"""Тесты формата фигур и его проверки.

Запуск:

    python -m unittest tests.test_figures -v

Проверяется две вещи: что данные читаются правильно и что битые данные
отвергаются с понятным сообщением. Второе важнее: файлы правятся руками,
и после удаления редактора никакой другой проверки не останется.
"""
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from hexawar.core import figures  # noqa: E402


def make_data(cells, name='Фигура'):
    return {'name': name, 'power': cells}


def cell(dq, dr, power=1):
    return {'dq': dq, 'dr': dr, 'power': power}


class ValidateTest(unittest.TestCase):
    def test_accepts_valid_figure(self):
        name, power = figures.validate(
            make_data([cell(1, 0), cell(0, -1, 2)]))
        self.assertEqual(name, 'Фигура')
        self.assertEqual(power, {(1, 0): 1, (0, -1): 2})

    def test_name_is_trimmed(self):
        name, _ = figures.validate(make_data([cell(1, 0)], name='  Воин  '))
        self.assertEqual(name, 'Воин')

    def test_rejects_empty_name(self):
        for name in ('', '   ', None, 5):
            with self.subTest(name=name):
                with self.assertRaises(figures.FigureError):
                    figures.validate(make_data([cell(1, 0)], name=name))

    def test_rejects_empty_power_list(self):
        with self.assertRaises(figures.FigureError):
            figures.validate(make_data([]))

    def test_rejects_own_cell(self):
        """Фигура не влияет на свою клетку: (0, 0) запрещена."""
        with self.assertRaises(figures.FigureError) as scope:
            figures.validate(make_data([cell(0, 0)]))
        self.assertIn('свою клетку', str(scope.exception))

    def test_rejects_duplicate_cells(self):
        with self.assertRaises(figures.FigureError) as scope:
            figures.validate(make_data([cell(1, 0), cell(1, 0, 2)]))
        self.assertIn('дважды', str(scope.exception))

    def test_rejects_power_out_of_range(self):
        for value in (0, 3, -1, 10):
            with self.subTest(power=value):
                with self.assertRaises(figures.FigureError) as scope:
                    figures.validate(make_data([cell(1, 0, value)]))
                self.assertIn('сила', str(scope.exception))

    def test_rejects_non_integer_power(self):
        for value in (1.5, '2', None, True):
            with self.subTest(power=value):
                with self.assertRaises(figures.FigureError):
                    figures.validate(make_data([cell(1, 0, value)]))

    def test_rejects_non_integer_coordinates(self):
        for bad in ({'dq': 0.5, 'dr': 0, 'power': 1},
                    {'dq': 0, 'dr': '1', 'power': 1}):
            with self.subTest(cell=bad):
                with self.assertRaises(figures.FigureError):
                    figures.validate(make_data([bad]))

    def test_rejects_cell_beyond_board(self):
        with self.assertRaises(figures.FigureError) as scope:
            figures.validate(make_data([cell(figures.BOARD_RADIUS + 1, 0)]))
        self.assertIn('дальше доски', str(scope.exception))

    def test_accepts_cell_at_board_edge(self):
        _, power = figures.validate(
            make_data([cell(figures.BOARD_RADIUS, 0)]))
        self.assertEqual(power, {(figures.BOARD_RADIUS, 0): 1})

    def test_rejects_missing_fields(self):
        for data in ({}, {'name': 'X'}, {'power': [cell(1, 0)]},
                     make_data([{'dq': 1, 'dr': 0}]),
                     make_data([{'dq': 1, 'power': 1}])):
            with self.subTest(data=data):
                with self.assertRaises(figures.FigureError):
                    figures.validate(data)


class LoadTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.mkdtemp()

    def write(self, filename, data):
        path = os.path.join(self.directory, filename)
        with open(path, 'w', encoding='utf-8') as handle:
            json.dump(data, handle, ensure_ascii=False)
        return path

    def test_id_comes_from_filename(self):
        path = self.write('scout.json', make_data([cell(1, 0)]))
        figure = figures.load(path)
        self.assertEqual(figure.figure_id, 'scout')

    def test_broken_json_is_reported(self):
        path = os.path.join(self.directory, 'broken.json')
        with open(path, 'w', encoding='utf-8') as handle:
            handle.write('{ это не json')
        with self.assertRaises(figures.FigureError) as scope:
            figures.load(path)
        self.assertIn('JSON', str(scope.exception))

    def test_error_mentions_filename(self):
        path = self.write('bad.json', make_data([cell(0, 0)]))
        with self.assertRaises(figures.FigureError) as scope:
            figures.load(path)
        self.assertIn('bad.json', str(scope.exception))

    def test_load_all_reads_directory(self):
        self.write('a.json', make_data([cell(1, 0)], name='А'))
        self.write('b.json', make_data([cell(0, 1)], name='Б'))
        self.write('notes.txt', {})
        loaded = figures.load_all(self.directory)
        self.assertEqual(sorted(loaded), ['a', 'b'])
        self.assertEqual(loaded['a'].name, 'А')

    def test_missing_directory_gives_empty(self):
        self.assertEqual(figures.load_all(os.path.join(self.directory,
                                                       'нет')), {})


class WarriorEquivalenceTest(unittest.TestCase):
    """Нынешний гекс — это фигура «Воин».

    Проверка нужна перед переделкой движка: если фигура воина совпадает
    с теперешним правилом «влияние 1 на шесть соседей», то после перехода
    на фигуры поле с одними воинами обязано давать прежние числа.
    """

    def test_warrior_matches_plain_hex(self):
        from hexawar.core.hexgrid import DIRECTIONS

        figure = figures.load_all()[ 'warrior']
        self.assertEqual(figure.power, {(dq, dr): 1 for dq, dr in DIRECTIONS})

    def test_warrior_influences_six_cells(self):
        figure = figures.load_all()['warrior']
        self.assertEqual(len(figure.power), 6)
        self.assertEqual(figure.total, 6)


class RealFiguresTest(unittest.TestCase):
    """Все файлы в figures/ обязаны читаться: каталог идёт в репозиторий."""

    def test_repository_figures_are_valid(self):
        loaded = figures.load_all()
        self.assertTrue(loaded, 'в figures/ нет ни одной фигуры')
        for figure_id, figure in loaded.items():
            with self.subTest(figure=figure_id):
                self.assertTrue(figure.name)
                self.assertTrue(figure.power)


if __name__ == '__main__':
    unittest.main()
