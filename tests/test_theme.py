"""Тесты темы оформления.

Запуск из корня проекта:

    python -m unittest discover -s tests -v

Тема одна — тёмная. Тесты проверяют, что палитра полна и что цвета гексов
читаются: шов виден на заливках, гексы игроков различимы между собой и на
фоне. Пропущенный ключ иначе всплыл бы только при отрисовке.
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from hexawar.core.color import tint  # noqa: E402
from hexawar.settings import BEVEL_STRENGTH  # noqa: E402
from hexawar.theme import DARK, PLAYER_KEYS, ThemeManager  # noqa: E402

# Ключи, без которых отрисовка упадёт или покажет мусор. Проверяются явно:
# опечатка в имени ключа иначе всплывёт только в конкретном кадре.
REQUIRED_KEYS = (
    'name',
    'background_top', 'background_bottom', 'background_noise',
    'background_noise_mode', 'vignette', 'map_shadow',
    'seam', 'empty_fill', 'black_fill', 'white_fill', 'hover_glow',
    'text_primary', 'text_secondary', 'text_shadow',
    'panel_fill', 'panel_border', 'panel_shadow',
    'button_primary', 'button_primary_hover', 'button_primary_text',
    'button_secondary', 'button_secondary_hover', 'button_secondary_text',
    'button_border',
)


class PaletteTest(unittest.TestCase):
    def test_required_keys_present(self):
        """Все нужные цвета на месте."""
        missing = [key for key in REQUIRED_KEYS if key not in DARK]
        self.assertFalse(missing, 'в палитре нет ключей: %s' % missing)

    def test_name_matches(self):
        self.assertEqual(DARK['name'], 'dark')

    def test_manager_exposes_palette(self):
        manager = ThemeManager()
        self.assertIs(manager.current, DARK)
        self.assertEqual(manager['empty_fill'], DARK['empty_fill'])
        self.assertEqual(manager.seam, DARK['seam'])


class BackgroundTest(unittest.TestCase):
    def test_background_is_dark(self):
        """Фон тёмной темы темнее светлых элементов интерфейса."""
        top = DARK['background_top']
        self.assertLess(sum(top) / 3, 60, 'фон слишком светлый: %s' % (top,))

    def test_gradient_goes_darker_downwards(self):
        """Градиент фона идёт от светлого к тёмному, а не наоборот."""
        top = sum(DARK['background_top']) / 3
        bottom = sum(DARK['background_bottom']) / 3
        self.assertGreater(top, bottom)


class PlayerTileTest(unittest.TestCase):
    def test_player_fills_resolve(self):
        manager = ThemeManager()
        for owner in PLAYER_KEYS:
            self.assertEqual(len(manager.tile_fill(owner)), 3)

    def test_empty_owner_has_fill(self):
        manager = ThemeManager()
        self.assertEqual(len(manager.tile_fill(0)), 3)

    def test_black_and_white_differ(self):
        manager = ThemeManager()
        self.assertNotEqual(manager.tile_fill(1), manager.tile_fill(2))

    def test_unknown_owner_falls_back_to_empty(self):
        """Неизвестный владелец не должен ронять отрисовку."""
        manager = ThemeManager()
        self.assertEqual(manager.tile_fill(99), manager.tile_fill(0))

    def test_white_player_visible_on_dark(self):
        self.assertGreater(sum(DARK['white_fill']) / 3, 200)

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
        заливке шов почти сливается намеренно: там силуэт держит светлая
        фаска, а светлая сетка на поле выглядела бы навязчиво.
        """
        seam = DARK['seam']
        for owner in (0, 2):
            fill = DARK[PLAYER_KEYS[owner]] if owner else DARK['empty_fill']
            difference = sum(abs(a - b) for a, b in zip(seam, fill))
            self.assertGreater(
                difference, 30,
                'шов %s слишком близок к заливке %s' % (seam, fill))

    def test_seam_visible_on_black(self):
        """Шов не теряется на чёрных гексах.

        Он темнее заливки, но не настолько, чтобы слиться: иначе между двумя
        чёрными клетками границы не было бы видно.
        """
        difference = sum(abs(a - b) for a, b in zip(DARK['seam'], DARK['black_fill']))
        self.assertGreater(difference, 30,
                           'шов %s сливается с чёрной заливкой %s'
                           % (DARK['seam'], DARK['black_fill']))

    def test_seam_is_subtle(self):
        """Шов не перетягивает внимание на себя.

        Сравниваем с разницей между заливками игроков: граница клеток должна
        быть слабее, чем различие «чья это клетка». Иначе сетка читается
        сильнее карты.
        """
        manager = ThemeManager()
        seam = manager.seam
        empty = manager.tile_fill(0)
        black = manager.tile_fill(1)
        white = manager.tile_fill(2)
        subtle = sum(abs(a - b) for a, b in zip(seam, empty))
        strongest = max(sum(abs(a - b) for a, b in zip(black, empty)),
                        sum(abs(a - b) for a, b in zip(white, empty)))
        self.assertLess(subtle, strongest,
                        'шов %s спорит с заливками' % (seam,))


if __name__ == '__main__':
    unittest.main()
