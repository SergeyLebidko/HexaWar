"""Математика гексагональной сетки.

Модуль не знает ни про pygame, ни про карту: только координаты и формулы,
поэтому его можно проверять тестами без окна.

Используются две системы координат:

* offset (col, row) — как карта лежит на экране. Ряды идут подряд, нечётные
  сдвинуты вправо на полгекса (раскладка odd-r). Удобна для хранения поля:
  двумерный список без дырок.
* axial (q, r) — удобна для логики. В ней соседние гексы — это шесть
  фиксированных смещений, а расстояние считается простой формулой.

Гексы pointy-top (вершина вверх), как в Hexagon: форма спрайтов совпадает,
поэтому карта выглядит так же, как поле старой игры.
"""
from math import sqrt

# Шесть направлений в axial-координатах. Порядок соответствует сторонам
# pointy-top гекса, начиная с востока и дальше по часовой стрелке.
DIRECTIONS = [
    (1, 0), (1, -1), (0, -1),
    (-1, 0), (-1, 1), (0, 1),
]


def offset_to_axial(col, row):
    """Переводит offset (col, row) в axial (q, r) для раскладки odd-r."""
    q = col - (row - (row & 1)) // 2
    return q, row


def axial_to_offset(q, r):
    """Переводит axial (q, r) в offset (col, row) для раскладки odd-r."""
    col = q + (r - (r & 1)) // 2
    return col, r


def axial_to_cube(q, r):
    """Третья координата куба. В кубе x + y + z = 0."""
    return q, -q - r, r


def cube_distance(q1, r1, q2, r2):
    """Расстояние в гексах между двумя клетками по кубической метрике."""
    x1, y1, z1 = axial_to_cube(q1, r1)
    x2, y2, z2 = axial_to_cube(q2, r2)
    return max(abs(x1 - x2), abs(y1 - y2), abs(z1 - z2))


def distance(a, b):
    """Расстояние между двумя offset-клетками (col, row)."""
    aq, ar = offset_to_axial(*a)
    bq, br = offset_to_axial(*b)
    return cube_distance(aq, ar, bq, br)


def neighbors(col, row):
    """Шесть соседей клетки в offset-координатах."""
    q, r = offset_to_axial(col, row)
    result = []
    for dq, dr in DIRECTIONS:
        result.append(axial_to_offset(q + dq, r + dr))
    return result


def neighbors_in_bounds(col, row, cols, rows):
    """Соседи, лежащие внутри прямоугольной карты."""
    return [(c, r) for c, r in neighbors(col, row)
            if 0 <= c < cols and 0 <= r < rows]


def ring(center, radius):
    """Все клетки на расстоянии ровно radius от центра.

    Обход начинается в углу кольца и идёт по шести его сторонам, поэтому
    каждая клетка попадает в результат ровно один раз. Угол — это центр,
    сдвинутый на radius в направлении пятого соседа; дальше стороны
    проходятся по кругу теми же шестью направлениями.
    """
    if radius <= 0:
        return [center]
    cq, cr = offset_to_axial(*center)
    dq, dr = DIRECTIONS[4]
    q, r = cq + dq * radius, cr + dr * radius

    result = []
    for dq, dr in DIRECTIONS:
        for _ in range(radius):
            result.append(axial_to_offset(q, r))
            q += dq
            r += dr
    return result


def spiral(center, radius):
    """Центр и все кольца вокруг него до указанного радиуса включительно."""
    result = [center]
    for step in range(1, radius + 1):
        result.extend(ring(center, step))
    return result


def line(a, b):
    """Клетки на прямой между двумя гексами (линейная интерполяция в кубе).

    Нужна для прямых выстрелов и проверки видимости. Возвращает список
    начиная с a и заканчивая b.
    """
    aq, ar = offset_to_axial(*a)
    bq, br = offset_to_axial(*b)
    ax, ay, az = axial_to_cube(aq, ar)
    bx, by, bz = axial_to_cube(bq, br)

    n = max(abs(bx - ax), abs(by - ay), abs(bz - az))
    if n == 0:
        return [a]

    result = []
    for i in range(n + 1):
        t = i / n
        # Кубическое округление: округляем все три оси и правим ту, где
        # ошибка больше, чтобы координаты снова дали сумму ноль.
        x, y, z = ax + (bx - ax) * t, ay + (by - ay) * t, az + (bz - az) * t
        rx, ry, rz = round(x), round(y), round(z)
        dx, dy, dz = abs(rx - x), abs(ry - y), abs(rz - z)
        if dx > dy and dx > dz:
            rx = -ry - rz
        elif dy > dz:
            ry = -rx - rz
        else:
            rz = -rx - ry
        result.append(axial_to_offset(rx, rz))
    return result


def axial_to_pixel(q, r, radius):
    """Центр гекса в пикселях для pointy-top раскладки."""
    x = sqrt(3) * radius * (q + r / 2)
    y = 1.5 * radius * r
    return x, y


def pixel_to_axial(x, y, radius):
    """Ближайший гекс к точке, в axial-координатах."""
    q = (sqrt(3) / 3 * x - y / 3) / radius
    r = (2 / 3 * y) / radius
    return _cube_round(q, r)


def _cube_round(q, r):
    """Округление дробных axial-координат до ближайшего гекса."""
    x, y, z = q, -q - r, r
    rx, ry, rz = round(x), round(y), round(z)
    dx, dy, dz = abs(rx - x), abs(ry - y), abs(rz - z)
    if dx > dy and dx > dz:
        rx = -ry - rz
    elif dy > dz:
        ry = -rx - rz
    else:
        rz = -rx - ry
    return rx, rz


def offset_to_pixel(col, row, radius):
    """Центр клетки в пикселях по offset-координатам."""
    return axial_to_pixel(*offset_to_axial(col, row), radius)


def pixel_to_offset(x, y, radius):
    """Ближайшая клетка к точке в offset-координатах."""
    q, r = pixel_to_axial(x, y, radius)
    return axial_to_offset(q, r)
