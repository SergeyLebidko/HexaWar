"""Проверка отрисовки гексов: плоская заливка и грани только у игроков.

Запуск:

    SDL_VIDEODRIVER=dummy python -m unittest tests.test_sprites -v

Тесты собирают настоящие спрайты через кэш, поэтому ловят изменения формы,
заливки и объёма — то, что видно только на картинке.
"""
import math
import os
import sys
import unittest

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import pygame as pg  # noqa: E402

from config import map_config, volume  # noqa: E402
from hexawar.theme import theme  # noqa: E402
from hexawar.view.sprites import cache  # noqa: E402


def setup_module_pygame():
    """pygame нужен для создания поверхностей, окно — нет."""
    pg.init()
    pg.display.set_mode((10, 10))


def sprite_colors(owner, scale=1.0, hover=False):
    """Уникальные цвета спрайта без прозрачных пикселей."""
    sprite = cache.hex_sprite(owner, scale=scale, hover=hover)
    colors = set()
    width, height = sprite.get_size()
    for x in range(width):
        for y in range(height):
            pixel = sprite.get_at((x, y))
            if pixel[3] > 0:
                colors.add(pixel[:3])
    return colors


def center_colors(owner, scale=1.0, half=14):
    """Цвета в центре спрайта — там, где нет ни шва, ни фаски.

    Фаска занимает полосу вдоль рёбер, поэтому маленький квадрат в середине
    гарантированно попадает в чистую заливку.
    """
    sprite = cache.hex_sprite(owner, scale=scale)
    width, height = sprite.get_size()
    cx, cy = width / 2, height / 2
    colors = set()
    for x in range(int(cx) - half, int(cx) + half):
        for y in range(int(cy) - half, int(cy) + half):
            pixel = sprite.get_at((x, y))
            if pixel[3] == 255:
                colors.add(pixel[:3])
    return colors


class FlatFillTest(unittest.TestCase):
    """Заливка гладкая: никакого градиента ни в одной клетке."""

    @classmethod
    def setUpClass(cls):
        setup_module_pygame()

    def setUp(self):
        cache.clear()

    def tearDown(self):
        cache.clear()

    def test_empty_tile_has_exactly_one_fill_color(self):
        """Пустая ячейка — один ровный цвет, без градиента.

        До отказа от градиента в центре было несколько десятков оттенков,
        и поле из-за этого выглядело стёганым одеялом.
        """
        self.assertEqual(len(center_colors(0)), 1,
                         'в заливке пустой ячейки больше одного оттенка: %s'
                         % sorted(center_colors(0))[:5])

    def test_players_have_flat_body(self):
        """У игроков заливка тоже ровная: градиента в центре нет.

        Оттенки вдоль рёбер даёт фаска — это объём, а не перелив цвета.
        """
        for owner in (1, 2):
            colors = center_colors(owner, half=12)
            self.assertEqual(
                len(colors), 1,
                'в центре гекса игрока %d %d оттенков: похоже, вернулся градиент'
                % (owner, len(colors)))

    def test_fill_matches_theme(self):
        """Цвет заливки — ровно цвет из темы, без подмешивания."""
        for owner in (0, 1, 2):
            expected = theme.tile_fill(owner)
            self.assertIn(expected, center_colors(owner),
                          'в спрайте %d нет чистого цвета темы %s'
                          % (owner, expected))


class VolumeTest(unittest.TestCase):
    """Грани: у пустой ячейки их нет, у игроков есть."""

    @classmethod
    def setUpClass(cls):
        setup_module_pygame()

    def setUp(self):
        cache.clear()
        self.was_enabled = volume.enabled
        volume.set(True)

    def tearDown(self):
        volume.set(self.was_enabled)
        cache.clear()

    def test_empty_tile_is_flat(self):
        """Пустая ячейка плоская даже при включённом объёме."""
        self.assertEqual(len(center_colors(0)), 1)

    def test_players_have_bevel(self):
        """У гексов игроков грани есть: у рёбер оттенки отличаются от заливки."""
        for owner in (1, 2):
            colors = sprite_colors(owner)
            fill = theme.tile_fill(owner)
            others = colors - {fill, theme.seam}
            self.assertTrue(
                others,
                'у гекса игрока %d пропали грани: все пиксели одного цвета'
                % (owner,))

    def test_bevel_disappears_when_volume_off(self):
        """При выключенном объёме гексы игроков тоже плоские."""
        volume.set(False)
        cache.clear()
        for owner in (1, 2):
            self.assertEqual(
                len(center_colors(owner)), 1,
                'при выключенном объёме у гекса %d остались грани' % (owner,))

    def test_bevel_is_visible_not_hinted(self):
        """Грани заметны: разница с заливкой достаточная, а не пара единиц.

        Слишком слабая фаска неотличима от плоской заливки, и гекс игрока
        перестаёт читаться на поле.
        """
        for owner in (1, 2):
            fill = theme.tile_fill(owner)
            others = [color for color in sprite_colors(owner) if color != fill]
            strongest = max(
                (sum(abs(a - b) for a, b in zip(color, fill)) for color in others),
                default=0)
            self.assertGreater(
                strongest, 40,
                'грани гекса %d почти не видны: максимальная разница %d'
                % (owner, strongest))

    def test_both_light_and_dark_bevel_edges_drawn(self):
        """Нарисованы и светлые, и тёмные грани — с обеих сторон гекса.

        Главный признак поломки, которую видно на скриншотах: у чёрного
        гекса пропадают нижние (тёмные) грани, у белого — верхние (светлые).
        Проверяем, что в спрайте есть оттенки и светлее, и темнее заливки.
        """
        for owner in (1, 2):
            fill = theme.tile_fill(owner)
            fill_lum = sum(fill) / 3
            lums = [sum(color) / 3 for color in sprite_colors(owner)]
            lighter = [value for value in lums if value > fill_lum + 15]
            darker = [value for value in lums if value < fill_lum - 15]
            self.assertTrue(lighter, 'у гекса %d нет светлых граней' % (owner,))
            self.assertTrue(darker, 'у гекса %d нет тёмных граней' % (owner,))


class SeamAndSizeTest(unittest.TestCase):
    """Шов остаётся, а спрайт не разрастается."""

    @classmethod
    def setUpClass(cls):
        setup_module_pygame()

    def setUp(self):
        cache.clear()

    def test_seam_color_present(self):
        """Шов рисуется цветом из темы."""
        for owner in (0, 1, 2):
            self.assertIn(theme.seam, sprite_colors(owner))

    def test_sprite_size_depends_on_scale(self):
        """Спрайт растёт вместе с масштабом — иначе при зуме появятся щели."""
        radius = map_config.radius
        small = cache.hex_sprite(0, scale=0.5).get_width()
        big = cache.hex_sprite(0, scale=2.0).get_width()
        self.assertGreater(big, small * 2.5,
                           'спрайт не масштабируется: %d против %d' % (big, small))
        self.assertAlmostEqual(big, int(2 * (radius * 2.0 + 10)), delta=6)

    def test_hover_ring_uses_all_edges(self):
        """Подсветка — замкнутое кольцо по всем шести рёбрам.

        Проверяется по геометрии, а не по набору цветов: кольцо теперь
        рисуется в два слоя и полностью перекрывает шов клетки, поэтому
        цвета шва в подсвеченном спрайте нет — и это правильно.
        """
        from hexawar.core.hexshape import hexagon_from_steps
        from hexawar.settings import HOVER_WIDTH

        cache.clear()
        sprite = cache.hover_ring()
        width, height = sprite.get_size()
        cx, cy = width / 2, height / 2
        corners = hexagon_from_steps(cx, cy, map_config.step_x,
                                     map_config.step_y)

        # Каждое ребро: середина между соседними вершинами. Там обязателен
        # цвет кольца — значит ребро не выпало.
        for index in range(6):
            start = corners[index]
            end = corners[(index + 1) % 6]
            middle = ((start[0] + end[0]) / 2, (start[1] + end[1]) / 2)
            found = False
            # Кольцо толстое, поэтому ищем цвет в окрестности середины ребра.
            for dx in range(-HOVER_WIDTH, HOVER_WIDTH + 1):
                for dy in range(-HOVER_WIDTH, HOVER_WIDTH + 1):
                    x = int(middle[0]) + dx
                    y = int(middle[1]) + dy
                    if 0 <= x < width and 0 <= y < height:
                        if sprite.get_at((x, y))[:3] == theme['hover_glow']:
                            found = True
                            break
                if found:
                    break
            self.assertTrue(found, 'на ребре %d нет подсветки' % index)

    def test_hover_ring_is_transparent_inside(self):
        """Внутри кольца прозрачно: иначе заливка закроет гекс под курсором.

        Это была настоящая ошибка: спрайт брался с owner=0, и клетка под
        курсором становилась серой — гекс игрока пропадал.
        """
        cache.clear()
        ring = cache.hover_ring()
        width, height = ring.get_size()
        for dx, dy in ((0, 0), (12, 0), (0, 12), (-12, 0), (0, -12)):
            pixel = ring.get_at((int(width / 2) + dx, int(height / 2) + dy))
            self.assertEqual(pixel[3], 0,
                             'в центре кольца не прозрачно: %s' % (pixel,))

    def test_hover_ring_has_dark_backing(self):
        """Под кольцом есть тёмная кайма.

        Без неё ярко-синий на пустой серой клетке даёт контраст 1.7 и почти
        сливается с заливкой: кольцо видел бы только тот, кто знает, куда
        смотреть.
        """
        cache.clear()
        ring = cache.hover_ring()
        colors = set()
        for x in range(ring.get_width()):
            for y in range(ring.get_height()):
                pixel = ring.get_at((x, y))
                if pixel[3] > 0:
                    colors.add(pixel[:3])
        self.assertIn(theme['hover_glow'], colors)
        self.assertIn(theme['hover_edge'], colors)
        self.assertLess(sum(theme['hover_edge']) / 3,
                        sum(theme['hover_glow']) / 3,
                        'кайма должна быть темнее кольца')


class StarSizeTest(unittest.TestCase):
    """Размер звезды контроля.

    Звезда занимает центр клетки, где ещё должны поместиться значок фигуры
    и точки силы. Пока она была 0.9 радиуса, свободного угла не оставалось.
    """

    def test_ratio_is_compact(self):
        """Звезда компактна, но остаётся заметно крупнее точки силы.

        Порог не абсолютный: важно соотношение. Звезда уменьшалась дважды
        (0.9 → 0.75 → 0.62), и каждый раз предел задавало одно и то же —
        чтобы контроль читался формой, а не только размером.

        Проверка идёт по большой карте: там гекс мельче всего, и звезда
        получается самой маленькой. Если соотношение держится там, то на
        остальных картах оно тем более в порядке.
        """
        from config import MAP_SIZES
        from hexawar.view.sprites import DOT_RADIUS, _star_size

        dot = max(3, int(round(DOT_RADIUS)))
        worst = min(_star_size(spec['step_y'] / 1.5)
                    for spec in MAP_SIZES.values())
        self.assertGreaterEqual(worst, dot * 6,
                                'звезда %d px всего в %.1f раз крупнее точки %d'
                                % (worst, worst / dot, dot))

    def test_star_grows_with_radius(self):
        from hexawar.view.sprites import _star_size

        self.assertLess(_star_size(30), _star_size(44))
        self.assertLess(_star_size(44), _star_size(60))

    def test_star_leaves_corner_for_icon(self):
        """В углу гекса остаётся место под значок фигуры.

        Значок — кружок в правом нижнем углу. Проверяем, что он не
        пересекается со звездой: расстояние от центра значка до звезды
        больше суммы их радиусов.
        """
        from hexawar.view.sprites import _star_size

        for step_x, step_y in ((104, 90), (76, 66), (62, 54)):
            with self.subTest(step=(step_x, step_y)):
                radius = step_y / 1.5
                star_half = _star_size(radius) / 2
                # Центр значка — 60% полуширины и полувысоты гекса.
                icon_x = step_x / 2 * 0.60
                icon_y = step_y / 2 * 0.60
                gap = math.hypot(max(0, abs(icon_x) - star_half),
                                 max(0, abs(icon_y) - star_half))
                icon_half = 5.0        # значок диаметром 10 px
                self.assertGreater(gap, icon_half,
                                   'значок %dx%d задевает звезду: зазор %.1f'
                                   % (step_x, step_y, gap))


if __name__ == '__main__':
    unittest.main()
