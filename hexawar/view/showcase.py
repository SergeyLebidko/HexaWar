"""Витрина гексов: все состояния в одном окне.

Отдельный экран нужен для подбора оттенков: чёрный и белый гексы на подложке
выглядят иначе, чем по отдельности, а объём усиливает разницу между заливкой
и кромкой. Здесь все варианты стоят рядом, поэтому сравнивать их можно
глазами, а не на словах.

Показываются: пустая ячейка, гексы обоих игроков, они же под курсором и
несколько масштабов — кэш спрайтов квантует масштаб, и на витрине видно,
как выглядит каждый шаг.
"""
import pygame as pg

from config import map_config
from hexawar.fonts import fonts
from hexawar.view.renderer import Layer
from hexawar.settings import W, H
from hexawar.view.sprites import cache
from hexawar.theme import theme
from hexawar.view.widgets import draw_panel

# Строки витрины: подпись, владелец, подсветка.
ROWS = (
    ('Пустая ячейка', 0, False),
    ('Чёрные', 1, False),
    ('Белые', 2, False),
    ('Чёрные под курсором', 1, True),
    ('Белые под курсором', 2, True),
)

# Масштабы слева направо. 1.0 — базовый размер гекса на карте.
COLUMNS = (0.55, 0.75, 1.0, 1.25)


class Showcase(Layer):
    """Полноэкранный слой-витрина. Рисуется только когда открыт."""

    CARD_MARGIN = 70
    LABEL_WIDTH = 210

    def __init__(self, sc):
        Layer.__init__(self, sc)
        self.visible = False

    def toggle(self):
        self.visible = not self.visible
        self.invalidate_all()

    def close(self):
        if self.visible:
            self.visible = False
            self.invalidate_all()

    @property
    def card(self):
        return pg.Rect(self.CARD_MARGIN, self.CARD_MARGIN,
                       W - self.CARD_MARGIN * 2, H - self.CARD_MARGIN * 2)

    def layout(self):
        """Возвращает (карточка, сетка ячеек, вертикальный шаг).

        Сетка считается один раз на кадр, чтобы подписи и гексы не могли
        разъехаться из-за разных формул.
        """
        card = self.card
        top = card.y + 130
        bottom = card.bottom - 60
        row_height = (bottom - top) / len(ROWS)
        left = card.x + self.LABEL_WIDTH
        right = card.right - 40
        col_width = (right - left) / len(COLUMNS)
        columns = [left + col_width * (index + 0.5) for index in range(len(COLUMNS))]
        return card, columns, top, row_height

    def redraw(self, rect):
        self.surface.fill((0, 0, 0, 0), rect)
        if not self.visible:
            return

        # Затемнение под витриной: она закрывает карту и должна читаться как
        # отдельный экран, а не как надпись поверх поля.
        self.surface.fill((*theme['vignette'], 190), rect)

        card, columns, top, row_height = self.layout()
        draw_panel(self.surface, card, radius=20, shadow=14)

        # Панель полупрозрачна для карточек интерфейса, но под витриной лежит
        # карта: если оставить альфу, сквозь витрину просвечивают гексы. Здесь
        # подложка должна быть плотной.
        self._fill_opaque(card.inflate(-2, -2), 20)

        title = fonts.bold(26).render('Витрина гексов', True, theme['text_primary'])
        self.surface.blit(title, title.get_rect(center=(card.centerx, card.y + 44)))

        hint = fonts.medium(15).render(
            'F2 — закрыть   ·   колесо — объёмные/плоские',
            True, theme['text_secondary'])
        self.surface.blit(hint, hint.get_rect(center=(card.centerx, card.y + 76)))

        fit = self._fit_scale(row_height, columns)
        for row_index, (label, owner, hover) in enumerate(ROWS):
            center_y = int(top + row_height * (row_index + 0.5))
            text = fonts.medium(16).render(label, True, theme['text_primary'])
            self.surface.blit(text, text.get_rect(midleft=(card.x + 36, center_y)))

            for center_x, scale in zip(columns, COLUMNS):
                sprite = cache.hex_sprite(owner, scale=scale * fit, hover=hover)
                self.surface.blit(sprite, sprite.get_rect(center=(center_x, center_y)))

        legend = fonts.medium(14).render(
            'слева направо: масштаб %s' % ', '.join('%.2f' % s for s in COLUMNS),
            True, theme['text_secondary'])
        self.surface.blit(legend, legend.get_rect(center=(card.centerx, card.bottom - 34)))

    def _fill_opaque(self, rect, radius):
        """Заливает карточку непрозрачным цветом темы."""
        color = theme['panel_fill']
        opaque = (color[0], color[1], color[2], 255)
        pg.draw.rect(self.surface, opaque, rect, border_radius=radius)
        pg.draw.rect(self.surface, theme['panel_border'], rect,
                     width=1, border_radius=radius)

    @staticmethod
    def _fit_scale(row_height, columns):
        """Масштаб, при котором самый крупный столбец помещается в ячейку."""
        radius = map_config.radius + 26  # запас под тень и свечение
        cell_width = columns[1] - columns[0] if len(columns) > 1 else row_height
        limit = min(row_height, cell_width) / (radius * 2)
        return max(0.3, min(1.0, limit))
