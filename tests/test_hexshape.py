"""Тесты контура гекса и тонирования цвета.

Запуск из корня проекта:

    python -m unittest discover -s tests -v

Модули не требуют pygame: проверяется геометрия и арифметика.
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from hexawar.core.color import mix, tint  # noqa: E402
from hexawar.core.hexshape import hexagon_points, point_in_polygon  # noqa: E402
from hexawar.settings import HEX_MARGIN  # noqa: E402

RADIUS = 44


class HexShapeTest(unittest.TestCase):
    def test_six_corners_without_rounding(self):
        points = hexagon_points(100, 100, RADIUS, scale=1.0)
        # Со скруглением каждый угол заменён несколькими точками, но контур
        # остаётся замкнутым и симметричным.
        self.assertGreater(len(points), 6)

    def test_pointy_top(self):
        """Верхняя и нижняя точки контура должны быть вершинами, а не рёбрами."""
        points = hexagon_points(0, 0, RADIUS)
        xs = [x for x, _ in points]
        ys = [y for _, y in points]
        # У pointy-top гекса высота больше ширины.
        self.assertGreater(max(ys) - min(ys), max(xs) - min(xs))
        # И сверху есть точка, близкая к оси X = 0.
        top = min(points, key=lambda p: p[1])
        self.assertAlmostEqual(top[0], 0, places=1)

    def test_scale_shrinks(self):
        big = hexagon_points(0, 0, RADIUS, scale=1.0)
        small = hexagon_points(0, 0, RADIUS, scale=0.5)
        big_height = max(y for _, y in big) - min(y for _, y in big)
        small_height = max(y for _, y in small) - min(y for _, y in small)
        self.assertAlmostEqual(small_height / big_height, 0.5, places=2)

    def test_center_inside(self):
        points = hexagon_points(100, 100, RADIUS)
        self.assertTrue(point_in_polygon(100, 100, points))

    def test_far_point_outside(self):
        points = hexagon_points(100, 100, RADIUS)
        for dx, dy in ((0, 100), (100, 0), (-100, -100), (0, -100)):
            self.assertFalse(point_in_polygon(100 + dx, 100 + dy, points),
                             'точка %s,%s должна быть снаружи' % (dx, dy))

    def test_points_near_center_inside(self):
        points = hexagon_points(0, 0, RADIUS)
        inner = (RADIUS - HEX_MARGIN) * 0.5
        for dx, dy in ((inner, 0), (-inner, 0), (0, inner), (0, -inner)):
            self.assertTrue(point_in_polygon(dx, dy, points),
                            'точка %s,%s должна быть внутри' % (dx, dy))

    def test_neighbors_do_not_overlap(self):
        """Центры соседних гексов лежат вне контура друг друга."""
        from hexawar.core import hexgrid
        for col, row in ((3, 3), (0, 0), (5, 2)):
            x, y = hexgrid.offset_to_pixel(col, row, RADIUS)
            points = hexagon_points(x, y, RADIUS)
            for c, r in hexgrid.neighbors(col, row):
                nx, ny = hexgrid.offset_to_pixel(c, r, RADIUS)
                # Центр соседа чуть внутри своей ячейки, но должен оказаться
                # снаружи контура текущей.
                self.assertFalse(point_in_polygon(nx, ny, points))


class TintTest(unittest.TestCase):
    def test_lighten_keeps_black_visible(self):
        """Главная причина существования tint: чёрный обязан светлеть."""
        result = tint((0, 0, 0), 1.2)
        self.assertTrue(all(channel > 0 for channel in result),
                        'чёрный не осветлился: %s' % (result,))

    def test_lighten_white_stays_white(self):
        self.assertEqual(tint((255, 255, 255), 1.2), (255, 255, 255))

    def test_darken_white(self):
        result = tint((255, 255, 255), 0.9)
        self.assertTrue(all(channel < 255 for channel in result))

    def test_darken_black_stays_black(self):
        self.assertEqual(tint((0, 0, 0), 0.9), (0, 0, 0))

    def test_neutral_factor(self):
        color = (120, 60, 200)
        self.assertEqual(tint(color, 1.0), color)

    def test_channels_in_range(self):
        for color in ((0, 0, 0), (255, 255, 255), (128, 0, 255), (10, 200, 30)):
            for factor in (0.5, 0.9, 1.0, 1.1, 1.5, 2.0):
                result = tint(color, factor)
                self.assertTrue(all(0 <= channel <= 255 for channel in result),
                                '%s при %s дал %s' % (color, factor, result))

    def test_tint_preserves_alpha_handling(self):
        """Функция принимает цвет с альфой и возвращает RGB."""
        self.assertEqual(len(tint((10, 20, 30, 128), 1.1)), 3)

    def test_mix_endpoints(self):
        a, b = (0, 0, 0), (200, 100, 50)
        self.assertEqual(mix(a, b, 0.0), a)
        self.assertEqual(mix(a, b, 1.0), b)

    def test_mix_middle(self):
        self.assertEqual(mix((0, 0, 0), (100, 100, 100), 0.5), (50, 50, 50))


if __name__ == '__main__':
    unittest.main()
