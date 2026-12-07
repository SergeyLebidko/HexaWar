"""Кэш готовых спрайтов гексов.

Гексы прилегают друг к другу вплотную, поэтому у спрайта нет ни тени, ни
внешней обводки: и то и другое при такой раскладке залезало бы на соседа и
давало грязные стыки. Вместо них спрайт строится как «оболочка»:

* силуэт цвета шва, выступающий за геометрическую границу на SEAM_OVERLAP —
  это страховка от щели в один пиксель при округлении;
* заливка внутри, отступившая от границы на половину толщины шва.

Сосед рисует свою оболочку так же, поэтому на общей границе оказывается по
половине шва с каждой стороны — ровно одна линия, а не две.

Заливка плоская: никакого градиента. Рельеф поля должен читаться по швам и
по граням гексов игроков, а не по переливам цвета — градиент делал поле
похожим на стёганое одеяло и спорил с сеткой.

Объём (грани) получают только гексы игроков: у пустой ячейки граней нет,
поэтому она остаётся ровным плоским пятном. Если объём выключен клавишей,
гексы игроков тоже становятся плоскими.

Каждый спрайт рисуется один раз и дальше только блитится. Отрисовка блитом
дешевле, чем polygon + линии, поэтому визуальные эффекты не замедляют кадр.
"""
from math import cos, pi, sin, sqrt

import pygame as pg
from pygame import gfxdraw

from config import map_config, volume
from hexawar.core.color import mix
from hexawar.core.hexshape import hexagon_points
from hexawar.settings import (BEVEL_STEP, BEVEL_WIDTH, SEAM_OVERLAP,
                              SEAM_WIDTH, SPRITE_PAD)
from hexawar.theme import theme

# Направление на источник света для фаски. Свет падает сверху-слева.
LIGHT_X, LIGHT_Y = -0.42, -0.91

# Цвета зон влияния.
#
# Одной яркости не хватает: чёрная зона упирается в фон и перестаёт
# отличаться от пустых клеток, а белая выцветает до почти белого. Поэтому
# стороны различаются ещё и оттенком — холодный синий у чёрных, тёплый
# янтарный у белых. Это читается мгновенно и не спорит с самими гексами,
# которые остаются чисто чёрными и белыми.
ZONE_TINT_BLACK = (22, 46, 140)
ZONE_TINT_WHITE = (255, 208, 120)

# Маркеры силы берутся контрастными к СВОЕЙ заливке, а не к заливке вообще:
# на светлой янтарной зоне светлые точки не видны совсем. Поэтому у чёрных
# маркеры светлые, у белых — тёмные.
ZONE_ACCENT_BLACK = (205, 232, 255)
ZONE_ACCENT_WHITE = (100, 62, 16)


def _int_points(points):
    """Полигон в целых пикселях: так gfxdraw не даёт двойных линий."""
    return [(int(round(x)), int(round(y))) for x, y in points]


def _mask(size, points):
    """Маска по контуру гекса: ею обрезаются грани."""
    mask = pg.Surface((size, size), pg.SRCALPHA)
    gfxdraw.filled_polygon(mask, _int_points(points), (255, 255, 255, 255))
    return mask


def _shift(color, delta):
    """Сдвигает яркость на фиксированное число единиц, зажимая в 0..255.

    Именно сдвиг, а не умножение: у почти чёрной заливки умножение почти
    ничего не меняет (29 * 0.7 = 20, разница 9), а у почти белой не меняет
    осветление (241 * 1.3 упирается в 255). Из-за этого у чёрного гекса
    пропадали нижние грани, а у белого — верхние.
    """
    return tuple(max(0, min(255, channel + delta)) for channel in color)


def _add_bevel(layer, cx, cy, radius, scale, fill, width, step):
    """Фаска по рёбрам: грани к свету светлее, от света темнее.

    Кольцо между контуром и сжатой копией делится на шесть трапеций по
    числу рёбер; яркость каждой считается по её нормали. Так у гекса
    появляются настоящие грани, а не только заливка.

    Шаг задан в единицах яркости, поэтому обе грани видны на любой заливке:
    и у тёмной, и у светлой клетки светлая грань светлее на столько же,
    на сколько тёмная темнее.

    Фаска намеренно заметнее шва: именно она отличает гекс игрока от пустой
    ячейки, поэтому её нельзя делать почти невидимой.
    """
    size = layer.get_size()[0]
    r = radius * scale
    if r <= width:
        return

    factor = 1.0 - width / r
    outer = hexagon_points(cx, cy, radius, scale)
    inner = [(cx + (x - cx) * factor, cy + (y - cy) * factor) for x, y in outer]

    ring = pg.Surface((size, size), pg.SRCALPHA)
    for index in range(6):
        following = (index + 1) % 6
        # Нормаль ребра — от центра к его середине.
        normal_x = (outer[index][0] + outer[following][0]) / 2 - cx
        normal_y = (outer[index][1] + outer[following][1]) / 2 - cy
        length = sqrt(normal_x * normal_x + normal_y * normal_y) or 1
        dot = (normal_x / length) * LIGHT_X + (normal_y / length) * LIGHT_Y
        color = _shift(fill, int(round(step * dot)))
        quad = [outer[index], outer[following], inner[following], inner[index]]
        points = _int_points(quad)
        gfxdraw.filled_polygon(ring, points, (*color, 255))
        gfxdraw.aapolygon(ring, points, (*color, 255))

    ring.blit(_mask(size, hexagon_points(cx, cy, radius, scale)), (0, 0),
              special_flags=pg.BLEND_RGBA_MIN)
    layer.blit(ring, (0, 0))


def make_hex_sprite(radius, fill, seam, scale=1.0, pad=SPRITE_PAD,
                    glow=None, volume=False):
    """Собирает гекс как спрайт.

    radius — радиус гекса в пикселях до масштабирования;
    pad — запас вокруг гекса под подсветку;
    glow — цвет подсветки (используется для ячейки под курсором);
    volume — добавить грани по рёбрам (только для гексов игроков).
    """
    size = int(2 * (radius * scale + pad))
    cx = cy = size / 2
    layer = pg.Surface((size, size), pg.SRCALPHA)

    # 1. Оболочка цвета шва. Выступает за границу на SEAM_OVERLAP, чтобы
    #    между спрайтами не проскочила прозрачная щель.
    grow = (radius * scale + SEAM_OVERLAP) / (radius * scale)
    shell = hexagon_points(cx, cy, radius, scale * grow)
    gfxdraw.filled_polygon(layer, _int_points(shell), (*seam, 255))
    gfxdraw.aapolygon(layer, _int_points(shell), (*seam, 255))

    # 2. Заливка. Отступает внутрь ровно на половину толщины шва: тогда на
    #    общей границе двух гексов остаётся полоса шириной в один шов, а не
    #    два. Запас SEAM_OVERLAP сюда не входит — он спрятан под заливкой
    #    соседа и нужен только против щели в один пиксель.
    #
    #    Заливка плоская: цвет один на весь гекс, без градиента.
    inset = SEAM_WIDTH * scale / 2
    inner_scale = scale * (radius * scale - inset) / (radius * scale)
    body = _int_points(hexagon_points(cx, cy, radius, inner_scale))
    gfxdraw.filled_polygon(layer, body, (*fill, 255))
    gfxdraw.aapolygon(layer, body, (*fill, 255))

    if volume:
        _add_bevel(layer, cx, cy, radius, inner_scale, fill,
                   BEVEL_WIDTH * inner_scale, BEVEL_STEP)

    if glow:
        # Подсветка — яркое кольцо по всей кромке. В отличие от шва, ему нужны
        # все шесть рёбер: подсвеченная клетка рисуется последней, поэтому её
        # кольцо целиком ложится поверх соседей, а не режется ими.
        glow_points = hexagon_points(cx, cy, radius, scale * 0.94)
        width = max(2, int(round(3 * scale)))
        for index in range(6):
            pg.draw.line(layer, glow, glow_points[index],
                         glow_points[(index + 1) % 6], width)

    return layer.convert_alpha()


def _zone_fill(net):
    """Цвет заливки пустой клетки по перевесу.

    Светлое пятно у чёрных, тёмное у белых: стороны у нас чёрная и белая,
    поэтому различать их можно только яркостью. Насыщенность растёт с силой,
    но слабее, чем линейно: разница между 1 и 2 видна, между 5 и 6 — уже нет,
    и это нормально, потому что там обе уже глубоко в контроле.
    """
    # Насыщенность подобрана по замеру: сдвиг меньше ~40 единиц яркости на
    # фоне шума и градиента не читается вовсе. Первая версия давала 18-36 —
    # именно поэтому «ничего не менялось» на глаз.
    if net > 0:
        strength = min(1.0, net / 6.0)
        return mix(theme['empty_fill'], ZONE_TINT_BLACK, 0.34 + 0.58 * strength)
    strength = min(1.0, -net / 6.0)
    return mix(theme['empty_fill'], ZONE_TINT_WHITE, 0.34 + 0.58 * strength)


def _zone_markers(layer, cx, cy, radius, scale, net, style):
    """Маркеры силы внутри спрайта: точки или шкала у кромки."""
    count = min(6, abs(net))
    color = ZONE_ACCENT_BLACK if net > 0 else ZONE_ACCENT_WHITE

    if style == 'fill+dots':
        marker_radius = radius * scale * 0.31
        dot = max(3, int(round(3.0 * scale)))
        for index in range(count):
            if count == 1:
                px, py = cx, cy
            else:
                angle = 2 * pi * index / count - pi / 2
                px = cx + marker_radius * cos(angle)
                py = cy + marker_radius * sin(angle)
            pg.draw.circle(layer, color, (int(px), int(py)), dot)
        return

    if style == 'fill+bars':
        unit = max(2, int(round(3 * scale)))
        gap = max(1, int(round(1.6 * scale)))
        height = max(2, int(round(3.4 * scale)))
        total = count * unit + (count - 1) * gap
        start = cx - total / 2
        top = cy + radius * scale * 0.42
        for index in range(count):
            pg.draw.rect(layer, color,
                         (int(start + index * (unit + gap)), int(top),
                          unit, height))


def make_zone_sprite(radius, net, style, scale=1.0, pad=SPRITE_PAD):
    """Пустая клетка под влиянием: заливка силой и маркеры.

    Размер и геометрия те же, что у обычного гекса, поэтому спрайт ложится
    ровно в сетку и не спорит со швами.
    """
    size = int(2 * (radius * scale + pad))
    cx = cy = size / 2
    layer = pg.Surface((size, size), pg.SRCALPHA)

    grow = (radius * scale + SEAM_OVERLAP) / (radius * scale)
    shell = hexagon_points(cx, cy, radius, scale * grow)
    gfxdraw.filled_polygon(layer, _int_points(shell), (*theme.seam, 255))
    gfxdraw.aapolygon(layer, _int_points(shell), (*theme.seam, 255))

    inset = SEAM_WIDTH * scale / 2
    inner_scale = scale * (radius * scale - inset) / (radius * scale)
    body = _int_points(hexagon_points(cx, cy, radius, inner_scale))
    gfxdraw.filled_polygon(layer, body, (*_zone_fill(net), 255))
    gfxdraw.aapolygon(layer, body, (*_zone_fill(net), 255))

    _zone_markers(layer, cx, cy, radius, inner_scale, net, style)
    return layer.convert_alpha()


class SpriteCache:
    """Кэширует спрайты по (владелец, состояние, масштаб, тема, объём).

    Масштаб квантуется: зум камеры идёт шагами, поэтому полный набор картинок
    невелик и считается один раз на каждую пару (тема, объём).
    """

    # Шагов на единицу масштаба. При 20 зум 0.45 и 1.0 ложатся на разные
    # ступени, а соседние ступени отличаются на 5% — пересчёт спрайта при
    # зуме не заметен глазом.
    SCALE_STEPS = 20

    # Верхняя граница кэша с запасом над максимальным зумом камеры (2.2).
    # С прежним пределом «20 шагов», то есть масштабом 1.0, при приближении
    # карта растягивалась, а спрайты оставались прежнего размера — отсюда
    # были щели между гексами при зуме.
    MAX_SCALE = 3.0

    def __init__(self):
        self._cache = {}
        self._zone_cache = {}

    @staticmethod
    def quantize(scale):
        steps = round(scale * SpriteCache.SCALE_STEPS)
        limit = round(SpriteCache.MAX_SCALE * SpriteCache.SCALE_STEPS)
        steps = max(1, min(limit, steps))
        return steps / SpriteCache.SCALE_STEPS

    def clear(self):
        self._cache = {}
        self._zone_cache = {}

    def zone_sprite(self, net, style, scale=1.0):
        """Спрайт пустой клетки с влиянием.

        net — перевес (положительный у чёрных), style — вариант визуала.
        Заливка и маркеры силы зависят только от net и зума, поэтому их
        можно запечь в спрайт и дальше только блитить. Это принципиально:
        рисовать маркеры полигонами каждый кадр стоило около 9 мс на экран.
        """
        if style == 'off' or not net:
            return self.hex_sprite(0, scale=scale)
        # Варианты A и C рисуют одинаковую заливку: разница между ними только
        # в границе контроля, которую рисует mapview. Спрайт у них общий,
        # поэтому ключ кэша приводим к одному виду.
        if style in ('fill', 'fill-outline'):
            style = 'fill'
        quantized = self.quantize(scale)
        key = (style, net, quantized)
        cached = self._zone_cache.get(key)
        if cached is not None:
            return cached
        sprite = make_zone_sprite(map_config.radius, net, style,
                                  scale=quantized)
        self._zone_cache[key] = sprite
        return sprite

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

        sprite = make_hex_sprite(
            map_config.radius,
            theme.tile_fill(owner),
            theme.seam,
            scale=quantized,
            glow=theme['hover_glow'] if hover else None,
            # Грани получают только гексы игроков: у пустых ячеек их нет,
            # поэтому поле остаётся ровной плоской поверхностью.
            volume=volume.enabled and bool(owner),
        )
        self._cache[key] = sprite
        return sprite


cache = SpriteCache()
