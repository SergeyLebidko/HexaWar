"""Headless-проверка обработки событий: настоящие события pygame.

Запуск:

    SDL_VIDEODRIVER=dummy python tests/test_events.py

Отличие от test_behaviour.py: здесь методы вызываются не напрямую, а через
Game.handle_event с настоящими объектами событий. Именно так ловятся ошибки
вида «сигнатура метода не совпадает с тем, как его зовёт обработчик» —
прямой вызов такой промах скрывает.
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


def make_game():
    from hexawar.settings import H, W
    sc = pg.display.set_mode((W, H))
    from hexawar.main import Game
    game = Game(sc)
    game.renderer.draw()
    return game


def move(game, pos, rel=(0, 0), buttons=(0, 0, 0)):
    game.handle_event(pg.event.Event(
        pg.MOUSEMOTION, pos=pos, rel=rel, buttons=buttons))


def click(game, pos, button=1):
    game.handle_event(pg.event.Event(
        pg.MOUSEBUTTONDOWN, pos=pos, button=button))
    game.handle_event(pg.event.Event(
        pg.MOUSEBUTTONUP, pos=pos, button=button))


def key(game, k):
    game.handle_event(pg.event.Event(pg.KEYDOWN, key=k, mod=0, unicode=''))
    game.handle_event(pg.event.Event(pg.KEYUP, key=k, mod=0))


def screen_of(game, col, row):
    return game.mapview.screen_center(col, row)


def main():
    pg.init()

    # --- движение мыши над картой ---
    game = make_game()
    game.change_size('S')
    game.renderer.draw()
    center = screen_of(game, 4, 4)
    move(game, (int(center[0]), int(center[1])))
    check('движение мыши ставит подсветку',
          game.mapview.hover == (4, 4), 'hover=%s' % (game.mapview.hover,))
    game.renderer.draw()

    # Уход курсора за пределы карты снимает подсветку.
    move(game, (1390, 890))
    check('уход за карту снимает подсветку', game.mapview.hover is None,
          'hover=%s' % (game.mapview.hover,))

    # Курсор над панелью не подсвечивает гекс под ней.
    move(game, (700, 20))
    check('курсор над панелью не подсвечивает карту', game.mapview.hover is None)

    # --- рисование настоящими событиями ---
    game.change_size('S')
    game.renderer.draw()
    game.set_owner(1)
    p1 = screen_of(game, 2, 2)
    p2 = screen_of(game, 6, 4)
    game.handle_event(pg.event.Event(
        pg.MOUSEBUTTONDOWN, pos=(int(p1[0]), int(p1[1])), button=1))
    move(game, (int(p2[0]), int(p2[1])), buttons=(1, 0, 0))
    game.handle_event(pg.event.Event(
        pg.MOUSEBUTTONUP, pos=(int(p2[0]), int(p2[1])), button=1))
    check('рисование мышью красит начало', game.tilemap.tile(2, 2).owner == 1)
    check('рисование мышью красит конец', game.tilemap.tile(6, 4).owner == 1)
    from hexawar.core.hexgrid import line
    check('линия кисти не рвётся',
          all(game.tilemap.tile(c, r).owner == 1 for c, r in line((2, 2), (6, 4))))

    # --- правая кнопка стирает ---
    click(game, (int(p2[0]), int(p2[1])), button=3)
    check('правая кнопка стирает', game.tilemap.tile(6, 4).owner == 0)

    # --- перетаскивание средней кнопкой ---
    # На средней карте прокрутка есть только по вертикали: по ширине она
    # влезает в окно целиком, и камера справедливо держит её по центру.
    game.change_size('M')
    game.renderer.draw()
    game.handle_event(pg.event.Event(
        pg.MOUSEBUTTONDOWN, pos=(700, 500), button=2))
    before = (game.camera.center_x, game.camera.center_y)
    move(game, (700, 400), rel=(0, -100), buttons=(0, 1, 0))
    after = (game.camera.center_x, game.camera.center_y)
    game.handle_event(pg.event.Event(
        pg.MOUSEBUTTONUP, pos=(700, 400), button=2))
    check('средняя кнопка прокручивает карту', after != before,
          '%s -> %s' % (before, after))

    # Большая карта прокручивается и по горизонтали: проверяем именно ось X.
    game.change_size('L')
    game.renderer.draw()
    game.handle_event(pg.event.Event(
        pg.MOUSEBUTTONDOWN, pos=(700, 500), button=2))
    before_x = game.camera.center_x
    move(game, (600, 500), rel=(-100, 0), buttons=(0, 1, 0))
    after_x = game.camera.center_x
    game.handle_event(pg.event.Event(
        pg.MOUSEBUTTONUP, pos=(600, 500), button=2))
    check('большая карта прокручивается по горизонтали', after_x != before_x,
          '%s -> %s' % (before_x, after_x))

    # --- колесо меняет масштаб ---
    game.change_size('M')
    before_zoom = game.camera.zoom
    game.handle_event(pg.event.Event(pg.MOUSEWHEEL, x=0, y=1))
    check('колесо приближает', game.camera.zoom > before_zoom,
          '%s -> %s' % (before_zoom, game.camera.zoom))
    game.handle_event(pg.event.Event(pg.MOUSEWHEEL, x=0, y=-1))
    check('колесо отдаляет', abs(game.camera.zoom - before_zoom) < 1e-6)

    # --- все кнопки панели ---
    click(game, (40 + 36 + 6, 33))  # M
    check('кнопка M меняет размер', game.tilemap.cols == 15)
    click(game, (40 + 36 + 6 + 36 + 6, 33))  # L
    check('кнопка L меняет размер', game.tilemap.cols == 21)

    from hexawar.theme import theme
    theme_before = theme.name
    click(game, game.hud.buttons[3].rect.center)
    check('кнопка темы переключает тему', theme.name != theme_before,
          '%s -> %s' % (theme_before, theme.name))

    from config import volume
    volume_before = volume.enabled
    click(game, game.hud.buttons[4].rect.center)
    check('кнопка объёма переключает объём', volume.enabled != volume_before)

    click(game, game.hud.buttons[5].rect.center)  # Демо
    counts = game.tilemap.counts()
    check('кнопка демо делит карту', counts[1] > 0 and counts[2] > 0,
          str(counts))

    click(game, game.hud.buttons[6].rect.center)  # Сброс
    check('кнопка сброса очищает карту', game.tilemap.counts()[1] == 0)

    click(game, game.hud.buttons[7].rect.center)  # Витрина
    check('кнопка витрины открывает её', game.showcase.visible)
    game.renderer.draw()
    click(game, game.hud.buttons[7].rect.center)
    check('кнопка витрины закрывает её', not game.showcase.visible)

    # --- клик по пустому месту панели не красит карту ---
    game.tilemap.clear()
    click(game, (1350, 60))
    check('клик по шапке не красит карту', game.tilemap.counts()[1] == 0)

    # --- клавиши ---
    game.set_owner(0)
    key(game, pg.K_1)
    check('клавиша 1 выбирает чёрных', game.paint_owner == 1)
    key(game, pg.K_2)
    check('клавиша 2 выбирает белых', game.paint_owner == 2)

    game.change_size('M')
    key(game, pg.K_F5)
    check('F5 даёт маленькую карту', game.tilemap.cols == 9)
    key(game, pg.K_F7)
    check('F7 даёт большую карту', game.tilemap.cols == 21)

    theme_before = theme.name
    key(game, pg.K_t)
    check('T переключает тему', theme.name != theme_before)

    # Esc закрывает витрину, а не игру, если витрина открыта.
    game.showcase.toggle()
    key(game, pg.K_ESCAPE)
    check('Esc закрывает витрину', not game.showcase.visible and game.running)
    key(game, pg.K_ESCAPE)
    check('Esc на карте закрывает игру', not game.running)

    # --- витрина не мешает отрисовке ---
    game2 = make_game()
    game2.showcase.toggle()
    game2.renderer.invalidate_all()
    game2.renderer.draw()
    move(game2, (700, 450))
    game2.renderer.draw()
    check('витрина рисуется и не падает', True)

    pg.quit()

    print()
    if failures:
        print('Провалено: %d' % len(failures))
        return 1
    print('Все проверки пройдены')
    return 0


if __name__ == '__main__':
    sys.exit(main())
