"""Экран новой партии: размер поля и сторона игрока.

Показывается при запуске и по кнопке «Новая партия». Здесь же выбирается,
за кого играет человек: белые всегда ходят первыми, чёрными — компьютер,
но сторону игрока можно выбрать любую.

Вход в партию один — этот экран: отладочные переключатели размера и кисти
из панели убраны, чтобы состояние поля менялось только здесь.
"""
import pygame as pg

from config import MAP_SIZES, map_config
from hexawar.fonts import fonts
from hexawar.core.influence import BLACK, WHITE
from hexawar.view.renderer import Layer
from hexawar.settings import H, W
from hexawar.theme import theme
from hexawar.view.widgets import Button, draw_panel

# Подписи размеров: буква, полное название и число клеток.
SIZE_LABELS = {
    'S': ('Маленькая', '9 × 8'),
    'M': ('Средняя', '14 × 11'),
    'L': ('Большая', '19 × 14'),
}

# Подписи сторон: что видит игрок на кнопке выбора.
SIDE_LABELS = {
    WHITE: 'Белые',
    BLACK: 'Чёрные',
}


class StartScreen(Layer):
    """Карточка выбора размера поля и стороны игрока."""

    CARD_WIDTH = 460
    CARD_HEIGHT = 470

    def __init__(self, sc):
        Layer.__init__(self, sc)
        self.visible = True
        self.selected = map_config.size
        # За кого играет человек. Компьютер получает противоположную сторону.
        self.human_side = WHITE
        self.buttons = self._build_buttons()

    @property
    def card(self):
        return pg.Rect(0, 0, self.CARD_WIDTH, self.CARD_HEIGHT).move(
            (W - self.CARD_WIDTH) // 2, (H - self.CARD_HEIGHT) // 2)

    def _build_buttons(self):
        card = self.card
        buttons = []

        # Первая строка — размер поля.
        width = (self.CARD_WIDTH - 80 - 20) // 3
        size_top = card.y + 122
        for index, size in enumerate(('S', 'M', 'L')):
            rect = (card.x + 40 + index * (width + 10), size_top, width, 66)
            buttons.append(Button(rect, size, ('size', size), font_size=24))

        # Вторая строка — сторона игрока.
        side_top = size_top + 116
        half = (self.CARD_WIDTH - 80 - 12) // 2
        for index, side in enumerate((WHITE, BLACK)):
            rect = (card.x + 40 + index * (half + 12), side_top, half, 56)
            buttons.append(Button(rect, SIDE_LABELS[side], ('side', side),
                                  font_size=18))

        buttons.append(Button(
            (card.centerx - 110, card.bottom - 76, 220, 44),
            'Начать партию', 'start', primary=True, font_size=18))
        return buttons

    def open(self):
        """Открывает экран, подтягивая текущие настройки в подсветку."""
        self.visible = True
        self.selected = map_config.size
        self._sync_active()
        self.invalidate_all()

    def close(self):
        self.visible = False
        self.invalidate_all()

    def select_size(self, size):
        if size in MAP_SIZES:
            self.selected = size
            self._sync_active()
            self.invalidate(self.bounds)

    def select_side(self, side):
        if side in (WHITE, BLACK):
            self.human_side = side
            self._sync_active()
            self.invalidate(self.bounds)

    def _sync_active(self):
        for button in self.buttons:
            if not isinstance(button.action, tuple):
                continue
            kind, value = button.action
            if kind == 'size':
                button.active = value == self.selected
            elif kind == 'side':
                button.active = value == self.human_side

    def action_at(self, pos):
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

    def redraw(self, rect):
        self.surface.fill((0, 0, 0, 0), rect)
        if not self.visible:
            return

        # Затемнение: карточка должна читаться как отдельный экран, а не
        # как надпись поверх поля.
        self.surface.fill((*theme['vignette'], 190), rect)

        card = self.card
        draw_panel(self.surface, card, radius=20, shadow=14)
        color = theme['panel_fill']
        pg.draw.rect(self.surface, (color[0], color[1], color[2], 255),
                     card.inflate(-2, -2), border_radius=20)

        title = fonts.bold(26).render('Новая партия', True,
                                      theme['text_primary'])
        self.surface.blit(title, title.get_rect(center=(card.centerx,
                                                        card.y + 44)))

        self._label('Размер поля', card.y + 96)
        self._label('Ваша сторона', card.y + 210)

        self._sync_active()
        for button in self.buttons:
            button.draw(self.surface)

        # Под выбором — расшифровка, чтобы не решать вслепую.
        name, cells = SIZE_LABELS[self.selected]
        caption = '%s, %s клеток' % (name, cells)
        self._hint(caption, card.y + 322)

        # Кто какими играет и кто ходит первым.
        if self.human_side == WHITE:
            roles = 'Вы играете белыми, компьютер — чёрными'
        else:
            roles = 'Вы играете чёрными, компьютер — белыми'
        self._hint(roles, card.y + 348)
        self._hint('Белые всегда ходят первыми', card.y + 372)

    def _label(self, text, y):
        """Подпись раздела внутри карточки."""
        card = self.card
        rendered = fonts.medium(14).render(text, True, theme['text_secondary'])
        self.surface.blit(rendered, rendered.get_rect(center=(card.centerx, y)))

    def _hint(self, text, y):
        card = self.card
        rendered = fonts.medium(14).render(text, True, theme['text_secondary'])
        self.surface.blit(rendered, rendered.get_rect(center=(card.centerx, y)))
