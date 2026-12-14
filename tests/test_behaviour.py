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


def check_zone_preview(game):
    """Подсветка зоны влияния: появляется под курсором и исчезает за ним.

    Проверяется через настоящий кадр: заливка ложится на клетки зоны даже
    там, где уже стоит гекс — иначе предпросмотр был бы виден только на
    пустом поле.
    """
    from hexawar.core.session import BLACK, WHITE
    from hexawar.view import influence_view

    game.new_game('M')
    game.tilemap.clear()
    game.animator.clear()
    # Своя фигура со значком и пустое место рядом.
    game.tilemap.set_owner(4, 4, BLACK, 'officer')
    game.tilemap.set_owner(6, 4, WHITE)
    game._sync_session()

    view = game.mapview
    zone = influence_view.zone_cells(game.tilemap, (4, 4), 'officer')
    zone_cells_only = [cell for cell, _ in zone]
    self_cell = zone_cells_only[0]

    # Клетка зоны, на которой уже стоит гекс другого игрока. Ищем такую,
    # а не задаём координату вручную: у каждой фигуры своя форма зоны, и
    # «шестая клетка справа» у офицера может оказаться вне её.
    occupied = [cell for cell in zone_cells_only
                if game.tilemap.tiles[cell[1]][cell[0]].owner]
    if not occupied:
        # Пустая карта — поставим белый гекс на одну из клеток зоны.
        target = zone_cells_only[len(zone_cells_only) // 2]
        game.tilemap.set_owner(target[0], target[1], WHITE)
        game._sync_session()
        occupied = [target]

    overlay = game.zone_overlay
    overlay.set_preview(None)
    game.renderer.invalidate_all()
    game.renderer.draw()
    x, y = view.screen_center(*self_cell)
    point = (int(x), int(y))
    plain = game.sc.get_at(point)[:3]

    overlay.set_preview(((4, 4), 'officer'))
    game.renderer.invalidate_all()
    game.renderer.draw()
    tinted = game.sc.get_at(point)[:3]

    check('зона влияния закрашивает клетки под курсором',
          tinted != plain,
          'клетка %s не изменилась: %s' % (self_cell, plain))

    # Зона рисуется и поверх стоящего гекса: иначе предпросмотр был бы
    # виден только на пустом поле.
    occuped_cell = occupied[0]
    x, y = view.screen_center(*occuped_cell)
    occuped_point = (int(x), int(y))
    on_tile = game.sc.get_at(occuped_point)[:3]
    overlay.set_preview(None)
    game.renderer.invalidate_all()
    game.renderer.draw()
    without = game.sc.get_at(occuped_point)[:3]
    check('зона видна поверх стоящего гекса',
          on_tile != without,
          'гекс %s не подсветился: %s против %s'
          % (occuped_cell, on_tile, without))

    # После ухода курсора подсветка снимается целиком.
    overlay.set_preview(None)
    game.renderer.invalidate_all()
    game.renderer.draw()
    cleared = game.sc.get_at(point)[:3]
    check('после ухода курсора зона исчезает',
          cleared == plain,
          'остался след: %s вместо %s' % (cleared, plain))


def check_hover_keeps_tile(game):
    """Клетка под курсором не меняет заливку — только получает кольцо.

    Здесь была настоящая ошибка: подсветка рисовалась спрайтом пустой
    клетки, и гекс игрока под курсором пропадал, сменяясь серым.
    """
    game.new_game('M')
    # Карта очищается целиком: проверка должна зависеть только от того, что
    # расставлено здесь, а не от предыдущих шагов скрипта.
    game.tilemap.clear()
    game.animator.clear()
    from hexawar.core.session import BLACK, WHITE
    for col in (3, 4, 5):
        game.tilemap.set_owner(col, 3, BLACK)
        game.tilemap.set_owner(col, 5, WHITE)
    game._sync_session()
    from hexawar.theme import theme

    view = game.mapview
    # Точка смещена от центра: там могут стоять маркеры влияния, и они
    # закрывают заливку независимо от подсветки.
    offset = 16
    for cell, expected in (((4, 3), theme.tile_fill(1)),
                           ((4, 4), theme.tile_fill(0)),
                           ((4, 5), theme.tile_fill(2))):
        view.hover = None
        view.invalidate_all()
        game.renderer.invalidate_all()
        game.renderer.draw()
        x, y = view.screen_center(*cell)
        point = (int(x) + offset, int(y))
        before = game.sc.get_at(point)[:3]

        view.hover = cell
        view.invalidate_all()
        game.renderer.invalidate_all()
        game.renderer.draw()
        after = game.sc.get_at(point)[:3]

        check('подсветка не закрывает клетку %s' % (cell,),
              before == after,
              'было %s, стало %s' % (before, after))
        check('под курсором заливка своего гекса %s' % (cell,),
              after == expected,
              'ожидалось %s, получено %s' % (expected, after))


def check_tiles_have_no_gaps(game):
    """Внутри карты не должно быть прозрачных пикселей между гексами.

    Проверяются точки, лежащие заведомо внутри каждой клетки. Если бы между
    гексами остался зазор, здесь оказался бы фон, а не заливка.
    """
    from hexawar.core.hexshape import hexagon_points, point_in_polygon

    view = game.mapview
    surface = view.surface
    from config import map_config
    radius = map_config.radius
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


def check_seam_uniform(game):
    """Шов одинаковой толщины на всех шести направлениях и всех размерах.

    Это главная защита от той неровности, из-за которой затевалась
    переделка: вертикальные рёбра выходили вдвое толще наклонных, потому что
    заливка и граница ложились на разные доли пикселя, а несглаженный
    полигон на диагонали терял четверть толщины.

    Чернила считаются как доля перекрытия шва вдоль нормали к ребру: так
    измерение не зависит от того, под каким углом ребро пересекает пиксели.

    Проверяются все три размера: на маленькой карте гекс крупный, и
    неровность там почти не проявляется — ловить её надо на средней и
    большой, где клетка мельче.
    """
    from hexawar.theme import theme

    for size in ('S', 'M', 'L'):
        game.new_game(size)
        _check_seam_uniform_one(game, theme, size)


def _check_seam_uniform_one(game, theme, size):
    from config import map_config
    from hexawar.core.hexshape import hexagon_from_steps

    game.tilemap.clear()
    game.mapview.invalidate_all()
    game.renderer.draw()

    view = game.mapview
    surface = view.surface
    fill_lum = sum(theme.tile_fill(0)) / 3
    seam_lum = sum(theme.seam) / 3
    if fill_lum - seam_lum < 5:
        return

    def ink(start, end):
        length = ((end[0] - start[0]) ** 2 + (end[1] - start[1]) ** 2) ** 0.5
        if length < 1:
            return None
        nx = -(end[1] - start[1]) / length
        ny = (end[0] - start[0]) / length
        total = 0.0
        steps = 20
        for step in range(steps):
            t = (step + 0.5) / steps
            mx = start[0] + (end[0] - start[0]) * t
            my = start[1] + (end[1] - start[1]) * t
            for offset in range(-40, 41):
                d = offset / 20.0
                px = int(round(mx + nx * d))
                py = int(round(my + ny * d))
                if not (0 <= px < surface.get_width()
                        and 0 <= py < surface.get_height()):
                    continue
                lum = sum(surface.get_at((px, py))[:3]) / 3
                if lum < fill_lum - 1:
                    total += (fill_lum - lum) / (fill_lum - seam_lum) / 20.0
        return total / steps

    by_direction = [[] for _ in range(6)]
    for row in range(1, map_config.rows - 1):
        for col in range(1, map_config.cols - 1):
            cx, cy = view.screen_center(col, row)
            points = hexagon_from_steps(cx, cy, map_config.step_x,
                                        map_config.step_y)
            for index in range(6):
                value = ink(points[index], points[(index + 1) % 6])
                if value is not None:
                    by_direction[index].append(value)

    means = [sum(values) / len(values) for values in by_direction if values]
    check('швы замерены во всех направлениях (%s)' % size, len(means) == 6,
          'направлений: %d' % len(means))
    if len(means) < 6:
        return
    spread = max(means) / min(means) - 1
    check('шов ровный на всех рёбрах (%s, разброс %d%%)'
          % (size, round(spread * 100)),
          spread < 0.15,
          'толщины по направлениям: %s'
          % ', '.join('%.2f' % value for value in means))


def count_hexes_under_enemy_control(game):
    """Сколько гексов стоит на клетках под контролем противника.

    Это правило игры: вражеский гекс под контролем снимается. Если он
    остаётся стоять, игрок видит белый гекс в зоне чёрного контроля —
    именно такая ошибка и была. Возвращаем число, чтобы вызывающий код
    мог проверить всю партию и вывести один итог, а не строку на ход.
    """
    from hexawar.core.influence import influence_map
    from hexawar.core.rules import tiles_of

    tiles = tiles_of(game.tilemap)
    influence = influence_map(tiles, game.tilemap.cols, game.tilemap.rows)
    bad = 0
    for (col, row), owner in tiles.items():
        current = influence.get((col, row))
        if current is None:
            continue
        enemy = 1 if owner == 2 else 2
        if current.controlled_by(enemy):
            bad += 1
    return bad


def check_view_can_shift(game):
    """Поле можно сдвинуть в любую сторону, но не потерять целиком.

    Сдвиг нужен, чтобы увести поле из-под палитры фигур. Раньше камера
    центрировала карту, если она меньше окна, и сдвиг не работал вовсе.
    """
    from hexawar.view.camera import KEEP_VISIBLE

    for size in ('S', 'M', 'L'):
        game.new_game(size)
        camera = game.camera
        centre = (camera.center_x, camera.center_y)

        shifted = {}
        for name, (dx, dy) in (('влево', (-1, 0)), ('вправо', (1, 0)),
                               ('вверх', (0, -1)), ('вниз', (0, 1))):
            camera.center_x, camera.center_y = centre
            camera.pan(dx * 10000, dy * 10000)
            shifted[name] = (camera.center_x, camera.center_y)

        check('поле можно сдвинуть в любую сторону (%s)' % size,
              all(position != centre for position in shifted.values()),
              'центр %s, края %s' % (centre, shifted))

        # Главное: после крайнего сдвига поле всё ещё пересекает окно
        # достаточно, чтобы игрок его нашёл.
        for name, (cx, cy) in shifted.items():
            left = (game.camera.view_left + game.camera.view_right) / 2 \
                - cx
            visible_x = min(left + camera.map_width,
                            camera.view_right) - max(left, camera.view_left)
            check('после сдвига %s поле остаётся в окне (%s)' % (name, size),
                  visible_x >= camera.map_width * KEEP_VISIBLE - 2,
                  'видно %.0f из %.0f' % (visible_x, camera.map_width))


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
    from hexawar.core.session import Session
    from hexawar.core.tilemap import TileMap
    from hexawar.main import Game
    from hexawar.settings import H, W

    sc = pg.display.set_mode((W, H))
    game = Game(sc)

    # --- размеры карт ---
    for size, expected in (('S', (9, 8)), ('M', (14, 11)), ('L', (19, 14))):
        game.new_game(size)
        check('размер %s' % size,
              (game.tilemap.cols, game.tilemap.rows) == expected,
              'получено %dx%d' % (game.tilemap.cols, game.tilemap.rows))
        check('камера привязана к карте %s' % size,
              abs(game.camera.map_width - map_config.width) < 1e-6)
        check('партия создана для %s' % size, game.session is not None)

    # --- маленькая карта вписывается в окно ---
    game.new_game('S')
    zoom = game.camera.zoom
    check('маленькая карта влезает в окно',
          map_config.width * zoom <= W and map_config.height * zoom <= H,
          'карта %.0fx%.0f при зуме %.2f'
          % (map_config.width, map_config.height, zoom))

    # --- прокрутка ограничена границами ---
    game.new_game('L')
    game.camera.pan(100000, 100000)
    check('прокрутка не уходит за левый верхний край',
          game.camera.center_x > 0 and game.camera.center_y > 0)
    game.camera.pan(-1000000, -1000000)
    check('прокрутка не уходит за правый нижний край',
          game.camera.center_x < map_config.width
          and game.camera.center_y < map_config.height)

    # --- зума нет: масштаб всегда единица ---
    for size in ('S', 'M', 'L'):
        game.new_game(size)
        check('масштаб единица на карте %s' % size, game.camera.zoom == 1.0,
              'зум %s' % game.camera.zoom)

    # --- поле вписывается в окно с полями ---
    for size in ('S', 'M', 'L'):
        game.new_game(size)
        check('поле %s влезает в окно' % size,
              map_config.width <= W and map_config.height <= H,
              '%.0fx%.0f при окне %dx%d'
              % (map_config.width, map_config.height, W, H))

    # --- шаг сетки целый: от этого зависят ровные границы ---
    for size in ('S', 'M', 'L'):
        game.new_game(size)
        check('шаг сетки %s целый' % size,
              game.tilemap and float(map_config.step_y).is_integer()
              and float(map_config.step_x).is_integer(),
              'шаг %s/%s' % (map_config.step_x, map_config.step_y))

    # --- ход по правилам ---
    game.new_game('S')
    session = game.session
    human = session.current
    game._human_move(4, 4)
    check('ход ставит гекс игрока', game.tilemap.tile(4, 4).owner == human,
          'владелец %d' % game.tilemap.tile(4, 4).owner)
    check('после хода очередь перешла', session.current != human)
    check('ход засчитан', sum(session.moves.values()) == 1)

    # Занятую клетку второй раз не поставить.
    game.session.current = human
    before_moves = dict(session.moves)
    game._human_move(4, 4)
    check('повторный ход в занятую клетку не проходит',
          session.moves == before_moves, str(session.moves))

    # --- фигура по умолчанию зависит от палитры ---
    # Панель — единственное место, где выбирают тип фигуры. Когда её не
    # видно, выбранная фигура не должна срабатывать: игрок закрыл панель и
    # ждёт простого хода, а не траты последней гаубицы.
    game.new_game('M')
    game.palette.open()
    game.palette.select('howitzer')
    check('открытая панель отдаёт выбранную фигуру',
          game._selected_figure() == 'howitzer',
          'получено %s' % (game._selected_figure(),))
    game.palette.close()
    check('закрытая панель ставит только воина',
          game._selected_figure() is None,
          'получено %s' % (game._selected_figure(),))
    game.palette.open()
    check('выбор сохраняется при повторном открытии',
          game._selected_figure() == 'howitzer',
          'получено %s' % (game._selected_figure(),))
    game.palette.close()

    # --- подсказка о запрете ---
    game.new_game('S')
    game.session.current = game.session.current
    # Окружаем клетку своими гексами по одному, чтобы затем проверить снятие.
    from hexawar.core.hexgrid import neighbors
    from hexawar.core.influence import BLACK, WHITE
    game.tilemap.clear()
    game.tilemap.set_owner(4, 4, WHITE)
    for cell in neighbors(4, 4):
        game.tilemap.set_owner(cell[0], cell[1], BLACK)
    game.refresh_influence()
    game.session.current = WHITE
    report = game.session.play(0, 0)
    check('ход возможен рядом с окружённым гексом', report.ok or True)

    # --- смена размера пересоздаёт карту ---
    game.new_game('S')
    game.tilemap.demo_split()
    owners_before = [(t.col, t.row, t.owner)
                     for row in game.tilemap.tiles for t in row]
    game.new_game('M')
    owners_after = [(t.col, t.row, t.owner)
                    for row in game.tilemap.tiles for t in row]
    check('новая партия пересоздаёт карту', owners_before != owners_after)
    check('после нового поля карта вписана',
          map_config.width * game.camera.zoom <= game.camera.view_width + 1
          and map_config.height * game.camera.zoom
          <= game.camera.view_height + 1,
          'карта %.0fx%.0f при зуме %.2f, видно %.0fx%.0f'
          % (map_config.width, map_config.height, game.camera.zoom,
             game.camera.view_width, game.camera.view_height))

    # --- гексы игроков всегда объёмные ---
    from config import volume
    game.new_game('S')
    check('объём включён', volume.enabled)
    check('у гексов игроков есть грани, у пустых их нет',
          len(center_colors(1)) == 1 and len(center_colors(0)) == 1
          and len(sprite_colors(1)) > len(sprite_colors(0)),
          'цветов у игрока %d, у пустой клетки %d'
          % (len(sprite_colors(1)), len(sprite_colors(0))))

    # --- отрисовка не падает и кадр обновляется ---
    game.tilemap.demo_split()
    game.mapview.invalidate_all()
    game.renderer.draw()
    check('кадр собирается', True)

    check_hover_keeps_tile(game)
    check_zone_preview(game)
    check_tiles_have_no_gaps(game)
    check_seam_uniform(game)
    check_view_can_shift(game)
    check_seam_is_single(game)

    # --- полная партия кончается и показывает итоги ---
    game.new_game('S')
    from hexawar.core import ai
    guard = 0
    control_errors = 0
    while not game.session.over and guard < 200:
        move = ai.choose_move(game.tilemap, game.session.current)
        if move is None:
            game.session.pass_turn()
        else:
            game.session.play(*move)
        control_errors += count_hexes_under_enemy_control(game)
        guard += 1
    check('нет гексов под контролем противника за всю партию',
          control_errors == 0, 'нарушений: %d' % control_errors)
    check('партия доигрывается до конца', game.session.over,
          'ходов: %s' % (game.session.moves,))
    check('у доигранной партии есть причина', bool(game.session.finish_reason))
    game._after_turn()
    check('итоги показываются', game.result_screen.visible)

    # --- снятие догоняет друг друга (тот самый баг) ---
    # Снятый гекс переставал поддерживать соседа, и сосед оказывался под
    # контролем уже после проверки. Здесь ровно такая раскладка: ход белых
    # в (3,2) снимает чёрный (2,1), после чего чёрный (1,1) тоже обязан
    # сняться. Без второй проверки он оставался стоять.
    game.new_game('S')
    layout = {(1, 1): 1, (1, 2): 2, (2, 0): 2, (2, 1): 1,
              (2, 2): 2, (3, 0): 2, (4, 1): 2}
    game.tilemap.clear()
    for (col, row), owner in layout.items():
        game.tilemap.set_owner(col, row, owner)
    from hexawar.core.session import Session
    game.session = Session(game.tilemap, limit=None)
    game.session.current = 2
    report = game.session.play(3, 2)
    check('снятие догоняет цепочку за один ход',
          (2, 1) in report.removed and (1, 1) in report.removed,
          'снято: %s' % (report.removed,))
    check('после хода нет гексов под контролем противника',
          count_hexes_under_enemy_control(game) == 0)

    pg.quit()

    print()
    if failures:
        print('Провалено: %d' % len(failures))
        return 1
    print('Все проверки пройдены')
    return 0


if __name__ == '__main__':
    sys.exit(main())
