"""Headless-проверка поведения: камера, покраска, размеры, темы.

Запуск:

    python tests/test_behaviour.py

Окно создаётся в dummy-режиме SDL, поэтому тесты идут без монитора. Скрипт
проверяет связку «главный цикл — камера — карта»: то, что не видно по
скриншоту, но ломается при изменении обработки ввода.
"""
import os
import sys

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Корень нужен для пакета hexawar и config.py, который лежит рядом с запуском.
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import pygame as pg  # noqa: E402

failures = []


def check(name, condition, details=''):
    if condition:
        print('ok   %s' % name)
    else:
        print('FAIL %s %s' % (name, details))
        failures.append(name)


def main():
    pg.init()
    pg.display.set_mode((10, 10))

    from config import map_config
    from hexawar.main import Game
    from hexawar.settings import H, W
    from hexawar.theme import theme

    sc = pg.display.set_mode((W, H))
    game = Game(sc)

    # --- размеры карт ---
    for size, expected in (('S', (9, 8)), ('M', (20, 16)), ('L', (34, 26))):
        game.change_size(size)
        check('размер %s' % size,
              (game.tilemap.cols, game.tilemap.rows) == expected,
              'получено %dx%d' % (game.tilemap.cols, game.tilemap.rows))
        check('камера привязана к карте %s' % size,
              abs(game.camera.map_width - map_config.width) < 1e-6)

    # --- маленькая карта вписывается в окно ---
    game.change_size('S')
    zoom = game.camera.zoom
    check('маленькая карта влезает в окно',
          map_config.width * zoom <= W and map_config.height * zoom <= H,
          'карта %.0fx%.0f при зуме %.2f' % (map_config.width, map_config.height, zoom))

    # --- прокрутка ограничена границами ---
    game.change_size('L')
    game.camera.pan(100000, 100000)
    check('прокрутка не уходит за левый верхний край',
          game.camera.center_x > 0 and game.camera.center_y > 0)
    game.camera.pan(-1000000, -1000000)
    check('прокрутка не уходит за правый нижний край',
          game.camera.center_x < map_config.width and game.camera.center_y < map_config.height)

    # --- зум держит точку под курсором ---
    game.reset_map()
    camera = game.camera
    before = camera.screen_to_world(300, 250)
    camera.zoom_at(300, 250, 1.5)
    after = camera.screen_to_world(300, 250)
    check('зум держит точку под курсором',
          abs(before[0] - after[0]) < 1.0 and abs(before[1] - after[1]) < 1.0,
          '%s -> %s' % (before, after))

    # --- покраска ---
    game.change_size('S')
    game.set_owner(1)
    game._apply_paint(2, 2)
    check('покраска ставит владельца', game.tilemap.tile(2, 2).owner == 1)
    game.set_owner(2)
    game._apply_paint(2, 2)
    check('покраска перекрашивает', game.tilemap.tile(2, 2).owner == 2)
    game._apply_paint(2, 2, owner=0)
    check('сброс возвращает пустую клетку', game.tilemap.tile(2, 2).owner == 0)

    # --- линия кистью не оставляет разрывов ---
    game.tilemap.clear()
    game.set_owner(1)
    game._paint_line((0, 0), (5, 3))
    from hexawar.core.hexgrid import line
    expected = line((0, 0), (5, 3))
    check('кисть закрашивает всю линию',
          all(game.tilemap.tile(c, r).owner == 1 for c, r in expected))

    # --- клик за пределами карты ничего не меняет ---
    game.tilemap.clear()
    owners = {(t.col, t.row): t.owner for row in game.tilemap.tiles for t in row}
    game._apply_paint(-1, -1)
    game._apply_paint(999, 999)
    after = {(t.col, t.row): t.owner for row in game.tilemap.tiles for t in row}
    check('клик за пределами карты ничего не меняет', owners == after)

    # --- смена темы не теряет владельцев ---
    game.demo_split()
    owners_before = [(t.col, t.row, t.owner) for row in game.tilemap.tiles for t in row]
    before_theme = theme.name
    game.switch_theme()
    owners_after = [(t.col, t.row, t.owner) for row in game.tilemap.tiles for t in row]
    check('смена темы не меняет карту', owners_before == owners_after)
    check('тема переключилась', theme.name != before_theme,
          '%s -> %s' % (before_theme, theme.name))
    game.switch_theme()
    check('тема переключается обратно', theme.name == before_theme,
          '%s != %s' % (theme.name, before_theme))

    # --- объём гексов ---
    from config import volume
    before_volume = volume.enabled
    game.switch_volume()
    check('объём переключается', volume.enabled != before_volume)
    game.switch_volume()

    # --- отрисовка не падает и обновляет кадр ---
    game.tilemap.demo_split()
    game.mapview.invalidate_all()
    game.renderer.draw()
    check('кадр собирается', True)

    # --- витрина ---
    game.showcase.toggle()
    game.renderer.invalidate_all()
    game.renderer.draw()
    game.showcase.close()
    check('витрина открывается и закрывается', not game.showcase.visible)

    pg.quit()

    print()
    if failures:
        print('Провалено: %d' % len(failures))
        return 1
    print('Все проверки пройдены')
    return 0


if __name__ == '__main__':
    sys.exit(main())
