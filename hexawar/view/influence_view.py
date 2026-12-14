"""Мелкие помощники чтения влияния для отрисовки.

Сама логика влияния живёт в ``core/influence.py``; здесь только то, что нужно
слою карты: быстро достать перевес по клетке и перечислить клетки зоны
фигуры. Отдельный модуль остался, потому что рисование границы зон убрано,
а чтение перевеса используется в mapview.
"""
from hexawar.core import figures as figures_module
from hexawar.core import hexgrid


def net_at(zones, col, row):
    """Перевес на клетке: 0, если влияния нет."""
    entry = zones.get((col, row))
    return entry.net if entry is not None else 0


def zone_cells(tilemap, cell, figure_id=None):
    """Клетки, на которые повлияет фигура, поставленная в ``cell``.

    Возвращает список пар ``(клетка, сила)`` в границах карты. Своя клетка
    в список не попадает: фигура на себя не влияет — так же, как в правилах
    (см. ``core/figures.py``).

    figure_id — None для воина. Зона воина задана в коде, остальные берутся
    из каталога ``figures``.

    Нужна отрисовке: при наведении на клетку показывается, куда ударит
    фигура. Ради этого не стоит пересчитывать всё влияние — достаточно
    смещений самой фигуры.
    """
    power = (figures_module.figure_power(figure_id) if figure_id
             else figures_module.warrior_power())
    col, row = cell
    q, r = hexgrid.offset_to_axial(col, row)
    result = []
    for (dq, dr), value in power.items():
        target = hexgrid.axial_to_offset(q + dq, r + dr)
        if tilemap.in_bounds(*target):
            result.append((target, value))
    return result
