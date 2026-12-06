"""Кнопки и панели в стиле Hexagon.

Общие элементы интерфейса: скруглённая панель с мягкой тенью и кнопка с
тремя состояниями (обычное, под курсором, нажата/активна). Всё рисуется
векторно, без ассетов, поэтому масштабируется и перекрашивается под тему
без пересборки картинок.
"""
import pygame as pg

from hexawar.fonts import fonts
from hexawar.theme import theme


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


class Button:
    """Кнопка с текстом. Действие возвращается методом hit(), а не вызывается
    сама: так главный цикл остаётся единственным местом, где меняется
    состояние игры."""

    def __init__(self, rect, label, action, primary=False, font_size=16):
        self.rect = pg.Rect(rect)
        self.label = label
        self.action = action
        self.primary = primary
        self.hover = False
        self.active = False
        self.font = fonts.semibold(font_size)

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

        text = self.font.render(self.label, True, text_color)
        surface.blit(text, text.get_rect(center=rect.center))
