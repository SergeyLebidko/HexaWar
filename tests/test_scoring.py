"""Тесты подсчёта очков.

Запуск:

    python -m unittest tests.test_scoring -v

Правило: свой гекс даёт 1 очко, своя звезда — 2. Звезда стоит на клетке,
которую сторона контролирует. Счёт — основа партии и оценки хода в ИИ,
поэтому проверяется и арифметика, и границы: чужие гексы, спорные клетки,
звезда на своём гексе, разбивка на гексы и звёзды.
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from hexawar.core import scoring  # noqa: E402
from hexawar.core.hexgrid import neighbors  # noqa: E402
from hexawar.core.influence import BLACK, WHITE  # noqa: E402
from hexawar.core.tilemap import TileMap  # noqa: E402


def empty_map(cols=9, rows=8):
    return TileMap(cols, rows)


class BasicScoreTest(unittest.TestCase):
    def test_empty_field_scores_zero(self):
        """На пустом поле очков нет ни у кого."""
        tilemap = empty_map()
        self.assertEqual(scoring.score(tilemap, BLACK).total, 0)
        self.assertEqual(scoring.score(tilemap, WHITE).total, 0)

    def test_own_hexes_count(self):
        """Каждый свой гекс стоит одно очко."""
        tilemap = empty_map()
        for cell in [(1, 1), (3, 3), (5, 4)]:
            tilemap.set_owner(cell[0], cell[1], BLACK)
        score = scoring.score(tilemap, BLACK)
        self.assertEqual(score.hexes, 3)
        self.assertEqual(score.total, 3)
        self.assertEqual(scoring.score(tilemap, WHITE).total, 0)

    def test_enemy_hexes_do_not_count(self):
        """Чужие гексы очков не приносят."""
        tilemap = empty_map()
        tilemap.set_owner(2, 2, WHITE)
        self.assertEqual(scoring.score(tilemap, BLACK).total, 0)

    def test_control_gives_star_points(self):
        """Пустая клетка под контролем — это звезда и два очка."""
        tilemap = empty_map()
        for cell in neighbors(4, 4):
            tilemap.set_owner(cell[0], cell[1], BLACK)
        score = scoring.score(tilemap, BLACK)
        self.assertEqual(score.hexes, 6)
        # Внутри кольца клетка (4,4) под контролем — одна звезда.
        self.assertGreaterEqual(score.stars, 1)
        self.assertEqual(score.total,
                         score.hexes + 2 * score.stars)

    def test_contested_tiles_do_not_count(self):
        """Спорная клетка (перевес меньше порога) звезды не даёт.

        Два белых соседа дают перевес 2 — это влияние, но не контроль.
        """
        tilemap = empty_map()
        for cell in neighbors(4, 4)[:2]:
            tilemap.set_owner(cell[0], cell[1], WHITE)
        score = scoring.score(tilemap, WHITE)
        self.assertEqual(score.hexes, 2)
        self.assertEqual(score.stars, 0)
        self.assertEqual(score.total, 2)

    def test_three_neighbours_give_star(self):
        """Три соседа дают звезду и её два очка."""
        tilemap = empty_map()
        for cell in neighbors(4, 4)[:3]:
            tilemap.set_owner(cell[0], cell[1], WHITE)
        score = scoring.score(tilemap, WHITE)
        self.assertEqual(score.hexes, 3)
        self.assertGreaterEqual(score.stars, 1)
        self.assertGreaterEqual(score.total, 5)

    def test_star_on_own_hex(self):
        """Звезда на своём гексе тоже считается: 1 за гекс и 2 за звезду.

        Это главное отличие нового правила: гекс внутри своей зоны даёт
        3 очка, а не 1. В плотном кольце звёзды получаются у всех семи
        гексов — у каждого достаточно своих соседей.
        """
        tilemap = empty_map()
        tilemap.set_owner(4, 4, BLACK)
        for cell in neighbors(4, 4):
            tilemap.set_owner(cell[0], cell[1], BLACK)
        score = scoring.score(tilemap, BLACK)
        self.assertEqual(score.hexes, 7)
        self.assertEqual(score.stars, 7,
                         'все гексы плотного кольца должны быть под контролем')
        self.assertEqual(score.total, 7 + 2 * 7)

    def test_star_can_be_taken_on_enemy_hex(self):
        """Звезда на чужом гексе достаётся тому, чьё влияние сильнее."""
        tilemap = empty_map()
        tilemap.set_owner(4, 4, WHITE)      # белый гекс
        for cell in neighbors(4, 4):        # окружён чёрными
            tilemap.set_owner(cell[0], cell[1], BLACK)
        black = scoring.score(tilemap, BLACK)
        white = scoring.score(tilemap, WHITE)
        self.assertEqual(black.stars, 1, 'чёрные не забрали звезду')
        self.assertEqual(white.hexes, 1, 'белые потеряли свой гекс')
        self.assertEqual(white.stars, 0, 'белые не должны иметь звезду')

    def test_scores_are_independent(self):
        """Очки сторон считаются независимо и не мешают друг другу."""
        tilemap = empty_map()
        for cell in neighbors(2, 2):
            tilemap.set_owner(cell[0], cell[1], BLACK)
        for cell in neighbors(7, 5):
            tilemap.set_owner(cell[0], cell[1], WHITE)
        points = scoring.scores(tilemap)
        self.assertGreater(points[BLACK].total, 0)
        self.assertGreater(points[WHITE].total, 0)


class ScoreBreakdownTest(unittest.TestCase):
    def test_breakdown_adds_up(self):
        """Итог всегда равен гексам плюс удвоенным звёздам."""
        tilemap = empty_map()
        for cell in neighbors(3, 3):
            tilemap.set_owner(cell[0], cell[1], BLACK)
        score = scoring.score(tilemap, BLACK)
        self.assertEqual(score.total,
                         score.hexes * scoring.HEX_POINTS
                         + score.stars * scoring.STAR_POINTS)

    def test_weights_are_documented(self):
        """Веса зафиксированы: гекс 1, звезда 2."""
        self.assertEqual(scoring.HEX_POINTS, 1)
        self.assertEqual(scoring.STAR_POINTS, 2)

    def test_totals_match_breakdown(self):
        """Сводные очки совпадают с суммой по разбивке."""
        tilemap = empty_map()
        tilemap.set_owner(1, 1, BLACK)
        points = scoring.scores(tilemap)
        totals = scoring.totals(tilemap)
        self.assertEqual(totals[BLACK], points[BLACK].total)
        self.assertEqual(totals[WHITE], points[WHITE].total)


class WinnerTest(unittest.TestCase):
    def test_draw_on_empty_field(self):
        self.assertEqual(scoring.winner(empty_map()), 0)

    def test_more_points_wins(self):
        tilemap = empty_map()
        tilemap.set_owner(1, 1, BLACK)
        tilemap.set_owner(1, 3, BLACK)
        tilemap.set_owner(6, 6, WHITE)
        self.assertEqual(scoring.winner(tilemap), BLACK)

    def test_equal_points_is_draw(self):
        tilemap = empty_map()
        tilemap.set_owner(1, 1, BLACK)
        tilemap.set_owner(7, 6, WHITE)
        self.assertEqual(scoring.winner(tilemap), 0)


if __name__ == '__main__':
    unittest.main()
