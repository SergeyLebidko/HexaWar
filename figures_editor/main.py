"""Редактор фигур HexaWar: доска, клики и сохранение.

Самостоятельное приложение: не импортирует пакет hexawar и не участвует в
игре. Предназначено для того, чтобы нарисовать зону влияния фигуры и
сохранить её в figures/<id>.json. После разработки каталог удаляется
целиком и ничего не ломает.

Запуск:

    python figures_editor/main.py                 обычный запуск
    python figures_editor/main.py --selftest      кадр в PNG без окна
    python figures_editor/main.py --out DIR       куда писать фигуры

Отрисовка намеренно схематичная: плоская сетка и крупные цифры. Редактор
должен показывать параметры фигуры, а не изображать игровое поле — цифры
на настоящем гексе с фаской и швами в мелком масштабе тонут.
"""
import argparse
import os
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(BASE_DIR)
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

import pygame as pg  # noqa: E402

import export  # noqa: E402
from board import Board, axial_to_pixel, hexagon_points  # noqa: E402

W, H = 1180, 900
HEADER = 96
FOOTER = 62
FPS = 60

# Радиус доски в клетках и размер гекса в пикселях. Высота доски радиуса R
# равна 3*size*R + 2*size, поэтому при R=10 и size=22 она занимает 704 px —
# ровно в доступную полосу между шапкой и подвалом.
RADIUS = 10
HEX_SIZE = 22

BG = (28, 32, 40)
HEX_EMPTY = (58, 64, 76)
HEX_BORDER = (92, 100, 116)
HEX_ONE = (86, 146, 176)
HEX_TWO = (44, 168, 162)
CENTER_FILL = (74, 62, 50)
CENTER_BORDER = (220, 186, 120)
TEXT = (232, 240, 248)
TEXT_DIM = (150, 164, 182)
ACCENT = (44, 168, 162)
WARN = (232, 130, 110)


def font(size, bold=False):
    """Шрифт с запасным вариантом: редактор не должен зависеть от ассетов."""
    for name in ('inter,dejavusans,liberationsans', 'dejavusans',
                 'liberationsans'):
        try:
            return pg.font.SysFont(name, size, bold=bold)
        except Exception:
            continue
    return pg.font.Font(None, size)


class Editor:
    def __init__(self, out_dir=None):
        self.board = Board(RADIUS)
        self.out_dir = out_dir or export.FIGURE_DIR
        self.name = ''
        self.filename = ''
        self.filename_touched = False
        self.focus = 'name'
        self.message = ''
        self.message_ok = True
        self.dragging = False
        self.brush = 1
        self.mouse = None
        self.center = (W // 2, HEADER + (H - HEADER - FOOTER) // 2)

    # --- координаты ---

    def cell_at(self, pos):
        """Клетка под точкой экрана или None.

        Перебор всех клеток доски: их 330, и это проще и надёжнее, чем
        обратное преобразование, в котором легко ошибиться на границе.
        """
        best = None
        best_distance = None
        for dq, dr in self.board.cells:
            x, y = self.cell_center(dq, dr)
            distance = ((pos[0] - x) ** 2 + (pos[1] - y) ** 2) ** 0.5
            if distance <= HEX_SIZE and (best_distance is None
                                         or distance < best_distance):
                best, best_distance = (dq, dr), distance
        return best

    def cell_center(self, dq, dr):
        dx, dy = axial_to_pixel(dq, dr, HEX_SIZE)
        return self.center[0] + dx, self.center[1] + dy

    # --- прямоугольники шапки и подвала ---
    #
    # Все они считаются в одном месте: отрисовка берёт готовый прямоугольник,
    # и попадание мышью проверяется по нему же. Разъехавшиеся «где нарисовано»
    # и «куда кликать» — самая частая причина неработающих кнопок.

    NAME_FIELD = pg.Rect(28, 50, 360, 32)
    FILE_FIELD = pg.Rect(430, 50, 300, 32)

    def field_rect(self, kind):
        return self.NAME_FIELD if kind == 'name' else self.FILE_FIELD

    @property
    def save_button(self):
        return pg.Rect(W - 210, H - FOOTER + 8, 180, 34)

    @property
    def clear_button(self):
        return pg.Rect(W - 400, H - FOOTER + 8, 170, 34)

    # --- ввод ---

    def handle_key(self, event):
        if event.key == pg.K_ESCAPE:
            return 'quit'
        if event.key == pg.K_TAB:
            self.focus = 'file' if self.focus == 'name' else 'name'
            return None
        if event.key in (pg.K_RETURN, pg.K_KP_ENTER):
            self.save()
            return None
        if event.key == pg.K_BACKSPACE:
            if self.focus == 'name':
                self.name = self.name[:-1]
            elif self.focus == 'file':
                self.filename = self.filename[:-1]
                self.filename_touched = True
            return None

        text = event.unicode
        if not text or not text.isprintable():
            return None
        if self.focus == 'name':
            self.name += text
        elif self.focus == 'file':
            self.filename = export.normalize_filename(self.filename + text)
            self.filename_touched = True
        return None

    def handle_click(self, pos, right=False, double=False):
        # Сначала шапка и подвал: они перекрывают края доски, и клик по
        # кнопке не должен заодно закрашивать клетку под ней.
        for kind in ('name', 'file'):
            if self.field_rect(kind).collidepoint(pos):
                self.focus = kind
                return
        if self.save_button.collidepoint(pos):
            self.save()
            return
        if self.clear_button.collidepoint(pos):
            self.board.clear()
            self.message = 'Доска очищена'
            self.message_ok = True
            return

        # Клик по доске не снимает фокус с поля: иначе набранный текст потом
        # некуда печатать, и символы молча теряются. Чтобы вернуться к доске,
        # фокус и так не мешает — клавиши обрабатываются отдельно.
        cell = self.cell_at(pos)
        if cell is None:
            self.dragging = False
            return
        if right:
            self.board.set(cell[0], cell[1], 0)
            return
        if double:
            self.board.set(cell[0], cell[1], 0)
            return
        self.board.cycle(cell[0], cell[1])
        self.dragging = True
        self.brush = self.board.drawing_brush(cell[0], cell[1])

    def handle_drag(self, pos):
        if not self.dragging:
            return
        cell = self.cell_at(pos)
        if cell is not None:
            self.board.set(cell[0], cell[1], self.brush)

    def save(self):
        filename = self.filename or export.normalize_filename(self.name)
        try:
            path = export.save(self.name, filename, self.board.payload(),
                               self.out_dir)
        except export.SaveError as error:
            self.message = str(error)
            self.message_ok = False
            return False
        try:
            shown = os.path.relpath(path, _ROOT)
        except ValueError:
            shown = path
        self.message = 'Сохранено: %s' % shown
        self.message_ok = True
        return True

    # --- отрисовка ---

    def draw(self, surface):
        surface.fill(BG)
        self._draw_header(surface)
        self._draw_board(surface)
        self._draw_footer(surface)

    def _draw_header(self, surface):
        title = font(21, bold=True).render('Редактор фигур', True, TEXT)
        surface.blit(title, (28, 12))

        hint_text = ('клик: 0 → 1 → 2 → 0    правый клик: стереть    '
                     'Tab: поле    Enter: сохранить')
        hint = font(13).render(hint_text, True, TEXT_DIM)
        surface.blit(hint, (W - 28 - hint.get_width(), 18))

        # Два поля ввода: название и имя файла.
        self._draw_field(surface, 'Название', self.name or '', 'name')
        shown = self.filename or export.normalize_filename(self.name)
        self._draw_field(surface, 'Файл', shown + '.json' if shown else '',
                         'file')

    def _draw_field(self, surface, label, value, kind):
        rect = self.field_rect(kind)
        focused = self.focus == kind
        border = ACCENT if focused else HEX_BORDER
        pg.draw.rect(surface, (20, 24, 30), rect, border_radius=6)
        pg.draw.rect(surface, border, rect, width=1, border_radius=6)

        caption = font(12).render(label, True, TEXT_DIM)
        surface.blit(caption, (rect.x + 2, rect.y + 9))

        text = font(17).render(value, True, TEXT)
        surface.blit(text, (rect.x + 78, rect.y + 7))

        # Курсор в активном поле: без него непонятно, куда печатается текст.
        if focused:
            caret_x = rect.x + 80 + text.get_width()
            pg.draw.line(surface, TEXT, (caret_x, rect.y + 8),
                         (caret_x, rect.bottom - 8), 2)

    def _draw_board(self, surface):
        # Центр — фигура. Рисуется первым, чтобы соседи легли поверх.
        cx, cy = self.center
        pg.draw.polygon(surface, CENTER_FILL,
                         hexagon_points(cx, cy, HEX_SIZE))
        pg.draw.polygon(surface, CENTER_BORDER,
                         hexagon_points(cx, cy, HEX_SIZE), 3)
        # Подпись «фигура» не влезает в мелкий центр: клетка и так выделена
        # цветом и толстой обводкой, а пояснение стоит в шапке.
        mark = font(11, bold=True).render('•', True, CENTER_BORDER)
        surface.blit(mark, mark.get_rect(center=(cx, cy - 2)))

        number = font(16, bold=True)
        for dq, dr in self.board.cells:
            x, y = self.cell_center(dq, dr)
            power = self.board.get(dq, dr)
            fill = {0: HEX_EMPTY, 1: HEX_ONE, 2: HEX_TWO}[power]
            points = hexagon_points(x, y, HEX_SIZE - 1)
            pg.draw.polygon(surface, fill, points)
            pg.draw.polygon(surface, HEX_BORDER, points, 1)
            if power:
                text = number.render(str(power), True, (10, 24, 30))
                surface.blit(text, text.get_rect(center=(int(x), int(y))))

    def _draw_footer(self, surface):
        y = H - FOOTER + 12
        summary = 'Клеток: %d    Сумма силы: %d' % (
            len(self.board.power), self.board.total)
        text = font(15).render(summary, True, TEXT)
        surface.blit(text, (28, y))

        color = ACCENT if self.message_ok else WARN
        if self.message:
            message = font(14).render(self.message, True, color)
            surface.blit(message, (250, y + 2))

        self._draw_button(surface, self.clear_button, 'Очистить', ACCENT, False)
        self._draw_button(surface, self.save_button, 'Сохранить', ACCENT, True)

    def _draw_button(self, surface, rect, label, color, filled):
        if filled:
            pg.draw.rect(surface, color, rect, border_radius=8)
            text_color = (8, 30, 30)
        else:
            hover = self.mouse is not None and rect.collidepoint(self.mouse)
            pg.draw.rect(surface, (20, 24, 30), rect, border_radius=8)
            pg.draw.rect(surface, ACCENT if hover else HEX_BORDER, rect,
                         width=1, border_radius=8)
            text_color = TEXT
        text = font(16, bold=True).render(label, True, text_color)
        surface.blit(text, text.get_rect(center=rect.center))


def run(out_dir=None):
    pg.init()
    pg.display.set_caption('HexaWar — редактор фигур')
    surface = pg.display.set_mode((W, H))
    editor = Editor(out_dir)
    clock = pg.time.Clock()

    running = True
    while running:
        for event in pg.event.get():
            if event.type == pg.QUIT:
                running = False
            elif event.type == pg.KEYDOWN:
                running = editor.handle_key(event) != 'quit'
            elif event.type == pg.MOUSEBUTTONDOWN:
                if event.button == 1:
                    editor.handle_click(event.pos,
                                        double=(event.clicks == 2))
                elif event.button == 3:
                    editor.handle_click(event.pos, right=True)
            elif event.type == pg.MOUSEBUTTONUP:
                editor.dragging = False
            elif event.type == pg.MOUSEMOTION:
                editor.mouse = event.pos
                editor.handle_drag(event.pos)

        editor.draw(surface)
        pg.display.update()
        clock.tick(FPS)

    pg.quit()
    return 0


def selftest(out_dir):
    """Рисует один кадр с примером фигуры и сохраняет PNG без окна.

    Нужен, чтобы проверять вид редактора там, где нет экрана: в тестах и
    на машине разработчика.
    """
    os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
    pg.init()
    surface = pg.display.set_mode((W, H))
    editor = Editor(out_dir)
    editor.name = 'Разведчик'
    editor.filename = 'scout'
    example = {(0, -1): 2, (1, -1): 1, (2, -2): 2, (-1, 0): 1, (3, -1): 1}
    for cell, value in example.items():
        editor.board.set(cell[0], cell[1], value)
    editor.draw(surface)

    out = os.path.join(BASE_DIR, 'selftest.png')
    pg.image.save(surface, out)
    pg.quit()
    print('saved', out)
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description='Редактор фигур HexaWar')
    parser.add_argument('--selftest', action='store_true',
                        help='сохранить кадр в PNG и выйти')
    parser.add_argument('--out', default=None,
                        help='каталог для JSON (по умолчанию figures/)')
    args = parser.parse_args(argv)

    if args.selftest:
        return selftest(args.out)
    return run(args.out)


if __name__ == '__main__':
    sys.exit(main())
