"""Верхняя панель: чей ход, счёт и кнопка новой партии.

Панель занимает полную ширину окна и имеет плотную подложку: карта
начинается под ней, поэтому гексы не просвечивают сквозь кнопки.

Всё умещается в одну строку: слева кнопка новой партии (иконка без
подписи), дальше состояние хода и счёт, справа — размер поля, зум и FPS.
Вторая строка была бы лишней: на карте и так мало места, а подсказка о
влиянии показывается там же, в свободном промежутке.
"""
import pygame as pg

from config import map_config
from hexawar.fonts import fonts
from hexawar.core.influence import BLACK, WHITE
from hexawar.view.renderer import Layer
from hexawar.settings import W
from hexawar.theme import theme
from hexawar.view.widgets import Button

PANEL_MARGIN = 16
BUTTON_HEIGHT = 34

# Высота панели. Одна строка: отступ, кнопка и нижний отступ.
HUD_HEIGHT = 66

# Подписи сторон. Цвет берётся из темы, поэтому подпись — только слово.
SIDE_NAMES = {WHITE: 'Белые', BLACK: 'Чёрные'}


class Hud(Layer):
    def __init__(self, sc):
        Layer.__init__(self, sc)
        self.zoom = 1.0
        self.fps = 0.0
        self.counts = {0: 0, 1: 0, 2: 0}
        self.hint = ''
        self.current = WHITE
        self.points = {WHITE: 0, BLACK: 0}
        self.move_number = 1
        self.limit = 0
        self.over = False
        self.buttons = self._build_buttons()
        self.invalidate(self.bounds)

    def _build_buttons(self):
        # Кнопка — только иконка перезапуска: действие частое, а слово
        # «Новая партия» занимало бы четверть панели.
        button = Button((PANEL_MARGIN, (HUD_HEIGHT - BUTTON_HEIGHT) // 2,
                         BUTTON_HEIGHT + 6, BUTTON_HEIGHT),
                        'Новая партия', 'new_game',
                        icon='restart', icon_size=20)
        # Текст состояния начинается сразу после кнопки.
        self._status_x = button.rect.right + 16
        return [button]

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

    def set_hint(self, text):
        """Подсказка о влиянии под курсором.

        Обновляем только при изменении текста: подсказка меняется на каждом
        движении мыши, а перерисовывать панель ради того же текста незачем.
        """
        if text == self.hint:
            return
        self.hint = text
        self.invalidate(self.bounds)

    def set_session(self, current, points, move_number, limit, over):
        """Обновляет состояние партии на панели.

        move_number — сколько ходов сделал тот, чей сейчас ход: именно это
        число игроку интересно видеть против лимита.
        """
        state = (current, dict(points), move_number, limit, over)
        marker = (self.current, dict(self.points), self.move_number,
                  self.limit, self.over)
        if state == marker:
            return
        self.current = current
        self.points = dict(points)
        self.move_number = move_number
        self.limit = limit
        self.over = over
        self.invalidate(self.bounds)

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

        for button in self.buttons:
            button.draw(self.surface)

        self._draw_status()
        self._draw_stats()

    def _draw_status(self):
        """Строка состояния: чей ход, номер, счёт и подсказка о влиянии."""
        center_y = HUD_HEIGHT // 2
        x = self._status_x

        if self.over:
            title = 'Партия окончена'
        else:
            title = 'Ход: %s' % SIDE_NAMES.get(self.current, '—')
        text = fonts.semibold(15).render(title, True, theme['text_primary'])
        self.surface.blit(text, text.get_rect(midleft=(x, center_y)))
        x += text.get_width() + 18

        move = fonts.medium(14).render(
            'ход %d из %d' % (self.move_number, self.limit),
            True, theme['text_secondary'])
        self.surface.blit(move, move.get_rect(midleft=(x, center_y)))
        x += move.get_width() + 20

        score = fonts.medium(14).render(
            'Белые %d · Чёрные %d' % (self.points.get(WHITE, 0),
                                      self.points.get(BLACK, 0)),
            True, theme['text_secondary'])
        self.surface.blit(score, score.get_rect(midleft=(x, center_y)))
        x += score.get_width() + 20

        if self.hint:
            hint = fonts.medium(14).render(self.hint, True,
                                           theme['text_primary'])
            self.surface.blit(hint, hint.get_rect(midleft=(x, center_y)))

    def _draw_stats(self):
        """Счётчики справа на панели."""
        text = ('%d×%d   зум %.2f   %d FPS'
                % (map_config.cols, map_config.rows, self.zoom, int(self.fps)))
        rendered = fonts.medium(14).render(text, True, theme['text_secondary'])
        rect = rendered.get_rect()
        rect.midright = (W - PANEL_MARGIN, HUD_HEIGHT // 2)
        self.surface.blit(rendered, rect)
