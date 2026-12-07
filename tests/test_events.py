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
    # Карта после переключения размера вписана целиком, поэтому сначала
    # приближаем её: иначе прокручивать нечего и камера держит центр.
    game.change_size('L')
    game.camera.zoom_at(700, 450, 2.0)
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

    before_x = game.camera.center_x
    game.handle_event(pg.event.Event(
        pg.MOUSEBUTTONDOWN, pos=(700, 500), button=2))
    move(game, (600, 500), rel=(-100, 0), buttons=(0, 1, 0))
    after_x = game.camera.center_x
    game.handle_event(pg.event.Event(
        pg.MOUSEBUTTONUP, pos=(600, 500), button=2))
    check('карта прокручивается и по горизонтали', after_x != before_x,
          '%s -> %s' % (before_x, after_x))

    # Пока карта вписана целиком, прокрутка не должна её сдвигать.
    game.change_size('S')
    centre = (game.camera.center_x, game.camera.center_y)
    game.handle_event(pg.event.Event(
        pg.MOUSEBUTTONDOWN, pos=(700, 500), button=2))
    move(game, (600, 400), rel=(-100, -100), buttons=(0, 1, 0))
    game.handle_event(pg.event.Event(
        pg.MOUSEBUTTONUP, pos=(600, 400), button=2))
    check('вписанная карта не сдвигается прокруткой',
          (game.camera.center_x, game.camera.center_y) == centre,
          '%s -> %s' % (centre, (game.camera.center_x, game.camera.center_y)))

    # --- колесо меняет масштаб ---
    game.change_size('M')
    before_zoom = game.camera.zoom
    game.handle_event(pg.event.Event(pg.MOUSEWHEEL, x=0, y=1))
    check('колесо приближает', game.camera.zoom > before_zoom,
          '%s -> %s' % (before_zoom, game.camera.zoom))
    game.handle_event(pg.event.Event(pg.MOUSEWHEEL, x=0, y=-1))
    check('колесо отдаляет', abs(game.camera.zoom - before_zoom) < 1e-6)

    # --- все кнопки панели ---
    # Ищем кнопки по подписи, а не по индексу: порядок в панели меняется,
    # и тест не должен падать от того, что кнопку передвинули.
    buttons = {button.label: button for button in game.hud.buttons}

    click(game, buttons['M'].rect.center)
    check('кнопка M меняет размер', game.tilemap.cols == 14)
    click(game, buttons['L'].rect.center)
    check('кнопка L меняет размер', game.tilemap.cols == 19)

    # --- выбор фракции кнопками и рисование ими ---
    click(game, buttons['Белые'].rect.center)
    check('кнопка «Белые» выбирает белую кисть', game.paint_owner == 2)
    check('выбранная фракция подсвечена на панели',
          buttons['Белые'].active and not buttons['Чёрные'].active)

    game.change_size('S')
    game.tilemap.clear()
    game.renderer.draw()
    cx, cy = game.mapview.screen_center(3, 3)
    click(game, (int(cx), int(cy)))
    check('белая кисть ставит белый гекс', game.tilemap.tile(3, 3).owner == 2,
          'получен владелец %d' % game.tilemap.tile(3, 3).owner)

    click(game, buttons['Чёрные'].rect.center)
    check('кнопка «Чёрные» выбирает чёрную кисть', game.paint_owner == 1)
    cx, cy = game.mapview.screen_center(4, 3)
    click(game, (int(cx), int(cy)))
    check('чёрная кисть ставит чёрный гекс', game.tilemap.tile(4, 3).owner == 1,
          'получен владелец %d' % game.tilemap.tile(4, 3).owner)

    click(game, buttons['Ластик'].rect.center)
    check('кнопка «Ластик» выбирает ластик', game.paint_owner == 0)
    cx, cy = game.mapview.screen_center(3, 3)
    click(game, (int(cx), int(cy)))
    check('ластик стирает клетку', game.tilemap.tile(3, 3).owner == 0)

    # Клавиши 1/2/0 должны переключать те же кисти и обновлять панель.
    key(game, pg.K_2)
    check('клавиша 2 подсвечивает кнопку «Белые»', buttons['Белые'].active)
    key(game, pg.K_1)
    check('клавиша 1 подсвечивает кнопку «Чёрные»', buttons['Чёрные'].active)

    click(game, buttons['Демо'].rect.center)
    counts = game.tilemap.counts()
    check('кнопка демо делит карту', counts[1] > 0 and counts[2] > 0,
          str(counts))

    click(game, buttons['Сброс'].rect.center)
    check('кнопка сброса очищает карту', game.tilemap.counts()[1] == 0)
    # Влияние обязано пересчитаться вместе с гексами: иначе поле покажет
    # контроль над пустотой — это была реальная регрессия.
    check('сброс очищает и влияние', not game.mapview.zones,
          'осталось зон: %d' % len(game.mapview.zones))

    click(game, buttons['Витрина'].rect.center)
    check('кнопка витрины открывает её', game.showcase.visible)
    game.renderer.draw()
    click(game, buttons['Витрина'].rect.center)
    check('кнопка витрины закрывает её', not game.showcase.visible)

    # --- переключатели вариантов влияния ---
    zone_buttons = {button.label: button for button in game.hud.buttons
                    if isinstance(button.action, tuple)
                    and button.action[0] == 'zone'}
    check('в панели пять вариантов влияния', len(zone_buttons) == 5,
          'найдено %d' % len(zone_buttons))

    for label in ('B', 'A', 'D', '—', 'C'):
        click(game, zone_buttons[label].rect.center)
        active = [b.label for b in zone_buttons.values() if b.active]
        check('вариант %s включён' % label,
              active == [label],
              'активны: %s' % active)

    # Выключенная подсветка не рисует зон, но карта остаётся рабочей.
    game.renderer.draw()
    check('с выключенной подсветкой кадр собирается', True)
    click(game, zone_buttons['B'].rect.center)

    # --- подсказка влияния при наведении ---
    game.change_size('S')
    game.tilemap.clear()
    game.refresh_influence()
    from hexawar.core.hexgrid import neighbors as hex_neighbors
    for cell in hex_neighbors(3, 3):
        game._apply_paint(cell[0], cell[1], owner=1)
    cx, cy = game.mapview.screen_center(3, 3)
    move(game, (int(cx), int(cy)))
    check('подсказка показывает влияние',
          'чёрные' in game.hud.hint and 'контроль' in game.hud.hint,
          'подсказка: %r' % game.hud.hint)

    # На занятой клетке подсказка тоже работает.
    occupied = hex_neighbors(3, 3)[0]
    cx, cy = game.mapview.screen_center(*occupied)
    move(game, (int(cx), int(cy)))
    check('подсказка работает и на занятой клетке',
          'чёрные' in game.hud.hint,
          'подсказка: %r' % game.hud.hint)

    # Уход мыши на панель убирает подсказку.
    move(game, (700, 20))
    check('на панели подсказка очищается', game.hud.hint == '',
          'подсказка: %r' % game.hud.hint)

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
    check('F7 даёт большую карту', game.tilemap.cols == 19)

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
