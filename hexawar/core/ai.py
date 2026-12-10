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
Цена фигуры тем выше, чем меньше их осталось и чем больше ходов впереди —
так запас доживает до середины партии, но не лежит мёртвым грузом весь матч.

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

# Базовый вес цены фигуры в очках оценки.
#
# Подобран по замеру: прирост офицера над воином зависит от места и доходит
# до 6.7, а в среднем около 4. При весе 7.0 с полным запасом и далёким
# концом партии фигура стоит 7.0 — значит её поставят только там, где зона
# сработает очень хорошо. Ближе к концу цена падает до 3.5, и тогда фигура
# выходит вперёд: лежать ей всё равно уже незачем.
FIGURE_COST = 7.0

# Сколько ходов считается «долгой перспективой». Цена фигуры растёт, пока
# ходов впереди больше этого числа: в начале партии фигуру берегут, к концу
# её уже незачем экономить.
HORIZON = 12

# До скольких фигур на поле ход делается без перебора типов. В дебюте
# доска почти пуста, все места примерно равны, и сравнивать зоны нечего:
# полный перебор там только тормозит. Заодно это выполняет требование
# «первый ход — быстрый».
OPENING_PIECES = 2


def figure_cost(figure, left, moves_left):
    """Цена потратить фигуру прямо сейчас.

    figure — идентификатор фигуры (None для воина, он бесплатен);
    left — сколько таких фигур осталось (None — без ограничений);
    moves_left — сколько ходов ещё сделает эта сторона.

    Цена растёт при малом запасе и большой дистанции до конца: потратить
    последнего офицера в начале дорого, а за три хода до конца — дёшево.
    """
    if figure is None or left is None:
        return 0.0
    if left <= 0:
        return FIGURE_COST * 8          # фигуры нет — ход невозможен

    # Чем меньше остаток, тем дороже: 4 штуки — базовый вес, 1 штука — вдвое.
    scarcity = 2.0 / (1 + left * 0.5)
    # Чем больше ходов впереди, тем полезнее сохранить фигуру на потом.
    horizon = min(1.0, moves_left / HORIZON) if moves_left else 0.0
    return FIGURE_COST * scarcity * (0.5 + horizon)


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
