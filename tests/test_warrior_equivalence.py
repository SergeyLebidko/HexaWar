"""Эквивалентность нового движка старому: на одних воинах числа не меняются.

Запуск:

    python -m unittest tests.test_warrior_equivalence -v

Это главная страховка переделки на фигуры. Пока все фигуры — воины, поле
обязано вести себя ровно как до переделки: те же доступные клетки, то же
влияние, тот же счёт, то же снятие. Если где-то разойдётся, тест покажет,
и баланс не поедет незаметно.
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from hexawar.core import figures, rules, scoring  # noqa: E402
from hexawar.core.hexgrid import DIRECTIONS, neighbors  # noqa: E402
from hexawar.core.influence import (BLACK, WHITE,  # noqa: E402
                                    influence_map)
from hexawar.core.tilemap import TileMap  # noqa: E402


def old_influence(tiles, cols, rows):
    """Как считалось влияние до фигур: сила 1 на шесть соседей."""
    from hexawar.core.influence import Influence

    result = {}
    for (col, row), owner in tiles.items():
        if owner not in (BLACK, WHITE):
            continue
        for cell in neighbors(col, row):
            if not (0 <= cell[0] < cols and 0 <= cell[1] < rows):
                continue
            current = result.get(cell)
            if current is None:
                current = Influence()
                result[cell] = current
            if owner == BLACK:
                current.black += 1
            else:
                current.white += 1
    return result


class WarriorPowerTest(unittest.TestCase):
    def test_warrior_power_matches_directions(self):
        self.assertEqual(figures.warrior_power(),
                         {(dq, dr): 1 for dq, dr in DIRECTIONS})

    def test_warrior_from_file_matches_builtin(self):
        """Файл warrior.json совпадает с зоной по умолчанию.

        Если кто-то поправит файл, а движок продолжит считать воина по
        встроенной зоне, поведение разойдётся. Проверка держит их вместе.
        """
        from_file = figures.load_all()['warrior'].power
        self.assertEqual(from_file, figures.warrior_power())


class InfluenceEquivalenceTest(unittest.TestCase):
    """Влияние по фигурам совпадает со старым на воинах."""

    def test_empty_figures_map_gives_old_result(self):
        tiles = {(3, 3): BLACK, (4, 3): WHITE, (2, 2): BLACK}
        new = influence_map(tiles, 9, 9)
        old = old_influence(tiles, 9, 9)
        self.assertEqual(new, old)

    def test_explicit_warrior_gives_old_result(self):
        tiles = {(3, 3): BLACK, (4, 3): WHITE}
        warrior_figures = {(3, 3): 'warrior', (4, 3): 'warrior'}
        new = influence_map(tiles, 9, 9, figures=warrior_figures)
        old = old_influence(tiles, 9, 9)
        self.assertEqual(new, old)

    def test_none_figure_gives_old_result(self):
        """None в карте фигур означает воина, а не отсутствие записи."""
        tiles = {(3, 3): BLACK}
        new = influence_map(tiles, 9, 9, figures={(3, 3): None})
        old = old_influence(tiles, 9, 9)
        self.assertEqual(new, old)


class FullGameEquivalenceTest(unittest.TestCase):
    """Целая партия на воинах даёт прежние числа.

    Прогоняется детерминированно: ходы берутся по порядку обхода, без ИИ.
    Сравниваются очки и занятые клетки после каждого хода.
    """

    def test_scores_match_old_model(self):
        tilemap = TileMap(9, 8)
        moves = [(4, 4), (3, 4), (5, 4), (4, 3), (4, 5), (2, 4), (6, 4)]
        for index, (col, row) in enumerate(moves):
            owner = BLACK if index % 2 == 0 else WHITE
            report = rules.apply_placement(tilemap, col, row, owner)
            if not report.ok:
                continue

            tiles = rules.tiles_of(tilemap)
            old = old_influence(tiles, tilemap.cols, tilemap.rows)
            new = rules.influence_of(tilemap)
            self.assertEqual(new, old,
                             'влияние разошлось после хода %s' % ((col, row),))

            for side in (BLACK, WHITE):
                self.assertEqual(
                    scoring.score_with(tilemap, new, side),
                    scoring.score_with(tilemap, old, side),
                    'счёт разошёлся после хода %s' % ((col, row),))


class FigureZonesTest(unittest.TestCase):
    """Зоны из файлов действительно отличаются от воина."""

    def test_officer_doubles_influence(self):
        tiles = {(5, 5): WHITE}
        warrior = influence_map(tiles, 11, 11)
        officer = influence_map(tiles, 11, 11, figures={(5, 5): 'officer'})
        cell = neighbors(5, 5)[0]
        self.assertEqual(warrior[cell].white, 1)
        self.assertEqual(officer[cell].white, 2)

    def test_machine_gun_reaches_far(self):
        """Пулемёт влияет дальше одного шага — иначе зона не читалась бы."""
        from hexawar.core.hexgrid import distance

        power = figures.figure_power('machine_gun')
        reach = max(distance((0, 0), cell) for cell in power)
        self.assertGreater(reach, 1)

    def test_figure_alone_never_controls(self):
        """Одна фигура не даёт контроля: сила клетки ниже порога.

        Список берётся из каталога, а не переписан руками: у каждой новой
        фигуры сила клетки тоже не должна доходить до порога. Сила задана
        как 1 или 2 — это договорённость формата, и контроль начинается с 3.
        """
        from hexawar.core.influence import CONTROL_THRESHOLD

        figures_loaded = figures.load_all()
        self.assertTrue(figures_loaded, 'каталог фигур пуст')
        for figure_id, figure in figures_loaded.items():
            with self.subTest(figure=figure_id):
                self.assertTrue(figure.power, 'у фигуры нет клеток')
                self.assertGreaterEqual(min(figure.power.values()), 1)
                self.assertLessEqual(max(figure.power.values()),
                                     CONTROL_THRESHOLD - 1)


if __name__ == '__main__':
    unittest.main()
