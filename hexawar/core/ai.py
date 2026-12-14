"""Компьютерный соперник: выбор хода с оценкой прогресса контроля.

Перебирать все доступные клетки и брать лучший ход — обычная жадность; беда
в том, что каждое поставленное очко стоит одно очко, поэтому по чистому счёту
все ходы на пустом поле равны, и ИИ ставил бы гексы куда попало.

Поэтому оценка хода складывается из трёх частей:

* **счёт** — разница очков в свою пользу сразу после хода (свои гексы,
  контроль, снятие чужих);
* **прогресс контроля** — насколько ход приближает контроль над соседними
  пустыми клетками. Вклад растёт к порогу контроля нелинейно: клетка с
  влиянием 3 почти готова, с влиянием 1 — только начата;
* **цена фигуры** — сколько «стоит» потратить редкую фигуру сейчас.

Без второй части ИИ застраивал бы строки по порядку обхода: первый ход
действительно безразличен, но уже второй должен тяготеть к первому, иначе
фигура не складывается и контроля не возникает.

Без третьей части ИИ тратил бы сильные фигуры в первые же ходы: офицер даёт
почти вдвое больше оценки, чем воин, и жадный выбор всегда предпочтёт его.
Цена фигуры считается как «сколько ходов ещё приходится на одну фигуру»: пока
их много, запас берут по одному и только на хорошие места, а к концу партии
цена падает сама, и фигуры выходят без отдельного условия. Так у каждой
фигуры — включая те, что даются по одной на партию — есть шанс попасть на
поле, а не проиграть воину всегда.

Среди равноценных ходов выбор случайный. Поле симметрично, и на первом
ходу десятки клеток дают ровно одну и ту же оценку; если брать первую по
обходу, партия каждый раз начиналась бы с одной и той же клетки.
Случайность здесь ничего не портит: она работает только внутри набора
ходов с лучшей оценкой, поэтому качество игры остаётся прежним.
"""
import random

from hexawar.core import scoring
from hexawar.core.influence import BLACK, CONTROL_THRESHOLD, WHITE
from hexawar.core.rules import (apply_placement, available_moves,
                                influence_of, tiles_of)

# Вес прогресса контроля относительно реального очка. 0.35 хватает, чтобы
# ИИ собирал фигуры, но он не жертвует очками ради туманного потенциала.
POTENTIAL_WEIGHT = 0.35

# Насколько оценки должны совпасть, чтобы ходы считались равноценными.
# Строгого равенства мало: у симметричных клеток числа совпадают, но
# накопленная ошибка сложения может дать расхождение в последнем разряде.
SAME_GAIN = 1e-9

# Базовый вес цены фигуры.
#
# Цена считается как «сколько ходов приходится на одну фигуру», умноженное
# на этот вес. При весе 0.25 фигура с тридцатью ходами на счету стоит 7.5
# очков — её ставят только там, где зона сработает заметно лучше воина.
# К концу партии ходов на фигуру остаётся мало, цена падает, и запас
# выходит на поле сам.
FIGURE_COST = 0.25

# До скольких фигур на поле ход делается без перебора типов. В дебюте
# доска почти пуста, все места примерно равны, и сравнивать зоны нечего:
# полный перебор там только тормозит. Заодно это выполняет требование
# «первый ход — быстрый».
OPENING_PIECES = 2


def figure_cost(figure, left, moves_left):
    """Цена потратить фигуру прямо сейчас, в очках оценки.

    figure — идентификатор фигуры (None для воина, он бесплатен);
    left — сколько таких фигур осталось (None — без ограничений);
    moves_left — сколько ходов ещё сделает эта сторона.

    Считается «сколько ходов приходится на одну фигуру»: 30 ходов и один
    офицер — это 30, четыре офицера — 7.5. Пока ходов на фигуру много, её
    берегут: есть время выждать место, где зона сработает лучше. К концу
    партии это число падает само, и фигуры выходят без отдельного условия
    «близко к концу».

    Такой счёт не знает про абсолютные остатки — только про их отношение к
    времени. Поэтому уникальная фигура перестаёт быть «самой дорогой»: у
    гаубицы одна штука и тридцать ходов, но и место ей нужно одно. Раньше
    цена считалась по остатку и у неё всегда была наибольшей, из-за чего она
    не ставилась ни разу за партию.
    """
    if figure is None or left is None:
        return 0.0
    if left <= 0:
        return FIGURE_COST * 8          # фигуры нет — ход невозможен

    # Ходов на одну фигуру. Нижняя граница — один ход: ближе к концу цена
    # не должна уходить в ноль, иначе фигуру поставят куда попало.
    turns_per_figure = max(moves_left or 0, 1) / left
    return FIGURE_COST * turns_per_figure


def _clone(tilemap):
    """Копия карты с владельцами и типами фигур.

    Здесь достаточно создать новый TileMap и переписать клетки — это
    заметно быстрее глубокой копии при переборе десятков ходов. Тип фигуры
    важен: от него зависит зона влияния, а значит и оценка хода.
    """
    from hexawar.core.tilemap import TileMap
    clone = TileMap(tilemap.cols, tilemap.rows)
    for row, tiles in enumerate(tilemap.tiles):
        for col, tile in enumerate(tiles):
            if tile.owner:
                target = clone.tiles[row][col]
                target.owner = tile.owner
                target.figure = tile.figure
    return clone


def control_progress(influence, tilemap, owner):
    """Прогресс игрока к контролю над пустыми клетками.

    Принимает готовую карту влияния: пересчитывать её на каждый вариант
    перебора слишком дорого — на большой карте это сотни миллисекунд.
    """
    total = 0.0
    for row, cells in enumerate(tilemap.tiles):
        for col, tile in enumerate(cells):
            if tile.owner:
                continue
            entry = influence.get((col, row))
            if entry is None:
                continue
            own, foe = ((entry.black, entry.white) if owner == BLACK
                        else (entry.white, entry.black))
            net = own - foe
            if net <= 0:
                continue
            # Квадратичный рост: разница между влиянием 3 и 4 важнее, чем
            # между 1 и 2 — именно там клетка становится полезной.
            level = min(net, CONTROL_THRESHOLD) / CONTROL_THRESHOLD
            total += level * level
    return total


def _score_with(influence, tilemap, owner):
    """Итоговые очки игрока через готовую карту влияния.

    Берётся только сумма: ИИ сравнивает варианты одним числом, разбивка
    на гексы и звёзды ему не нужна.
    """
    return scoring.score_with(tilemap, influence, owner).total


def evaluate_move(tilemap, col, row, owner, figure=None):
    """Оценка одного хода. Считается на копии: ход может снять чужие гексы."""
    enemy = WHITE if owner == BLACK else BLACK
    clone = _clone(tilemap)
    before_influence = influence_of(clone)
    before = (_score_with(before_influence, clone, owner)
              - _score_with(before_influence, clone, enemy)
              + POTENTIAL_WEIGHT * control_progress(before_influence, clone,
                                                    owner))

    report = apply_placement(clone, col, row, owner, figure)
    if not report.ok:
        return None

    after_influence = report.influence
    after = (_score_with(after_influence, clone, owner)
             - _score_with(after_influence, clone, enemy)
             + POTENTIAL_WEIGHT * control_progress(after_influence, clone,
                                                   owner))
    return after - before


def choose_turn(tilemap, owner, figures=None, left=None, moves_left=None,
                rng=None):
    """Лучший ход с выбором фигуры. Возвращает ``(клетка, фигура)``.

    figures — доступные типы фигур в порядке предпочтения при равенстве;
    left — отображение ``фигура -> остаток`` (None означает «без лимита»);
    moves_left — сколько ходов ещё сделает эта сторона, для оценки редкости.

    Перебираются все пары «фигура × клетка»: у фигур разные зоны, поэтому
    лучшая клетка для воина не обязательно лучшая для пулемёта.

    На первом ходу, когда поле пустое, перебор фигур бессмыслен: все клетки
    симметричны, и любая фигура даёт одинаковый прирост. Тогда ставится
    воин — это и быстрее (первый ход не должен ждать), и правильнее: сильную
    фигуру лучше сохранить для места, где её зона сработает.
    """
    moves = available_moves(tilemap, owner)
    if not moves:
        return None

    figures = list(figures or [None])
    if None not in figures:
        figures.insert(0, None)

    # Быстрый путь для дебюта: пока на поле почти пусто, все места равны и
    # сравнивать зоны нечего — перебор типов только тормозит.
    if _is_empty(tilemap) or _piece_count(tilemap) <= OPENING_PIECES:
        return (rng or random).choice(moves), None

    enemy = WHITE if owner == BLACK else BLACK
    before_influence = influence_of(tilemap)
    before = (_score_with(before_influence, tilemap, owner)
              - _score_with(before_influence, tilemap, enemy)
              + POTENTIAL_WEIGHT * control_progress(before_influence, tilemap,
                                                    owner))

    gains = []
    for figure in figures:
        left_for = None if left is None else left.get(figure)
        if figure is not None and left_for is not None and left_for <= 0:
            continue
        cost = figure_cost(figure, left_for, moves_left)
        for col, row in moves:
            clone = _clone(tilemap)
            report = apply_placement(clone, col, row, owner, figure,
                                     influence=before_influence)
            if not report.ok:
                continue
            influence = report.influence
            after = (_score_with(influence, clone, owner)
                     - _score_with(influence, clone, enemy)
                     + POTENTIAL_WEIGHT * control_progress(influence, clone,
                                                           owner))
            gains.append(((col, row), figure, after - before - cost))

    if not gains:
        return None
    best_gain = max(gain for _, _, gain in gains)
    best = [entry for entry in gains if best_gain - entry[2] <= SAME_GAIN]
    cell, figure, _ = (rng or random).choice(best)
    return cell, figure


def _is_empty(tilemap):
    """На поле нет ни одной занятой клетки."""
    return _piece_count(tilemap) == 0


def _piece_count(tilemap):
    """Сколько фигур стоит на поле."""
    count = 0
    for row in tilemap.tiles:
        for tile in row:
            if tile.owner:
                count += 1
    return count


def choose_move(tilemap, owner, rng=None, figure=None):
    """Лучшая клетка для заданной фигуры.

    Оставлена для тестов и для случаев, когда тип уже выбран (например,
    подсказка игроку). Полный выбор хода с типом — ``choose_turn``.
    """
    moves = available_moves(tilemap, owner)
    if not moves:
        return None

    enemy = WHITE if owner == BLACK else BLACK
    before_influence = influence_of(tilemap)
    before = (_score_with(before_influence, tilemap, owner)
              - _score_with(before_influence, tilemap, enemy)
              + POTENTIAL_WEIGHT * control_progress(before_influence, tilemap,
                                                    owner))

    gains = []
    for col, row in moves:
        clone = _clone(tilemap)
        report = apply_placement(clone, col, row, owner, figure,
                                 influence=before_influence)
        if not report.ok:
            continue
        influence = report.influence
        after = (_score_with(influence, clone, owner)
                 - _score_with(influence, clone, enemy)
                 + POTENTIAL_WEIGHT * control_progress(influence, clone, owner))
        gains.append(((col, row), after - before))

    if not gains:
        return None
    best_gain = max(gain for _, gain in gains)
    # Равноценными считаем ходы, у которых оценка совпала в пределах
    # допуска: у симметричных клеток числа равны, но сложение дробных
    # величин может дать расхождение в последнем разряде.
    best_moves = [cell for cell, gain in gains
                  if best_gain - gain <= SAME_GAIN]
    if len(best_moves) == 1:
        return best_moves[0]
    return (rng or random).choice(best_moves)


def best_gain(tilemap, owner, figure=None):
    """Оценка лучшего хода — нужна тестам и будущей настройке сложности."""
    moves = available_moves(tilemap, owner)
    gains = [evaluate_move(tilemap, col, row, owner, figure)
             for col, row in moves]
    gains = [gain for gain in gains if gain is not None]
    return max(gains) if gains else None
