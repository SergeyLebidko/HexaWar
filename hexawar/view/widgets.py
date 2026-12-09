"""Кнопки и панели в стиле Hexagon.

Общие элементы интерфейса: скруглённая панель с мягкой тенью и кнопка
с тремя состояниями (обычное, под курсором, нажата/активна). Всё рисуется
векторно, без ассетов, поэтому масштабируется и перекрашивается под тему
без пересборки картинок.

Кнопка умеет быть иконкой: вместо подписи ей передаётся SVG-файл. Тогда
текста нет, а картинка центрируется и красится в цвет текста кнопки —
так иконка остаётся читаемой в любом состоянии.
"""
import io
import os

import pygame as pg

from hexawar.fonts import fonts
from hexawar.theme import theme

ICON_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    'assets', 'icons')

# Готовые иконки по (имя, размер, цвет): растеризация SVG стоит заметно
# дороже, чем блит готовой картинки, а панель перерисовывается часто.
_icon_cache = {}


def draw_panel(surface, rect, radius=16, shadow=6):
    """Скруглённая панель с тенью и тонкой обводкой."""
    if shadow:
        shadow_surface = pg.Surface((rect.width, rect.height), pg.SRCALPHA)
        pg.draw.rect(shadow_surface, theme['panel_shadow'],
                     shadow_surface.get_rect(), border_radius=radius)
        shadow_surface = pg.transform.box_blur(shadow_surface, shadow)
        surface.blit(shadow_surface, (rect.x, rect.y + 3))

    pg.draw.rect(surface, theme['panel_fill'], rect, border_radius=radius)
    pg.draw.rect(surface, theme['panel_border'], rect, width=1, border_radius=radius)


def draw_text(surface, text, font, color, center=None, topleft=None):
    rendered = font.render(text, True, color)
    rect = rendered.get_rect()
    if center is not None:
        rect.center = center
    elif topleft is not None:
        rect.topleft = topleft
    surface.blit(rendered, rect)
    return rect


def icon_image(name, size, color):
    """SVG-иконка нужного размера и цвета.

    Размер подставляется в сам SVG до разбора: растеризация сразу в нужном
    масштабе даёт чёткий контур, а растянутая картинка мылится. Иконки
    белые, поэтому умножение на цвет даёт нужный оттенок.
    """
    key = (name, size, color)
    cached = _icon_cache.get(key)
    if cached is not None:
        return cached

    path = os.path.join(ICON_DIR, name + '.svg')
    with open(path, encoding='utf-8') as handle:
        svg = handle.read()
    svg = svg.replace('width="24"', 'width="%d"' % size)
    svg = svg.replace('height="24"', 'height="%d"' % size)
    image = pg.image.load(io.BytesIO(svg.encode('utf-8')),
                          name + '.svg').convert_alpha()
    image.fill((*color, 255), special_flags=pg.BLEND_RGBA_MULT)
    _icon_cache[key] = image
    return image


class Button:
    """Кнопка с подписью или иконкой.

    Действие возвращается методом hit(), а не вызывается сама: так главный
    цикл остаётся единственным местом, где меняется состояние игры.
    """

    def __init__(self, rect, label, action, primary=False, font_size=16,
                 icon=None, icon_size=20):
        self.rect = pg.Rect(rect)
        self.label = label
        self.action = action
        self.primary = primary
        self.hover = False
        self.active = False
        self.font = fonts.semibold(font_size)
        # Иконка вместо подписи: удобно для частых действий, где слово
        # только занимает место.
        self.icon = icon
        self.icon_size = icon_size

    def hit(self, pos):
        return self.rect.collidepoint(pos)

    def set_hover(self, pos):
        hover = self.hit(pos)
        if hover != self.hover:
            self.hover = hover
            return True
        return False

    def draw(self, surface):
        rect = self.rect
        if self.primary:
            fill = theme['button_primary_hover'] if self.hover else theme['button_primary']
            text_color = theme['button_primary_text']
            border = None
        elif self.active:
            fill = theme['button_primary']
            text_color = theme['button_primary_text']
            border = None
        else:
            fill = theme['button_secondary_hover'] if self.hover else theme['button_secondary']
            text_color = theme['button_secondary_text']
            border = theme['button_border']

        pg.draw.rect(surface, fill, rect, border_radius=10)
        if border:
            pg.draw.rect(surface, border, rect, width=1, border_radius=10)

        if self.icon:
            image = icon_image(self.icon, self.icon_size, text_color)
            surface.blit(image, image.get_rect(center=rect.center))
            return

        text = self.font.render(self.label, True, text_color)
        surface.blit(text, text.get_rect(center=rect.center))


class Toggle:
    """Переключатель с подписью и ползунком.

    Состояние возвращается вместе с действием: экран сам решает, что делать,
    а виджет только рисует и сообщает факт клика. Внешний вид намеренно
    отличается от кнопок выбора — ползунок читается как «включено/выключено»,
    а не как ещё один вариант в ряду.
    """

    TRACK_WIDTH = 46
    TRACK_HEIGHT = 24
    KNOB_PAD = 3

    def __init__(self, rect, label, action, font_size=16):
        self.rect = pg.Rect(rect)
        self.label = label
        self.action = action
        self.value = False
        self.hover = False
        self.font = fonts.semibold(font_size)

    def hit(self, pos):
        """Кликабельна вся строка вместе с подписью: целиться в ползунок
        неудобно, а подпись — очевидная часть того же переключателя."""
        return self.rect.collidepoint(pos)

    def set_hover(self, pos):
        hover = self.hit(pos)
        if hover != self.hover:
            self.hover = hover
            return True
        return False

    @property
    def track(self):
        """Прямоугольник ползунка справа в строке."""
        return pg.Rect(
            self.rect.right - self.TRACK_WIDTH,
            self.rect.centery - self.TRACK_HEIGHT // 2,
            self.TRACK_WIDTH, self.TRACK_HEIGHT)

    def draw(self, surface):
        label_color = (theme['text_primary'] if self.hover or self.value
                       else theme['text_secondary'])
        text = self.font.render(self.label, True, label_color)
        surface.blit(text, text.get_rect(midleft=self.rect.midleft))

        track = self.track
        fill = (theme['button_primary'] if self.value
                else theme['button_secondary'])
        if self.hover and not self.value:
            fill = theme['button_secondary_hover']
        pg.draw.rect(surface, fill, track, border_radius=track.height // 2)
        if not self.value:
            pg.draw.rect(surface, theme['button_border'], track, width=1,
                         border_radius=track.height // 2)

        radius = track.height // 2 - self.KNOB_PAD
        knob_x = (track.right - self.KNOB_PAD - radius if self.value
                  else track.left + self.KNOB_PAD + radius)
        knob_color = (theme['button_primary_text'] if self.value
                      else theme['button_secondary_text'])
        pg.draw.circle(surface, knob_color, (knob_x, track.centery), radius)
