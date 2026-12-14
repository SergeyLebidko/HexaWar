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


class FigureChoiceTest(unittest.TestCase):
    """Выбор фигуры: ИИ ставит сильные фигуры осмысленно.

    Главная опасность — слить запас в первые ходы: офицер даёт почти вдвое
    больше оценки, чем воин, и жадный выбор всегда предпочтёт его. Поэтому
    у фигуры есть цена, которая растёт при малом остатке и большой дистанции
    до конца партии.
    """

    def test_first_move_is_fast(self):
        """Первый ход считается быстро: перебор типов в дебюте не нужен.

        На почти пустом поле все места равны, и полный перебор «фигура ×
        клетка» лишь тормозит. Требование к игре: первый ход ИИ не должен
        заставлять ждать.

        Проверяется время, а не выбор: цена фигуры и так не даёт потратить
        её в дебюте, поэтому единственная польза быстрого пути — скорость.
        """
        import time

        tilemap = TileMap(19, 14)
        tilemap.set_owner(9, 7, BLACK)     # одна фигура: дебют
        figures = ['officer', 'dugou', 'machine_gun']
        left = {None: None, 'officer': 6, 'dugou': 6, 'machine_gun': 3}

        started = time.perf_counter()
        cell, figure = ai.choose_turn(tilemap, WHITE, figures=figures,
                                      left=left, moves_left=60)
        elapsed = time.perf_counter() - started

        self.assertIsNotNone(cell)
        self.assertLess(elapsed, 0.15,
                        'дебютный ход занял %.0f мс — перебор не отключён'
                        % (elapsed * 1000))

    def test_strong_figure_used_when_it_pays(self):
        """Когда зона фигуры даёт много контроля, её ставят и в начале."""
        tilemap = TileMap(11, 11)
        # Готовый контроль: три своих гекса рядом, фигура завершает фигуру.
        for cell in ((4, 4), (5, 4), (6, 4), (4, 5), (7, 5)):
            tilemap.set_owner(cell[0], cell[1], BLACK)
        figures = ['officer', 'dugou', 'machine_gun']
        left = {None: None, 'officer': 4, 'dugou': 4, 'machine_gun': 2}
        cell, figure = ai.choose_turn(tilemap, BLACK, figures=figures,
                                      left=left, moves_left=20)
        self.assertIsNotNone(figure,
                             'фигура не поставлена там, где она решает')

    def test_exhausted_figure_is_skipped(self):
        """Фигуру, которой не осталось, ИИ не выбирает."""
        tilemap = TileMap(11, 11)
        for cell in ((4, 4), (5, 4), (6, 4), (4, 5)):
            tilemap.set_owner(cell[0], cell[1], BLACK)
        left = {None: None, 'officer': 0, 'dugou': 0, 'machine_gun': 0}
        cell, figure = ai.choose_turn(
            tilemap, BLACK, figures=['officer', 'dugou', 'machine_gun'],
            left=left, moves_left=20)
        self.assertIsNone(figure, 'поставлена фигура, которой нет')

    def test_cost_grows_with_scarcity(self):
        """Чем меньше остаток, тем дороже фигура."""
        few = ai.figure_cost('officer', 1, 20)
        many = ai.figure_cost('officer', 4, 20)
        self.assertGreater(few, many)

    def test_cost_falls_towards_end(self):
        """К концу партии фигура дешевле: лежать ей уже незачем."""
        start = ai.figure_cost('officer', 4, 20)
        finish = ai.figure_cost('officer', 4, 2)
        self.assertGreater(start, finish)

    def test_warrior_is_free(self):
        self.assertEqual(ai.figure_cost(None, None, 20), 0.0)

    def test_unique_figure_can_be_placed(self):
        """Фигуру, которой в партии одна, ИИ всё-таки ставит.

        Раньше цена вычиталась из оценки целиком и у уникальной фигуры была
        наибольшей: гаубица давала прирост 14.9 при цене 14.0, воин — 5.5
        при нулевой цене. ИИ выбирал воина, и единственная гаубица не
        появлялась на поле ни разу.
        """
        tilemap = TileMap(11, 11)
        for cell in ((2, 5), (3, 5), (2, 6), (3, 6), (4, 6)):
            tilemap.set_owner(cell[0], cell[1], BLACK)
        left = {None: None, 'howitzer': 1, 'officer': 0, 'dugou': 0,
                'machine_gun': 0, 'mortar': 0, 'drone': 0}
        # Ходов впереди немного: запас пора тратить, и место хорошее.
        _, figure = ai.choose_turn(tilemap, BLACK, figures=['howitzer'],
                                   left=left, moves_left=8)
        self.assertEqual(figure, 'howitzer',
                         'единственная гаубица не поставлена при живом запасе')

    def test_no_figure_when_reserve_is_gone(self):
        """При нулевом остатке фигура не ставится ни при какой цене."""
        self.assertGreater(ai.figure_cost('howitzer', 0, 20), 0.0)

    def test_reserve_survives_opening(self):
        """Запас не уходит в первые ходы партии."""
        tilemap = TileMap(14, 11)
        figures = ['officer', 'dugou', 'machine_gun']
        left = {None: None, 'officer': 4, 'dugou': 4, 'machine_gun': 2}
        rng = random.Random(3)
        session_left = dict(left)
        for step in range(8):
            cell, figure = ai.choose_turn(
                tilemap, BLACK, figures=[f for f in figures
                                         if session_left[f] > 0],
                left=session_left, moves_left=40 - step, rng=rng)
            if cell is None:
                break
            tilemap.set_owner(cell[0], cell[1], BLACK, figure)
            if figure is not None:
                session_left[figure] -= 1
        spent = sum(left[f] - session_left[f] for f in figures)
        total = sum(left[f] for f in figures)
        # Восемь ходов из сорока не должны съедать весь запас: половина и
        # больше — уже расточительство, потому что во второй половине партии
        # свои гексы дороже, и фигура там окупится лучше.
        self.assertLessEqual(
            spent, total // 2,
            'за восемь ходов из сорока потрачено %d фигур из %d — это больше '
            'половины запаса' % (spent, total))
        self.assertGreater(
            spent, 0,
            'за восемь ходов не потрачено ни одной фигуры: они лежат мёртвым '
            'грузом')


if __name__ == '__main__':
    unittest.main()
