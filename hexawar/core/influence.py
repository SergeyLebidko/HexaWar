"""Влияние гексов на соседние клетки.

Каждый гекс влияет на все шесть соседних клеток с силой 1. Влияния одной
фракции складываются, а итог считается разностью: влияния чёрных минус
влияния белых. Если модуль разности достигает CONTROL_THRESHOLD, клетка
считается контролируемой той стороной, в чью пользу перевес.

Модуль не знает про pygame: только координаты и числа, поэтому правила
проверяются тестами без окна.

Важное свойство модели: у клетки ровно шесть соседей, поэтому влияние одной
фракции никогда не превышает 6. Диапазон «просто влияния» (1..2) уже
диапазона контроля (3..6) — это надо учитывать при подборе визуала.
"""
from hexawar.core.hexgrid import neighbors

# Сколько нужно перевеса, чтобы клетка считалась контролируемой.
#
# Порог 3, а не 4: при четырёх клетка оказывалась под контролем слишком
# редко — за партию на средней карте таких набиралось около четверти от
# числа контролируемых при тройке. Тройка делает контроль заметной частью
# игры, а не редкой наградой. Цена решения: зона запрета шире, а гексы
# снимаются чаще.
CONTROL_THRESHOLD = 3

# Номера фракций. Пустая клетка — 0, как и в TileMap.
BLACK = 1
WHITE = 2


class Influence:
    """Влияние на одну клетку: сколько давит каждая сторона.

    Отдельный класс вместо голого кортежа: у значения есть смысл, и
    обращаться к ``net``/``controlled`` понятнее, чем к индексам.
    """

    __slots__ = ('black', 'white')

    def __init__(self, black=0, white=0):
        self.black = black
        self.white = white

    @property
    def net(self):
        """Перевес: положительный — в пользу чёрных, отрицательный — белых."""
        return self.black - self.white

    def controlled_by(self, owner):
        """Контролирует ли указанная фракция эту клетку."""
        net = self.net
        if owner == BLACK:
            return net >= CONTROL_THRESHOLD
        if owner == WHITE:
            return net <= -CONTROL_THRESHOLD
        return False

    @property
    def controlled(self):
        """Контролирует ли клетку хоть какая-то фракция."""
        return abs(self.net) >= CONTROL_THRESHOLD

    @property
    def contested(self):
        """Влияют обе стороны, но перевес недостаточен для контроля."""
        return self.black > 0 and self.white > 0 and not self.controlled

    @property
    def leader(self):
        """Кто имеет перевес: 1, 2 или 0 при равенстве."""
        net = self.net
        if net > 0:
            return BLACK
        if net < 0:
            return WHITE
        return 0

    def __eq__(self, other):
        if not isinstance(other, Influence):
            return NotImplemented
        return self.black == other.black and self.white == other.white

    def __repr__(self):
        return 'Influence(black=%d, white=%d, net=%+d)' % (
            self.black, self.white, self.net)


EMPTY = Influence()


def influence_map(tiles, cols, rows, figures=None):
    """Считает влияние на все клетки карты.

    tiles — отображение (col, row) -> владелец для занятых клеток. Принимаем
    именно его, а не TileMap: так функцию можно проверять на обычном словаре
    и переиспользовать в правилах без лишних связей.

    figures — необязательное отображение (col, row) -> тип фигуры. Если его
    нет, каждая фигура влияет как воин: сила 1 на шесть соседей. Так старые
    вызовы и тесты работают без изменений, а новый движок только добавляет
    сведения о зонах.
    """
    if figures:
        return _influence_from_figures(tiles, cols, rows, figures)

    result = {}
    for (col, row), owner in tiles.items():
        if owner not in (BLACK, WHITE):
            continue
        for cell in neighbors(col, row):
            if not (0 <= cell[0] < cols and 0 <= cell[1] < rows):
                continue
            current = result.get(cell)
            if current is None:
                current = Influence()
                result[cell] = current
            if owner == BLACK:
                current.black += 1
            else:
                current.white += 1
    return result


def _influence_from_figures(tiles, cols, rows, figures):
    """Влияние с учётом зон фигур.

    Зона фигуры — отображение смещений в axial-координатах и силы. Смещения
    заданы относительно самой фигуры, поэтому она влияет одинаково с любой
    клетки поля.
    """
    from hexawar.core import hexgrid
    from hexawar.core.figures import figure_power, warrior_power

    result = {}
    for (col, row), owner in tiles.items():
        if owner not in (BLACK, WHITE):
            continue
        figure_id = figures.get((col, row))
        power = figure_power(figure_id) if figure_id else warrior_power()
        for (dq, dr), value in power.items():
            # Смещение в axial складывается с axial-координатой фигуры.
            q, r = hexgrid.offset_to_axial(col, row)
            cell = hexgrid.axial_to_offset(q + dq, r + dr)
            if not (0 <= cell[0] < cols and 0 <= cell[1] < rows):
                continue
            current = result.get(cell)
            if current is None:
                current = Influence()
                result[cell] = current
            if owner == BLACK:
                current.black += value
            else:
                current.white += value
    return result


def influence_at(influence, cell):
    """Влияние на клетку или пустое значение, если на неё никто не влияет."""
    return influence.get(cell, EMPTY)
