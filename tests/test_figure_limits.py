"""Тесты лимитов сильных фигур и хода фигурой.

Запуск:

    python -m unittest tests.test_figure_limits -v

Проверяется три вещи: лимиты зависят от размера карты, у каждой стороны
свой запас, и исчерпанную фигуру поставить нельзя. Отдельно — что обычный
ход воином эти правила не задевают.
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from hexawar.core.influence import BLACK, WHITE  # noqa: E402
from hexawar.core.session import (FIGURE_LIMITS, MOVE_LIMITS,  # noqa: E402
                                  Session, default_figure_limits)
from hexawar.core.tilemap import TileMap  # noqa: E402


def make_session(size='M', limit=40):
    return Session(TileMap(14, 11), limit=limit,
                   figure_limits=default_figure_limits(size))


class LimitsBySizeTest(unittest.TestCase):
    def test_every_size_has_limits(self):
        """Лимиты заданы для всех сильных фигур на каждом размере.

        Список сверяется с каталогом figures: новая фигура не должна
        оказаться без лимита — иначе её можно было бы ставить без счёта.
        """
        from hexawar.core import figures

        strong = sorted(fid for fid in figures.load_all()
                        if fid != 'warrior')
        for size in ('S', 'M', 'L'):
            with self.subTest(size=size):
                self.assertEqual(sorted(default_figure_limits(size)), strong)

    def test_drones_outnumber_mortars(self):
        """Дронов не меньше, чем миномётов, и на большой карте больше.

        Фигуры почти равны по силе, но дрон разбросан шире — он отзывается
        на большее число мест, поэтому его и разрешено больше.
        """
        for size in ('S', 'M', 'L'):
            with self.subTest(size=size):
                limits = default_figure_limits(size)
                self.assertGreaterEqual(limits['drone'], limits['mortar'])
        self.assertGreater(default_figure_limits('L')['drone'],
                           default_figure_limits('L')['mortar'])

    def test_bigger_map_allows_more(self):
        """На большей карте фигур больше, на маленькой меньше всего."""
        for figure_id in ('officer', 'dugou', 'machine_gun'):
            with self.subTest(figure=figure_id):
                small = default_figure_limits('S')[figure_id]
                medium = default_figure_limits('M')[figure_id]
                large = default_figure_limits('L')[figure_id]
                self.assertLess(small, medium)
                self.assertLess(medium, large)

    def test_limits_are_reachable_within_move_limit(self):
        """Сильных фигур меньше, чем ходов: иначе лимит не имел бы смысла."""
        for size in ('S', 'M', 'L'):
            limits = default_figure_limits(size)
            with self.subTest(size=size):
                self.assertLess(sum(limits.values()), MOVE_LIMITS[size])

    def test_returns_copy(self):
        """Вызывающий может менять словарь, не портя общую таблицу."""
        limits = default_figure_limits('M')
        limits['officer'] = 99
        self.assertEqual(FIGURE_LIMITS['M']['officer'], 4)


class SpendTest(unittest.TestCase):
    def test_starts_with_full_set(self):
        session = make_session()
        self.assertEqual(session.figure_left_for(WHITE, 'officer'), 4)

    def test_placement_spends_one(self):
        session = make_session()
        report = session.play(5, 5, 'officer')
        self.assertTrue(report.ok)
        self.assertEqual(session.figure_left_for(WHITE, 'officer'), 3)

    def test_warrior_is_unlimited(self):
        session = make_session()
        for index in range(6):
            session.play(2 + index, 5)
            session.pass_turn()
        self.assertIsNone(session.figure_left_for(WHITE, 'warrior'))

    def test_figure_is_placed_with_type(self):
        session = make_session()
        session.play(5, 5, 'officer')
        self.assertEqual(session.tilemap.tile(5, 5).figure, 'officer')

    def test_rejected_move_does_not_spend(self):
        """Запрещённый ход не тратит запас фигур."""
        session = make_session()
        session.play(5, 5, 'dugou')
        before = session.figure_left_for(WHITE, 'dugou')
        report = session.play(5, 5, 'dugou')      # клетка занята
        self.assertFalse(report.ok)
        self.assertEqual(session.figure_left_for(WHITE, 'dugou'), before)


class ExhaustedTest(unittest.TestCase):
    def test_cannot_place_when_spent(self):
        session = make_session(limit=100)
        for index in range(4):
            report = session.play(2 + index, 5, 'officer')
            self.assertTrue(report.ok, report.reason)
            session.pass_turn()
        report = session.play(8, 5, 'officer')
        self.assertFalse(report.ok)
        self.assertIn('кончились', report.reason)

    def test_warrior_still_playable_after_figures_spent(self):
        """Когда фигуры кончились, обычный ход остаётся доступным."""
        session = make_session(limit=100)
        for index in range(4):
            session.play(2 + index, 5, 'officer')
            session.pass_turn()
        report = session.play(2, 6, None)
        self.assertTrue(report.ok, report.reason)


class SideLimitsTest(unittest.TestCase):
    def test_each_side_has_own_reserve(self):
        """У сторон свои запасы: ход белых не тратит запас чёрных."""
        session = make_session()
        session.play(5, 5, 'officer')            # белые
        self.assertEqual(session.figure_left_for(WHITE, 'officer'), 3)
        self.assertEqual(session.figure_left_for(BLACK, 'officer'), 4)

    def test_black_spends_own(self):
        session = make_session()
        session.play(5, 5, 'officer')            # белые
        session.play(6, 5, 'officer')            # чёрные
        self.assertEqual(session.figure_left_for(BLACK, 'officer'), 3)
        self.assertEqual(session.figure_left_for(WHITE, 'officer'), 3)


class NoLimitsTest(unittest.TestCase):
    def test_without_limits_any_figure_allowed(self):
        """Сессия без лимитов не ограничивает фигуры вовсе."""
        session = Session(TileMap(9, 8), limit=40)
        self.assertIsNone(session.figure_left_for(WHITE, 'officer'))
        report = session.play(4, 4, 'officer')
        self.assertTrue(report.ok)


if __name__ == '__main__':
    unittest.main()
