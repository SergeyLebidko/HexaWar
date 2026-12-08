"""Карточка результатов: счёт, победитель и новая партия.

Показывается, когда партия окончена: по лимиту ходов или потому, что
играть больше некуда. Из неё же начинается следующая партия, поэтому
отдельного меню после игры нет.
"""
import pygame as pg

from hexawar.fonts import fonts
from hexawar.settings import H, W
from hexawar.theme import theme
from hexawar.view.renderer import Layer
from hexawar.view.widgets import Button, draw_panel

BLACK, WHITE = 1, 2

TITLES = {
    WHITE: 'Победили белые',
    BLACK: 'Победили чёрные',
    0: 'Ничья',
}


class ResultScreen(Layer):
    """Карточка итогов партии."""

    CARD_WIDTH = 470
    CARD_HEIGHT = 330

    def __init__(self, sc):
        Layer.__init__(self, sc)
        self.visible = False
        self.summary = None
        self.button = Button(
            (0, 0, 240, 46), 'Новая партия', 'new_game',
            primary=True, font_size=18)

    @property
    def card(self):
        return pg.Rect(0, 0, self.CARD_WIDTH, self.CARD_HEIGHT).move(
            (W - self.CARD_WIDTH) // 2, (H - self.CARD_HEIGHT) // 2)

    def open(self, summary):
        self.summary = summary
        self.visible = True
        card = self.card
        self.button.rect.centerx = card.centerx
        self.button.rect.bottom = card.bottom - 34
        self.invalidate_all()

    def action_at(self, pos):
        if self.visible and self.button.hit(pos):
            return self.button.action
        return None

    def set_hover(self, pos):
        if not self.visible:
            return False
        if self.button.set_hover(pos):
            self.invalidate(self.bounds)
            return True
        return False

    def redraw(self, rect):
        self.surface.fill((0, 0, 0, 0), rect)
        if not self.visible or self.summary is None:
            return

        self.surface.fill((*theme['vignette'], 200), rect)

        card = self.card
        draw_panel(self.surface, card, radius=20, shadow=14)
        color = theme['panel_fill']
        pg.draw.rect(self.surface, (color[0], color[1], color[2], 255),
                     card.inflate(-2, -2), border_radius=20)

        winner = self.summary.get('winner')
        title_text = TITLES.get(winner, 'Партия окончена')
        title = fonts.bold(28).render(title_text, True, theme['text_primary'])
        self.surface.blit(title, title.get_rect(center=(card.centerx,
                                                        card.y + 56)))

        reason = self.summary.get('reason', '')
        if reason:
            text = fonts.medium(15).render(reason, True,
                                           theme['text_secondary'])
            self.surface.blit(text, text.get_rect(center=(card.centerx,
                                                          card.y + 90)))

        points = self.summary.get('points', {})
        self._draw_row(card, card.y + 150, 'Белые', points.get(WHITE, 0),
                       'white')
        self._draw_row(card, card.y + 200, 'Чёрные', points.get(BLACK, 0),
                       'black')

        self.button.draw(self.surface)

    def _draw_row(self, card, y, name, points, side):
        """Строка счёта: название стороны и очки.

        Цветная метка слева повторяет цвет гексов на поле, чтобы не
        приходилось сверяться с подписью.
        """
        fill = theme.tile_fill(WHITE if side == 'white' else BLACK)
        marker = pg.Rect(card.x + 60, y - 12, 24, 24)
        pg.draw.rect(self.surface, fill, marker, border_radius=6)
        pg.draw.rect(self.surface, theme['seam'], marker, width=1,
                     border_radius=6)

        label = fonts.medium(19).render(name, True, theme['text_primary'])
        self.surface.blit(label, label.get_rect(midleft=(card.x + 98, y)))

        value = fonts.bold(26).render(str(points), True, theme['text_primary'])
        self.surface.blit(value, value.get_rect(midright=(card.right - 60, y)))
