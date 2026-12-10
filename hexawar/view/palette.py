"""Палитра фигур: плавающая панель внизу по центру.

Пока новых фигур нет, панель пуста: она показывает только воина, потому что
играть можно лишь им. Устроена так, чтобы типы добавлялись списком, без
правки отрисовки.

Панель плавает над полем, а не занимает полосу: поле на больших картах и так
почти во всё окно, и отнимать у него высоту значило бы уменьшать гексы.
Если панель закрывает нужные клетки, игрок сдвигает поле — за это отвечает
камера.

Модуль не знает про правила игры: он рисует то, что ему передали, и
возвращает действие кликом. Так же устроена верхняя панель.
"""
import pygame as pg

from hexawar.fonts import fonts
from hexawar.settings import W
from hexawar.theme import theme
from hexawar.view.renderer import Layer
from hexawar.view.widgets import icon_image

# Зазоры между панелью и краями окна.
GAP = 15

# Высота панели. Хватает на иконку 28 px и подпись под ней.
PALETTE_HEIGHT = 68

# Размеры ячейки фигуры.
CELL_PAD = 10
ICON_SIZE = 28
NAME_FONT = 12
COUNT_FONT = 11

# Предельная ширина панели: дальше ячейки начнут сжиматься. Пока фигур
# немного, ограничение не действует — оно на будущее.
MAX_WIDTH = W - 2 * GAP

# Место кнопки вызова панели: левый нижний угол, под панелью.
TOGGLE_SIZE = 38


class Palette(Layer):
    """Панель доступных фигур: список ячеек и выбор текущей."""

    def __init__(self, sc, figures=None):
        Layer.__init__(self, sc)
        self.visible = False
        # Список фигур: (id, подпись, остаток или None для «без лимита»).
        # Пока в игре один воин, ограничений нет — отсюда None.
        self.figures = list(figures) if figures else [('warrior', 'Воин', None)]
        self.selected = self.figures[0][0]
        self.hover_action = None
        self._cells = []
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
        """Считает место панели и ячеек по текущему набору фигур."""
        font = fonts.medium(NAME_FONT)
        widths = []
        for _, name, _ in self.figures:
            text = font.render(name, True, (0, 0, 0)).get_width()
            widths.append(max(ICON_SIZE, text) + CELL_PAD * 2)

        gap = 6
        total = sum(widths) + gap * (len(widths) - 1) + CELL_PAD * 2
        # Крестик закрытия справа в заголовке панели не нужен: панель
        # закрывается той же кнопкой слева внизу. Здесь только ячейки.

        width = min(total, MAX_WIDTH)
        left = (W - width) // 2
        top = self.surface.get_height() - GAP - PALETTE_HEIGHT

        cells = []
        x = left + CELL_PAD
        pad = (width - CELL_PAD * 2 - sum(widths)) // max(1, len(widths) - 1) \
            if len(widths) > 1 else 0
        pad = max(0, min(gap, pad))
        for index, (figure_id, name, _) in enumerate(self.figures):
            rect = pg.Rect(x, top + (PALETTE_HEIGHT - 52) // 2,
                           widths[index], 52)
            cells.append((rect, ('pick', figure_id)))
            x += widths[index] + pad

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
        if any(f[0] == figure_id for f in self.figures):
            self.selected = figure_id
            self.invalidate(self.bounds)
            return True
        return False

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
        count_font = fonts.medium(COUNT_FONT)

        for rect, action in self._cells:
            figure_id = action[1]
            selected = figure_id == self.selected
            hovered = action == self.hover_action

            if selected:
                fill = theme['button_primary']
            elif hovered:
                fill = theme['button_secondary_hover']
            else:
                fill = theme['button_secondary']
            pg.draw.rect(self.surface, fill, rect, border_radius=8)
            if not selected:
                pg.draw.rect(self.surface, theme['button_border'], rect,
                             width=1, border_radius=8)

            text_color = (theme['button_primary_text'] if selected
                          else theme['button_secondary_text'])
            icon = icon_image('hex', ICON_SIZE, text_color)
            self.surface.blit(icon, icon.get_rect(
                center=(rect.centerx, rect.y + 17)))

            entry = next((f for f in self.figures if f[0] == figure_id), None)
            label = entry[1] if entry else ''
            limit = entry[2] if entry else None

            text = name_font.render(label, True, text_color)
            self.surface.blit(text, text.get_rect(
                center=(rect.centerx, rect.y + 36)))

            if limit is not None:
                badge = count_font.render(str(limit), True, text_color)
                self.surface.blit(badge, badge.get_rect(
                    topright=(rect.right - 5, rect.y + 3)))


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
