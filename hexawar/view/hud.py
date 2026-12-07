"""Верхняя панель: размер карты, демо-заливка и статистика.

Панель занимает полную ширину окна и имеет плотную подложку: карта
начинается под ней, поэтому гексы не просвечивают сквозь кнопки. Слой
перерисовывается только при наведении или смене данных, а не каждый кадр.
"""
import pygame as pg

from config import map_config
from hexawar.fonts import fonts
from hexawar.view.renderer import Layer
from hexawar.settings import W
from hexawar.theme import theme
from hexawar.view.widgets import Button

PANEL_MARGIN = 16
BUTTON_HEIGHT = 34

# Высота, которую панель занимает в окне. Камера получает остальную часть.
# Шапка: отступ, ряд кнопок и нижний отступ.
# Считается явно, иначе строка подсказки вылезает на карту.
HUD_HEIGHT = 84


class Hud(Layer):
    def __init__(self, sc):
        Layer.__init__(self, sc)
        self.owner = 1
        self.zoom = 1.0
        self.fps = 0.0
        self.counts = {0: 0, 1: 0, 2: 0}
        self.hint = ''
        self.buttons = self._build_buttons()
        # Подсветка кнопок должна быть верной с первого кадра, до перерисовки.
        self._sync_active()
        self.invalidate(self.bounds)

    def _build_buttons(self):
        x = PANEL_MARGIN
        y = PANEL_MARGIN
        buttons = []

        def add(label, action, width):
            nonlocal x
            buttons.append(Button((x, y, width, BUTTON_HEIGHT), label, action))
            x += width + 6

        for size in ('S', 'M', 'L'):
            add(size, ('size', size), 36)
        x += 12
        add('Чёрные', ('owner', 1), 84)
        add('Белые', ('owner', 2), 76)
        add('Ластик', ('owner', 0), 78)
        x += 12
        add('Демо', 'demo', 70)
        add('Сброс', 'clear', 70)
        x += 12
        add('Витрина', 'showcase', 88)

        # Вторая строка целиком отдана подсказке о влиянии: вариантов
        # отрисовки больше нет, выбран один, поэтому переключать нечего.
        self._hint_x = PANEL_MARGIN + 4
        return buttons

    @property
    def bounds(self):
        return pg.Rect(0, 0, W, HUD_HEIGHT)

    @property
    def viewport(self):
        """Область окна, оставшаяся карте: (left, top, right, bottom)."""
        return 0, HUD_HEIGHT, W, self.surface.get_height()

    def action_at(self, pos):
        if pos[1] >= HUD_HEIGHT:
            return None
        for button in self.buttons:
            if button.hit(pos):
                return button.action
        return None

    def set_hover(self, pos):
        changed = False
        for button in self.buttons:
            changed = button.set_hover(pos) or changed
        if changed:
            self.invalidate(self.bounds)

    def set_owner(self, owner):
        """Выбирает активную кисть и сразу отражает это на панели.

        Флаг active у кнопок выставляется здесь, а не только при перерисовке:
        иначе состояние кнопки зависит от того, успел ли слой перерисоваться,
        и по нему нельзя судить о выбранной фракции.
        """
        if owner == self.owner:
            return
        self.owner = owner
        self._sync_active()
        self.invalidate(self.bounds)

    def set_hint(self, text):
        """Подсказка о влиянии под курсором.

        Обновляем только при изменении текста: подсказка меняется на каждом
        движении мыши, а перерисовывать панель ради того же текста незачем.
        """
        if text == self.hint:
            return
        self.hint = text
        self.invalidate(self.bounds)

    def _sync_active(self):
        """Синхронизирует подсветку кнопок с текущим размером и кистью."""
        for button in self.buttons:
            if isinstance(button.action, tuple):
                kind, value = button.action
                if kind == 'size':
                    button.active = value == map_config.size
                elif kind == 'owner':
                    button.active = value == self.owner
            else:
                button.active = False

    def set_stats(self, zoom, counts, fps):
        """Обновляет строку состояния справа на панели.

        FPS округляется: перерисовывать панель шестьдесят раз в секунду
        из-за колебаний счётчика бессмысленно.
        """
        rounded_fps = int(fps)
        if (abs(zoom - self.zoom) < 0.005 and counts == self.counts
                and rounded_fps == int(self.fps)):
            return
        self.zoom = zoom
        self.counts = counts
        self.fps = float(rounded_fps)
        self.invalidate(self.bounds)

    def refresh(self):
        self.invalidate(self.bounds)

    def redraw(self, rect):
        self.surface.fill((0, 0, 0, 0), rect)
        bounds = self.bounds
        if not rect.colliderect(bounds):
            return

        # Плотная подложка на всю ширину. Панель полупрозрачна у карточек
        # интерфейса, но здесь под ней карта — если оставить альфу, сквозь
        # кнопки будут просвечивать гексы.
        color = theme['panel_fill']
        pg.draw.rect(self.surface, (color[0], color[1], color[2], 255), bounds)
        pg.draw.line(self.surface, theme['panel_border'],
                     (bounds.left, bounds.bottom - 1),
                     (bounds.right, bounds.bottom - 1))

        self._sync_active()
        for button in self.buttons:
            button.draw(self.surface)

        self._draw_status()
        self._draw_stats()

    def _draw_status(self):
        """Вторая строка панели: подсказка о влиянии под курсором."""
        if not self.hint:
            return
        font = fonts.medium(14)
        hint = font.render(self.hint, True, theme['text_primary'])
        self.surface.blit(hint, (self._hint_x,
                                 PANEL_MARGIN + BUTTON_HEIGHT + 9))

    def _draw_stats(self):
        """Счётчики справа на панели."""
        text = ('%d×%d   зум %.2f   чёрные %d   белые %d   %d FPS'
                % (map_config.cols, map_config.rows, self.zoom,
                   self.counts.get(1, 0), self.counts.get(2, 0), int(self.fps)))
        rendered = fonts.medium(14).render(text, True, theme['text_secondary'])
        rect = rendered.get_rect()
        rect.topright = (W - PANEL_MARGIN, PANEL_MARGIN + 10)
        self.surface.blit(rendered, rect)
