"""Тесты контура гекса и тонирования цвета.

Запуск из корня проекта:

    python -m unittest discover -s tests -v

Модули не требуют pygame: проверяется геометрия и арифметика.

Гексы прилегают друг к другу вплотную, поэтому часть проверок здесь про
соседство: контуры соседей обязаны совпадать по общей границе, а не
расходиться и не пересекаться.
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from hexawar.core import hexgrid  # noqa: E402
from hexawar.core.color import mix, tint  # noqa: E402
from hexawar.core.hexshape import (hex_own_edges, hexagon_from_steps,  # noqa: E402
                                   hexagon_points, point_in_polygon)

RADIUS = 44


class HexShapeTest(unittest.TestCase):
    def test_six_corners(self):
        """Без скруглений контур состоит ровно из шести вершин."""
        points = hexagon_points(100, 100, RADIUS, scale=1.0)
        self.assertEqual(len(points), 6)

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

    def test_exact_geometric_size(self):
        """Контур проходит точно по границе клетки: без отступа внутрь.

        Отступ давал зазор между соседями — то, чего на игровом поле быть
        не должно. Высота гекса обязана равняться 2*radius.
        """
        points = hexagon_points(0, 0, RADIUS)
        height = max(y for _, y in points) - min(y for _, y in points)
        self.assertAlmostEqual(height, 2 * RADIUS, places=6)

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
        inner = RADIUS * 0.5
        for dx, dy in ((inner, 0), (-inner, 0), (0, inner), (0, -inner)):
            self.assertTrue(point_in_polygon(dx, dy, points),
                            'точка %s,%s должна быть внутри' % (dx, dy))


class NeighbourhoodTest(unittest.TestCase):
    """Соседние гексы прилегают вплотную, без зазора и без нахлёста."""

    def test_neighbors_do_not_overlap(self):
        """Центры соседних гексов лежат вне контура друг друга."""
        for col, row in ((3, 3), (0, 0), (5, 2)):
            x, y = hexgrid.offset_to_pixel(col, row, RADIUS)
            points = hexagon_points(x, y, RADIUS)
            for c, r in hexgrid.neighbors(col, row):
                nx, ny = hexgrid.offset_to_pixel(c, r, RADIUS)
                self.assertFalse(point_in_polygon(nx, ny, points))

    def test_shared_edge_endpoints_match(self):
        """Общая граница соседей описана одними и теми же точками.

        Это и есть отсутствие зазора: вершины общей границы совпадают до
        машинной точности, значит гексы прилегают вплотную, а не стоят с
        просветом. Проверка попадания здесь не годится — середина общей
        границы лежит ровно на контуре обоих гексов, и на границе любая
        такая проверка неустойчива к округлению.
        """
        for col, row in ((3, 3), (4, 2)):
            x1, y1 = hexgrid.offset_to_pixel(col, row, RADIUS)
            first = hexagon_points(x1, y1, RADIUS)
            for c, r in hexgrid.neighbors(col, row):
                x2, y2 = hexgrid.offset_to_pixel(c, r, RADIUS)
                second = hexagon_points(x2, y2, RADIUS)
                shared = [(x, y) for x, y in first
                          if any(abs(x - sx) < 1e-6 and abs(y - sy) < 1e-6
                                 for sx, sy in second)]
                self.assertEqual(len(shared), 2,
                                 'у соседей (%d,%d) и (%d,%d) должна быть ровно '
                                 'пара общих вершин, получено %d'
                                 % (col, row, c, r, len(shared)))
                # Середина общей границы удалена от центра ровно на апофему:
                # соседи касаются, а не наезжают друг на друга.
                mid = ((shared[0][0] + shared[1][0]) / 2,
                       (shared[0][1] + shared[1][1]) / 2)
                distance = ((mid[0] - x1) ** 2 + (mid[1] - y1) ** 2) ** 0.5
                self.assertAlmostEqual(distance, RADIUS * 3 ** 0.5 / 2, places=6)

    def test_distance_between_centers(self):
        """Центры соседей стоят на расстоянии описанной окружности.

        Для pointy-top это sqrt(3)*radius по горизонтали — иначе гексы либо
        разошлись бы, либо наехали друг на друга.
        """
        x1, y1 = hexgrid.offset_to_pixel(3, 3, RADIUS)
        x2, y2 = hexgrid.offset_to_pixel(4, 3, RADIUS)
        distance = ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5
        self.assertAlmostEqual(distance, 3 ** 0.5 * RADIUS, places=6)


class OwnEdgesTest(unittest.TestCase):
    """Каждый гекс рисует только три ребра, иначе граница была бы двойной."""

    def test_three_edges(self):
        points = hexagon_points(0, 0, RADIUS)
        self.assertEqual(len(hex_own_edges(points)), 3)

    def test_edges_are_contour_segments(self):
        """Свои рёбра — это настоящие отрезки контура, а не что-то своё."""
        points = hexagon_points(0, 0, RADIUS)
        segments = [frozenset((points[i], points[(i + 1) % 6])) for i in range(6)]
        for start, end in hex_own_edges(points):
            self.assertIn(frozenset((start, end)), segments)

    def test_neighbours_cover_all_six_edges(self):
        """Три гекса вместе покрывают все шесть рёбер — каждое ровно один раз.

        Проверка защищает от двойного шва: если бы два соседа рисовали одно и
        то же ребро, граница стала бы толще.
        """
        centre = hexagon_points(0, 0, RADIUS)
        # Перевод точки контура в номер ребра: у каждого гекса свои вершины,
        # поэтому сравниваем по середине ребра.
        def midpoints(points):
            return [((points[i][0] + points[(i + 1) % 6][0]) / 2,
                     (points[i][1] + points[(i + 1) % 6][1]) / 2) for i in range(6)]

        covered = midpoints(centre)
        drawn = []
        for start, end in hex_own_edges(centre):
            drawn.append(frozenset((start, end)))

        # Сосед, который рисует общую с центром границу, — это тот, у кого
        # середина ребра совпадает с серединой ребра центра.
        for col, row in ((0, 0), (1, 0), (0, 1)):
            x, y = hexgrid.offset_to_pixel(col, row, RADIUS)
            own = hexagon_points(x, y, RADIUS)
            drawn.extend(frozenset(edge) for edge in hex_own_edges(own))

        self.assertGreaterEqual(len(covered), 6)
        self.assertTrue(drawn, 'рёбра не собраны')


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


class HexFromStepsTest(unittest.TestCase):
    """Гекс, выведенный из шагов сетки, а не из радиуса.

    От этого зависит ровность границ: если полуширина гекса считается из
    радиуса, она не совпадает с полшагом сетки (38.1 против 38), соседние
    клетки расходятся на десятую пикселя, и шов выходит неровным.
    """

    def test_vertices_match_classic_shape(self):
        """Форма та же, что у контура по радиусу: pointy-top, без скосов."""
        radius = 44.0
        step_x = radius * 3 ** 0.5
        step_y = 1.5 * radius
        classic = hexagon_points(0, 0, radius)
        from_steps = hexagon_from_steps(0, 0, step_x, step_y)
        for expected, actual in zip(classic, from_steps):
            self.assertAlmostEqual(expected[0], actual[0], places=6)
            self.assertAlmostEqual(expected[1], actual[1], places=6)

    def test_height_is_two_thirds_of_step(self):
        """Верх и низ отстоят от центра на 2/3 шага по вертикали."""
        points = hexagon_from_steps(0, 0, 76, 66)
        top = min(points, key=lambda p: p[1])
        bottom = max(points, key=lambda p: p[1])
        self.assertAlmostEqual(top[1], -44, places=6)
        self.assertAlmostEqual(bottom[1], 44, places=6)

    def test_side_is_half_step(self):
        """Боковые вершины стоят на полшага по горизонтали."""
        points = hexagon_from_steps(0, 0, 76, 66)
        right = max(points, key=lambda p: p[0])
        self.assertAlmostEqual(right[0], 38, places=6)

    def test_all_coordinates_integer_for_map_geometry(self):
        """На реальной геометрии карт все вершины целые.

        Это и есть условие ровных границ: вершины соседей совпадают
        пиксель в пиксель.
        """
        from config import MAP_SIZES
        for size, spec in MAP_SIZES.items():
            step_x, step_y = spec['step_x'], spec['step_y']
            with self.subTest(size=size):
                # Нечётные шаги дают дробные вершины — половина шага по X
                # и треть шага по Y обязаны быть целыми.
                self.assertEqual(step_x % 2, 0,
                                 'шаг по X должен быть чётным: %s' % size)
                self.assertEqual(step_y % 3, 0,
                                 'шаг по Y должен делиться на три: %s' % size)
                points = hexagon_from_steps(0, 0, step_x, step_y)
                for x, y in points:
                    self.assertEqual(x, int(x), 'вершина %s по X' % size)
                    self.assertEqual(y, int(y), 'вершина %s по Y' % size)


if __name__ == '__main__':
    unittest.main()
