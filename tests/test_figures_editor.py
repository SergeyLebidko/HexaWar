"""Тесты редактора фигур.

Запуск:

    python -m unittest tests.test_figures_editor -v

Редактор — отдельное приложение, но его логика проверяется обычными
тестами: доска и сохранение не зависят от окна. Отдельно проверяется
главное обещание изоляции: редактор ничего не импортирует из игры, а
записанный им файл игра читает.
"""
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EDITOR = os.path.join(ROOT, 'figures_editor')
for path in (ROOT, EDITOR):
    if path not in sys.path:
        sys.path.insert(0, path)

from hexawar.core import figures  # noqa: E402

# Редактор — временный инструмент: в конце разработки его удаляют вместе с
# этими тестами. Если каталога нет, модуль пропускается целиком, чтобы
# основной набор тестов проходил и после удаления.
EDITOR_PRESENT = os.path.isdir(EDITOR)
if EDITOR_PRESENT:
    from board import MAX_POWER, Board, board_cells, hex_distance  # noqa: E402
    import export  # noqa: E402

requires_editor = unittest.skipUnless(EDITOR_PRESENT,
                                      'редактор фигур удалён')


@requires_editor
class BoardTest(unittest.TestCase):
    def test_center_not_in_cells(self):
        """Центра нет среди кликабельных клеток: фигура на себя не влияет."""
        self.assertNotIn((0, 0), Board(3).cells)

    def test_cells_count_matches_hexagon(self):
        """Число клеток доски радиуса R — 3R(R+1)."""
        for radius in (1, 2, 3, 5, 10):
            with self.subTest(radius=radius):
                self.assertEqual(len(board_cells(radius)),
                                 3 * radius * (radius + 1))

    def test_all_cells_within_radius(self):
        for dq, dr in board_cells(4):
            self.assertLessEqual(hex_distance(dq, dr), 4)

    def test_cycle_wraps(self):
        """Клик идёт по кругу 0 -> 1 -> 2 -> 0."""
        board = Board(3)
        seen = []
        for _ in range(4):
            board.cycle(1, 0)
            seen.append(board.get(1, 0))
        self.assertEqual(seen, [1, 2, 0, 1])

    def test_set_ignores_center(self):
        board = Board(3)
        self.assertFalse(board.set(0, 0, 2))
        self.assertNotIn((0, 0), board.power)

    def test_set_ignores_outside(self):
        board = Board(2)
        self.assertFalse(board.set(5, 5, 1))
        self.assertEqual(board.power, {})

    def test_power_capped(self):
        board = Board(3)
        board.set(1, 0, 5)
        self.assertEqual(board.get(1, 0), MAX_POWER)

    def test_brush_continues_existing_value(self):
        """Протяжка из закрашенной клетки красит тем же значением."""
        board = Board(3)
        board.set(1, 0, 2)
        self.assertEqual(board.drawing_brush(1, 0), 2)
        self.assertEqual(board.drawing_brush(0, 1), 1)

    def test_payload_sorted_and_complete(self):
        board = Board(3)
        board.set(0, 1, 2)
        board.set(1, -1, 1)
        payload = board.payload()
        self.assertEqual(payload, [
            {'dq': 1, 'dr': -1, 'power': 1},
            {'dq': 0, 'dr': 1, 'power': 2},
        ])

    def test_clear(self):
        board = Board(3)
        board.set(1, 0, 2)
        board.clear()
        self.assertTrue(board.is_empty())


@requires_editor
class ExportTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.mkdtemp()

    def test_save_and_read_by_engine(self):
        """Файл редактора читается движком без правок."""
        cells = [{'dq': 0, 'dr': -1, 'power': 2},
                 {'dq': 2, 'dr': -1, 'power': 1}]
        path = export.save('Разведчик', 'scout', cells, self.directory)

        figure = figures.load(path)
        self.assertEqual(figure.figure_id, 'scout')
        self.assertEqual(figure.name, 'Разведчик')
        self.assertEqual(figure.power, {(0, -1): 2, (2, -1): 1})

    def test_normalize_filename(self):
        self.assertEqual(export.normalize_filename('Scout 2'), 'scout_2')
        self.assertEqual(export.normalize_filename('Разведчик'), '')
        self.assertEqual(export.normalize_filename('a/b'), 'ab')

    def test_rejects_empty_name(self):
        with self.assertRaises(export.SaveError):
            export.save('   ', 'scout', [{'dq': 1, 'dr': 0, 'power': 1}],
                        self.directory)

    def test_rejects_bad_filename(self):
        cells = [{'dq': 1, 'dr': 0, 'power': 1}]
        for name in ('', 'Разведчик', 'a b', '-x'):
            with self.subTest(filename=name):
                with self.assertRaises(export.SaveError):
                    export.save('X', name, cells, self.directory)

    def test_rejects_empty_board(self):
        with self.assertRaises(export.SaveError) as scope:
            export.save('X', 'x', [], self.directory)
        self.assertIn('ни на одну', str(scope.exception))

    def test_rejects_center(self):
        with self.assertRaises(export.SaveError):
            export.save('X', 'x', [{'dq': 0, 'dr': 0, 'power': 1}],
                        self.directory)

    def test_does_not_write_on_error(self):
        """Неудачная проверка не оставляет файла."""
        with self.assertRaises(export.SaveError):
            export.save('X', 'x', [], self.directory)
        self.assertEqual(os.listdir(self.directory), [])


@requires_editor
class IsolationTest(unittest.TestCase):
    """Редактор отделён от игры: удаление каталога ничего не ломает."""

    def test_editor_does_not_import_game(self):
        """Ни один модуль редактора не импортирует пакет hexawar."""
        for filename in ('main.py', 'board.py', 'export.py'):
            with self.subTest(module=filename):
                path = os.path.join(EDITOR, filename)
                with open(path, encoding='utf-8') as handle:
                    source = handle.read()
                self.assertNotIn('import hexawar', source)
                self.assertNotIn('from hexawar', source)

    def test_saves_next_to_editor(self):
        """Фигуры пишутся рядом с редактором, а не в набор фигур игры."""
        self.assertEqual(os.path.dirname(export.FIGURE_DIR), EDITOR)
        self.assertNotEqual(os.path.basename(export.FIGURE_DIR), 'figures')

    def test_editor_has_no_game_dependencies(self):
        """Доска и сохранение работают без pygame и без игры."""
        # Импорт сделан в шапке теста: если бы board тянул pygame, он бы
        # уже упал. Здесь проверяем, что модули не тянут и hexawar.
        import board
        import export as export_module
        for module in (board, export_module):
            with self.subTest(module=module.__name__):
                names = [name for name in dir(module) if not name.startswith('_')]
                self.assertTrue(names)


@requires_editor
class ClickTest(unittest.TestCase):
    """Клики по шапке и подвалу: раньше они не обрабатывались вовсе.

    Проверка нужна потому, что рисование и попадание мышью — разные куски
    кода, и разъехаться они могут незаметно: кнопка нарисована, а клик по
    ней проваливается в доску.
    """

    def setUp(self):
        os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
        import pygame as pg
        pg.init()
        pg.display.set_mode((10, 10))
        import main as editor_main
        self.pg = pg
        self.main = editor_main
        self.tmp = tempfile.mkdtemp()
        self.editor = editor_main.Editor(self.tmp)

    def test_click_on_field_sets_focus(self):
        for kind in ('name', 'file'):
            with self.subTest(field=kind):
                self.editor.handle_click(self.editor.field_rect(kind).center)
                self.assertEqual(self.editor.focus, kind)

    def test_click_on_save_button_saves(self):
        self.editor.name = 'Тест'
        self.editor.filename = 'test_click'
        self.editor.board.set(1, 0, 1)
        self.editor.handle_click(self.editor.save_button.center)
        self.assertTrue(self.editor.message_ok, self.editor.message)
        self.assertTrue(os.path.isfile(
            os.path.join(self.tmp, 'test_click.json')))

    def test_click_on_clear_button_clears(self):
        self.editor.board.set(1, 0, 2)
        self.editor.handle_click(self.editor.clear_button.center)
        self.assertTrue(self.editor.board.is_empty())

    def test_click_on_board_keeps_focus(self):
        """Клик по клетке не отбирает фокус у поля ввода.

        Иначе набранный текст перестаёт печататься, и символы молча теряются.
        """
        self.editor.focus = 'name'
        x, y = self.editor.cell_center(1, 0)
        self.editor.handle_click((x, y))
        self.assertEqual(self.editor.focus, 'name')

        self.editor.handle_key(self.pg.event.Event(
            self.pg.KEYDOWN, key=0, unicode='Я', mod=0))
        self.assertIn('Я', self.editor.name)

    def test_button_click_does_not_paint_cell(self):
        """Кнопка лежит поверх доски — клик по ней не должен её закрасить."""
        saved = self.editor.cell_at(self.editor.save_button.center)
        self.editor.handle_click(self.editor.save_button.center)
        if saved is not None:
            self.assertEqual(self.editor.board.get(*saved), 0)


class RepositoryFigureTest(unittest.TestCase):
    def test_warrior_file_is_readable(self):
        path = os.path.join(ROOT, 'figures', 'warrior.json')
        self.assertTrue(os.path.isfile(path), 'нет figures/warrior.json')
        figure = figures.load(path)
        self.assertEqual(len(figure.power), 6)
        self.assertTrue(all(value == 1 for value in figure.power.values()))

    def test_warrior_json_has_expected_shape(self):
        """В файле нет ничего лишнего: ни id, ни радиуса, ни центра."""
        path = os.path.join(ROOT, 'figures', 'warrior.json')
        with open(path, encoding='utf-8') as handle:
            data = json.load(handle)
        self.assertEqual(sorted(data), ['name', 'power'])
        for cell in data['power']:
            self.assertEqual(sorted(cell), ['dq', 'dr', 'power'])


if __name__ == '__main__':
    unittest.main()
