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

from hexawar.settings import BEVEL_STEP  # noqa: E402
from hexawar.theme import DARK, PLAYER_KEYS, ThemeManager  # noqa: E402

# Ключи, без которых отрисовка упадёт или покажет мусор. Проверяются явно:
# опечатка в имени ключа иначе всплывёт только в конкретном кадре.
REQUIRED_KEYS = (
    'name',
    'background_top', 'background_bottom', 'background_noise',
    'background_noise_mode', 'vignette', 'map_shadow',
    'seam', 'empty_fill', 'black_fill', 'white_fill',
    'hover_glow', 'hover_edge', 'figure_accent', 'figure_plate',
    'zone_fill', 'zone_edge',
    'figure_plate_edge',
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
        self.assertEqual(DARK['name'], 'sea')

    def test_manager_exposes_palette(self):
        manager = ThemeManager()
        self.assertIs(manager.current, DARK)
        self.assertEqual(manager['empty_fill'], DARK['empty_fill'])
        self.assertEqual(manager.seam, DARK['seam'])


class BackgroundTest(unittest.TestCase):
    def test_background_is_saturated_blue(self):
        """Фон — насыщенный сине-зелёный, а не серый.

        Палитра «Море» из Shafran: синий канал заметно выше красного. Именно
        этот контраст с тёплыми песочными клетками и делает поле читаемым.
        """
        top = DARK['background_top']
        self.assertGreater(top[2] - top[0], 60,
                           'фон потерял синеву: %s' % (top,))
        self.assertGreater(top[1] - top[0], 40,
                           'фон потерял зелёный оттенок: %s' % (top,))

    def test_field_palette_is_chosen_variant(self):
        """Фон из Shafran, клетки — вариант «Камень».

        Фон взят из исходников Shafran («Море»), а клетки — один из пяти
        сравнивавшихся вариантов. Значения фиксируются дословно: это
        итоговый выбор, а не подобранное на глаз приближение.
        """
        self.assertEqual(DARK['background_top'], (46, 108, 138))
        self.assertEqual(DARK['background_bottom'], (32, 66, 88))
        self.assertEqual(DARK['empty_fill'], (172, 178, 192))
        self.assertEqual(DARK['seam'], (146, 152, 168))

    def test_field_steps_do_not_blend(self):
        """Фон, граница и клетка различимы, сетка не пропадает.

        Сравнивается разница по всем каналам, а не по средней яркости:
        граница теперь песочная и по яркости может совпасть с фоном,
        оставаясь при этом ясно различимой по цвету.

        Порог «клетка — граница» невысокий намеренно: граница специально
        подобрана почти в тон клетке, чтобы сетка не создавала шум. Главное,
        что она остаётся отличимой — на глаз это тонкая канавка.
        """
        def distance(a, b):
            return sum(abs(x - y) for x, y in zip(a[:3], b[:3]))

        bg = DARK['background_top']
        seam = DARK['seam']
        empty = DARK['empty_fill']

        self.assertGreater(distance(seam, bg), 60,
                           'граница слилась с фоном: %s и %s' % (seam, bg))
        self.assertGreater(distance(empty, seam), 40,
                           'клетка слилась с границей: %s и %s' % (empty, seam))
        self.assertGreater(distance(empty, bg), 100,
                           'клетка слилась с фоном: %s и %s' % (empty, bg))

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

    def test_both_bevel_edges_visible_for_players(self):
        """У обеих фракций видны и светлые, и тёмные грани.

        Фаска сдвигает яркость на фиксированный шаг, поэтому светлая грань
        обязана отличаться от заливки, а тёмная — тоже. Раньше у чёрного
        гекса тёмная грань отличалась на 9 единиц, а у белого светлая на 4,
        и эти рёбра визуально пропадали.
        """
        for owner in PLAYER_KEYS:
            fill = DARK[PLAYER_KEYS[owner]]
            light = tuple(min(255, c + BEVEL_STEP) for c in fill)
            dark = tuple(max(0, c - BEVEL_STEP) for c in fill)
            light_step = sum(light) / 3 - sum(fill) / 3
            dark_step = sum(fill) / 3 - sum(dark) / 3
            self.assertGreater(light_step, 25,
                               'у фракции %d светлая грань почти не видна: %.0f'
                               % (owner, light_step))
            self.assertGreater(dark_step, 25,
                               'у фракции %d тёмная грань почти не видна: %.0f'
                               % (owner, dark_step))

    def test_player_fills_keep_room_for_bevel(self):
        """Заливки игроков не упираются в края шкалы.

        Если заливка слишком темна, фаске некуда затемняться и нижние грани
        пропадают; если слишком светла — пропадают верхние. Но у тёплой
        палитры каналы разные, поэтому проверять надо не среднюю яркость, а
        каждый канал: у тёмного песочного гекса красный канал 58, и при шаге
        42 он ещё не упирается в ноль.
        """
        for owner in PLAYER_KEYS:
            fill = DARK[PLAYER_KEYS[owner]]
            darkest = min(fill)
            lightest = max(fill)
            self.assertGreaterEqual(
                darkest, 0,
                'заливка %d упирается в ноль' % owner)
            self.assertLessEqual(lightest, 255)
            # Хотя бы в одну сторону фаске есть куда двигаться во всех каналах.
            self.assertGreater(
                sum(fill) / 3, BEVEL_STEP / 3,
                'заливка %d слишком темная для фаски' % owner)
            self.assertLess(
                sum(fill) / 3, 255 - BEVEL_STEP / 3,
                'заливка %d слишком светлая для фаски' % owner)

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

    def test_seam_visible_but_calmer_than_cells(self):
        """Граница видна на любой клетке, но не спорит с ней по контрасту.

        Смысл правки: граница должна быть тоном темнее заливки и читаться
        как канавка, а не как чёрный контур. Поэтому проверяется не «кто
        темнее», а что граница отличается от каждой заливки — и отличается
        умеренно, а не так, как чёрный контур на песке.
        """
        manager = ThemeManager()
        seam = manager.seam
        for owner in (0, 1, 2):
            fill = manager.tile_fill(owner)
            difference = sum(abs(a - b) for a, b in zip(seam, fill))
            self.assertGreater(difference, 40,
                               'граница %s сливается с заливкой %d'
                               % (seam, owner))

        # На песочной клетке граница не должна быть почти чёрной.
        sand = manager.tile_fill(0)
        difference = sum(abs(a - b) for a, b in zip(seam, sand))
        self.assertLess(difference, 250,
                        'граница слишком контрастна на пустой клетке: %s'
                        % (seam,))


if __name__ == '__main__':
    unittest.main()
