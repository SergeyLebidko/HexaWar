"""Тесты состояния партии: очередь, лимит, пропуски, конец игры.

Запуск:

    python -m unittest tests.test_session -v

Партия проверяется целиком без окна: правила хода, лимит и окончание —
чистая логика, и её можно прогнать быстрее, чем открывается окно.
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from hexawar.core.hexgrid import neighbors  # noqa: E402
from hexawar.core.influence import BLACK, WHITE  # noqa: E402
from hexawar.core.rules import available_moves, has_moves  # noqa: E402
from hexawar.core.session import DEFAULT_LIMIT, Session  # noqa: E402
from hexawar.core.tilemap import TileMap  # noqa: E402


def make_session(cols=9, rows=8, limit=10):
    return Session(TileMap(cols, rows), limit=limit)


class TurnOrderTest(unittest.TestCase):
    def test_white_moves_first(self):
        """Первыми ходят белые."""
        session = make_session()
        self.assertEqual(session.current, WHITE)

    def test_turn_passes_after_move(self):
        """После хода очередь переходит противнику."""
        session = make_session()
        session.play(4, 4)
        self.assertEqual(session.current, BLACK)
        session.play(3, 4)
        self.assertEqual(session.current, WHITE)

    def test_moves_are_counted_per_player(self):
        """Счётчик ходов ведётся отдельно для каждой стороны."""
        session = make_session()
        session.play(4, 4)
        session.play(3, 4)
        session.play(5, 4)
        self.assertEqual(session.moves[WHITE], 2)
        self.assertEqual(session.moves[BLACK], 1)

    def test_illegal_move_does_not_change_state(self):
        """Запрещённый ход не меняет ни поле, ни очередь."""
        session = make_session()
        session.play(4, 4)
        before = session.current
        report = session.play(4, 4)  # клетка занята
        self.assertFalse(report.ok)
        self.assertEqual(session.current, before)
        self.assertEqual(session.moves[WHITE], 1)


class LimitTest(unittest.TestCase):
    def test_limit_for_counts_down(self):
        session = make_session(limit=3)
        self.assertEqual(session.limit_for(WHITE), 3)
        session.play(4, 4)
        self.assertEqual(session.limit_for(WHITE), 2)

    def test_game_ends_when_both_limits_used(self):
        """Партия кончается, когда оба исчерпали лимит."""
        session = make_session(limit=2)
        moves = [(1, 1), (7, 6), (2, 2), (6, 6)]
        for col, row in moves:
            session.play(col, row)
        self.assertTrue(session.over, 'партия должна была закончиться')
        self.assertIn('лимит', session.finish_reason)

    def test_no_moves_after_limit(self):
        """После исчерпания лимита ход невозможен."""
        session = make_session(limit=1)
        session.play(4, 4)
        session.play(3, 4)
        self.assertTrue(session.over)
        report = session.play(5, 4)
        self.assertFalse(report.ok)


class FinishTest(unittest.TestCase):
    def test_finish_has_reason_and_points(self):
        """У оконченной партии есть причина и итоговый счёт."""
        session = make_session(limit=1)
        session.play(4, 4)
        session.play(3, 4)
        summary = session.summary()
        self.assertTrue(summary['reason'])
        self.assertIn(WHITE, summary['points'])
        self.assertIn(BLACK, summary['points'])
        self.assertEqual(summary['moves'][WHITE], 1)

    def test_winner_is_reported(self):
        """После конца партии известен победитель."""
        session = make_session(limit=1)
        session.play(4, 4)
        session.play(0, 0)
        summary = session.summary()
        self.assertIn(summary['winner'], (0, BLACK, WHITE))


class AvailableMovesTest(unittest.TestCase):
    def test_empty_field_all_cells_available(self):
        """На пустом поле доступны все клетки."""
        tilemap = TileMap(3, 3)
        self.assertEqual(len(available_moves(tilemap, WHITE)), 9)

    def test_occupied_cells_are_not_available(self):
        """Занятые клетки недоступны."""
        tilemap = TileMap(3, 3)
        tilemap.set_owner(1, 1, WHITE)
        moves = available_moves(tilemap, WHITE)
        self.assertNotIn((1, 1), moves)
        self.assertEqual(len(moves), 8)

    def test_controlled_cells_are_not_available(self):
        """Клетки под контролем противника недоступны."""
        tilemap = TileMap(5, 5)
        for cell in neighbors(2, 2):
            tilemap.set_owner(cell[0], cell[1], BLACK)
        moves = available_moves(tilemap, WHITE)
        self.assertNotIn((2, 2), moves)

    def test_has_moves_matches_list(self):
        """Быстрая проверка наличия ходов согласована со списком."""
        tilemap = TileMap(5, 5)
        self.assertTrue(has_moves(tilemap, WHITE))
        for row in range(5):
            for col in range(5):
                tilemap.set_owner(col, row, WHITE)
        self.assertFalse(has_moves(tilemap, BLACK))


class PassTurnTest(unittest.TestCase):
    def test_pass_switches_turn(self):
        """Пропуск передаёт ход и может закончить партию."""
        session = make_session(limit=10)
        session.pass_turn()
        self.assertEqual(session.current, BLACK)

    def test_default_limit_used(self):
        self.assertEqual(make_session(limit=DEFAULT_LIMIT).limit, DEFAULT_LIMIT)


if __name__ == '__main__':
    unittest.main()
