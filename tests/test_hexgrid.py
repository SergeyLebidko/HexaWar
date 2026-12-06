"""Тесты математики гексагональной сетки.

Запуск из корня проекта:

    python -m unittest discover -s tests -v

Модуль не требует pygame: проверяется только геометрия и координаты.
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from hexawar.core import hexgrid  # noqa: E402


class OffsetAxialTest(unittest.TestCase):
    def test_roundtrip(self):
        """Перевод offset -> axial -> offset возвращает то же самое."""
        for col in range(-6, 12):
            for row in range(-6, 12):
                q, r = hexgrid.offset_to_axial(col, row)
                self.assertEqual(hexgrid.axial_to_offset(q, r), (col, row))
                self.assertEqual(r, row)

    def test_cube_sum_is_zero(self):
        for col in range(0, 8):
            for row in range(0, 8):
                x, y, z = hexgrid.axial_to_cube(*hexgrid.offset_to_axial(col, row))
                self.assertEqual(x + y + z, 0)

    def test_row_shift(self):
        """В нечётном ряду первый столбец сдвинут влево на полгекса.

        Сдвиг задаётся осью q: для ряда 1 он равен нулю, для ряда 3 — единице,
        то есть клетка (2, 3) лежит там же по q, где (1, 3).
        """
        self.assertEqual(hexgrid.offset_to_axial(0, 0), (0, 0))
        self.assertEqual(hexgrid.offset_to_axial(0, 1), (0, 1))
        self.assertEqual(hexgrid.offset_to_axial(2, 3), (1, 3))
        self.assertEqual(hexgrid.offset_to_axial(1, 3), (0, 3))


class NeighborsTest(unittest.TestCase):
    def test_six_neighbors(self):
        result = hexgrid.neighbors(5, 5)
        self.assertEqual(len(result), 6)
        self.assertEqual(len(set(result)), 6)

    def test_neighbors_are_at_distance_one(self):
        for col in (0, 3, 7):
            for row in (0, 2, 9):
                for neighbor in hexgrid.neighbors(col, row):
                    self.assertEqual(hexgrid.distance((col, row), neighbor), 1)

    def test_neighbors_are_symmetric(self):
        """Если A — сосед B, то и B — сосед A."""
        for col, row in ((4, 4), (0, 0), (2, 7)):
            for c, r in hexgrid.neighbors(col, row):
                self.assertIn((col, row), hexgrid.neighbors(c, r))

    def test_bounds_filter(self):
        result = hexgrid.neighbors_in_bounds(0, 0, 5, 5)
        self.assertNotIn((-1, 0), result)
        self.assertNotIn((0, -1), result)
        for c, r in result:
            self.assertTrue(0 <= c < 5 and 0 <= r < 5)


class DistanceTest(unittest.TestCase):
    def test_zero_to_self(self):
        self.assertEqual(hexgrid.distance((3, 4), (3, 4)), 0)

    def test_symmetric(self):
        self.assertEqual(hexgrid.distance((1, 2), (8, 6)),
                         hexgrid.distance((8, 6), (1, 2)))

    def test_horizontal_row(self):
        """Клетки в одном ряду через одну соседнюю — это два шага."""
        self.assertEqual(hexgrid.distance((2, 4), (5, 4)), 3)


class RingSpiralTest(unittest.TestCase):
    def test_ring_size(self):
        """У кольца радиуса n ровно 6n клеток."""
        for radius in range(1, 5):
            self.assertEqual(len(hexgrid.ring((6, 6), radius)), 6 * radius)

    def test_ring_distance(self):
        center = (6, 6)
        for radius in range(1, 4):
            for cell in hexgrid.ring(center, radius):
                self.assertEqual(hexgrid.distance(center, cell), radius)

    def test_ring_unique(self):
        cells = hexgrid.ring((6, 6), 3)
        self.assertEqual(len(cells), len(set(cells)))

    def test_spiral_count(self):
        """Центр плюс все кольца: 1 + 3n(n+1) клеток."""
        for radius in range(0, 5):
            expected = 1 + 3 * radius * (radius + 1)
            self.assertEqual(len(hexgrid.spiral((6, 6), radius)), expected)

    def test_spiral_unique(self):
        cells = hexgrid.spiral((6, 6), 3)
        self.assertEqual(len(cells), len(set(cells)))


class LineTest(unittest.TestCase):
    def test_starts_and_ends(self):
        a, b = (2, 3), (7, 8)
        result = hexgrid.line(a, b)
        self.assertEqual(result[0], a)
        self.assertEqual(result[-1], b)

    def test_adjacent_line(self):
        a = (4, 4)
        b = hexgrid.neighbors(4, 4)[0]
        self.assertEqual(hexgrid.line(a, b), [a, b])

    def test_line_length(self):
        """Длина прямой не меньше расстояния и клетки идут подряд."""
        a, b = (1, 1), (9, 6)
        result = hexgrid.line(a, b)
        self.assertGreaterEqual(len(result), hexgrid.distance(a, b) + 1)
        for first, second in zip(result, result[1:]):
            self.assertEqual(hexgrid.distance(first, second), 1)

    def test_same_point(self):
        self.assertEqual(hexgrid.line((3, 3), (3, 3)), [(3, 3)])


class PixelTest(unittest.TestCase):
    RADIUS = 44

    def test_offset_roundtrip(self):
        """Центр клетки переводится обратно в ту же клетку."""
        for col in range(0, 10):
            for row in range(0, 10):
                x, y = hexgrid.offset_to_pixel(col, row, self.RADIUS)
                self.assertEqual(hexgrid.pixel_to_offset(x, y, self.RADIUS), (col, row))

    def test_center_is_stable(self):
        """Небольшое смещение внутри гекса не меняет клетку."""
        for col, row in ((0, 0), (3, 2), (7, 5)):
            x, y = hexgrid.offset_to_pixel(col, row, self.RADIUS)
            for dx, dy in ((5, 5), (-5, 5), (5, -5), (-5, -5), (0, 10), (0, -10)):
                self.assertEqual(hexgrid.pixel_to_offset(x + dx, y + dy, self.RADIUS),
                                 (col, row),
                                 msg='смещение %s,%s' % (dx, dy))

    def test_neighbor_centers_are_adjacent(self):
        """Соседние гексы стоят на расстоянии 2r·cos(30°) друг от друга."""
        from math import sqrt
        expected = sqrt(3) * self.RADIUS
        for col, row in ((3, 3), (0, 1), (5, 4)):
            x, y = hexgrid.offset_to_pixel(col, row, self.RADIUS)
            for c, r in hexgrid.neighbors(col, row):
                nx, ny = hexgrid.offset_to_pixel(c, r, self.RADIUS)
                self.assertAlmostEqual(
                    ((nx - x) ** 2 + (ny - y) ** 2) ** 0.5, expected, places=6)


if __name__ == '__main__':
    unittest.main()
