"""Контур гекса.

Одна и та же функция используется и для отрисовки, и для попадания мышью,
поэтому картинка и логика не расходятся. Модуль не знает про pygame: только
математика, проверяется тестами без окна.
"""
from math import cos, hypot, pi, sin

from hexawar.settings import CORNER_ROUNDING, HEX_MARGIN

# Сколько отрезков используется для каждого скруглённого угла.
# Четыре дают достаточную гладкость при 3 px и не раздувают контур.
_ROUNDING_SEGMENTS = 4


def hexagon_points(cx, cy, radius, scale=1.0):
    """Контур pointy-top гекса со скруглёнными углами.

    Каждый угол заменяется квадратичной кривой Безье: она срезает остриё,
    оставляя края прямыми. Радиус скругления масштабируется вместе с гексом,
    поэтому при уменьшении фигуры форма не «плывёт».
    """
    r = (radius - HEX_MARGIN) * scale
    corners = []
    # Pointy-top: первый угол смотрит вверх, дальше через каждые 60 градусов.
    alpha = pi / 2
    for _ in range(6):
        corners.append((cx + r * cos(alpha), cy - r * sin(alpha)))
        alpha -= pi / 3

    rounding = CORNER_ROUNDING * scale
    if rounding <= 0:
        return corners

    points = []
    for index in range(6):
        previous = corners[index - 1]
        current = corners[index]
        following = corners[(index + 1) % 6]

        to_previous = (previous[0] - current[0], previous[1] - current[1])
        to_following = (following[0] - current[0], following[1] - current[1])
        length_previous = hypot(*to_previous)
        length_following = hypot(*to_following)

        # Скругление не должно занимать больше половины ребра, иначе соседние
        # углы начнут наезжать друг на друга.
        limit = min(length_previous, length_following) / 2 * 0.9
        radius_here = min(rounding, limit)

        start = (current[0] + to_previous[0] / length_previous * radius_here,
                 current[1] + to_previous[1] / length_previous * radius_here)
        end = (current[0] + to_following[0] / length_following * radius_here,
               current[1] + to_following[1] / length_following * radius_here)

        for step in range(_ROUNDING_SEGMENTS + 1):
            t = step / _ROUNDING_SEGMENTS
            inverse = 1 - t
            points.append((
                inverse ** 2 * start[0] + 2 * inverse * t * current[0] + t ** 2 * end[0],
                inverse ** 2 * start[1] + 2 * inverse * t * current[1] + t ** 2 * end[1],
            ))
    return points


def point_in_polygon(x, y, points):
    """Проверка попадания точки в выпуклый многоугольник.

    Гекс выпуклый, поэтому достаточно проверить, что точка лежит по одну
    сторону от каждого ребра, что и центр. Рёбра, на которых точка оказалась
    ровно на прямой, пропускаются: продолжение ребра уходит далеко за
    пределы фигуры, и решать должен другой край.
    """
    cx = sum(px for px, _ in points) / len(points)
    cy = sum(py for _, py in points) / len(points)
    for index in range(len(points)):
        x1, y1 = points[index]
        x2, y2 = points[(index + 1) % len(points)]
        # Знак векторного произведения: с какой стороны от ребра лежит точка.
        side = (x2 - x1) * (y - y1) - (y2 - y1) * (x - x1)
        center_side = (x2 - x1) * (cy - y1) - (y2 - y1) * (cx - x1)
        if side == 0 or center_side == 0:
            continue
        if (side > 0) != (center_side > 0):
            return False
    return True
