"""Доска редактора: гексагон, состояние силы и попадание мышью.

Модуль самостоятельный: ни pygame, ни пакета hexawar. Редактор должен быть
полностью отделён от игры, чтобы его удаление ничего не ломало, — поэтому
геометрия гекса здесь своя, короткая.
"""
from math import cos, pi, sin

# Смещения соседей в axial-координатах: тот же порядок, что в игре.
DIRECTIONS = [
    (1, 0), (1, -1), (0, -1),
    (-1, 0), (-1, 1), (0, 1),
]

# Пределы силы: 0 — клетка не закрашена, 1 и 2 — влияние.
MAX_POWER = 2


def hex_distance(dq, dr):
    """Расстояние от центра до клетки (dq, dr) в гексах."""
    return max(abs(dq), abs(dr), abs(dq + dr))


def board_cells(radius):
    """Все клетки доски: ``[(dq, dr), ...]`` без центра.

    Порядок — построчно, слева направо: по нему доска обходится при
    отрисовке, и он же даёт устойчивый список для сохранения.
    """
    cells = []
    for dr in range(-radius, radius + 1):
        for dq in range(-radius, radius + 1):
            if hex_distance(dq, dr) <= radius and (dq, dr) != (0, 0):
                cells.append((dq, dr))
    return cells


def hexagon_points(cx, cy, size):
    """Шесть вершин pointy-top гекса по часовой стрелке, начиная с верхней.

    size — радиус описанной окружности: расстояние от центра до вершины.
    """
    points = []
    alpha = pi / 2
    for _ in range(6):
        points.append((cx + size * cos(alpha), cy - size * sin(alpha)))
        alpha -= pi / 3
    return points


def axial_to_pixel(dq, dr, size):
    """Смещение центра клетки от центра доски в пикселях.

    Pointy-top: шаг по X — sqrt(3)/2 на единицу axial q, по Y — 1.5 на
    единицу r. Коэффициент sqrt(3) берётся из той же формулы, что в игре,
    поэтому доска выглядит как настоящее поле, только крупнее.
    """
    x = (3 ** 0.5) * size * (dq + dr / 2.0)
    y = 1.5 * size * dr
    return x, y


class Board:
    """Состояние доски: сила в каждой клетке.

    Центр хранится отдельно и всегда нулевой: фигура на себя не влияет.
    """

    def __init__(self, radius=10):
        self.radius = radius
        self.cells = board_cells(radius)
        self._cell_set = set(self.cells)
        self.power = {}

    def in_board(self, dq, dr):
        return (dq, dr) in self._cell_set

    def get(self, dq, dr):
        return self.power.get((dq, dr), 0)

    def set(self, dq, dr, value):
        """Ставит силу в клетке. Центр и клетки вне доски игнорируются."""
        if not self.in_board(dq, dr):
            return False
        if value <= 0:
            return self.power.pop((dq, dr), None) is not None
        if value == self.get(dq, dr):
            return False
        self.power[(dq, dr)] = min(value, MAX_POWER)
        return True

    def cycle(self, dq, dr):
        """Следующая сила по клику: 0 -> 1 -> 2 -> 0."""
        return self.set(dq, dr, (self.get(dq, dr) + 1) % (MAX_POWER + 1))

    def clear(self):
        self.power.clear()

    def is_empty(self):
        return not self.power

    @property
    def total(self):
        return sum(self.power.values())

    def drawing_brush(self, dq, dr):
        """Значение, которым красит протяжка, начатая в этой клетке.

        Пустая клетка начинает с единицы, закрашенная продолжает тем же
        значением, что уже стоит: так протяжка не «перескакивает» через 2.
        """
        return self.get(dq, dr) or 1

    def payload(self):
        """Данные для JSON: клетки в устойчивом порядке."""
        return [{'dq': dq, 'dr': dr, 'power': self.power[(dq, dr)]}
                for dq, dr in sorted(self.power, key=lambda c: (c[1], c[0]))]
