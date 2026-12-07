"""Тесты отрисовки влияния: спрайты зон и граница контроля.

Запуск:

    python -m unittest tests.test_zone_view -v

Проверяется то, что видно только на картинке: заливка зависит от силы,
маркеры появляются в нужных вариантах, граница обводит периметр зоны.
"""
import os
import sys
import unittest

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import pygame as pg  # noqa: E402

from hexawar.core.influence import Influence  # noqa: E402
from hexawar.view.sprites import cache  # noqa: E402

STYLES = ('fill', 'fill+dots', 'fill+bars', 'off')


def setup():
    pg.init()
    pg.display.set_mode((10, 10))


def sprite_colors(sprite):
    colors = set()
    width, height = sprite.get_size()
    for x in range(0, width, 2):
        for y in range(0, height, 2):
            pixel = sprite.get_at((x, y))
            if pixel[3] > 0:
                colors.add(pixel[:3])
    return colors


class ZoneSpriteTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        setup()

    def setUp(self):
        cache.clear()

    def tearDown(self):
        cache.clear()

    def test_zero_net_is_plain_empty_tile(self):
        """Без влияния рисуется обычная пустая клетка."""
        plain = cache.hex_sprite(0)
        zone = cache.zone_sprite(0, 'fill+dots')
        self.assertEqual(plain.get_size(), zone.get_size())

    def test_strength_changes_fill(self):
        """Чем больше перевес, тем заметнее заливка."""
        weak = cache.zone_sprite(1, 'fill')
        strong = cache.zone_sprite(6, 'fill')

        def centre_color(sprite):
            width, height = sprite.get_size()
            return sprite.get_at((width // 2, height // 2))[:3]

        self.assertLess(sum(centre_color(strong)) / 3,
                        sum(centre_color(weak)) / 3,
                        'сильное влияние должно давать более тёмную заливку')

    def test_black_and_white_zones_differ(self):
        """Зоны сторон различаются заметно, а не на пару единиц."""
        def centre_color(net):
            sprite = cache.zone_sprite(net, 'fill')
            width, height = sprite.get_size()
            return sprite.get_at((width // 2, height // 2))[:3]

        black = centre_color(3)
        white = centre_color(-3)
        difference = sum(abs(a - b) for a, b in zip(black, white))
        self.assertGreater(difference, 120,
                           'зоны слишком похожи: %s и %s (разница %d)'
                           % (black, white, difference))

    def test_fill_contrast_is_noticeable(self):
        """Заливка отличается от пустой клетки заметно, а не на 20 единиц.

        Первая версия сдвигала цвет всего на 18-36 единиц яркости, и зоны
        визуально не отличались от обычного поля. Порог 40 — нижняя граница
        того, что читается на фоне шума и градиента.
        """
        from hexawar.theme import DARK

        empty = DARK['empty_fill']

        def centre(net):
            sprite = cache.zone_sprite(net, 'fill')
            width, height = sprite.get_size()
            return sprite.get_at((width // 2, height // 2))[:3]

        # Считаем полную разницу RGB, а не только яркость: у чёрной зоны
        # контраст создаётся в первую очередь оттенком, а не светлотой.
        # Пороги разные: у чёрной зоны контраст держится на оттенке (синий
        # против серого) и по сумме RGB он скромнее, чем у светлой янтарной.
        for net, side, minimum in ((6, 'чёрных', 118), (-6, 'белых', 240)):
            difference = sum(abs(a - b) for a, b in zip(centre(net), empty))
            self.assertGreater(difference, minimum,
                               'зона %s почти не отличается от пустой клетки: '
                               '%s против %s (разница %d)'
                               % (side, centre(net), empty, difference))

    def test_markers_contrast_with_their_own_fill(self):
        """Маркеры контрастны своей заливке, а не заливке «в среднем».

        На светлой янтарной зоне светлые точки не видны совсем — именно так
        и было. Проверяем разницу для обеих сторон.
        """
        from hexawar.view.sprites import (ZONE_ACCENT_BLACK,
                                          ZONE_ACCENT_WHITE, _zone_fill)

        for net, accent in ((6, ZONE_ACCENT_BLACK), (-6, ZONE_ACCENT_WHITE)):
            fill = _zone_fill(net)
            difference = sum(abs(a - b) for a, b in zip(accent, fill))
            self.assertGreater(difference, 250,
                               'маркеры при net %+d сливаются с заливкой: '
                               '%s на %s (разница %d)'
                               % (net, accent, fill, difference))

    def test_zones_differ_by_hue_not_only_brightness(self):
        """Стороны различаются оттенком, иначе одна из них сливается с фоном.

        Чисто яркостная шкала упирается: чёрная зона темнее фона уже не
        станет, а белая выцветает. Поэтому у чёрных синий оттенок, у белых
        тёплый янтарный.
        """
        def centre_color(net):
            sprite = cache.zone_sprite(net, 'fill')
            width, height = sprite.get_size()
            return sprite.get_at((width // 2, height // 2))[:3]

        black = centre_color(6)
        white = centre_color(-6)
        self.assertGreater(black[2] - black[0], 20,
                           'у зоны чёрных нет холодного оттенка: %s' % (black,))
        self.assertGreater(white[0] - white[2], 15,
                           'у зоны белых нет тёплого оттенка: %s' % (white,))

    def test_dots_style_adds_markers(self):
        """Вариант с точками добавляет больше цветов, чем чистая заливка."""
        self.assertLess(len(sprite_colors(cache.zone_sprite(4, 'fill'))),
                        len(sprite_colors(cache.zone_sprite(4, 'fill+dots'))))

    def test_bars_style_adds_markers(self):
        self.assertLess(len(sprite_colors(cache.zone_sprite(4, 'fill'))),
                        len(sprite_colors(cache.zone_sprite(4, 'fill+bars'))))

    def test_off_style_matches_plain_tile(self):
        """Выключенная подсветка выглядит как обычная пустая клетка."""
        plain = cache.hex_sprite(0)
        off = cache.zone_sprite(5, 'off')
        self.assertEqual(sprite_colors(plain), sprite_colors(off))

    def test_sprites_scale_with_zoom(self):
        """Спрайт зоны масштабируется вместе с зумом, иначе появятся щели."""
        small = cache.zone_sprite(3, 'fill+dots', scale=0.5)
        big = cache.zone_sprite(3, 'fill+dots', scale=2.0)
        self.assertGreater(big.get_width(), small.get_width() * 3)

    def test_cache_distinguishes_style_and_strength(self):
        """Разные стили и силы не должны делить один спрайт."""
        a = cache.zone_sprite(2, 'fill')
        b = cache.zone_sprite(2, 'fill+dots')
        c = cache.zone_sprite(5, 'fill')
        self.assertIsNot(a, b)
        self.assertIsNot(a, c)


class ControlOutlineTest(unittest.TestCase):
    """Граница контроля обводит периметр зоны, а не каждую клетку."""

    @classmethod
    def setUpClass(cls):
        setup()

    def render_outline(self, zones, cols=12, rows=12):
        from config import map_config
        from hexawar.view.influence_view import draw_control_outline

        surface = pg.Surface((1400, 900), pg.SRCALPHA)

        class FakeCamera:
            zoom = 1.0

        class FakeView:
            def __init__(self):
                self.zones = zones
                self.tilemap = type('T', (), {'cols': cols, 'rows': rows})()
                self.camera = FakeCamera()

            def screen_center(self, col, row):
                x, y = map_config.tile_center(col, row)
                return x + 40, y + 40

        draw_control_outline(surface, FakeView(), surface.get_rect(),
                             0, cols - 1, 0, rows - 1)
        return surface

    def test_no_zones_draws_nothing(self):
        surface = self.render_outline({})
        self.assertEqual(surface.get_at((0, 0))[3], 0)

    def test_outline_drawn_only_for_controlled(self):
        """Слабое влияние границу не рисует, контроль — рисует."""
        weak = {(5, 5): Influence(black=3, white=0)}
        self.assertEqual(self.render_outline(weak).get_at((5, 5))[3], 0)

        strong = {(5, 5): Influence(black=5, white=0)}
        surface = self.render_outline(strong)
        drawn = sum(1 for x in range(surface.get_width())
                    for y in range(0, surface.get_height(), 3)
                    if surface.get_at((x, y))[3] > 0)
        self.assertGreater(drawn, 0, 'граница контроля не нарисована')

    def test_colors_differ_by_side(self):
        """Границы чёрных и белых разных цветов."""
        from hexawar.view.influence_view import OUTLINE_BLACK, OUTLINE_WHITE
        black = self.render_outline({(5, 5): Influence(black=5, white=0)})
        white = self.render_outline({(5, 5): Influence(black=0, white=5)})
        black_colors = {black.get_at((x, y))[:3]
                        for x in range(black.get_width())
                        for y in range(black.get_height()) if black.get_at((x, y))[3]}
        white_colors = {white.get_at((x, y))[:3]
                        for x in range(white.get_width())
                        for y in range(white.get_height()) if white.get_at((x, y))[3]}
        self.assertIn(OUTLINE_BLACK, black_colors)
        self.assertIn(OUTLINE_WHITE, white_colors)


if __name__ == '__main__':
    unittest.main()
