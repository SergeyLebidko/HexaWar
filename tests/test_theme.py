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

from hexawar.theme import (DEFAULT_THEME, DARK, LIGHT, PLAYER_KEYS,  # noqa: E402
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
        """Чёрные гексы не сливаются с фоном тёмной темы.

        Заливка может быть близка к фону, но кромка обязана быть заметно
        светлее — иначе на тёмной теме гекс теряет силуэт.
        """
        fill = DARK['black_fill']
        border = DARK['black_border']
        background = sum(DARK['background_top']) / 3
        self.assertGreater(border[0], fill[0])
        self.assertGreater(border[0] - background, 40,
                           'кромка чёрного гекса (%s) слишком близка к фону (%.0f)'
                           % (border, background))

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


class TileColorsTest(unittest.TestCase):
    def test_player_colors_resolve(self):
        manager = ThemeManager()
        for owner in PLAYER_KEYS:
            fill, border = manager.tile_colors(owner)
            self.assertNotEqual(fill, border)
            self.assertEqual(len(fill), 3)
            self.assertEqual(len(border), 3)

    def test_empty_owner_has_colors(self):
        manager = ThemeManager()
        fill, border = manager.tile_colors(0)
        self.assertEqual(len(fill), 3)
        self.assertEqual(len(border), 3)

    def test_black_and_white_differ(self):
        manager = ThemeManager()
        self.assertNotEqual(manager.tile_colors(1), manager.tile_colors(2))

    def test_tile_colors_change_with_theme(self):
        manager = ThemeManager('dark')
        dark_colors = manager.tile_colors(2)
        manager.toggle()
        self.assertNotEqual(dark_colors, manager.tile_colors(2))


if __name__ == '__main__':
    unittest.main()
