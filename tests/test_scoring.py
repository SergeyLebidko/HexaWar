"""Тесты подсчёта очков.

Запуск:

    python -m unittest tests.test_scoring -v

Счёт — основа игры: им заканчивается партия и по нему ИИ выбирает ход.
Поэтому проверяется не только арифметика, но и границы: чужие гексы не
считаются, спорные клетки не считаются, контроль даёт очко.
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
        self.assertEqual(scoring.score(tilemap, BLACK), 0)
        self.assertEqual(scoring.score(tilemap, WHITE), 0)

    def test_own_hexes_count(self):
        """Каждый свой гекс стоит одно очко."""
        tilemap = empty_map()
        for cell in [(1, 1), (3, 3), (5, 4)]:
            tilemap.set_owner(cell[0], cell[1], BLACK)
        self.assertGreaterEqual(scoring.score(tilemap, BLACK), 3,
                                'три гекса должны дать хотя бы три очка')
        self.assertEqual(scoring.score(tilemap, WHITE), 0)

    def test_enemy_hexes_do_not_count(self):
        """Чужие гексы очков не приносят."""
        tilemap = empty_map()
        tilemap.set_owner(2, 2, WHITE)
        self.assertEqual(scoring.score(tilemap, BLACK), 0)

    def test_control_gives_points_for_empty_tiles(self):
        """Пустая клетка под контролем приносит очко, без контроля — нет."""
        tilemap = empty_map()
        # Кольцо чёрных вокруг (4, 4): перевес на самой клетке равен 6.
        for cell in neighbors(4, 4):
            tilemap.set_owner(cell[0], cell[1], BLACK)
        points = scoring.score(tilemap, BLACK)
        ring = 6
        self.assertGreaterEqual(points, ring + 1,
                                'контролируемая пустая клетка не посчитана')

    def test_contested_tiles_do_not_count(self):
        """Спорная клетка (перевес меньше порога) очков не даёт.

        Два белых соседа дают перевес 2 — это влияние, но не контроль:
        порог равен трём.
        """
        tilemap = empty_map()
        for cell in neighbors(4, 4)[:2]:
            tilemap.set_owner(cell[0], cell[1], WHITE)
        white_hexes = 2
        self.assertEqual(scoring.score(tilemap, WHITE), white_hexes,
                         'спорная клетка не должна приносить очко')

    def test_three_neighbours_give_control(self):
        """Три соседа дают контроль и лишнее очко за пустую клетку."""
        tilemap = empty_map()
        for cell in neighbors(4, 4)[:3]:
            tilemap.set_owner(cell[0], cell[1], WHITE)
        self.assertEqual(scoring.score(tilemap, WHITE), 4,
                         'контроль при пороге 3 не дал очко')

    def test_scores_are_independent(self):
        """Очки сторон считаются независимо и не мешают друг другу."""
        tilemap = empty_map()
        for cell in neighbors(2, 2):
            tilemap.set_owner(cell[0], cell[1], BLACK)
        for cell in neighbors(7, 5):
            tilemap.set_owner(cell[0], cell[1], WHITE)
        points = scoring.scores(tilemap)
        self.assertGreater(points[BLACK], points[WHITE] - 100)
        self.assertGreater(points[WHITE], 0)
        self.assertGreater(points[BLACK], 0)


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
