"""Отрисовка границы контролируемых зон.

Заливку и маркеры силы рисует спрайт клетки (см. ``zone_sprite``), а вот
граница зависит от соседей, поэтому в спрайт её не запечь. Здесь она
рисуется линиями поверх карты.

Ключевое решение: обводится не каждая клетка, а **внешний периметр зоны**.
Обводка каждой клетки дала бы «пузырчатую» сетку из одинаковых кружков,
которая спорит со швами поля и не читается как одна область.
"""
import pygame as pg

from config import map_config
from hexawar.core.hexgrid import neighbors
from hexawar.core.hexshape import hexagon_points

# Цвета границы по стороне перевеса.
OUTLINE_BLACK = (128, 196, 255)
OUTLINE_WHITE = (255, 186, 120)

# Толщина линии при масштабе 1.0. Масштабируется вместе с зумом, но не
# тоньше одного пикселя — иначе на отдалении граница исчезает.
OUTLINE_WIDTH = 2.0


def net_at(zones, col, row):
    """Перевес на клетке: 0, если влияния нет."""
    entry = zones.get((col, row))
    return entry.net if entry is not None else 0


def is_controlled(zones, col, row):
    entry = zones.get((col, row))
    return entry is not None and entry.controlled


def _edge_owner(zones, cell):
    """Кто контролирует клетку: 1, 2 или 0."""
    entry = zones.get(cell)
    if entry is None or not entry.controlled:
        return 0
    return entry.leader


def _neighbour_by_edge(col, row, index, zoom, screen_center):
    """Сосед за ребром с номером index.

    Определяем по направлению от центра к середине ребра: так не нужно
    держать отдельную таблицу соответствия рёбер и сторон света, а порядок
    вершин контура остаётся единственным источником истины.
    """
    from math import hypot

    cx, cy = screen_center(col, row)
    points = hexagon_points(cx, cy, 1.0, 1.0)
    mid_x = (points[index][0] + points[(index + 1) % 6][0]) / 2
    mid_y = (points[index][1] + points[(index + 1) % 6][1]) / 2
    length = hypot(mid_x, mid_y) or 1

    best = None
    best_dot = -2
    for cell in neighbors(col, row):
        nx, ny = screen_center(*cell)
        dx, dy = nx - cx, ny - cy
        distance = hypot(dx, dy) or 1
        dot = (dx / distance) * (mid_x / length) + (dy / distance) * (mid_y / length)
        if dot > best_dot:
            best, best_dot = cell, dot
    return best


def draw_control_outline(surface, view, rect, first_col, last_col,
                         first_row, last_row):
    """Рисует внешний периметр контролируемых зон в видимой области."""
    zones = view.zones
    if not zones:
        return

    zoom = view.camera.zoom
    width = max(1, int(round(OUTLINE_WIDTH * zoom)))

    def screen_center(col, row):
        return view.screen_center(col, row)

    for row in range(first_row, last_row + 1):
        if not (0 <= row < view.tilemap.rows):
            continue
        for col in range(first_col, last_col + 1):
            if not (0 <= col < view.tilemap.cols):
                continue
            owner = _edge_owner(zones, (col, row))
            if not owner:
                continue

            cx, cy = screen_center(col, row)
            points = hexagon_points(cx, cy, map_config.radius, zoom)
            color = OUTLINE_BLACK if owner == 1 else OUTLINE_WHITE

            for index in range(6):
                other = _neighbour_by_edge(col, row, index, zoom, screen_center)
                # Ребро на периметре, если сосед не в этой же зоне: за краем
                # карты, неконтролируемый или принадлежит другой стороне.
                if other is not None and _edge_owner(zones, other) == owner:
                    continue
                start = points[index]
                end = points[(index + 1) % 6]
                if not rect.colliderect(pg.Rect(
                        min(start[0], end[0]) - width,
                        min(start[1], end[1]) - width,
                        abs(start[0] - end[0]) + width * 2,
                        abs(start[1] - end[1]) + width * 2)):
                    continue
                pg.draw.line(surface, color, start, end, width)
