"""Тесты темы оформления.

Запуск из корня проекта:

    python -m unittest discover -s tests -v

Модуль темы не рисует, но от него зависит и фон, и гексы, поэтому важно
проверить, что темы содержат одинаковый набор ключей: пропущенный цвет
иначе всплывёт только при перерисовке в конкретной теме.
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from hexawar.core.color import tint  # noqa: E402
from hexawar.settings import BEVEL_STRENGTH  # noqa: E402
from hexawar.theme import (DARK, DEFAULT_THEME, LIGHT, PLAYER_KEYS,  # noqa: E402
                           THEMES, ThemeManager)


class ThemeKeysTest(unittest.TestCase):
    def test_same_keys_in_both_themes(self):
        """Набор цветов одинаков: иначе тема отрисуется наполовину."""
        missing_in_dark = set(LIGHT) - set(DARK)
        missing_in_light = set(DARK) - set(LIGHT)
        self.assertFalse(missing_in_dark, 'нет в тёмной теме: %s' % missing_in_dark)
        self.assertFalse(missing_in_light, 'нет в светлой теме: %s' % missing_in_light)

    def test_name_matches_key(self):
        self.assertEqual(LIGHT['name'], 'light')
        self.assertEqual(DARK['name'], 'dark')
        self.assertEqual(THEMES['light'], LIGHT)
        self.assertEqual(THEMES['dark'], DARK)


class DefaultThemeTest(unittest.TestCase):
    def test_default_is_dark(self):
        """Оформление по умолчанию тёмное, как в Hexagon."""
        self.assertEqual(DEFAULT_THEME, 'dark')
        self.assertEqual(ThemeManager().name, 'dark')

    def test_toggle_from_default(self):
        manager = ThemeManager()
        manager.toggle()
        self.assertEqual(manager.name, 'light')
        manager.toggle()
        self.assertEqual(manager.name, 'dark')


class DarkThemeTest(unittest.TestCase):
    def test_background_is_dark(self):
        """Фон тёмной темы темнее светлых элементов интерфейса."""
        top = DARK['background_top']
        self.assertLess(sum(top) / 3, 60, 'фон слишком светлый: %s' % (top,))

    def test_black_player_stands_out(self):
        """Чёрные гексы различимы на тёмной теме.

        Заливка почти совпадает с фоном, поэтому силуэт держат фаска и шов:
        без них чёрный гекс растворился бы в подложке. Проверяем именно их,
        а не заливку.
        """
        fill = DARK['black_fill']
        bevel_edge = tint(fill, 1.0 + BEVEL_STRENGTH)
        self.assertGreater(sum(bevel_edge) / 3 - sum(fill) / 3, 5,
                           'фаска чёрного гекса слишком слабая: %s на %s'
                           % (bevel_edge, fill))

    def test_seam_visible_on_black(self):
        """Шов не теряется на чёрных гексах тёмной темы.

        Он темнее заливки, но не настолько, чтобы слиться: иначе между двумя
        чёрными клетками границы не было бы видно.
        """
        difference = sum(abs(a - b) for a, b in zip(DARK['seam'], DARK['black_fill']))
        self.assertGreater(difference, 30,
                           'шов %s сливается с чёрной заливкой %s'
                           % (DARK['seam'], DARK['black_fill']))

    def test_white_player_visible_on_dark(self):
        self.assertGreater(sum(DARK['white_fill']) / 3, 200)

    def test_empty_tile_visible_on_dark(self):
        """Пустая ячейка различима на фоне: заливка светлее подложки."""
        fill = DARK['empty_fill']
        background = sum(DARK['background_top']) / 3
        self.assertGreater(sum(fill) / 3 - background, 20,
                           'пустая ячейка (%s) почти равна фону (%.0f)'
                           % (fill, background))

    def test_text_contrast(self):
        """Текст читается на панели тёмной темы."""
        text = sum(DARK['text_primary']) / 3
        panel = sum(DARK['panel_fill'][:3]) / 3
        self.assertGreater(text - panel, 100)


class SeamTest(unittest.TestCase):
    """Шов — единственная граница между гексами, поэтому он должен читаться."""

    def test_seam_differs_from_light_fills(self):
        """На светлых заливках шов обязан быть заметен.

        Именно там он несёт всю работу по разделению клеток. На чёрной
        заливке тёмной темы шов почти сливается намеренно: там силуэт держит
        светлая фаска, а светлая сетка на поле выглядела бы навязчиво.
        """
        for theme in (LIGHT, DARK):
            seam = theme['seam']
            for owner in (0, 2):
                fill = theme[PLAYER_KEYS[owner]] if owner else theme['empty_fill']
                difference = sum(abs(a - b) for a, b in zip(seam, fill))
                self.assertGreater(
                    difference, 30,
                    'в теме %s шов %s слишком близок к заливке %s'
                    % (theme['name'], seam, fill))

    def test_seam_is_subtle(self):
        """Шов не перетягивает внимание на себя.

        Сравниваем с разницей между заливками игроков: граница клеток должна
        быть слабее, чем различие «чья это клетка». Иначе сетка читается
        сильнее карты.
        """
        manager = ThemeManager()
        for name in THEMES:
            manager.current = THEMES[name]
            seam = manager.seam
            empty = manager.tile_fill(0)
            black = manager.tile_fill(1)
            white = manager.tile_fill(2)
            subtle = sum(abs(a - b) for a, b in zip(seam, empty))
            strongest = max(sum(abs(a - b) for a, b in zip(black, empty)),
                            sum(abs(a - b) for a, b in zip(white, empty)))
            self.assertLess(subtle, strongest,
                            'в теме %s шов (%s) спорит с заливками' % (name, seam))

    def test_seam_survives_theme_switch(self):
        """У обеих тем шов есть и он разный: иначе светлая тема станет грязной."""
        self.assertIn('seam', LIGHT)
        self.assertIn('seam', DARK)
        self.assertNotEqual(LIGHT['seam'], DARK['seam'])

    def test_manager_exposes_seam(self):
        manager = ThemeManager('dark')
        self.assertEqual(manager.seam, DARK['seam'])
        manager.toggle()
        self.assertEqual(manager.seam, LIGHT['seam'])


class TileColorsTest(unittest.TestCase):
    def test_player_fills_resolve(self):
        manager = ThemeManager()
        for owner in PLAYER_KEYS:
            fill = manager.tile_fill(owner)
            self.assertEqual(len(fill), 3)

    def test_empty_owner_has_fill(self):
        manager = ThemeManager()
        self.assertEqual(len(manager.tile_fill(0)), 3)

    def test_black_and_white_differ(self):
        manager = ThemeManager()
        self.assertNotEqual(manager.tile_fill(1), manager.tile_fill(2))

    def test_fills_change_with_theme(self):
        manager = ThemeManager('dark')
        dark_fill = manager.tile_fill(2)
        manager.toggle()
        self.assertNotEqual(dark_fill, manager.tile_fill(2))

    def test_unknown_owner_falls_back_to_empty(self):
        """Неизвестный владелец не должен ронять отрисовку."""
        manager = ThemeManager()
        self.assertEqual(manager.tile_fill(99), manager.tile_fill(0))


if __name__ == '__main__':
    unittest.main()
