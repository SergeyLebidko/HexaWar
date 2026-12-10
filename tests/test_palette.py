"""Тесты палитры фигур и кнопок вокруг неё.

Запуск:

    python -m unittest tests.test_palette -v

Проверяется ввод, а не картинка: попадание мышью в ячейку, выбор фигуры,
открытие и закрытие. Отрисовку глазами проверяет снимок, а логику —
эти тесты.

Главная ловушка, от которой защищают проверки: прямоугольники отрисовки и
прямоугольники попадания должны совпадать. Если их считать в двух местах,
кнопка рисуется там, где не нажимается, — именно так было с полями в
редакторе фигур.
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')

import pygame as pg  # noqa: E402

from hexawar.settings import H, W  # noqa: E402
from hexawar.view.palette import (Palette, PaletteToggle,  # noqa: E402
                                  ResetViewButton)


class PaletteTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pg.init()
        pg.display.set_mode((10, 10))

    def setUp(self):
        self.sc = pg.display.set_mode((W, H))
        self.palette = Palette(self.sc)

    def test_closed_by_default(self):
        self.assertFalse(self.palette.visible)

    def test_action_ignored_when_closed(self):
        self.assertIsNone(self.palette.action_at((W // 2, H - 30)))

    def test_open_and_close(self):
        self.palette.open()
        self.assertTrue(self.palette.visible)
        self.palette.close()
        self.assertFalse(self.palette.visible)

    def test_toggle(self):
        self.palette.toggle()
        self.assertTrue(self.palette.visible)
        self.palette.toggle()
        self.assertFalse(self.palette.visible)

    def test_click_on_cell_selects_figure(self):
        self.palette.open()
        rect, action = self.palette.cell_rects()[0]
        self.assertEqual(self.palette.action_at(rect.center), action)

    def test_panel_is_centred_with_gaps(self):
        """Панель стоит по центру внизу, с равными зазорами по бокам."""
        self.palette.open()
        panel = self.palette.panel_rect
        self.assertAlmostEqual(panel.centerx, W // 2, delta=1)
        left_gap = panel.left
        right_gap = W - panel.right
        self.assertAlmostEqual(left_gap, right_gap, delta=1)
        self.assertGreater(left_gap, 0)

    def test_panel_has_bottom_gap(self):
        """Снизу остаётся зазор, панель не прилипает к краю."""
        self.palette.open()
        panel = self.palette.panel_rect
        self.assertGreater(H - panel.bottom, 5)

    def test_cells_do_not_overlap(self):
        self.palette.open()
        rects = [rect for rect, _ in self.palette.cell_rects()]
        for first in range(len(rects)):
            for second in range(first + 1, len(rects)):
                self.assertFalse(rects[first].colliderect(rects[second]))

    def test_select_known_figure(self):
        self.assertTrue(self.palette.select('warrior'))
        self.assertEqual(self.palette.selected, 'warrior')

    def test_select_unknown_figure_ignored(self):
        before = self.palette.selected
        self.assertFalse(self.palette.select('нет такой'))
        self.assertEqual(self.palette.selected, before)

    def test_several_figures_fit_panel(self):
        """Несколько фигур раскладываются без наложений и в пределах окна."""
        figures = [('warrior', 'Воин', None),
                   ('officer', 'Офицер', 2),
                   ('tower', 'Бастион', 1),
                   ('cannon', 'Пушка', 1)]
        palette = Palette(self.sc, figures)
        palette.open()
        panels = palette.panel_rect
        self.assertLessEqual(panels.width, W)
        for rect, _ in palette.cell_rects():
            self.assertTrue(panels.contains(rect))


class ButtonTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pg.init()

    def setUp(self):
        self.sc = pg.display.set_mode((W, H))

    def test_toggle_is_in_bottom_left(self):
        button = PaletteToggle(self.sc)
        rect = button.rect
        self.assertLess(rect.left, 60)
        self.assertGreater(H - rect.bottom, 5)

    def test_toggle_action_at_centre(self):
        button = PaletteToggle(self.sc)
        self.assertEqual(button.action_at(button.rect.center),
                         'toggle_palette')

    def test_reset_is_under_scores(self):
        button = ResetViewButton(self.sc)
        self.assertLess(button.rect.top, 140)
        self.assertLess(button.rect.left, 60)

    def test_reset_action_at_centre(self):
        button = ResetViewButton(self.sc)
        self.assertEqual(button.action_at(button.rect.center), 'reset_view')

    def test_buttons_do_not_overlap_palette_toggle(self):
        toggle = PaletteToggle(self.sc)
        reset = ResetViewButton(self.sc)
        self.assertFalse(toggle.rect.colliderect(reset.rect))

    def test_miss_gives_no_action(self):
        button = PaletteToggle(self.sc)
        self.assertIsNone(button.action_at((W // 2, H // 2)))


if __name__ == '__main__':
    unittest.main()
