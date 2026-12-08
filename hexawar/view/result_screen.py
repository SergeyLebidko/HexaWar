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

    CARD_WIDTH = 520
    CARD_HEIGHT = 440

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
        self._draw_table(card, card.y + 134, WHITE, 'Белые', points.get(WHITE))
        self._draw_table(card, card.y + 236, BLACK, 'Чёрные', points.get(BLACK))

        self.button.draw(self.surface)

    def _draw_table(self, card, top, owner, name, score):
        """Блок одной стороны: заголовок и разбивка «гексы / звёзды / всего».

        Разбивка объясняет правило без чтения документации: видно, что дали
        гексы, что звёзды и как из этого получился итог.
        """
        from hexawar.core.scoring import HEX_POINTS, STAR_POINTS, Score

        if score is None:
            score = Score()
        left = card.x + 40
        right = card.right - 40

        # Метка цвета фракции и название.
        fill = theme.tile_fill(owner)
        marker = pg.Rect(left, top, 18, 18)
        pg.draw.rect(self.surface, fill, marker, border_radius=5)
        pg.draw.rect(self.surface, theme['seam'], marker, width=1,
                     border_radius=5)
        header = fonts.semibold(17).render(name, True, theme['text_primary'])
        self.surface.blit(header, header.get_rect(midleft=(left + 28,
                                                           top + 9)))

        total = fonts.bold(26).render(str(score.total), True,
                                      theme['text_primary'])
        self.surface.blit(total, total.get_rect(midright=(right, top + 10)))

        muted = theme['text_secondary']
        row_y = top + 34
        row = fonts.medium(14).render(
            'гексы %d × %d = %d' % (score.hexes, HEX_POINTS,
                                    score.hex_points), True, muted)
        self.surface.blit(row, row.get_rect(topleft=(left + 28, row_y)))

        stars = fonts.medium(14).render(
            'звёзды %d × %d = %d' % (score.stars, STAR_POINTS,
                                     score.star_points), True, muted)
        self.surface.blit(stars, stars.get_rect(topleft=(left + 28, row_y + 20)))


