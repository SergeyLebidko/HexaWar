"""Правила влияния: где можно ставить фигуру и кого снимать.

Правила вынесены из отрисовки и из TileMap: карта хранит владельцев и типы
фигур, а всё, что зависит от влияния, решается здесь. Так логика
проверяется тестами без окна, а игрок и ИИ ходят одним и тем же кодом.

Модель:

* каждая фигура влияет по своей зоне: у воина это сила 1 на шесть соседей,
  у офицера — сила 2 на те же шесть клеток, у пулемёта — три луча по пять;
* перевес стороны — сумма её влияний минус влияния противника;
* перевес 3 и больше означает контроль;
* на контролируемую противником клетку ставить нельзя;
* вражеский гекс на клетке, которую контролируют (перевес ≥ 3), снимается.
"""
from hexawar.core.influence import BLACK, WHITE, influence_map


def tiles_of(tilemap):
    """Отображение (col, row) -> владелец для всех занятых клеток."""
    result = {}
    for row, tiles in enumerate(tilemap.tiles):
        for col, tile in enumerate(tiles):
            if tile.owner:
                result[(col, row)] = tile.owner
    return result


def figures_of(tilemap):
    """Отображение (col, row) -> тип фигуры.

    Включены только клетки с необычной фигурой: воин не записывается, потому
    что None означает именно его. Так карта влияния не пересчитывает лишнее.
    """
    result = {}
    for row, tiles in enumerate(tilemap.tiles):
        for col, tile in enumerate(tiles):
            if tile.owner and tile.figure:
                result[(col, row)] = tile.figure
    return result


def influence_of(tilemap):
    """Карта влияния для текущего положения на поле.

    Единая точка: и правила, и счёт должны считать влияние одинаково, иначе
    контроль в подсказке разойдётся с контролем при снятии гексов.
    """
    return influence_map(tiles_of(tilemap), tilemap.cols, tilemap.rows,
                         figures_of(tilemap))


def can_place(tilemap, col, row, owner, influence=None):
    """Можно ли поставить гекс указанной фракции в клетку.

    Возвращает (можно, причина). Причина — короткая строка для панели:
    игрок должен понимать, почему клик не сработал.
    """
    tile = tilemap.tile(col, row)
    if tile is None:
        return False, 'за пределами карты'
    if tile.owner == owner:
        return False, 'клетка уже занята'
    if tile.owner:
        return False, 'клетка занята противником'

    if influence is None:
        influence = influence_of(tilemap)
    current = influence.get((col, row))
    if current is not None and current.controlled_by(_enemy(owner)):
        return False, 'клетка под контролем противника'
    return True, ''


def _enemy(owner):
    return WHITE if owner == BLACK else BLACK


def available_moves(tilemap, owner):
    """Все клетки, куда игрок может поставить гекс.

    Список нужен и правилам (если он пуст — ход пропускается), и ИИ, который
    перебирает варианты. Влияние считается один раз на всё поле: при простом
    переборе через can_place оно пересчитывалось бы на каждую клетку.
    """
    influence = influence_of(tilemap)
    enemy = _enemy(owner)
    moves = []
    for row, tiles in enumerate(tilemap.tiles):
        for col, tile in enumerate(tiles):
            if tile.owner:
                continue
            current = influence.get((col, row))
            if current is not None and current.controlled_by(enemy):
                continue
            moves.append((col, row))
    return moves


def has_moves(tilemap, owner):
    """Есть ли у игрока хоть один ход. Дешевле, чем строить весь список."""
    influence = influence_of(tilemap)
    enemy = _enemy(owner)
    for row, tiles in enumerate(tilemap.tiles):
        for col, tile in enumerate(tiles):
            if tile.owner:
                continue
            current = influence.get((col, row))
            if current is None or not current.controlled_by(enemy):
                return True
    return False


class Report:
    """Что изменилось после попытки постановки.

    Список изменённых клеток нужен отрисовке, а снятые и причина — панели:
    по ним видно, что произошло, без повторного разбора карты.

    influence — карта влияния уже после хода. Передаётся, чтобы вызывающий
    код не пересчитывал её заново: ИИ оценивает десятки ходов подряд, и
    каждый пересчёт обходил бы всё поле.
    """

    __slots__ = ('placed', 'removed', 'reason', 'changed', 'influence')

    def __init__(self, placed=None, removed=None, reason='', changed=None,
                 influence=None):
        self.placed = placed
        self.removed = removed or []
        self.reason = reason
        self.changed = changed or []
        self.influence = influence

    @property
    def ok(self):
        return self.placed is not None

    def __repr__(self):
        return 'Report(placed=%s, removed=%s, reason=%r)' % (
            self.placed, self.removed, self.reason)


def _affected(tilemap, cells):
    """Клетки, у которых могло измениться влияние: сами и все их соседи."""
    from hexawar.core.hexgrid import neighbors
    result = set()
    for cell in cells:
        result.add(cell)
        for near in neighbors(*cell):
            if tilemap.in_bounds(*near):
                result.add(near)
    return result


def apply_placement(tilemap, col, row, owner, figure=None, influence=None):
    """Ставит фигуру по правилам и возвращает отчёт.

    figure — тип фигуры или None для воина.
    influence — заранее посчитанная карта влияния. Передаётся, чтобы не
    пересчитывать её дважды: ИИ оценивает сотни ходов на одном поле.

    Если постановка запрещена, карта не меняется и в отчёте лежит причина.

    Снятие вражеских гексов повторяется, пока что-то снимается. Одного
    прохода недостаточно: снятый гекс переставал поддерживать своих соседей,
    и те могли попасть под контроль уже после проверки. Из-за этого на поле
    оставался чужой гекс на клетке, которую противник контролирует.
    Новые снятия при этом только уменьшают влияние снимаемой стороны, так
    что цикл сходится: каждая итерация убирает хотя бы один гекс.

    Карта влияния после хода возвращается в отчёте: её всё равно пришлось
    посчитать, а вызывающему коду (ИИ, счёт) она нужна почти всегда.
    """
    allowed, reason = can_place(tilemap, col, row, owner,
                               influence=influence)
    if not allowed:
        return Report(reason=reason)

    tilemap.set_owner(col, row, owner, figure)
    placed = (col, row)

    # Снимаем попавших под контроль; после каждого снятия влияние меняется,
    # поэтому проверка повторяется, пока есть что снимать. Первый пересчёт
    # обязателен: переданная карта не знает о только что поставленной фигуре.
    removed = []
    while True:
        influence = influence_of(tilemap)
        round_removed = []
        for (cell_col, cell_row), cell_owner in tiles_of(tilemap).items():
            if cell_owner == owner:
                continue
            current = influence.get((cell_col, cell_row))
            if current is not None and current.controlled_by(owner):
                round_removed.append((cell_col, cell_row))
        if not round_removed:
            break
        for cell_col, cell_row in round_removed:
            tilemap.set_owner(cell_col, cell_row, 0)
            removed.append((cell_col, cell_row))

    changed = sorted(_affected(tilemap, [placed] + removed))
    return Report(placed=placed, removed=removed, changed=changed,
                  influence=influence)


def describe(influence, cell):
    """Текст для подсказки: сколько давит каждая сторона и что это значит.

    Работает и для занятых клеток: игроку полезно видеть, под каким
    влиянием стоит его гекс.
    """
    entry = influence.get(cell)
    if entry is None or (entry.black == 0 and entry.white == 0):
        return 'влияния нет'
    net = entry.net
    if entry.controlled:
        state = 'контроль чёрных' if net > 0 else 'контроль белых'
    elif entry.contested:
        state = 'спор'
    else:
        state = 'влияние %s' % ('чёрных' if net > 0 else 'белых')
    return 'чёрные %d · белые %d · итог %+d — %s' % (
        entry.black, entry.white, net, state)
