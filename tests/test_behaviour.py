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

# Помощники для проверки пикселей спрайтов берём из теста спрайтов: там уже
# есть и подсчёт цветов, и выбор центральной области. Копировать их сюда
# значило бы поддерживать две версии одной и той же проверки.
from tests.test_sprites import center_colors, sprite_colors  # noqa: E402

failures = []


def check(name, condition, details=''):
    if condition:
        print('ok   %s' % name)
    else:
        print('FAIL %s %s' % (name, details))
        failures.append(name)


def check_tiles_have_no_gaps(game):
    """Внутри карты не должно быть прозрачных пикселей между гексами.

    Проверяются точки, лежащие заведомо внутри каждой клетки. Если бы между
    гексами остался зазор, здесь оказался бы фон, а не заливка.
    """
    from hexawar.core.hexshape import hexagon_points, point_in_polygon

    view = game.mapview
    surface = view.surface
    radius = game.camera.zoom * 44
    # Отступ от границы: пиксели ровно на стыке не считаем, там шов.
    inner_radius = radius - 2.5
    if inner_radius <= 2:
        return

    missing = 0
    checked = 0
    for row, tiles in enumerate(game.tilemap.tiles):
        for tile in tiles:
            cx, cy = view.screen_center(tile.col, tile.row)
            # Точки по шести направлениям от центра: они далеко от шва.
            points = hexagon_points(cx, cy, inner_radius)
            for px, py in points:
                x, y = int(px), int(py)
                if not (0 <= x < surface.get_width() and 0 <= y < surface.get_height()):
                    continue
                if not point_in_polygon(px, py, points):
                    continue
                checked += 1
                if surface.get_at((x, y))[3] == 0:
                    missing += 1

    check('между гексами нет прозрачных щелей (%d точек)' % checked,
          missing == 0, 'прозрачных точек: %d' % missing)


def check_seam_is_single(game):
    """На границе двух гексов ровно одна тёмная полоса, а не две.

    Проверка идёт по пустым клеткам: на них шов темнее заливки, и его легко
    отличить. Чёрные клетки для замера не годятся — они сами тёмные.
    """
    from hexawar.settings import SEAM_WIDTH

    # Пустая карта: любая тёмная полоса на разрезе — это шов и только он.
    game.tilemap.clear()
    game.mapview.invalidate_all()
    game.renderer.draw()

    view = game.mapview
    surface = view.surface
    row = game.tilemap.rows // 2
    _, y = view.screen_center(0, row)
    y = int(y)
    if not (0 <= y < surface.get_height()):
        return

    width = max(1, int(round(SEAM_WIDTH * view.camera.zoom)))
    # Шов ищем по цвету из темы, а не по «тёмности»: порог на глаз ломается
    # при смене оттенков, а сравнение с цветом темы — нет.
    from hexawar.theme import theme
    seam = theme.seam
    fill = theme.tile_fill(0)
    limit = (sum(seam) + sum(fill)) / 6

    runs = []
    run = 0
    for x in range(1, surface.get_width() - 1):
        pixel = surface.get_at((x, y))
        if pixel[3] == 0:
            run = 0
            continue
        dark = sum(pixel[:3]) / 3 < limit
        if dark:
            run += 1
        elif run:
            runs.append(run)
            run = 0

    check('шов между гексами найден', bool(runs))
    if not runs:
        return

    too_wide = [r for r in runs if r > width + 2]
    check('шов между гексами одиночный, не двойной',
          not too_wide,
          'найдено полос %d, ожидаемая ширина %d, получено %s'
          % (len(runs), width, runs[:10]))


def main():
    pg.init()
    pg.display.set_mode((10, 10))

    from config import map_config
    from hexawar.main import Game
    from hexawar.settings import H, W

    sc = pg.display.set_mode((W, H))
    game = Game(sc)

    # --- размеры карт ---
    for size, expected in (('S', (9, 8)), ('M', (14, 11)), ('L', (19, 14))):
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
    # После вписывания карта целиком видна, и камера прижата к её центру:
    # любой зум «вокруг точки» съедается ограничением границ. Поэтому сначала
    # приближаем карту настолько, чтобы она перестала влезать, и только
    # потом проверяем, что точка под курсором остаётся на месте.
    game.change_size('L')
    camera = game.camera
    camera.zoom_at(camera.view_width / 2, camera.view_height / 2, 2.0)
    before = camera.screen_to_world(300, 250)
    camera.zoom_at(300, 250, 1.2)
    after = camera.screen_to_world(300, 250)
    check('зум держит точку под курсором',
          abs(before[0] - after[0]) < 1.0 and abs(before[1] - after[1]) < 1.0,
          '%s -> %s' % (before, after))

    # А когда карта целиком влезает, центр не должен «уезжать» за границы:
    # камера держит её посередине, и зум не сдвигает поле вбок.
    game.change_size('S')
    camera = game.camera
    # Уменьшаем, чтобы карта заведомо осталась меньше видимой области.
    camera.zoom_at(camera.view_width / 2, camera.view_height / 2, 0.8)
    centre_before = (camera.center_x, camera.center_y)
    camera.zoom_at(200, 200, 1.02)
    check('вписанная карта остаётся по центру после зума',
          (camera.center_x, camera.center_y) == centre_before,
          '%s -> %s' % (centre_before, (camera.center_x, camera.center_y)))

    # --- покраска ---
    game.change_size('S')
    game.set_owner(1)
    game._apply_paint(2, 2)
    check('покраска ставит владельца', game.tilemap.tile(2, 2).owner == 1)
    # Перекрасить чужой гекс больше нельзя: правила влияния запрещают
    # ставить на занятую клетку. Сначала стираем, потом ставим другого.
    game.set_owner(2)
    game._apply_paint(2, 2)
    check('чужой гекс перекрасить нельзя', game.tilemap.tile(2, 2).owner == 1,
          'получен владелец %d' % game.tilemap.tile(2, 2).owner)
    game._apply_paint(2, 2, owner=0)
    check('сброс возвращает пустую клетку', game.tilemap.tile(2, 2).owner == 0)
    game._apply_paint(2, 2)
    check('после сброса ставится другая фракция',
          game.tilemap.tile(2, 2).owner == 2,
          'получен владелец %d' % game.tilemap.tile(2, 2).owner)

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

    # --- смена размера не теряет владельцев и вписывает карту ---
    game.demo_split()
    owners_before = [(t.col, t.row, t.owner) for row in game.tilemap.tiles for t in row]
    game.change_size('M')
    owners_after = [(t.col, t.row, t.owner) for row in game.tilemap.tiles for t in row]
    check('смена размера пересоздаёт карту', owners_before != owners_after)
    check('после смены размера карта вписана',
          map_config.width * game.camera.zoom <= game.camera.view_width + 1
          and map_config.height * game.camera.zoom <= game.camera.view_height + 1,
          'карта %.0fx%.0f при зуме %.2f, видно %.0fx%.0f'
          % (map_config.width, map_config.height, game.camera.zoom,
             game.camera.view_width, game.camera.view_height))

    # --- гексы игроков всегда объёмные ---
    from config import volume
    game.change_size('S')
    check('объём включён', volume.enabled)
    check('у гексов игроков есть грани, у пустых их нет',
          len(center_colors(1)) == 1 and len(center_colors(0)) == 1
          and len(sprite_colors(1)) > len(sprite_colors(0)),
          'цветов у игрока %d, у пустой клетки %d'
          % (len(sprite_colors(1)), len(sprite_colors(0))))

    # --- отрисовка не падает и обновляет кадр ---
    game.tilemap.demo_split()
    game.mapview.invalidate_all()
    game.renderer.draw()
    check('кадр собирается', True)

    check_tiles_have_no_gaps(game)
    check_seam_is_single(game)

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
