"""Headless-проверка обработки событий: настоящие события pygame.

Запуск:

    SDL_VIDEODRIVER=dummy python tests/test_events.py

Отличие от test_behaviour.py: здесь события проходят через Game.handle_event
целиком, как от живого окна. Именно так ловятся ошибки вида «сигнатура
метода не совпадает с тем, как его зовёт обработчик» — прямой вызов такой
промах скрывает.

Сценарий повторяет путь игрока: экран выбора размера, начало партии, ход
по клику, ответ компьютера, экран итогов.
"""
import os
import sys

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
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


def start_game(game, size='S'):
    """Проходит экран выбора размера так же, как игрок."""
    buttons = {b.label: b for b in game.start_screen.buttons}
    click(game, buttons[size].rect.center)
    click(game, buttons['Начать партию'].rect.center)


def main():
    pg.init()

    # --- стартовый экран ---
    game = make_game()
    check('при запуске открыт экран новой партии',
          game.start_screen.visible and game.session is None)

    screen_buttons = {b.label: b for b in game.start_screen.buttons}
    check('на экране три размера поля',
          all(name in screen_buttons for name in ('S', 'M', 'L')))
    check('на экране выбор стороны',
          'Белые' in screen_buttons and 'Чёрные' in screen_buttons)
    check('по умолчанию играем белыми',
          game.start_screen.human_side == 2)

    click(game, screen_buttons['Чёрные'].rect.center)
    check('кнопка «Чёрные» выбирает чёрную сторону',
          game.start_screen.human_side == 1)
    click(game, screen_buttons['Белые'].rect.center)
    check('кнопка «Белые» возвращает белую сторону',
          game.start_screen.human_side == 2)

    click(game, screen_buttons['S'].rect.center)
    check('кнопка S выбирает маленькое поле',
          game.start_screen.selected == 'S')
    click(game, screen_buttons['L'].rect.center)
    check('кнопка L выбирает большое поле',
          game.start_screen.selected == 'L')

    # --- переключатель лимита ходов ---
    check('по умолчанию лимит включён', game.start_screen.limit_moves)
    toggle = game.start_screen.toggle
    click(game, toggle.rect.center)
    check('клик по переключателю отключает лимит',
          not game.start_screen.limit_moves)
    click(game, toggle.rect.center)
    check('повторный клик включает лимит', game.start_screen.limit_moves)

    # Клик мимо кнопок не должен начинать партию.
    click(game, (5, 880))
    check('клик мимо кнопки не начинает партию', game.session is None)

    click(game, screen_buttons['S'].rect.center)
    click(game, screen_buttons['Начать партию'].rect.center)
    check('партия началась', game.session is not None)
    check('стартовый экран закрылся', not game.start_screen.visible)
    check('поле маленького размера', game.tilemap.cols == 9)
    check('первыми ходят белые', game.session.current == 2)

    # --- ход кликом ---
    game.renderer.draw()
    cx, cy = screen_of(game, 4, 4)
    click(game, (int(cx), int(cy)))
    check('клик по клетке ставит гекс', game.tilemap.tile(4, 4).owner == 2,
          'владелец %d' % game.tilemap.tile(4, 4).owner)
    check('после хода очередь у компьютера', game.session.current == 1)

    # Компьютер отвечает по таймеру.
    from hexawar.main import AI_DELAY_MS
    check('таймер компьютера взведён', game._ai_delay > 0)
    game._tick_ai(AI_DELAY_MS + 1)
    check('компьютер сделал ход', game.session.moves[1] == 1,
          str(game.session.moves))
    check('ход вернулся игроку', game.session.current == 2)

    # Повторный клик по занятой клетке не тратит ход.
    before = dict(game.session.moves)
    click(game, (int(cx), int(cy)))
    check('клик по занятой клетке не тратит ход',
          game.session.moves == before, str(game.session.moves))

    # --- панель ---
    hud_buttons = {b.label: b for b in game.hud.buttons}
    check('в панели есть кнопка новой партии', 'Новая партия' in hud_buttons)
    check('в панели нет отладочных кнопок',
          not any(name in hud_buttons
                  for name in ('Демо', 'Сброс', 'Ластик', 'Чёрные', 'Белые')),
          str(list(hud_buttons)))

    click(game, hud_buttons['Новая партия'].rect.center)
    check('кнопка новой партии открывает выбор размера',
          game.start_screen.visible)

    check('кнопки витрины в панели нет',
          not any('Витрина' in label for label in hud_buttons),
          str(list(hud_buttons)))

    # --- партия без лимита ---
    game.start_screen.open()
    if game.start_screen.limit_moves:
        game.start_screen.toggle_limit()
    game.new_game('S', human_side=2, limit_moves=False)
    check('без лимита партия создаётся',
          game.session is not None and game.session.unlimited,
          'лимит %s' % (game.session.limit if game.session else '—'))
    check('без лимита нет ограничения ходов',
          game.session.limit_for(2) is None)
    check('панель без лимита показывает просто номер хода',
          game.hud._move_text() == 'ход 1', game.hud._move_text())

    game.new_game('S', human_side=2, limit_moves=True)
    check('с лимитом панель показывает «из»',
          game.hud._move_text() == 'ход 1 из 25', game.hud._move_text())

    # --- счёт стоит по центру панели ---
    # Место счёта не должно зависеть от длины чисел: строку перерисовывают
    # каждый ход, и «прыгающий» счёт отвлекает.
    from hexawar.core.scoring import Score
    from hexawar.settings import W as SCREEN_W
    from hexawar.view.hud import Hud as HudClass

    probe = HudClass(game.sc)
    centres = []
    for points in ({2: Score(0, 0), 1: Score(0, 0)},
                   {2: Score(12, 9), 1: Score(87, 66)}):
        canvas = pg.Surface((SCREEN_W, 120), pg.SRCALPHA)
        canvas.fill((0, 0, 0, 0))
        probe.surface = canvas
        widths = [probe._draw_side_score(side, 0, 33, draw=False)
                  for side in (2, 1)]
        total = sum(widths) + probe.SCORE_SECTION_GAP
        start = (SCREEN_W - total) // 2
        probe._draw_side_score(2, start, 33, draw=True)
        probe._draw_side_score(1, start + widths[0] + probe.SCORE_SECTION_GAP,
                               33, draw=True)
        xs = [x for x in range(SCREEN_W) for y in range(20, 46)
              if canvas.get_at((x, y))[3] > 100]
        centres.append((min(xs) + max(xs)) / 2)

    check('блоки счёта стоят по центру панели',
          all(abs(centre - SCREEN_W / 2) <= 2 for centre in centres),
          'центры: %s, панель %d' % (centres, SCREEN_W / 2))
    check('место счёта не зависит от длины чисел',
          abs(centres[0] - centres[1]) <= 1,
          'центры: %s' % (centres,))
    check('между сторонами зазор больше внутреннего',
          probe.SCORE_SECTION_GAP > probe.SCORE_ITEM_GAP * 2,
          'зазор %d против %d'
          % (probe.SCORE_SECTION_GAP, probe.SCORE_ITEM_GAP))

    # --- наведение не пишет подсказку о влиянии ---
    start_game(game, 'S')
    from hexawar.core.hexgrid import neighbors as hex_neighbors
    for cell in hex_neighbors(3, 3):
        game.tilemap.set_owner(cell[0], cell[1], 2)
    game.refresh_influence()
    game.renderer.draw()
    cx, cy = screen_of(game, 3, 3)
    move(game, (int(cx), int(cy)))
    check('наведение не засоряет строку подсказкой о влиянии',
          game.hud.hint == '', 'подсказка: %r' % game.hud.hint)

    # А вот ошибка хода показана быть обязана: иначе клик «не срабатывает»
    # без объяснений.
    occupied = hex_neighbors(3, 3)[0]
    game.session.current = game.human_side
    game._human_move(*occupied)
    check('запрещённый ход объясняет причину', game.hud.hint != '',
          'подсказка: %r' % game.hud.hint)

    # --- размеры карты и отсутствие зума ---
    for size, cols in (('S', 9), ('M', 14), ('L', 19)):
        game.new_game(size)
        check('поле размера %s' % size, game.tilemap.cols == cols,
              '%d столбцов' % game.tilemap.cols)

    game.new_game('M')
    check('масштаб всегда единица', game.camera.zoom == 1.0,
          'зум %s' % game.camera.zoom)

    # Колесо больше не масштабирует: размер гекса задан геометрией карты.
    game.handle_event(pg.event.Event(pg.MOUSEWHEEL, x=0, y=1))
    check('колесо не меняет масштаб', game.camera.zoom == 1.0)

    # --- курсор над панелью ---
    game.new_game('S')
    move(game, (700, 20))
    check('курсор над панелью не подсвечивает карту',
          game.mapview.hover is None)
    cx, cy = screen_of(game, 4, 4)
    move(game, (int(cx), int(cy)))
    check('курсор над картой подсвечивает клетку',
          game.mapview.hover == (4, 4), 'hover=%s' % (game.mapview.hover,))

    # Клик по пустому месту шапки не должен ставить гекс под ней.
    click(game, (1350, 20))
    check('клик по шапке не ставит гекс', game.tilemap.counts()[2] == 0,
          str(game.tilemap.counts()))

    # --- конец партии и экран итогов ---
    # Лимит в один ход на каждого: после хода белых ход переходит чёрным,
    # после их хода партия обязана закрыться.
    from hexawar.core.session import Session
    game.session = Session(game.tilemap, limit=1)
    game.session.play(4, 4)
    game._after_turn()
    game.session.play(5, 4)
    game._after_turn()
    check('при исчерпанном лимите партия кончается', game.session.over)
    check('экран итогов показан', game.result_screen.visible)
    game.renderer.draw()

    result_buttons = [game.result_screen.button]
    click(game, result_buttons[0].rect.center)
    check('кнопка новой партии на итогах открывает выбор размера',
          game.start_screen.visible and not game.result_screen.visible)

    # --- игра за чёрных: компьютер ходит первым ---
    game.new_game('S', human_side=1)
    check('выбрана чёрная сторона', game.human_side == 1)
    check('компьютер играет белыми', game.computer_side == 2)
    check('первым ходит компьютер', game.session.current == 2)
    check('таймер компьютера взведён', game._ai_delay > 0)
    game._tick_ai(AI_DELAY_MS + 1)
    check('компьютер сделал первый ход', game.session.moves[2] == 1,
          str(game.session.moves))
    check('ход перешёл человеку', game.session.current == 1)

    from hexawar.core import rules as game_rules
    available = game_rules.available_moves(game.tilemap, 1)
    game._human_move(*available[0])
    check('человек чёрными сделал ход', game.session.moves[1] == 1,
          str(game.session.moves))

    # --- Esc ---
    game.new_game('S')
    key(game, pg.K_ESCAPE)
    check('Esc на карте закрывает игру', not game.running)

    pg.quit()

    print()
    if failures:
        print('Провалено: %d' % len(failures))
        return 1
    print('Все проверки пройдены')
    return 0


if __name__ == '__main__':
    sys.exit(main())
