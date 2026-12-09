"""Тесты компьютерного соперника.

Запуск:

    python -m unittest tests.test_ai -v

Главное, что проверяется: перебор не портит поле. Правила снимают чужие
гексы под контролем, поэтому ИИ обязан считать каждый вариант на копии —
иначе первый же просмотренный ход изменил бы настоящую карту.
"""
import os
import random
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from hexawar.core import ai, scoring  # noqa: E402
from hexawar.core.hexgrid import neighbors  # noqa: E402
from hexawar.core.influence import BLACK, WHITE  # noqa: E402
from hexawar.core.tilemap import TileMap  # noqa: E402


def snapshot(tilemap):
    return tuple(tile.owner for row in tilemap.tiles for tile in row)


class ChooseMoveTest(unittest.TestCase):
    def test_returns_move_on_empty_field(self):
        """На пустом поле ИИ находит ход."""
        move = ai.choose_move(TileMap(5, 5), BLACK)
        self.assertIsNotNone(move)
        self.assertEqual(len(move), 2)

    def test_move_is_legal(self):
        """Предложенный ход действительно разрешён правилами."""
        from hexawar.core.rules import can_place
        tilemap = TileMap(5, 5)
        for cell in neighbors(2, 2)[:3]:
            tilemap.set_owner(cell[0], cell[1], WHITE)
        move = ai.choose_move(tilemap, BLACK)
        allowed, reason = can_place(tilemap, move[0], move[1], BLACK)
        self.assertTrue(allowed, 'ИИ предложил запрещённый ход: %s' % reason)

    def test_returns_none_when_no_moves(self):
        """Когда ходить некуда, ИИ возвращает None."""
        tilemap = TileMap(3, 3)
        for row in range(3):
            for col in range(3):
                tilemap.set_owner(col, row, WHITE)
        self.assertIsNone(ai.choose_move(tilemap, BLACK))

    def test_search_does_not_change_field(self):
        """Перебор не меняет настоящее поле.

        Это ключевая защита: постановка может снять чужие гексы, поэтому
        без копирования карты ИИ испортил бы поле ещё до своего хода.
        """
        tilemap = TileMap(7, 6)
        for cell in neighbors(3, 3):
            tilemap.set_owner(cell[0], cell[1], WHITE)
        before = snapshot(tilemap)
        ai.choose_move(tilemap, BLACK)
        self.assertEqual(snapshot(tilemap), before,
                         'перебор изменил поле')

    def test_prefers_move_that_gains_points(self):
        """Из двух вариантов выбирается тот, что приносит больше очков."""
        tilemap = TileMap(7, 7)
        # Угол, куда ставить бесполезно, и место рядом со своими гексами,
        # где новый гекс усиливает контроль.
        for cell in neighbors(3, 3)[:3]:
            tilemap.set_owner(cell[0], cell[1], BLACK)
        move = ai.choose_move(tilemap, BLACK)
        self.assertIsNotNone(move)
        gain = ai.evaluate_move(tilemap, move[0], move[1], BLACK)
        best = ai.best_gain(tilemap, BLACK)
        self.assertEqual(gain, best, 'выбран не лучший по оценке ход')


class EqualMovesTest(unittest.TestCase):
    """Равноценные ходы разбираются случайно, но не портят качество."""

    def test_first_move_varies_between_games(self):
        """Первый ход на пустом поле не всегда в одну и ту же клетку.

        На симметричном поле десятки клеток дают одинаковую оценку. Пока
        при равенстве бралась первая по обходу, партия каждый раз начиналась
        с одной клетки — это и было замечено в игре.
        """
        rng = random.Random(1)
        seen = set()
        for _ in range(20):
            seen.add(ai.choose_move(TileMap(9, 8), BLACK, rng=rng))
        self.assertGreater(len(seen), 1,
                           'все первые ходы совпали: %s' % sorted(seen)[:3])

    def test_same_seed_gives_same_move(self):
        """С одинаковым зерном выбор повторяется — на этом держатся тесты."""
        first = ai.choose_move(TileMap(9, 8), BLACK, rng=random.Random(5))
        second = ai.choose_move(TileMap(9, 8), BLACK, rng=random.Random(5))
        self.assertEqual(first, second)

    def test_chosen_move_has_best_gain(self):
        """Случайность не выходит за пределы лучших ходов."""
        tilemap = TileMap(9, 8)
        best = ai.best_gain(tilemap, BLACK)
        rng = random.Random(3)
        for _ in range(15):
            move = ai.choose_move(TileMap(9, 8), BLACK, rng=rng)
            gain = ai.evaluate_move(tilemap, move[0], move[1], BLACK)
            self.assertAlmostEqual(gain, best, places=9,
                                   msg='выбран ход хуже лучшего: %r' % (move,))


class EvaluateMoveTest(unittest.TestCase):
    def test_illegal_move_has_no_score(self):
        """Запрещённый ход не получает оценки."""
        tilemap = TileMap(5, 5)
        for row in range(5):
            for col in range(5):
                tilemap.set_owner(col, row, WHITE)
        self.assertIsNone(ai.evaluate_move(tilemap, 2, 2, BLACK))

    def test_evaluation_does_not_leak_state(self):
        """Оценка одного хода не меняет карту для следующей оценки."""
        tilemap = TileMap(6, 6)
        for cell in neighbors(2, 2):
            tilemap.set_owner(cell[0], cell[1], WHITE)
        before = snapshot(tilemap)
        ai.evaluate_move(tilemap, 5, 5, BLACK)
        ai.evaluate_move(tilemap, 0, 5, BLACK)
        self.assertEqual(snapshot(tilemap), before)


if __name__ == '__main__':
    unittest.main()
