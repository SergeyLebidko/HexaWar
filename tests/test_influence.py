"""Тесты влияния и правил.

Запуск:

    python -m unittest tests.test_influence -v

Модули не знают про pygame: проверяется чистая арифметика соседства и
правила постановки.
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from hexawar.core.hexgrid import neighbors  # noqa: E402
from hexawar.core.influence import (CONTROL_THRESHOLD, Influence,  # noqa: E402
                                    influence_map)
from hexawar.core.rules import (apply_placement, can_place,  # noqa: E402
                                describe, tiles_of)
from hexawar.core.tilemap import TileMap  # noqa: E402

BLACK, WHITE = 1, 2


def ring(center, cols=12, rows=12, owner=BLACK, skip=()):
    """Гексы по всему кольцу вокруг центра (влияние 6)."""
    return {cell: owner for cell in neighbors(*center)
            if cell not in skip and 0 <= cell[0] < cols and 0 <= cell[1] < rows}


class InfluenceArithmeticTest(unittest.TestCase):
    def test_single_hex_influences_six_neighbours(self):
        """Один гекс даёт ровно по единице каждому из шести соседей."""
        inf = influence_map({(5, 5): BLACK}, 12, 12)
        reached = {cell for cell, value in inf.items() if value.black}
        self.assertEqual(reached, set(neighbors(5, 5)))
        for cell in reached:
            self.assertEqual(inf[cell].black, 1)

    def test_hex_does_not_influence_itself(self):
        """Собственная клетка гекса в карту влияния не попадает."""
        inf = influence_map({(5, 5): BLACK}, 12, 12)
        self.assertNotIn((5, 5), inf)

    def test_ring_gives_six(self):
        """Полное кольцо вокруг клетки даёт влияние 6."""
        inf = influence_map(ring((5, 5)), 12, 12)
        self.assertEqual(inf[(5, 5)], Influence(black=6, white=0))
        self.assertEqual(inf[(5, 5)].net, 6)

    def test_two_by_two_cube_gives_control(self):
        """Куб 2x2 уже даёт контроль — свойство порога 3.

        При пороге 4 плотная группа из четырёх гексов контроля не давала,
        и это считалось нормой: «нужно окружение хотя бы с четырёх сторон».
        С порогом 3 такой куб контролирует одну клетку — это осознанное
        изменение баланса, а не поломка.
        """
        cube = {(4, 4): BLACK, (5, 4): BLACK, (4, 5): BLACK, (5, 5): BLACK}
        inf = influence_map(cube, 12, 12)
        self.assertEqual(max(value.net for value in inf.values()), 3)
        self.assertTrue(any(value.controlled for value in inf.values()),
                        'куб 2x2 должен давать контроль при пороге 3')

    def test_threshold_boundary(self):
        """2 — это влияние, 3 — уже контроль."""
        two = Influence(black=2, white=0)
        three = Influence(black=3, white=0)
        self.assertFalse(two.controlled)
        self.assertTrue(three.controlled)
        self.assertEqual(CONTROL_THRESHOLD, 3)

    def test_opposing_influences_subtract(self):
        """Влияния противоположных сторон вычитаются."""
        inf = influence_map({
            (5, 4): BLACK, (6, 4): BLACK, (5, 6): BLACK,      # 3 чёрных
            (4, 5): WHITE, (4, 4): WHITE,                      # 2 белых
        }, 12, 12)
        # клетка (5,5) граничит со всеми перечисленными?
        entry = inf.get((5, 5))
        if entry is not None:
            self.assertEqual(entry.net, entry.black - entry.white)

    def test_net_matches_black_minus_white(self):
        entry = Influence(black=5, white=2)
        self.assertEqual(entry.net, 3)
        self.assertEqual(entry.leader, BLACK)
        # Перевес 3 при пороге 3 — уже контроль.
        self.assertTrue(entry.controlled)

    def test_control_by_white(self):
        entry = Influence(black=0, white=5)
        self.assertTrue(entry.controlled)
        self.assertTrue(entry.controlled_by(WHITE))
        self.assertFalse(entry.controlled_by(BLACK))
        self.assertEqual(entry.leader, WHITE)

    def test_equal_influences_are_contested(self):
        entry = Influence(black=3, white=3)
        self.assertEqual(entry.net, 0)
        self.assertFalse(entry.controlled)
        self.assertTrue(entry.contested)
        self.assertEqual(entry.leader, 0)

    def test_influence_outside_map_is_dropped(self):
        """Влияние за пределы карты не считается."""
        inf = influence_map({(0, 0): BLACK}, 12, 12)
        for cell in inf:
            self.assertTrue(0 <= cell[0] < 12 and 0 <= cell[1] < 12)


class PlacementRulesTest(unittest.TestCase):
    def make_map(self, cols=12, rows=12):
        return TileMap(cols, rows)

    def test_place_on_empty_tile(self):
        tilemap = self.make_map()
        report = apply_placement(tilemap, 5, 5, BLACK)
        self.assertTrue(report.ok)
        self.assertEqual(tilemap.tile(5, 5).owner, BLACK)

    def test_cannot_place_on_occupied(self):
        tilemap = self.make_map()
        apply_placement(tilemap, 5, 5, BLACK)
        allowed, reason = can_place(tilemap, 5, 5, WHITE)
        self.assertFalse(allowed)
        self.assertIn('занята', reason)

    def test_cannot_place_on_enemy_controlled_tile(self):
        """На клетку под контролем противника ставить нельзя."""
        tilemap = self.make_map()
        for cell in ring((6, 6)):
            tilemap.set_owner(cell[0], cell[1], BLACK)
        allowed, reason = can_place(tilemap, 6, 6, WHITE)
        self.assertFalse(allowed)
        self.assertIn('контрол', reason)

    def test_can_place_on_influenced_but_not_controlled(self):
        """Влияние без контроля постановку не запрещает."""
        tilemap = self.make_map()
        # Куб 2x2 даёт максимум 3 — контроля нет.
        for cell in ((4, 4), (5, 4), (4, 5), (5, 5)):
            tilemap.set_owner(cell[0], cell[1], BLACK)
        allowed, _ = can_place(tilemap, 6, 5, WHITE)
        self.assertTrue(allowed)

    def test_enemy_hex_is_removed_when_controlled(self):
        """Вражеский гекс снимается, если попал под контроль."""
        tilemap = self.make_map()
        tilemap.set_owner(6, 6, WHITE)
        # Ставим чёрные вокруг так, чтобы после хода перевес стал 4.
        for cell in neighbors(6, 6):
            if cell != (6, 6):
                tilemap.set_owner(cell[0], cell[1], BLACK)

        # Уберём один чёрный, чтобы проверить именно снятие новым ходом.
        first = neighbors(6, 6)[0]
        tilemap.set_owner(first[0], first[1], 0)
        report = apply_placement(tilemap, first[0], first[1], BLACK)
        self.assertTrue(report.ok)
        self.assertIn((6, 6), report.removed)
        self.assertEqual(tilemap.tile(6, 6).owner, 0)

    def test_removal_repeats_until_stable(self):
        """Снятие повторяется, пока остаётся чужой гекс под контролем.

        Снятый гекс переставал поддерживать своих соседей, и те могли
        попасть под контроль уже после проверки. Из-за этого на поле
        оставался чужой гекс на клетке, которую контролирует противник, —
        ровно та ошибка, которую видно на поле.

        Раскладка ниже воспроизводит такой случай: белый ход в (3,2) снимает
        чёрный (2,1), и без повторной проверки чёрный (1,1) остаётся стоять
        с перевесом белых -3.
        """
        tilemap = TileMap(5, 4)
        layout = {(1, 1): BLACK, (1, 2): WHITE, (2, 0): WHITE,
                  (2, 1): BLACK, (2, 2): WHITE, (3, 0): WHITE,
                  (4, 1): WHITE}
        for cell, owner in layout.items():
            tilemap.set_owner(cell[0], cell[1], owner)

        report = apply_placement(tilemap, 3, 2, WHITE)
        self.assertTrue(report.ok)
        self.assertIn((2, 1), report.removed)
        self.assertIn((1, 1), report.removed)

        influence = influence_map(tiles_of(tilemap), 5, 4)
        for cell, owner in tiles_of(tilemap).items():
            enemy = WHITE if owner == BLACK else BLACK
            current = influence.get(cell)
            self.assertFalse(
                current is not None and current.controlled_by(enemy),
                'гекс %s остался под контролем противника' % (cell,))

    def test_no_hex_stays_under_enemy_control(self):
        """После любого хода на поле нет чужого гекса под контролем.

        Свойство проверяется на нескольких раскладках, а не на одной:
        ошибка зависела от того, сколько поддержки терял сосед снятого
        гекса, и на удачной раскладке не проявлялась.
        """
        import random

        random.seed(7)
        cols, rows = 5, 4
        cells = [(c, r) for r in range(rows) for c in range(cols)]
        checked = 0
        for _ in range(3000):
            chosen = random.sample(cells, random.randint(4, 7))
            target = random.choice([c for c in cells if c not in chosen])
            owner = random.choice((BLACK, WHITE))

            tilemap = TileMap(cols, rows)
            for cell in chosen:
                tilemap.set_owner(cell[0], cell[1],
                                  random.choice((BLACK, WHITE)))

            # Раскладка до хода должна быть чистой, иначе ошибка была раньше.
            influence = influence_map(tiles_of(tilemap), cols, rows)
            if any(influence.get(cell) is not None
                   and influence[cell].controlled_by(
                       WHITE if o == BLACK else BLACK)
                   for cell, o in tiles_of(tilemap).items()):
                continue

            allowed, _ = can_place(tilemap, *target, owner)
            if not allowed:
                continue

            apply_placement(tilemap, *target, owner)
            influence = influence_map(tiles_of(tilemap), cols, rows)
            for cell, current_owner in tiles_of(tilemap).items():
                enemy = WHITE if current_owner == BLACK else BLACK
                current = influence.get(cell)
                self.assertFalse(
                    current is not None and current.controlled_by(enemy),
                    'после хода %s в %s гекс %s под контролем противника'
                    % (owner, target, cell))
            checked += 1

        self.assertGreater(checked, 100,
                           'проверено раскладок: %d' % checked)

    def test_report_lists_changed_cells(self):
        """Отчёт содержит клетки, которые надо перерисовать."""
        tilemap = self.make_map()
        report = apply_placement(tilemap, 5, 5, BLACK)
        self.assertIn((5, 5), report.changed)
        for cell in neighbors(5, 5):
            self.assertIn(cell, report.changed)

    def test_rejected_placement_changes_nothing(self):
        tilemap = self.make_map()
        apply_placement(tilemap, 5, 5, BLACK)
        before = tiles_of(tilemap)
        report = apply_placement(tilemap, 5, 5, WHITE)
        self.assertFalse(report.ok)
        self.assertTrue(report.reason)
        self.assertEqual(tiles_of(tilemap), before)


class DescribeTest(unittest.TestCase):
    def test_untouched_cell(self):
        self.assertIn('нет', describe({}, (3, 3)))

    def test_shows_both_sides_and_result(self):
        text = describe({(3, 3): Influence(black=4, white=1)}, (3, 3))
        self.assertIn('чёрные 4', text)
        self.assertIn('белые 1', text)
        self.assertIn('+3', text)

    def test_names_control(self):
        text = describe({(3, 3): Influence(black=5, white=0)}, (3, 3))
        self.assertIn('контроль чёрных', text)
        text = describe({(3, 3): Influence(black=0, white=5)}, (3, 3))
        self.assertIn('контроль белых', text)


if __name__ == '__main__':
    unittest.main()
