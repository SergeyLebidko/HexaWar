"""Компьютерный соперник: жадный выбор хода с оценкой прогресса контроля.

Стратегия нарочно простая, но не совсем слепая. Перебирать все доступные
клетки и брать лучший ход — обычная жадность; беда в том, что каждое
поставленное очко стоит одно очко, поэтому по чистому счёту все ходы на
пустом поле равны, и ИИ ставил бы гексы куда попало.

Поэтому оценка хода складывается из двух частей:

* **счёт** — разница очков в свою пользу сразу после хода (свои гексы,
  контроль, снятие чужих);
* **прогресс контроля** — насколько ход приближает контроль над соседними
  пустыми клетками. Вклад растёт к порогу контроля нелинейно: клетка с
  влиянием 3 почти готова, с влиянием 1 — только начата.

Без второй части ИИ застраивал бы строки по порядку обхода: первый ход
действительно безразличен, но уже второй должен тяготеть к первому, иначе
фигура не складывается и контроля не возникает.
"""
from hexawar.core import scoring
from hexawar.core.influence import (BLACK, CONTROL_THRESHOLD, WHITE,
                                    influence_map)
from hexawar.core.rules import apply_placement, available_moves, tiles_of

# Вес прогресса контроля относительно реального очка. 0.35 хватает, чтобы
# ИИ собирал фигуры, но он не жертвует очками ради туманного потенциала.
POTENTIAL_WEIGHT = 0.35


def _clone(tilemap):
    """Копия карты с владельцами клеток.

    Здесь достаточно создать новый TileMap и переписать владельцев —
    это заметно быстрее глубокой копии при переборе десятков ходов.
    """
    from hexawar.core.tilemap import TileMap
    clone = TileMap(tilemap.cols, tilemap.rows)
    for row, tiles in enumerate(tilemap.tiles):
        for col, tile in enumerate(tiles):
            if tile.owner:
                clone.tiles[row][col].owner = tile.owner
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


def evaluate_move(tilemap, col, row, owner):
    """Оценка одного хода. Считается на копии: ход может снять чужие гексы."""
    enemy = WHITE if owner == BLACK else BLACK
    clone = _clone(tilemap)
    before_influence = influence_map(tiles_of(clone), clone.cols, clone.rows)
    before = (_score_with(before_influence, clone, owner)
              - _score_with(before_influence, clone, enemy)
              + POTENTIAL_WEIGHT * control_progress(before_influence, clone,
                                                    owner))

    report = apply_placement(clone, col, row, owner)
    if not report.ok:
        return None

    after_influence = report.influence
    after = (_score_with(after_influence, clone, owner)
             - _score_with(after_influence, clone, enemy)
             + POTENTIAL_WEIGHT * control_progress(after_influence, clone,
                                                   owner))
    return after - before


def choose_move(tilemap, owner):
    """Лучший ход для игрока или None, если ходить некуда.

    При равной оценке берётся первый по порядку обхода: поле обходится
    построчно, поэтому ход предсказуем и тесты стабильны.
    """
    moves = available_moves(tilemap, owner)
    if not moves:
        return None

    enemy = WHITE if owner == BLACK else BLACK
    before_influence = influence_map(tiles_of(tilemap), tilemap.cols,
                                     tilemap.rows)
    before = (_score_with(before_influence, tilemap, owner)
              - _score_with(before_influence, tilemap, enemy)
              + POTENTIAL_WEIGHT * control_progress(before_influence, tilemap,
                                                    owner))

    best = None
    best_gain = None
    for col, row in moves:
        clone = _clone(tilemap)
        report = apply_placement(clone, col, row, owner)
        if not report.ok:
            continue
        influence = report.influence
        after = (_score_with(influence, clone, owner)
                 - _score_with(influence, clone, enemy)
                 + POTENTIAL_WEIGHT * control_progress(influence, clone, owner))
        gain = after - before
        if best_gain is None or gain > best_gain:
            best = (col, row)
            best_gain = gain
    return best


def best_gain(tilemap, owner):
    """Оценка лучшего хода — нужна тестам и будущей настройке сложности."""
    moves = available_moves(tilemap, owner)
    gains = [evaluate_move(tilemap, col, row, owner) for col, row in moves]
    gains = [gain for gain in gains if gain is not None]
    return max(gains) if gains else None
