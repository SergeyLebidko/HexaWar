"""Верхняя панель: чей ход, счёт и кнопка новой партии.

Панель занимает полную ширину окна и имеет плотную подложку: карта
начинается под ней, поэтому гексы не просвечивают сквозь кнопки.

Всё умещается в одну строку: слева кнопка новой партии (иконка без
подписи), дальше состояние хода и счёт, справа — размер поля.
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
        self.counts = {0: 0, 1: 0, 2: 0}
        self.hint = ''
        self.current = WHITE
        # Разбивка очков: Score с числом гексов и звёзд на каждую сторону.
        from hexawar.core.scoring import Score
        self.points = {WHITE: Score(), BLACK: Score()}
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

        points — разбивка очков (Score) на каждую сторону: панель показывает
        и гексы, и звёзды, чтобы игрок видел, откуда взялось число.
        move_number — сколько ходов сделал тот, чей сейчас ход.
        """
        state = (current, points.get(BLACK), points.get(WHITE),
                 move_number, limit, over)
        marker = (self.current, self.points.get(BLACK), self.points.get(WHITE),
                  self.move_number, self.limit, self.over)
        if state == marker:
            return
        self.current = current
        self.points = dict(points)
        self.move_number = move_number
        self.limit = limit
        self.over = over
        self.invalidate(self.bounds)

    def set_stats(self, counts):
        """Обновляет счётчики справа на панели.

        Перерисовка нужна только при изменении чисел: счётчик кадров убран,
        а размер поля постоянен.
        """
        if counts == self.counts:
            return
        self.counts = counts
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

        move = fonts.medium(14).render(self._move_text(),
                                       True, theme['text_secondary'])
        self.surface.blit(move, move.get_rect(midleft=(x, center_y)))

        # Счёт с разбивкой: видно, сколько дали гексы и сколько звёзды.
        # Блоки стоят по центру панели, чтобы не смещаться вместе с длиной
        # подписи хода: счёт — главная информация строки, и его место
        # должно быть постоянным.
        self._draw_score_centered(center_y)

    def _move_text(self):
        """Подпись хода: с лимитом — «ход N из M», без него — просто номер.

        Без лимита партия кончается только когда ходить некуда, поэтому
        показывать «из M» нечего: остаётся порядковый номер хода.
        """
        if self.limit is None:
            return 'ход %d' % self.move_number
        return 'ход %d из %d' % (self.move_number, self.limit)

    # Размеры блока счёта. Счёт — главное табло партии, поэтому он крупнее
    # служебных подписей: иконки, числа и метка фракции заметно больше, чем
    # строка «ход N из M».
    SCORE_ICON = 20          # сторона иконки гекса и звезды
    SCORE_FONT = 18          # шрифт очков за гексы и звёзды
    SCORE_TOTAL_FONT = 21    # шрифт итога, он самый важный
    SCORE_SWATCH = 18        # сторона метки фракции

    # Отступы внутри блока стороны и между блоками. Между сторонами
    # промежуток заметно больше: иначе два блока сливаются в один список
    # чисел, и непонятно, где чей счёт.
    SCORE_ICON_GAP = 5
    SCORE_ITEM_GAP = 16
    SCORE_SECTION_GAP = 52

    def _draw_score_centered(self, center_y):
        """Рисует счёт обеих сторон по центру панели.

        Ширина блоков сначала измеряется, потом они рисуются от общей
        середины: иначе счёт съезжал бы вслед за длиной подписи хода.
        """
        sides = [side for side in (WHITE, BLACK) if side in self.points]
        if not sides:
            return

        widths = [self._draw_side_score(side, 0, center_y, draw=False)
                  for side in sides]
        total_width = sum(widths) + self.SCORE_SECTION_GAP * (len(sides) - 1)
        x = (W - int(total_width)) // 2

        for index, side in enumerate(sides):
            if index:
                x += self.SCORE_SECTION_GAP
            drawn = self._draw_side_score(side, x, center_y, draw=True)
            x += drawn

    def _draw_side_score(self, side, x, center_y, draw=True):
        """Блок счёта одной стороны; возвращает его ширину.

        При draw=False только измеряет: ширины берутся из тех же отрисованных
        строк и иконок, поэтому измерение и рисование не могут разойтись.
        """
        from hexawar.view.widgets import icon_image

        score = self.points.get(side)
        if score is None:
            return 0

        start = x
        item_gap = self.SCORE_ITEM_GAP
        muted = theme['text_secondary']
        icon_size = self.SCORE_ICON

        # Метка фракции — квадрат её цвета.
        side_px = self.SCORE_SWATCH
        swatch = pg.Rect(x, center_y - side_px // 2, side_px, side_px)
        if draw:
            pg.draw.rect(self.surface, theme.tile_fill(side), swatch,
                         border_radius=5)
            pg.draw.rect(self.surface, theme['seam'], swatch, width=1,
                         border_radius=5)
        x = swatch.right + item_gap

        for icon_name, points in (('hex', score.hex_points),
                                  ('star', score.star_points)):
            icon = icon_image(icon_name, icon_size, muted)
            if draw:
                self.surface.blit(icon, icon.get_rect(midleft=(x, center_y)))
            x += icon_size + self.SCORE_ICON_GAP
            value = fonts.medium(self.SCORE_FONT).render(str(points), True,
                                                         muted)
            if draw:
                self.surface.blit(value, value.get_rect(midleft=(x, center_y)))
            x += value.get_width() + item_gap

        # Итог: выделен цветом основного текста и крупнее остальных чисел.
        total = fonts.semibold(self.SCORE_TOTAL_FONT).render(
            str(score.total), True, theme['text_primary'])
        if draw:
            self.surface.blit(total, total.get_rect(midleft=(x, center_y)))
        x += total.get_width()

        return x - start

    def _draw_stats(self):
        """Размер поля справа на панели."""
        text = '%d×%d' % (map_config.cols, map_config.rows)
        rendered = fonts.medium(14).render(text, True, theme['text_secondary'])
        rect = rendered.get_rect()
        rect.midright = (W - PANEL_MARGIN, HUD_HEIGHT // 2)
        self.surface.blit(rendered, rect)
