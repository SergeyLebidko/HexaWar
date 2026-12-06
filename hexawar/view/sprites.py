"""Кэш готовых спрайтов гексов.

Каждый гекс рисуется один раз в отдельную поверхность (мягкая тень, градиент,
внутренняя светлая кромка, сглаженный контур) и дальше только блитится.
Отрисовка блитом дешевле, чем polygon + линии, поэтому визуальные эффекты
не только не замедляют кадр, но и ускоряют его.

Главное отличие от Hexagon: заливки бывают тёмными (чёрный игрок) и
светлыми (белый игрок), поэтому объём строится не умножением цвета, а мягким
тонированием: светлые оттенки подмешиваются к белому, тёмные — к чёрному.
Иначе чёрный гекс при любом множителе остался бы чёрным и выглядел плоским.
"""
from math import cos, pi, sin, sqrt

import pygame as pg
from pygame import gfxdraw

from config import volume, map_config
from hexawar.settings import (BORDER_WIDTH, VOLUME_DARK, VOLUME_LIGHT,
                      BEVEL_WIDTH, BEVEL_STRENGTH)
from hexawar.theme import theme
from hexawar.core.hexshape import hexagon_points
from hexawar.core.color import tint

# Направление на источник света для фаски. Свет падает сверху-слева, как и
# тень под гексами, поэтому объём и тень не спорят друг с другом.
LIGHT_X, LIGHT_Y = -0.42, -0.91

# Запас вокруг гекса под тень и свечение. Одинаков для всех состояний: если
# у разных состояний он разный, размеры картинок отличаются на нечётное число
# пикселей и при центрировании гексы смещаются друг относительно друга.
PADDING = 26

# Состояния гекса на карте.




def _hex_points(cx, cy, radius, scale=1.0):
    return hexagon_points(cx, cy, radius, scale)


def _int_points(cx, cy, radius, scale=1.0):
    return [(int(x), int(y)) for x, y in _hex_points(cx, cy, radius, scale)]


def _corner_points(cx, cy, radius, scale=1.0):
    """Контур без скруглений: грани фаски должны сходиться в настоящих углах."""
    r = (radius - 3) * scale
    points = []
    alpha = pi / 2
    for _ in range(6):
        points.append((cx + r * cos(alpha), cy - r * sin(alpha)))
        alpha -= pi / 3
    return points


def _gradient_body(size, cx, cy, radius, fill, scale=1.0):
    """Вертикальный градиент, обрезанный по форме гекса.

    "Плоский" вариант: без купола и фаски. Применяется, когда объём выключен.
    """
    body = pg.Surface((size, size), pg.SRCALPHA)
    top, bottom = tint(fill, 1.12), tint(fill, 0.88)
    for y in range(size):
        t = y / max(1, size - 1)
        color = (
            int(top[0] + (bottom[0] - top[0]) * t),
            int(top[1] + (bottom[1] - top[1]) * t),
            int(top[2] + (bottom[2] - top[2]) * t),
        )
        pg.draw.line(body, color, (0, y), (size, y))

    mask = pg.Surface((size, size), pg.SRCALPHA)
    gfxdraw.filled_polygon(mask, _int_points(cx, cy, radius, scale), (255, 255, 255, 255))
    body.blit(mask, (0, 0), special_flags=pg.BLEND_RGBA_MIN)
    return body


def _mask(size, cx, cy, radius, scale=1.0):
    """Маска по контуру гекса: ею обрезаются эффекты объёма."""
    mask = pg.Surface((size, size), pg.SRCALPHA)
    gfxdraw.filled_polygon(mask, _int_points(cx, cy, radius, scale), (255, 255, 255, 255))
    return mask


def _add_dome(layer, cx, cy, radius, scale, fill, dark, light):
    """Радиальный градиент: светлое пятно смещено к верхнему левому углу.

    Линейный градиент красит все гексы одинаково, поэтому они выглядят
    плоскими плитками. Купол даёт центру объём: блик сверху-слева, тень
    по краям.

    Градиент считается в маленькой текстуре и растягивается: рисовать
    десятки кругов в полном размере спрайта заметно дороже, а на глаз
    разницы нет.
    """
    size = layer.get_size()[0]
    small = 64
    gradient = pg.Surface((small, small), pg.SRCALPHA)
    origin_x, origin_y = int(small * 0.38), int(small * 0.30)
    max_radius = int(small * 0.95)
    for r in range(max_radius, 0, -1):
        ratio = r / max_radius
        color = tint(fill, dark + (light - dark) * (1 - ratio))
        pg.draw.circle(gradient, (*color, 255), (origin_x, origin_y), r)

    texture = pg.transform.smoothscale(gradient, (size, size))
    texture.blit(_mask(size, cx, cy, radius, scale), (0, 0), special_flags=pg.BLEND_RGBA_MIN)
    layer.blit(texture, (0, 0))


def _add_bevel(layer, cx, cy, radius, scale, fill, width, strength):
    """Фаска по рёбрам: грани к свету светлее, от света темнее.

    Кольцо между контуром и сжатой копией делится на шесть трапеций по
    числу рёбер; яркость каждой считается по её нормали. Так у гекса
    появляются настоящие грани, а не только градиент.

    Для светлых заливок фаска затемняет, для тёмных — осветляет: мягкое
    тонирование работает в обе стороны, поэтому чёрный гекс получает
    заметные грани, а белый — нетронутый блик.
    """
    size = layer.get_size()[0]
    r = (radius - 3) * scale
    if r <= width:
        return

    factor = 1.0 - width / r
    outer = _corner_points(cx, cy, radius, scale)
    inner = [(cx + (x - cx) * factor, cy + (y - cy) * factor) for x, y in outer]

    ring = pg.Surface((size, size), pg.SRCALPHA)
    for index in range(6):
        following = (index + 1) % 6
        # Нормаль ребра — от центра к его середине.
        normal_x = (outer[index][0] + outer[following][0]) / 2 - cx
        normal_y = (outer[index][1] + outer[following][1]) / 2 - cy
        length = sqrt(normal_x * normal_x + normal_y * normal_y) or 1
        dot = (normal_x / length) * LIGHT_X + (normal_y / length) * LIGHT_Y
        color = tint(fill, 1.0 + strength * dot)
        quad = [outer[index], outer[following], inner[following], inner[index]]
        points = [(int(round(x)), int(round(y))) for x, y in quad]
        gfxdraw.filled_polygon(ring, points, (*color, 255))
        gfxdraw.aapolygon(ring, points, (*color, 255))

    ring.blit(_mask(size, cx, cy, radius, scale), (0, 0), special_flags=pg.BLEND_RGBA_MIN)
    layer.blit(ring, (0, 0))


def _stroke(surface, points, color, width, cx, cy, radius, scale=1.0):
    """Обводка контура заданной толщины, растущая внутрь.

    gfxdraw.aapolygon рисует линию толщиной в один пиксель, а несколько
    сдвинутых копий дают рваный край. Поэтому граница строится как разница
    между внешним контуром и уменьшенной копией: получается ровное кольцо,
    которое не выходит за силуэт гекса.
    """
    if width <= 1:
        gfxdraw.aapolygon(surface, points, color)
        return

    outer = [(int(x), int(y)) for x, y in points]

    # Во сколько раз уменьшить контур, чтобы отступить на width пикселей.
    base_radius = (radius - 1) * scale
    if base_radius <= 0:
        gfxdraw.aapolygon(surface, outer, color)
        return
    factor = max(0.0, 1.0 - width / base_radius)

    ring = pg.Surface(surface.get_size(), pg.SRCALPHA)
    gfxdraw.filled_polygon(ring, outer, color)
    if factor > 0:
        inner = [(int(cx + (x - cx) * factor), int(cy + (y - cy) * factor))
                 for x, y in points]
        gfxdraw.filled_polygon(ring, inner, (0, 0, 0, 0))
    surface.blit(ring, (0, 0))


def make_hex_sprite(radius, fill, border, scale=1.0, pad=PADDING,
                    shadow_alpha=0, glow=None, blur=7,
                    border_width=BORDER_WIDTH, volume=False):
    """Собирает гекс как спрайт.

    radius — радиус гекса в пикселях до масштабирования;
    pad — запас вокруг гекса под тень и свечение;
    shadow_alpha — сила мягкой тени (0 отключает её);
    glow — цвет подсветки (используется для ячейки под курсором);
    border_width — толщина обводки в пикселях;
    volume — добавить объём (купол и фаску).
    """
    size = int(2 * (radius * scale + pad))
    cx = cy = size / 2
    layer = pg.Surface((size, size), pg.SRCALPHA)
    points = _int_points(cx, cy, radius, scale)

    if shadow_alpha:
        shadow = pg.Surface((size, size), pg.SRCALPHA)
        gfxdraw.filled_polygon(shadow, points, (0, 0, 0, 255))
        shadow = pg.transform.box_blur(shadow, blur)
        shadow.set_alpha(shadow_alpha)
        # Тень чуть ниже: свет падает сверху.
        layer.blit(shadow, (0, max(2, int(4 * scale))))

    if volume:
        # Купол заменяет линейный градиент: два градиента друг на друге
        # дали бы грязный цвет.
        _add_dome(layer, cx, cy, radius, scale, fill, VOLUME_DARK, VOLUME_LIGHT)
        _add_bevel(layer, cx, cy, radius, scale, fill,
                   BEVEL_WIDTH * scale, BEVEL_STRENGTH)
    else:
        layer.blit(_gradient_body(size, cx, cy, radius, fill, scale), (0, 0))

    _stroke(layer, points, (*border, 255), max(1, int(round(border_width * scale))),
            cx, cy, radius, scale)

    if glow:
        # Подсветка рисуется после обводки, поэтому это яркое кольцо поверх
        # кромки, а не размытое пятно вокруг. У гекса игрока обводка тёмная
        # или серая, и тонкое кольцо акцента видно и на чёрной, и на белой
        # заливке.
        glow_points = _int_points(cx, cy, radius, scale * 0.94)
        _stroke(layer, glow_points, (*glow, 255), max(2, int(round(3 * scale))),
                cx, cy, radius, scale)

    return layer.convert_alpha()


class SpriteCache:
    """Кэширует спрайты по (владелец, состояние, масштаб, тема, объём).

    Масштаб квантуется: зум камеры идёт шагами, поэтому полный набор картинок
    невелик и считается один раз на каждую пару (тема, объём).
    """

    SCALE_STEPS = 20

    def __init__(self):
        self._cache = {}

    @staticmethod
    def quantize(scale):
        step = max(1, min(SpriteCache.SCALE_STEPS, round(scale * SpriteCache.SCALE_STEPS)))
        return step / SpriteCache.SCALE_STEPS

    def clear(self):
        self._cache = {}

    def hex_sprite(self, owner, scale=1.0, hover=False):
        """Спрайт гекса.

        owner — 0 для пустой ячейки, 1 и 2 для игроков;
        hover — подсветка кольцом (используется независимо от владельца).
        """
        quantized = self.quantize(scale)
        key = (theme.name, volume.name, owner, hover, quantized)
        cached = self._cache.get(key)
        if cached is not None:
            return cached

        fill, border = theme.tile_colors(owner)
        glow = theme['hover_glow'] if hover else None

        # Тень есть только у цветных гексов игроков. У пустых ячеек её нет
        # намеренно: тень вышележащего гекса ложилась бы на соседние и
        # выдавала несуществующий рельеф.
        if owner:
            shadow_alpha = theme['sprite_shadow']
        else:
            shadow_alpha = 0

        sprite = make_hex_sprite(
            map_config.radius, fill, border, scale=quantized,
            shadow_alpha=shadow_alpha,
            glow=glow,
            border_width=BORDER_WIDTH,
            # Объём получают только гексы игроков: пустые ячейки остаются
            # плоскими, иначе сетка превращается в стёганое одеяло.
            volume=volume.enabled and bool(owner),
        )
        self._cache[key] = sprite
        return sprite


cache = SpriteCache()
