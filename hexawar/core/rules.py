"""Правила влияния: где можно ставить гекс и кого снимать.

Правила вынесены из отрисовки и из TileMap: карта хранит только владельцев,
а всё, что зависит от влияния, решается здесь. Так логика проверяется
тестами без окна, а игрок и будущий ИИ ходят одним и тем же кодом.

Модель:

* гекс влияет на шесть соседних клеток с силой 1;
* перевес стороны — сумма её влияний минус влияния противника;
* перевес 4 и больше означает контроль;
* на контролируемую противником клетку ставить нельзя;
* вражеский гекс на клетке, которую контролируют (перевес ≥ 4), снимается.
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
        influence = influence_map(tiles_of(tilemap), tilemap.cols, tilemap.rows)
    current = influence.get((col, row))
    if current is not None and current.controlled_by(_enemy(owner)):
        return False, 'клетка под контролем противника'
    return True, ''


def _enemy(owner):
    return WHITE if owner == BLACK else BLACK


class Report:
    """Что изменилось после попытки постановки.

    Список изменённых клеток нужен отрисовке, а снятые и причина — панели:
    по ним видно, что произошло, без повторного разбора карты.
    """

    __slots__ = ('placed', 'removed', 'reason', 'changed')

    def __init__(self, placed=None, removed=None, reason='', changed=None):
        self.placed = placed
        self.removed = removed or []
        self.reason = reason
        self.changed = changed or []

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


def apply_placement(tilemap, col, row, owner):
    """Ставит гекс по правилам и возвращает отчёт.

    Если постановка запрещена, карта не меняется и в отчёте лежит причина.
    Снятие вражеских гексов не каскадируется: снятие уменьшает влияние
    противника, а значит не может создать нового контроля. Это свойство
    модели, и оно проверяется тестом.
    """
    allowed, reason = can_place(tilemap, col, row, owner)
    if not allowed:
        return Report(reason=reason)

    tilemap.set_owner(col, row, owner)
    placed = (col, row)

    # Пересчитываем влияние уже с новым гексом и снимаем тех, кто попал
    # под контроль. Одного прохода достаточно: снятие только ослабляет
    # противника.
    influence = influence_map(tiles_of(tilemap), tilemap.cols, tilemap.rows)
    removed = []
    for (cell_col, cell_row), cell_owner in list(tiles_of(tilemap).items()):
        if cell_owner == owner:
            continue
        current = influence.get((cell_col, cell_row))
        if current is not None and current.controlled_by(owner):
            tilemap.set_owner(cell_col, cell_row, 0)
            removed.append((cell_col, cell_row))

    changed = sorted(_affected(tilemap, [placed] + removed))
    return Report(placed=placed, removed=removed, changed=changed)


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
