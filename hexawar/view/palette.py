"""Палитра фигур: плавающая панель внизу по центру.

Панель показывает фигуры, доступные игроку, и возвращает выбранную.
Остаток у каждой фигуры задаёт вызывающий код: у воина его нет (``None``
значит «без лимита»), у сильных фигур он убывает с каждым ходом. Когда
остаток дошёл до нуля, ячейка гаснет и не выбирается.

Панель плавает над полем, а не занимает полосу: поле на больших картах и так
почти во всё окно, и отнимать у него высоту значило бы уменьшать гексы.
Если панель закрывает нужные клетки, игрок сдвигает поле — за это отвечает
камера.

Модуль не знает про правила игры: он рисует то, что ему передали. Список
фигур собирает вызывающий код из ``core/figures.py``.
"""
import pygame as pg

from hexawar.fonts import fonts
from hexawar.settings import W
from hexawar.theme import theme
from hexawar.view.renderer import Layer
from hexawar.view.widgets import icon_image

# Зазоры между панелью и краями окна.
GAP = 15

# Высота панели. Хватает на иконку и подпись под ней.
PALETTE_HEIGHT = 74

# Размеры ячейки фигуры.
CELL_PAD = 9
ICON_SIZE = 26
NAME_FONT = 12

# Радиус плашки под значком в палитре. Значок 26 px, половина — 13:
# плашка ровно по его квадрату, поэтому ободок не обрезает контур, а
# зазор до края ячейки остаётся.
ICON_PLATE_RADIUS = 13

# Предельная ширина панели: дальше ячейки начнут сжиматься.
MAX_WIDTH = W - 2 * GAP

# Место кнопки вызова панели: левый нижний угол.
TOGGLE_SIZE = 38


class Palette(Layer):
    """Панель доступных фигур: список ячеек и выбор текущей."""

    def __init__(self, sc, figures=None):
        Layer.__init__(self, sc)
        self.visible = False
        # Список фигур: (id, подпись, значок, остаток или None).
        # Пока правила не ведут учёт, остаток у всех None — «без лимита».
        self.figures = list(figures) if figures else [
            ('warrior', 'Воин', 'hex', None)]
        self.selected = self.figures[0][0]
        self.hover_action = None
        self._cells = []
        self._panel = pg.Rect(0, 0, 0, 0)
        self.invalidate(self.bounds)

    @property
    def bounds(self):
        return pg.Rect(0, 0, W, self.surface.get_height())

    # --- геометрия ---

    def cell_rects(self):
        """Прямоугольники ячеек, в порядке отрисовки.

        Возвращает список пар (rect, действие). Отрисовка и попадание мышью
        берут их из одного места — иначе кнопка рисуется там, где не
        нажимается. Раскладка считается здесь же, чтобы вызывающему коду не
        приходилось помнить о порядке вызовов.
        """
        self._layout()
        return self._cells

    def _layout(self):
        """Считает место панели и ячеек по текущему набору фигур.

        Все ячейки одинаковой ширины — по самой длинной подписи. Иначе
        панель выглядит рваной: «Воин» и «Блиндаж» заметно разной ширины,
        и глаз цепляется за это раньше, чем за значки.
        """
        font = fonts.medium(NAME_FONT)
        widest = 0
        for _, name, _, _ in self.figures:
            text = font.render(name, True, (0, 0, 0)).get_width()
            widest = max(widest, text)
        cell_width = max(ICON_SIZE, widest) + CELL_PAD * 2

        gap = 6
        total = cell_width * len(self.figures) + gap * (len(self.figures) - 1) \
            + CELL_PAD * 2

        width = min(total, MAX_WIDTH)
        left = (W - width) // 2
        top = self.surface.get_height() - GAP - PALETTE_HEIGHT

        cells = []
        x = left + CELL_PAD
        if len(self.figures) > 1:
            free = width - CELL_PAD * 2 - cell_width * len(self.figures)
            pad = max(0, min(gap, free // (len(self.figures) - 1)))
        else:
            pad = 0
        for figure_id, _, _, _ in self.figures:
            rect = pg.Rect(x, top + (PALETTE_HEIGHT - 56) // 2,
                           cell_width, 56)
            cells.append((rect, ('pick', figure_id)))
            x += cell_width + pad

        self._panel = pg.Rect(left, top, width, PALETTE_HEIGHT)
        self._cells = cells
        return self._panel

    @property
    def panel_rect(self):
        return self._layout()

    # --- ввод ---

    def action_at(self, pos):
        if not self.visible:
            return None
        self._layout()
        for rect, action in self._cells:
            if rect.collidepoint(pos):
                return action
        return None

    def set_hover(self, pos):
        if not self.visible:
            if self.hover_action is not None:
                self.hover_action = None
                return True
            return False
        self._layout()
        action = None
        for rect, cell_action in self._cells:
            if rect.collidepoint(pos):
                action = cell_action
                break
        if action != self.hover_action:
            self.hover_action = action
            self.invalidate(self.bounds)
            return True
        return False

    def select(self, figure_id):
        """Выбирает фигуру. Исчерпанную выбрать нельзя."""
        for entry in self.figures:
            if entry[0] != figure_id:
                continue
            if entry[3] == 0:
                return False
            self.selected = figure_id
            self.invalidate(self.bounds)
            return True
        return False

    def set_left(self, left_by_id):
        """Обновляет остатки фигур: ``{figure_id: остаток или None}``."""
        updated = []
        for figure_id, name, icon, left in self.figures:
            new_left = left_by_id.get(figure_id, left)
            updated.append((figure_id, name, icon, new_left))
        if updated == self.figures:
            return False
        self.figures = updated
        # Если выбранная фигура кончилась, выбор переходит на воина: иначе
        # следующий клик по полю молча не сработал бы.
        current = next((f for f in self.figures if f[0] == self.selected),
                       None)
        if current is None or current[3] == 0:
            self.selected = self.figures[0][0]
        self.invalidate(self.bounds)
        return True

    def open(self):
        self.visible = True
        self.invalidate(self.bounds)

    def close(self):
        self.visible = False
        self.invalidate(self.bounds)

    def toggle(self):
        if self.visible:
            self.close()
        else:
            self.open()

    # --- отрисовка ---

    def redraw(self, rect):
        self.surface.fill((0, 0, 0, 0), rect)
        if not self.visible:
            return

        panel = self._layout()
        if not panel.colliderect(rect):
            return

        # Подложка панели: плотная, чтобы фигуры читались на любом поле.
        pg.draw.rect(self.surface, (*theme['panel_fill'][:3], 250), panel,
                     border_radius=12)
        pg.draw.rect(self.surface, theme['panel_border'], panel, width=1,
                     border_radius=12)

        name_font = fonts.medium(NAME_FONT)
        by_id = {f[0]: f for f in self.figures}

        for cell_rect, action in self._cells:
            figure_id = action[1]
            entry = by_id.get(figure_id)
            icon_name = entry[2] if entry else 'hex'
            label = entry[1] if entry else ''
            limit = entry[3] if entry else None

            selected = figure_id == self.selected
            hovered = action == self.hover_action
            spent = limit == 0

            if spent:
                # Исчерпанная фигура гаснет и не реагирует на курсор: так
                # видно, что её больше не поставить, не пытаясь кликнуть.
                fill = theme['panel_fill']
                text_color = theme['text_secondary']
            elif selected:
                fill = theme['button_primary']
                text_color = theme['button_primary_text']
            elif hovered:
                fill = theme['button_secondary_hover']
                text_color = theme['button_secondary_text']
            else:
                fill = theme['button_secondary']
                text_color = theme['button_secondary_text']
            pg.draw.rect(self.surface, fill, cell_rect, border_radius=8)
            if not selected:
                pg.draw.rect(self.surface, theme['button_border'], cell_rect,
                             width=1, border_radius=8)
            # Значок фигуры — тот же янтарный силуэт на тёмной плашке, что и
            # на поле: игрок связывает кнопку с фигурой на гексе. Плашка
            # нужна и здесь: на светлых состояниях кнопки янтарь даёт
            # контраст 1.5–2.8, то есть силуэт без подложки не читался бы.
            icon_center = (cell_rect.centerx, cell_rect.y + 19)
            if spent:
                icon_color = theme['text_secondary']
            else:
                icon_color = theme['figure_accent']
                pg.draw.circle(self.surface, theme['figure_plate'],
                               icon_center, ICON_PLATE_RADIUS)
                pg.draw.circle(self.surface, theme['figure_plate_edge'],
                               icon_center, ICON_PLATE_RADIUS, 1)
            icon = icon_image(icon_name, ICON_SIZE, icon_color)
            self.surface.blit(icon, icon.get_rect(center=icon_center))

            text = name_font.render(label, True, text_color)
            self.surface.blit(text, text.get_rect(
                center=(cell_rect.centerx, cell_rect.y + 42)))

            if limit is not None:
                badge = name_font.render(str(limit), True, text_color)
                self.surface.blit(badge, badge.get_rect(
                    topright=(cell_rect.right - 4, cell_rect.y + 2)))


def palette_figures(directory=None):
    """Собирает список фигур для панели из каталога ``figures``.

    Значок фигуры совпадает с её идентификатором: так имя файла JSON и файл
    иконки не расходятся. Если иконки нет, будет нарисован hex — панель не
    сломается.
    """
    from hexawar.core import figures as figures_module

    # Порядок показа и значки задаются здесь: идентификатор фигуры — имя
    # файла JSON, и иконка ищется по нему же. Ряд идёт от простого к
    # сложному: воин, затем поддержка, затем тяжёлые фигуры с большой зоной.
    order = ['warrior', 'officer', 'dugou', 'machine_gun', 'mortar', 'drone',
             'howitzer']
    loaded = figures_module.load_all(directory)

    result = []
    for figure_id in order:
        figure = loaded.get(figure_id)
        if figure is not None:
            result.append((figure_id, figure.name, figure_id, None))
    # Фигуры вне известного порядка тоже показываем: набор растёт, и
    # забытая строка не должна прятать фигуру из панели.
    for figure_id, figure in loaded.items():
        if figure_id not in order:
            result.append((figure_id, figure.name, figure_id, None))
    return result or [('warrior', 'Воин', 'hex', None)]


class PaletteToggle(Layer):
    """Кнопка вызова палитры в левом нижнем углу.

    Отдельный слой, потому что кнопка живёт независимо от панели: панель
    может быть закрыта, а кнопка видна всегда.
    """

    def __init__(self, sc, action='toggle_palette'):
        Layer.__init__(self, sc)
        self.action = action
        self.hover = False
        self.visible = True
        self.invalidate(self.bounds)

    @property
    def bounds(self):
        return pg.Rect(0, 0, W, self.surface.get_height())

    @property
    def rect(self):
        return pg.Rect(GAP, self.surface.get_height() - GAP - TOGGLE_SIZE,
                       TOGGLE_SIZE, TOGGLE_SIZE)

    def action_at(self, pos):
        if self.visible and self.rect.collidepoint(pos):
            return self.action
        return None

    def set_hover(self, pos):
        hover = self.visible and self.rect.collidepoint(pos)
        if hover != self.hover:
            self.hover = hover
            self.invalidate(self.bounds)
            return True
        return False

    def redraw(self, rect):
        self.surface.fill((0, 0, 0, 0), rect)
        if not self.visible:
            return
        button = self.rect
        if not button.colliderect(rect):
            return
        fill = (theme['button_secondary_hover'] if self.hover
                else theme['button_secondary'])
        pg.draw.rect(self.surface, fill, button, border_radius=9)
        pg.draw.rect(self.surface, theme['button_border'], button, width=1,
                     border_radius=9)
        icon = icon_image('hex', TOGGLE_SIZE - 14,
                          theme['button_secondary_text'])
        self.surface.blit(icon, icon.get_rect(center=button.center))


class ResetViewButton(Layer):
    """Кнопка возврата поля в центр — вверху слева, под панелью счёта."""

    def __init__(self, sc, action='reset_view'):
        Layer.__init__(self, sc)
        self.action = action
        self.hover = False
        self.visible = True
        self.invalidate(self.bounds)

    @property
    def bounds(self):
        return pg.Rect(0, 0, W, self.surface.get_height())

    @property
    def rect(self):
        return pg.Rect(GAP, 66 + GAP, TOGGLE_SIZE, TOGGLE_SIZE)

    def action_at(self, pos):
        if self.visible and self.rect.collidepoint(pos):
            return self.action
        return None

    def set_hover(self, pos):
        hover = self.visible and self.rect.collidepoint(pos)
        if hover != self.hover:
            self.hover = hover
            self.invalidate(self.bounds)
            return True
        return False

    def redraw(self, rect):
        self.surface.fill((0, 0, 0, 0), rect)
        if not self.visible:
            return
        button = self.rect
        if not button.colliderect(rect):
            return
        fill = (theme['button_secondary_hover'] if self.hover
                else theme['button_secondary'])
        pg.draw.rect(self.surface, fill, button, border_radius=9)
        pg.draw.rect(self.surface, theme['button_border'], button, width=1,
                     border_radius=9)
        # Крест из четырёх уголков — знак «вернуть в центр».
        color = theme['button_secondary_text']
        cx, cy = button.center
        step = 9
        for dx, dy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
            start = (cx + dx * step, cy + dy * step)
            pg.draw.line(self.surface, color, start,
                         (start[0] - dx * 5, start[1]), 2)
            pg.draw.line(self.surface, color, start,
                         (start[0], start[1] - dy * 5), 2)
