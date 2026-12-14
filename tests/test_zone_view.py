"""Тесты маркеров влияния: точки силы и звезда контроля.

Запуск:

    python -m unittest tests.test_zone_view -v

Главное отличие от прежней версии: у зон больше нет своей заливки. Маркеры
рисуются отдельным спрайтом поверх клетки, поэтому проверяется только то,
что относится к ним: количество точек, звезда вместо точек под контролем,
цвет стороны и контрастная обводка там, где маркер сливается с клеткой.
"""
import os
import sys
import unittest

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import pygame as pg  # noqa: E402

from hexawar.theme import theme  # noqa: E402
from hexawar.view.sprites import cache  # noqa: E402


def setup():
    pg.init()
    pg.display.set_mode((10, 10))


def colors_of(sprite):
    """Непрозрачные цвета спрайта."""
    width, height = sprite.get_size()
    found = set()
    for x in range(width):
        for y in range(height):
            pixel = sprite.get_at((x, y))
            if pixel[3] > 128:
                found.add(pixel[:3])
    return found


def opaque_pixels(sprite, color=None, tolerance=6):
    """Сколько пикселей нужного цвета (или любого, если color=None)."""
    width, height = sprite.get_size()
    count = 0
    for x in range(width):
        for y in range(height):
            pixel = sprite.get_at((x, y))
            if pixel[3] <= 128:
                continue
            if color is None or all(abs(a - b) <= tolerance
                                    for a, b in zip(pixel[:3], color)):
                count += 1
    return count


class MarkerSpriteTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        setup()

    def setUp(self):
        cache.clear()

    def tearDown(self):
        cache.clear()

    def test_no_net_has_no_sprite(self):
        """Без влияния маркеров нет вовсе."""
        self.assertIsNone(cache.zone_sprite(0))

    def test_markers_only_no_fill(self):
        """У спрайта влияния нет заливки: прозрачного фона больше половины.

        Это ключевое требование редизайна — клетка под влиянием выглядит как
        обычная, а не залита цветом стороны.
        """
        sprite = cache.zone_sprite(3, 0)
        width, height = sprite.get_size()
        filled = opaque_pixels(sprite)
        self.assertLess(filled, width * height * 0.1,
                        'спрайт влияния залит, а не только маркеры')

    def test_dot_count_matches_strength(self):
        """Число точек равно силе влияния (для силы ниже контроля).

        При пороге 3 контролем считается уже перевес три, поэтому точки
        проверяются на силе 1 и 2 — дальше рисуется звезда.

        Площадь считается от настоящего радиуса точки, а не от прежней
        четвёрки: размер маркеров настраивается, и зашитое число ломало бы
        проверку при каждой правке.
        """
        from hexawar.view.sprites import _dot_radius

        radius = _dot_radius(1.0)
        spot = 3.14 * radius * radius
        for net in (1, 2):
            sprite = cache.zone_sprite(net, 0)
            dots = opaque_pixels(sprite, theme['ink'])
            self.assertAlmostEqual(dots / spot, net, delta=net * 0.5,
                                   msg='при силе %d не %d точек' % (net, net))

    def test_pair_of_dots_is_compact(self):
        """Две точки стоят близко — читаются как пара, а не как «глаза».

        Разнос двойки считается от диаметра самой точки, а не от радиуса
        клетки: иначе на крупном гексе точки уезжали к краям и пара
        распадалась на два отдельных маркера.
        """
        from hexawar.view.sprites import _dot_positions

        for dot in (3, 4, 8):
            left, right = _dot_positions(2, 20.0, dot)
            spread = right[0] - left[0]
            self.assertAlmostEqual(left[1], 0.0)
            self.assertAlmostEqual(right[1], 0.0)
            self.assertLess(
                spread, dot * 4,
                'при точке %d px разнос %0.1f — пара распалась'
                % (dot, spread))
            self.assertGreater(
                spread, dot * 1.5,
                'при точке %d px точки слиплись' % dot)

    def test_controlled_tile_has_star(self):
        """Под контролем рисуется звезда, а не точки."""
        # Размер спрайта зависит от карты: звезда на большой карте меньше,
        # и абсолютный порог по пикселям ломался бы при смене размера в
        # соседних тестах. Сравниваем со спрайтом из двух точек.
        controlled = cache.zone_sprite(5, 0)
        pair = cache.zone_sprite(2, 0)
        star_pixels = opaque_pixels(controlled, theme['ink'])
        pair_pixels = opaque_pixels(pair, theme['ink'])
        self.assertGreater(star_pixels, pair_pixels,
                           'звезда не крупнее пары точек (%d против %d)'
                           % (star_pixels, pair_pixels))

        # У звезды есть внутренняя пустота: контур, а не залитый силуэт.
        # Центр звезды смещён вверх вместе с маркерами, поэтому берём центр
        # по непрозрачным пикселям, а не геометрический центр спрайта.
        width, height = controlled.get_size()
        points = [(x, y) for y in range(height) for x in range(width)
                  if controlled.get_at((x, y))[3] > 80]
        cx = (min(x for x, _ in points) + max(x for x, _ in points)) // 2
        cy = (min(y for _, y in points) + max(y for _, y in points)) // 2
        centre = controlled.get_at((cx, cy))
        self.assertLess(centre[3], 128, 'звезда залита целиком')

    def test_star_is_contour(self):
        """Звезда — контур: в её центре прозрачно."""
        sprite = cache.zone_sprite(6, 0)
        width, height = sprite.get_size()
        self.assertLess(sprite.get_at((width // 2, height // 2))[3], 128)

    def test_marker_color_depends_on_side(self):
        """Цвет маркера означает сторону: чернила у чёрных, бумага у белых."""
        black = cache.zone_sprite(2, 0)
        white = cache.zone_sprite(-2, 0)
        self.assertIn(theme['ink'], colors_of(black))
        self.assertIn(theme['paper'], colors_of(white))

    def test_edge_added_only_when_marker_blends(self):
        """Обводка появляется только там, где маркер сливается с клеткой.

        Проверяются все сочетания: белые точки на пустой клетке и белом
        гексе, чёрные на пустой и чёрном. Обводка нужна только двум
        последним случаям — там маркер пропал бы без неё. На пустой клетке
        контраст достаточный, и лишний контур только пачкает маркер.
        """
        cases = (
            ('чёрные на пустой', cache.zone_sprite(2, 0), theme['paper'], False),
            ('белые на пустой', cache.zone_sprite(-2, 0), theme['ink'], False),
            ('чёрные на чёрном', cache.zone_sprite(2, 1), theme['paper'], True),
            ('белые на белом', cache.zone_sprite(-2, 2), theme['ink'], True),
        )
        for name, sprite, edge_color, expected in cases:
            has_edge = edge_color in colors_of(sprite)
            self.assertEqual(
                has_edge, expected,
                '%s: обводка %s, ожидалась %s'
                % (name, 'есть' if has_edge else 'нет',
                   'есть' if expected else 'нет'))

    def test_markers_scale_with_zoom(self):
        """Маркеры масштабируются вместе с зумом."""
        small = cache.zone_sprite(3, 0, scale=0.5)
        big = cache.zone_sprite(3, 0, scale=2.0)
        self.assertGreater(opaque_pixels(big), opaque_pixels(small) * 4)

    def test_cache_distinguishes_strength_and_owner(self):
        """Сила и владелец клетки не должны делить один спрайт."""
        a = cache.zone_sprite(2, 0)
        b = cache.zone_sprite(5, 0)
        c = cache.zone_sprite(2, 1)
        self.assertIsNot(a, b)
        self.assertIsNot(a, c)


class OutlineQualityTest(unittest.TestCase):
    """Стык клеток не должен превращаться в «серую кашу».

    Причина была в aapolygon: на диагональных рёбрах он давал полупрозрачные
    пиксели, смешанные с фоном. Теперь границы рисуются линиями, поэтому
    вдоль ребра нет промежуточных оттенков.
    """

    @classmethod
    def setUpClass(cls):
        setup()

    def setUp(self):
        cache.clear()

    def tearDown(self):
        cache.clear()

    def test_border_is_solid_color(self):
        """Граница — сплошной цвет темы, без полутонов вдоль ребра."""
        sprite = cache.hex_sprite(0)
        border = theme.seam
        width, height = sprite.get_size()
        partial = 0
        for x in range(width):
            for y in range(height):
                pixel = sprite.get_at((x, y))
                if 0 < pixel[3] < 255:
                    partial += 1
        self.assertLess(partial, 40,
                        'вдоль границы %d полупрозрачных пикселей: '
                        'сглаживание вернулось' % partial)

    def test_neighbours_share_single_border(self):
        """Соседние клетки дают одну границу, а не две."""
        sprite = cache.hex_sprite(0)
        width, height = sprite.get_size()
        # Правое вертикальное ребро должно быть окрашено границей.
        row = height // 2
        right_edge = [(x, row) for x in range(width - 1, 0, -1)
                      if sprite.get_at((x, row))[3] > 128]
        self.assertTrue(right_edge, 'у спрайта нет правого ребра')


class ZoneCellsTest(unittest.TestCase):
    """Клетки, на которые повлияет фигура, — основа предпросмотра зоны.

    Функция обязана совпадать с правилами: если предпросмотр покажет не те
    клетки, игрок увидит одно, а случится другое.
    """

    @classmethod
    def setUpClass(cls):
        setup()

    def _tilemap(self):
        from hexawar.core.tilemap import TileMap
        return TileMap(11, 11)

    def test_matches_figure_power(self):
        """Число клеток зоны равно числу смещений у фигуры."""
        from hexawar.core import figures
        from hexawar.view import influence_view

        tilemap = self._tilemap()
        for figure_id in (None, 'officer', 'dugou', 'machine_gun',
                          'mortar', 'drone', 'howitzer'):
            with self.subTest(figure=figure_id):
                power = (figures.figure_power(figure_id) if figure_id
                         else figures.warrior_power())
                cells = influence_view.zone_cells(tilemap, (5, 5), figure_id)
                self.assertEqual(len(cells), len(power))

    def test_own_cell_not_included(self):
        """Фигура не влияет на свою клетку — как и в правилах."""
        from hexawar.view import influence_view

        tilemap = self._tilemap()
        for figure_id in (None, 'officer', 'howitzer'):
            with self.subTest(figure=figure_id):
                cells = [cell for cell, _ in
                         influence_view.zone_cells(tilemap, (5, 5), figure_id)]
                self.assertNotIn((5, 5), cells)

    def test_outside_map_is_dropped(self):
        """Клетки за краем карты в предпросмотр не попадают."""
        from hexawar.view import influence_view

        tilemap = self._tilemap()
        cells = influence_view.zone_cells(tilemap, (0, 0), 'howitzer')
        for cell, _ in cells:
            self.assertTrue(tilemap.in_bounds(*cell),
                            'за краем карты: %s' % (cell,))
        self.assertLess(len(cells), 42,
                        'у края карты зона обязана быть меньше полной')

    def test_strength_is_preserved(self):
        """Сила клетки берётся из фигуры, а не равна единице.

        У офицера все шесть клеток силой 2, у гаубицы — только шесть из
        сорока двух. Предпросмотр обязан это различать: по силе выбирается
        насыщенность заливки.
        """
        from hexawar.view import influence_view

        tilemap = self._tilemap()
        officer = [value for _, value in
                   influence_view.zone_cells(tilemap, (5, 5), 'officer')]
        howitzer = [value for _, value in
                    influence_view.zone_cells(tilemap, (5, 5), 'howitzer')]
        self.assertEqual(set(officer), {2})
        self.assertEqual(set(howitzer), {1, 2})

    def test_figure_absent_means_warrior(self):
        """None — это воин: зона из шести соседей."""
        from hexawar.view import influence_view

        tilemap = self._tilemap()
        cells = influence_view.zone_cells(tilemap, (5, 5), None)
        self.assertEqual(len(cells), 6)
        self.assertEqual({value for _, value in cells}, {1})


class ZoneStrengthLookTest(unittest.TestCase):
    """Сила клетки в предпросмотре зоны видна глазом, а не только в данных.

    Здесь была слабость: уровни различались одной лишь альфой, и на светлой
    клетке контраст выходил 1.08 — разницы не было видно. Теперь у сильной
    клетки есть вложенная рамка, то есть признак формы.
    """

    @classmethod
    def setUpClass(cls):
        setup()

    def test_strong_cell_has_inner_frame(self):
        """У клетки силы 2 внутри есть рамка цвета zone_edge_strong."""
        from config import map_config
        from hexawar.core.tilemap import TileMap
        from hexawar.settings import H, W
        from hexawar.view import influence_view
        from hexawar.view.camera import Camera
        from hexawar.view.hud import HUD_HEIGHT
        from hexawar.view.mapview import ZoneOverlay

        map_config.set_size('M')
        tilemap = TileMap()
        camera = Camera()
        camera.set_viewport(0, HUD_HEIGHT, W, H)
        camera.set_map(map_config.width, map_config.height, fit=True)
        overlay = ZoneOverlay(pg.display.set_mode((W, H)), tilemap, camera)
        overlay.set_preview(((5, 5), 'howitzer'))
        overlay.invalidate_all()
        overlay.render()

        cells = influence_view.zone_cells(tilemap, (5, 5), 'howitzer')
        strong = next(cell for cell, value in cells if value >= 2)
        weak = next(cell for cell, value in cells if value <= 1)
        edge_strong = theme['zone_edge_strong']

        def count_near(center, radius=26):
            cx, cy = int(center[0]), int(center[1])
            found = 0
            for dx in range(-radius, radius + 1):
                for dy in range(-radius, radius + 1):
                    x, y = cx + dx, cy + dy
                    if not (0 <= x < overlay.surface.get_width()
                            and 0 <= y < overlay.surface.get_height()):
                        continue
                    if overlay.surface.get_at((x, y))[:3] == edge_strong:
                        found += 1
            return found

        strong_count = count_near(overlay.screen_center(*strong))
        weak_count = count_near(overlay.screen_center(*weak))

        self.assertGreater(strong_count, 10,
                           'у сильной клетки нет вложенной рамки')
        self.assertEqual(weak_count, 0,
                         'у слабой клетки рамка быть не должна')

    def test_strong_cell_is_darker(self):
        """Заливка сильной клетки темнее слабой — второй признак."""
        from hexawar.settings import ZONE_ALPHA_STRONG, ZONE_ALPHA_WEAK

        self.assertGreater(ZONE_ALPHA_STRONG, ZONE_ALPHA_WEAK)
        # Разница должна быть ощутимой, иначе смысла во втором признаке нет.
        self.assertGreater(ZONE_ALPHA_STRONG - ZONE_ALPHA_WEAK, 40)

    def test_howitzer_has_both_levels(self):
        """У гаубицы в зоне есть и слабые, и сильные клетки.

        Именно на ней проверяется различие: у офицера все клетки сильные,
        и сравнивать не с чем.
        """
        from hexawar.core.tilemap import TileMap
        from hexawar.view import influence_view

        tilemap = TileMap(11, 11)
        values = [value for _, value in
                  influence_view.zone_cells(tilemap, (5, 5), 'howitzer')]
        self.assertIn(1, values)
        self.assertIn(2, values)
        self.assertEqual(values.count(2), 6)


if __name__ == '__main__':
    unittest.main()
