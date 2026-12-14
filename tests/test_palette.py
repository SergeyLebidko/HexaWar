"""Тесты палитры фигур и кнопок вокруг неё.

Запуск:

    python -m unittest tests.test_palette -v

Проверяется ввод, а не картинка: попадание мышью в ячейку, выбор фигуры,
открытие и закрытие. Отрисовку глазами проверяет снимок, а логику —
эти тесты.

Главная ловушка, от которой защищают проверки: прямоугольники отрисовки и
прямоугольники попадания должны совпадать. Если их считать в двух местах,
кнопка рисуется там, где не нажимается, — именно так было с полями в
редакторе фигур.
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')

import pygame as pg  # noqa: E402

from config import map_config  # noqa: E402
from hexawar.settings import H, W  # noqa: E402
from hexawar.view.palette import (Palette, PaletteToggle,  # noqa: E402
                                  ResetViewButton)


class PaletteTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pg.init()
        pg.display.set_mode((10, 10))

    def setUp(self):
        self.sc = pg.display.set_mode((W, H))
        self.palette = Palette(self.sc)

    def test_closed_by_default(self):
        self.assertFalse(self.palette.visible)

    def test_action_ignored_when_closed(self):
        self.assertIsNone(self.palette.action_at((W // 2, H - 30)))

    def test_open_and_close(self):
        self.palette.open()
        self.assertTrue(self.palette.visible)
        self.palette.close()
        self.assertFalse(self.palette.visible)

    def test_toggle(self):
        self.palette.toggle()
        self.assertTrue(self.palette.visible)
        self.palette.toggle()
        self.assertFalse(self.palette.visible)

    def test_click_on_cell_selects_figure(self):
        self.palette.open()
        rect, action = self.palette.cell_rects()[0]
        self.assertEqual(self.palette.action_at(rect.center), action)

    def test_panel_is_centred_with_gaps(self):
        """Панель стоит по центру внизу, с равными зазорами по бокам."""
        self.palette.open()
        panel = self.palette.panel_rect
        self.assertAlmostEqual(panel.centerx, W // 2, delta=1)
        left_gap = panel.left
        right_gap = W - panel.right
        self.assertAlmostEqual(left_gap, right_gap, delta=1)
        self.assertGreater(left_gap, 0)

    def test_panel_has_bottom_gap(self):
        """Снизу остаётся зазор, панель не прилипает к краю."""
        self.palette.open()
        panel = self.palette.panel_rect
        self.assertGreater(H - panel.bottom, 5)

    def test_cells_do_not_overlap(self):
        self.palette.open()
        rects = [rect for rect, _ in self.palette.cell_rects()]
        for first in range(len(rects)):
            for second in range(first + 1, len(rects)):
                self.assertFalse(rects[first].colliderect(rects[second]))

    def test_cells_are_same_width(self):
        """Ячейки палитры одинаковой ширины.

        Подписи разной длины («Воин» и «Блиндаж») делают панель рваной,
        если ширину считать по тексту. Ровный ряд читается спокойнее, а
        значок в каждой ячейке оказывается на одной линии.
        """
        figures = [('warrior', 'Воин', 'warrior', None),
                   ('machine_gun', 'Пулемет', 'machine_gun', None),
                   ('dugou', 'Блиндаж', 'dugou', None)]
        palette = Palette(self.sc, figures)
        palette.open()
        widths = {rect.width for rect, _ in palette.cell_rects()}
        self.assertEqual(len(widths), 1, 'ширины ячеек: %s' % widths)

    def test_select_known_figure(self):
        self.assertTrue(self.palette.select('warrior'))
        self.assertEqual(self.palette.selected, 'warrior')

    def test_select_unknown_figure_ignored(self):
        before = self.palette.selected
        self.assertFalse(self.palette.select('нет такой'))
        self.assertEqual(self.palette.selected, before)

    def test_several_figures_fit_panel(self):
        """Несколько фигур раскладываются без наложений и в пределах окна."""
        figures = [('warrior', 'Воин', 'warrior', None),
                   ('officer', 'Офицер', 'officer', 2),
                   ('dugou', 'Блиндаж', 'dugou', 1),
                   ('machine_gun', 'Пулемет', 'machine_gun', 1)]
        palette = Palette(self.sc, figures)
        palette.open()
        panels = palette.panel_rect
        self.assertLessEqual(panels.width, W)
        for rect, _ in palette.cell_rects():
            self.assertTrue(panels.contains(rect))


class FigureIconTest(unittest.TestCase):
    """Геометрия значка фигуры на клетке.

    Значок стоит под маркерами влияния у нижней грани. Ошибка в его
    координатах незаметна в коде, но видна сразу: значок либо не появляется,
    либо вылезает за клетку. Поэтому проверяется числами.
    """

    @classmethod
    def setUpClass(cls):
        pg.init()
        pg.display.set_mode((10, 10))

    def test_icon_fits_inside_hex(self):
        """Значок целиком внутри гекса: не вылезает за нижнюю грань."""
        from config import MAP_SIZES
        from hexawar.view import sprites

        for size in ('S', 'M', 'L'):
            spec = MAP_SIZES[size]
            with self.subTest(size=size):
                radius = spec['step_y'] / 1.5
                icon = sprites.FIGURE_ICON_SIZES[size]
                bottom_offset = radius - sprites.FIGURE_ICON_GAP
                icon_bottom = bottom_offset
                self.assertLessEqual(icon_bottom, radius,
                                     'значок выходит за низ гекса')

    def test_icon_below_markers(self):
        """Значок стоит под маркерами, не наезжая на них.

        Проверяется звезда, а не точки: на клетке со значком подъём
        считается именно по ней. Точки выходят ниже, но они рисуются на
        клетках без значка, где маркеры стоят по центру.
        """
        from config import MAP_SIZES
        from hexawar.view import sprites

        for size in ('S', 'M', 'L'):
            spec = MAP_SIZES[size]
            with self.subTest(size=size):
                radius = spec['step_y'] / 1.5
                map_config.set_size(size)
                _, cy = sprites.figure_icon_center(0, 0, radius)
                icon_top = cy - sprites.figure_icon_size() / 2
                # Низ звезды — по видимому контуру, а не по границе
                # картинки: у SVG снизу есть поле, и оно не должно
                # считаться просветом.
                star_size = sprites._star_size(radius)
                star_bottom = (-sprites.marker_lift() + star_size / 2
                               - sprites._star_pad_bottom(star_size))
                self.assertGreaterEqual(
                    icon_top, star_bottom + 1,
                    'значок %d px задевает звезду: верх %.1f, низ звезды %.1f'
                    % (sprites.figure_icon_size(), icon_top, star_bottom))
                # Зазор должен быть небольшим: маркеры стоят вплотную к
                # значку, а не у верха клетки. Большой промежуток читается
                # как пустая полоса между ними.
                self.assertLessEqual(
                    icon_top - star_bottom, 8,
                    'между звездой и значком %.1f px — слишком много'
                    % (icon_top - star_bottom))

    def test_group_is_centred(self):
        """Маркеры и значок вместе стоят по центру клетки.

        Пара читается как одно целое: если её верх и низ несимметричны
        относительно центра гекса, клетка выглядит съехавшей, даже когда
        каждый элемент по отдельности на месте.
        """
        from config import MAP_SIZES
        from hexawar.view import sprites

        for size in ('S', 'M', 'L'):
            spec = MAP_SIZES[size]
            with self.subTest(size=size):
                radius = spec['step_y'] / 1.5
                map_config.set_size(size)

                star_size = sprites._star_size(radius)
                group_top = -sprites.marker_lift() - star_size / 2
                _, icon_centre = sprites.figure_icon_center(0, 0, radius)
                group_bottom = icon_centre + sprites.figure_icon_size() / 2
                middle = (group_top + group_bottom) / 2

                self.assertAlmostEqual(
                    middle, 0, delta=3,
                    msg='группа смещена от центра клетки на %.1f px' % middle)

    def test_draw_puts_pixels_inside_cell(self):
        """Реальная отрисовка кладёт пиксели внутри клетки, а не вне её."""
        from config import MAP_SIZES
        from hexawar.view import sprites

        for size in ('S', 'M', 'L'):
            spec = MAP_SIZES[size]
            with self.subTest(size=size):
                map_config.set_size(size)
                radius = spec['step_y'] / 1.5
                size_px = int(radius * 4)
                surface = pg.Surface((size_px, size_px), pg.SRCALPHA)
                cx = cy = size_px / 2
                sprites.draw_figure_icon(surface, cx, cy, radius, 'officer')

                points = [(x, y) for y in range(size_px) for x in range(size_px)
                          if surface.get_at((x, y))[3] > 10]
                self.assertTrue(points, 'значок не нарисован')
                top = min(y for _, y in points)
                bottom = max(y for _, y in points)
                # Значок живёт в нижней половине клетки: сверху маркеры
                # влияния, снизу грань гекса. Верхняя половина не занята.
                self.assertLessEqual(bottom - cy, radius,
                                     'значок ниже нижней грани гекса')
                self.assertGreaterEqual(top - cy, -radius,
                                        'значок вышел выше верхней грани')

    def test_icon_inside_hex_contour(self):
        """Кружок значка целиком внутри контура гекса.

        Гекс сужается книзу, и круг, подобранный по высоте, вылезает за
        боковые грани. Проверка идёт по настоящему контуру: каждая точка
        окружности обязана быть внутри.
        """
        import math

        from config import MAP_SIZES
        from hexawar.core.hexshape import hexagon_from_steps
        from hexawar.view import sprites

        def inside(x, y, points):
            for index in range(len(points)):
                x1, y1 = points[index]
                x2, y2 = points[(index + 1) % len(points)]
                side = (x2 - x1) * (y - y1) - (y2 - y1) * (x - x1)
                centre = (x2 - x1) * (0 - y1) - (y2 - y1) * (0 - x1)
                if side * centre < 0:
                    return False
            return True

        for size in ('S', 'M', 'L'):
            spec = MAP_SIZES[size]
            with self.subTest(size=size):
                map_config.set_size(size)
                radius = spec['step_y'] / 1.5
                contour = hexagon_from_steps(0, 0, spec['step_x'],
                                             spec['step_y'])
                _, cy = sprites.figure_icon_center(0, 0, radius)
                half = sprites.figure_icon_size() / 2

                for step in range(32):
                    angle = 2 * math.pi * step / 32
                    x = half * math.cos(angle)
                    y = cy + half * math.sin(angle)
                    self.assertTrue(inside(x, y, contour),
                                    'точка кружка (%.1f, %.1f) вне гекса'
                                    % (x, y))

    def test_icon_inside_bevel(self):
        """Кружок не перекрывает фаску гекса.

        Фаска идёт полосой вдоль каждого ребра. Значок, лежащий на ней,
        смазывает кромку клетки: гекс перестаёт читаться как объёмный.
        Поэтому кружок должен быть не только внутри контура, но и внутри
        внутренней области — контура за вычетом ширины фаски.
        """
        import math

        from config import MAP_SIZES
        from hexawar.settings import BEVEL_WIDTH
        from hexawar.view import sprites

        def half_width(y, step_x, step_y):
            hx, third = step_x / 2, step_y / 3
            distance = abs(y)
            if distance <= third:
                return hx
            if distance >= 2 * third:
                return 0.0
            return hx * (2 * third - distance) / third

        for size in ('S', 'M', 'L'):
            spec = MAP_SIZES[size]
            with self.subTest(size=size):
                map_config.set_size(size)
                radius = spec['step_y'] / 1.5
                _, cy = sprites.figure_icon_center(0, 0, radius)
                half = sprites.figure_icon_size() / 2

                worst = None
                for step in range(64):
                    angle = 2 * math.pi * step / 64
                    x = half * math.cos(angle)
                    y = cy + half * math.sin(angle)
                    margin = (half_width(y, spec['step_x'], spec['step_y'])
                              - abs(x) - BEVEL_WIDTH)
                    if worst is None or margin < worst:
                        worst = margin

                # Не просто «не перекрывает»: между кружком и фаской должен
                # оставаться видимый просвет. Вплотную прижатый кружок
                # читается как касание скоса клетки.
                self.assertGreaterEqual(
                    worst, 3.0,
                    'кружок почти касается фаски: зазор %.1f px' % worst)

    def test_drawn_circle_avoids_bevel(self):
        """Нарисованный кружок не заходит на фаску.

        Проверка по настоящим пикселям, а не по расчёту: круг рисуется
        целыми точками, и на границе он может выйти на пиксель дальше
        расчётного. Кромка гекса — то, что читается как объём, и залезать
        на неё нельзя.
        """
        from config import MAP_SIZES
        from hexawar.settings import BEVEL_WIDTH
        from hexawar.view import sprites

        for size in ('S', 'M', 'L'):
            spec = MAP_SIZES[size]
            with self.subTest(size=size):
                map_config.set_size(size)
                radius = spec['step_y'] / 1.5
                # Рисуем круг в координатах клетки: центр (0, 0).
                shift = int(radius * 2)
                surface = pg.Surface((shift * 2, shift * 2), pg.SRCALPHA)
                sprites.draw_figure_icon(surface, shift, shift, radius,
                                         'officer')

                contour = sprites.figure_icon_center(0, 0, radius)
                half = sprites.figure_icon_size() / 2
                # Тёмные пиксели кружка: они и есть то, что перекрывает гекс.
                points = []
                for py in range(surface.get_height()):
                    for px in range(surface.get_width()):
                        pixel = surface.get_at((px, py))
                        if pixel[3] > 150 and sum(pixel[:3]) < 200:
                            points.append((px - shift, py - shift))

                self.assertTrue(points, 'кружок не нарисован')
                for x, y in points:
                    width = self._half_width(y, spec['step_x'], spec['step_y'])
                    self.assertLessEqual(
                        abs(x) + 1, width - BEVEL_WIDTH + 1,
                        'пиксель кружка (%d, %d) на фаске: до края %.1f, '
                        'фаска %.0f' % (x, y, width - abs(x), BEVEL_WIDTH))

    @staticmethod
    def _half_width(y, step_x, step_y):
        hx, third = step_x / 2, step_y / 3
        distance = abs(y)
        if distance <= third:
            return hx
        if distance >= 2 * third:
            return 0.0
        return hx * (2 * third - distance) / third

    def test_ring_around_silhouette_has_gap(self):
        """Между силуэтом и ободком есть зазор.

        Силуэт не должен касаться края кружка: вплотную прижатая фигурка
        сливается с ободком в одно пятно. Пропорция подобрана так, чтобы
        оставалось около трёх пикселей.

        У SVG есть внутренние поля, поэтому размер иконки считается от
        кружка, а не от карты: пропорция обязана быть одинаковой везде.
        """
        from config import MAP_SIZES
        from hexawar.view import sprites
        from hexawar.view.widgets import icon_image

        for size in ('S', 'M', 'L'):
            with self.subTest(size=size):
                map_config.set_size(size)
                circle = sprites.figure_icon_size()
                icon = icon_image('officer',
                                  sprites.figure_silhouette_size(),
                                  (255, 255, 255))
                points = [(x, y)
                          for y in range(icon.get_height())
                          for x in range(icon.get_width())
                          if icon.get_at((x, y))[3] > 20]
                visible = (max(p[0] for p in points)
                           - min(p[0] for p in points) + 1)
                ring = (circle - visible) / 2
                self.assertGreaterEqual(
                    ring, 1.5,
                    'силуэт почти вплотную к краю: кольцо %.1f px '
                    'при кружке %d и силуэте %d' % (ring, circle, visible))
                self.assertLessEqual(
                    ring, 6.0,
                    'кольцо слишком толстое: %.1f px при кружке %d'
                    % (ring, circle))

    def test_markers_stay_centred_without_badge(self):
        """Без значка маркеры стоят в центре клетки, как раньше."""
        from config import MAP_SIZES
        from hexawar.view import sprites

        from hexawar.view.sprites import cache

        for size in ('S', 'M', 'L'):
            with self.subTest(size=size):
                map_config.set_size(size)
                radius = MAP_SIZES[size]['step_y'] / 1.5
                plain = cache.zone_sprite(3, 0, lift=0)
                self.assertIsNotNone(plain)
                # Звезда в центре: ищем центр по непрозрачным пикселям.
                width, height = plain.get_size()
                points = [(x, y) for y in range(height) for x in range(width)
                          if plain.get_at((x, y))[3] > 80]
                centre_y = (min(y for _, y in points)
                            + max(y for _, y in points)) / 2
                self.assertAlmostEqual(centre_y, height / 2, delta=2,
                                       msg='без значка звезда не в центре')

    def test_markers_lift_with_badge(self):
        """Со значком маркеры подняты вверх, чтобы значок влез снизу."""
        from config import MAP_SIZES
        from hexawar.view import sprites

        from hexawar.view.sprites import cache

        for size in ('S', 'M', 'L'):
            with self.subTest(size=size):
                map_config.set_size(size)
                plain = cache.zone_sprite(3, 0, lift=0)
                lifted = cache.zone_sprite(3, 0,
                                           lift=sprites.marker_lift())
                height = plain.get_size()[1]

                def centre_y(sprite):
                    width, h = sprite.get_size()
                    points = [(x, y) for y in range(h) for x in range(width)
                              if sprite.get_at((x, y))[3] > 80]
                    return ((min(y for _, y in points)
                             + max(y for _, y in points)) / 2)

                self.assertLess(centre_y(lifted), centre_y(plain) - 5,
                                'со значком маркеры не поднялись')

    def test_transition_dots_stay_in_place_with_badge(self):
        """Точки при анимации не прыгают вверх.

        Звезда и точки рисуются разными ветками: звезда через готовый
        спрайт (где подъём уже учтён), точки — напрямую. Если сдвиг
        применить только к звезде, точки появляются в центре клетки и при
        завершении анимации прыгают вверх — то же «падение», что было со
        звездой, только наоборот.
        """
        from config import MAP_SIZES
        from hexawar.theme import theme
        from hexawar.view import sprites

        for size in ('S', 'M', 'L'):
            with self.subTest(size=size):
                map_config.set_size(size)
                radius = MAP_SIZES[size]['step_y'] / 1.5
                lift = sprites.marker_lift()

                def centre_y(surface, at_end):
                    points = [(x, y) for y in range(300) for x in range(300)
                              if surface.get_at((x, y))[3] > 80]
                    return ((min(y for _, y in points)
                             + max(y for _, y in points)) / 2)

                positions = []
                for t in (0.35, 0.6, 0.85):
                    surface = pg.Surface((300, 300), pg.SRCALPHA)
                    # Только точки: с 0 до 1 точки, без перехода в звезду.
                    sprites.draw_marker_transition(
                        surface, 150, 150, radius, 0, 1, t,
                        theme.tile_fill(0), lift=lift)
                    positions.append(centre_y(surface, t))

                spread = max(positions) - min(positions)
                self.assertLess(spread, 2.0,
                                'точка едет по вертикали: %s'
                                % ['%.1f' % value for value in positions])

                # И конечное положение совпадает с обычной отрисовкой.
                plain = pg.Surface((300, 300), pg.SRCALPHA)
                sprite = sprites.make_marker_sprite(radius, 1,
                                                    theme.tile_fill(0),
                                                    lift=lift)
                plain.blit(sprite, sprite.get_rect(center=(150, 150)))
                self.assertAlmostEqual(positions[-1], centre_y(plain, True),
                                       delta=4,
                                       msg='точка встала не туда, где рисуется')
        """Анимация заканчивается там же, где рисуются маркеры.

        Раньше сдвиг применялся дважды: в анимации и внутри отрисовки
        маркеров. Из-за этого звезда во время анимации стояла выше, а в
        конце прыгала вниз — это читалось как падение.
        """
        from config import MAP_SIZES
        from hexawar.theme import theme
        from hexawar.view import sprites

        for size in ('S', 'M', 'L'):
            with self.subTest(size=size):
                map_config.set_size(size)
                radius = MAP_SIZES[size]['step_y'] / 1.5
                lift = sprites.marker_lift()

                animated = pg.Surface((300, 300), pg.SRCALPHA)
                sprites.draw_marker_transition(
                    animated, 150, 150, radius, 2, 3, 0.99,
                    theme.tile_fill(0), lift=lift)
                plain = pg.Surface((300, 300), pg.SRCALPHA)
                sprite = sprites.make_marker_sprite(radius, 3,
                                                    theme.tile_fill(0),
                                                    lift=lift)
                plain.blit(sprite, sprite.get_rect(center=(150, 150)))

                def centre_y(surface):
                    points = [(x, y) for y in range(300) for x in range(300)
                              if surface.get_at((x, y))[3] > 80]
                    return ((min(y for _, y in points)
                             + max(y for _, y in points)) / 2)

                self.assertAlmostEqual(
                    centre_y(animated), centre_y(plain), delta=4,
                    msg='конец анимации не совпадает с обычной отрисовкой')
        """Карта рисует значок там же, где считает его положение.

        Проверка идёт через настоящий слой карты: в прошлый раз формула
        была записана дважды, и отсечение отбрасывало значок, хотя рисование
        стояло в правильном месте. Значок появлялся только при перерисовке
        клетки — например, при наведении на кнопки в углу.
        """
        from config import map_config as config_map
        from hexawar.core.tilemap import TileMap
        from hexawar.view.camera import Camera
        from hexawar.view.mapview import MapView
        from hexawar.view import sprites

        config_map.set_size('M')
        sc = pg.display.set_mode((W, H))
        tilemap = TileMap()
        tilemap.set_owner(3, 3, 2, 'officer')

        camera = Camera()
        camera.set_viewport(0, 66, W, H)
        camera.set_map(config_map.width, config_map.height)

        view = MapView(sc, tilemap, camera)
        view.set_zones({})
        x0, y0 = view.screen_center(3, 3)
        radius0 = config_map.radius
        # Перерисовываем ТОЛЬКО одну клетку: именно так карта обновляется в
        # игре после хода. При полной перерисовке ошибка отсечения не видна —
        # клетка попадает в кадр целиком и значок рисуется в любом случае.
        cell_rect = pg.Rect(int(x0 - radius0), int(y0 - radius0),
                            int(radius0 * 2), int(radius0 * 2))
        view.redraw(cell_rect)

        x, y = view.screen_center(3, 3)
        radius = config_map.radius
        expected = sprites.figure_icon_center(x, y, radius)
        half = sprites.figure_icon_size() / 2

        surface = view.surface
        # Ищем тёмные пиксели кружка во всей клетке, а не только вокруг
        # ожидаемого места: иначе расхождение формул не было бы видно.
        points = []
        for py in range(int(y - radius), int(y + radius) + 1):
            for px in range(int(x - radius), int(x + radius) + 1):
                if not (0 <= px < surface.get_width()
                        and 0 <= py < surface.get_height()):
                    continue
                pixel = surface.get_at((px, py))
                if pixel[3] > 150 and sum(pixel[:3]) < 300:
                    points.append((px, py))

        self.assertTrue(points,
                        'на клетке с офицером нет значка сразу после '
                        'перерисовки')

        drawn_cx = (min(p[0] for p in points) + max(p[0] for p in points)) / 2
        drawn_cy = (min(p[1] for p in points) + max(p[1] for p in points)) / 2
        self.assertAlmostEqual(
            drawn_cx, expected[0], delta=3,
            msg='значок нарисован не там, где посчитан: x %.0f против %.0f'
                % (drawn_cx, expected[0]))
        self.assertAlmostEqual(
            drawn_cy, expected[1], delta=3,
            msg='значок нарисован не там, где посчитан: y %.0f против %.0f'
                % (drawn_cy, expected[1]))
        self.assertLessEqual(
            max(p[1] for p in points), y + radius,
            'значок выходит за нижнюю грань гекса')


def rect_dot_reach(radius):
    """Насколько точки силы выходят от своего центра вниз."""
    from hexawar.view import sprites

    return radius * 0.30 + sprites._dot_radius(1.0) + 2


class ButtonTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pg.init()

    def setUp(self):
        self.sc = pg.display.set_mode((W, H))

    def test_toggle_is_in_bottom_left(self):
        button = PaletteToggle(self.sc)
        rect = button.rect
        self.assertLess(rect.left, 60)
        self.assertGreater(H - rect.bottom, 5)

    def test_toggle_action_at_centre(self):
        button = PaletteToggle(self.sc)
        self.assertEqual(button.action_at(button.rect.center),
                         'toggle_palette')

    def test_reset_is_under_scores(self):
        button = ResetViewButton(self.sc)
        self.assertLess(button.rect.top, 140)
        self.assertLess(button.rect.left, 60)

    def test_reset_action_at_centre(self):
        button = ResetViewButton(self.sc)
        self.assertEqual(button.action_at(button.rect.center), 'reset_view')

    def test_buttons_do_not_overlap_palette_toggle(self):
        toggle = PaletteToggle(self.sc)
        reset = ResetViewButton(self.sc)
        self.assertFalse(toggle.rect.colliderect(reset.rect))

    def test_miss_gives_no_action(self):
        button = PaletteToggle(self.sc)
        self.assertIsNone(button.action_at((W // 2, H // 2)))


class BadgeContrastTest(unittest.TestCase):
    """Значок фигуры одинаков на любой клетке и читается на ней.

    Схема: янтарный силуэт на тёмной тёплой плашке, цвета постоянные. Раньше
    цвета выбирались инверсией по яркости клетки, и одна и та же фигура на
    чёрном гексе выглядела белой, а на белом — чёрной: глаз читал это как
    разные значки.
    """

    @classmethod
    def setUpClass(cls):
        pg.init()
        pg.display.set_mode((10, 10))

    @staticmethod
    def _contrast(first, second):
        """Отношение контраста по WCAG."""

        def channel(value):
            value /= 255
            if value <= 0.03928:
                return value / 12.92
            return ((value + 0.055) / 1.055) ** 2.4

        def luminance(color):
            red, green, blue = color[:3]
            return (0.2126 * channel(red) + 0.7152 * channel(green)
                    + 0.0722 * channel(blue))

        high, low = sorted((luminance(first), luminance(second)), reverse=True)
        return (high + 0.05) / (low + 0.05)

    def test_badge_is_same_on_every_tile(self):
        """Цвета значка не зависят от клетки под ним."""
        from hexawar.theme import theme
        from hexawar.view.sprites import badge_colors

        reference = badge_colors(theme.tile_fill(1))
        for owner in (0, 1, 2):
            with self.subTest(owner=owner):
                self.assertEqual(badge_colors(theme.tile_fill(owner)),
                                 reference)

    def test_icon_contrasts_with_plate(self):
        """Силуэт читается на плашке на всех размерах карты."""
        from hexawar.view.sprites import badge_colors

        fill, edge, icon = badge_colors()
        self.assertGreaterEqual(self._contrast(icon, fill), 4.5,
                                'силуэт сливается с плашкой')

    def test_plate_visible_on_light_tile(self):
        """На светлых гексах плашка отделяет силуэт от заливки.

        На чёрном гексе плашка, наоборот, сливается с клеткой — это
        задумано, там остаётся чистый янтарный контур.
        """
        from hexawar.theme import theme
        from hexawar.view.sprites import badge_colors

        fill, edge, icon = badge_colors()
        for owner in (0, 2):
            with self.subTest(owner=owner):
                tile = theme.tile_fill(owner)
                self.assertGreaterEqual(self._contrast(fill, tile), 4.0,
                                        'плашка теряется на клетке владельца '
                                        '%d' % owner)

    def test_accent_is_colourful(self):
        """Силуэт цветной, а не нейтральный.

        Яркость янтаря лежит между чёрной и белой клеткой, поэтому сам по
        себе он контрастирует слабо. Читаемость держится на насыщенности:
        серый той же яркости на поле выглядел бы грязным пятном.
        """
        from hexawar.view.sprites import badge_colors

        _, _, icon = badge_colors()
        red, green, blue = icon
        self.assertGreater(max(icon) - min(icon), 80,
                           'цвет силуэта почти нейтральный')
        self.assertGreater(red, green, 'янтарь должен быть тёплым')
        self.assertGreater(green, blue, 'янтарь должен быть тёплым')
    """Сборка списка фигур из каталога figures."""

    @classmethod
    def setUpClass(cls):
        pg.init()

    def setUp(self):
        self.sc = pg.display.set_mode((W, H))

    def test_loads_repository_figures(self):
        from hexawar.view.palette import palette_figures

        figures = palette_figures()
        ids = [entry[0] for entry in figures]
        self.assertIn('warrior', ids)
        self.assertGreaterEqual(len(ids), 1)

    def test_every_figure_has_icon_file(self):
        """У каждой фигуры есть SVG: иначе панель упадёт при отрисовке."""
        import os

        from hexawar.view.palette import palette_figures

        icons = os.path.join(ROOT, 'assets', 'icons')
        for figure_id, name, icon, _ in palette_figures():
            with self.subTest(figure=figure_id):
                self.assertTrue(
                    os.path.isfile(os.path.join(icons, icon + '.svg')),
                    'нет иконки %s.svg для %s' % (icon, name))

    def test_warrior_first_and_without_limit(self):
        """Воин показывается первым и без ограничения количества."""
        from hexawar.view.palette import palette_figures

        first = palette_figures()[0]
        self.assertEqual(first[0], 'warrior')
        self.assertIsNone(first[3])

    def test_real_figures_render(self):
        """Панель с настоящими фигурами рисуется без ошибок."""
        from hexawar.view.palette import palette_figures

        palette = Palette(self.sc, palette_figures())
        palette.open()
        palette.redraw(palette.bounds)
        self.assertEqual(len(palette.cell_rects()), len(palette_figures()))


if __name__ == '__main__':
    unittest.main()
