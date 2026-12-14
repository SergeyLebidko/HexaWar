"""Кэш готовых спрайтов гексов и маркеров влияния.

Три решения, принятые по итогам перебора визуала:

* **Граница клетки — линия, а не «оболочка» из двух полигонов.** Раньше гекс
  рисовался как силуэт шва с заливкой внутри, и внутренний контур шёл через
  ``aapolygon``. На диагональных рёбрах сглаживание давало полупрозрачные
  пиксели, они смешивались с фоном — и стык превращался в «серую кашу»
  (вертикальные рёбра при этом оставались чистыми, потому что совпадали с
  пиксельной сеткой). Теперь заливка рисуется с нахлёстом, а границы —
  обычными линиями без сглаживания: они всегда сплошные.

* **У зон влияния нет заливки.** Клетка под влиянием выглядит ровно как
  обычная, а влияние показывают только маркеры. Раньше зона заливалась
  цветом стороны, и это спорило с заливками фракций: серые и синие пятна
  читались как третья сущность помимо игроков.

* **Маркеры рисуются поверх любой клетки.** Цвет маркера означает сторону:
  тёмные чернила у чёрных, светлая бумага у белых. Если маркер совпадает по
  светлоте с клеткой под ним (тёмный на чёрном гексе, светлый на белом),
  ему добавляется тонкая обводка противоположного тона. Это дешевле и
  спокойнее, чем ореол на всех маркерах: обводка появляется только там, где
  без неё маркер пропадёт.

Каждый спрайт рисуется один раз и дальше только блитится: отрисовка блитом
дешевле, чем polygon + линии, поэтому маркеры не замедляют кадр.
"""
import io
import math
import os

import pygame as pg

from pygame import gfxdraw

from config import map_config, volume
from hexawar.core.hexshape import hexagon_from_steps
from hexawar.core.influence import CONTROL_THRESHOLD
from hexawar.settings import (BEVEL_STEP, BEVEL_WIDTH, HOVER_EDGE_WIDTH,
                              HOVER_WIDTH, SEAM_WIDTH, SPRITE_PAD)
from hexawar.theme import theme
from hexawar.view.widgets import icon_image

# Направление на источник света для фаски. Свет падает сверху-слева.
LIGHT_X, LIGHT_Y = -0.42, -0.91

# Сколько силы нужно для контроля. Берётся из правил, а не хранится копией:
# дубль уже приводил к тому, что звёзды и запреты жили по разным порогам.
CONTROL_AT = CONTROL_THRESHOLD

# Звезда контроля лежит в assets/icons: это графика, а не код, поэтому путь
# считается от корня репозитория — так же, как шрифты.
STAR_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    'assets', 'icons', 'star.svg')

# Уменьшенные копии спрайтов по (id спрайта, масштаб): рост гекса требует
# промежуточных размеров, а пересборка спрайта каждый кадр была бы слишком
# дорогой. Копии короткоживущие, поэтому кэш маленький.
_scaled_cache = {}


def scaled_sprite(sprite, factor):
    """Уменьшенная копия спрайта для промежуточного кадра анимации."""
    if factor >= 1.0 - 1e-6:
        return sprite
    key = (id(sprite), round(factor, 2))
    cached = _scaled_cache.get(key)
    if cached is not None:
        return cached
    width = max(1, int(sprite.get_width() * factor))
    height = max(1, int(sprite.get_height() * factor))
    image = pg.transform.smoothscale(sprite, (width, height))
    _scaled_cache[key] = image
    return image


def clear_scaled_cache():
    """Сбрасывает кэш уменьшенных копий: нужен при смене темы или зума."""
    _scaled_cache.clear()


# Готовые звёзды по (размер, цвет): перекраска и масштабирование SVG стоят
# заметно дороже, чем блит готовой картинки.
_star_cache = {}


def _shift(color, delta):
    """Сдвигает яркость на фиксированное число единиц, зажимая в 0..255.

    Именно сдвиг, а не умножение: у почти чёрной заливки умножение почти
    ничего не меняет (29 * 0.7 = 20, разница 9), а у почти белой не меняет
    осветление (241 * 1.3 упирается в 255). Из-за этого у тёмного гекса
    пропадали нижние грани, а у светлого — верхние.
    """
    return tuple(max(0, min(255, channel + delta)) for channel in color)


def marker_color(net):
    """Цвет маркера влияния: чернила для чёрных, бумага для белых."""
    return theme['ink'] if net > 0 else theme['paper']


def _luminance(color):
    return sum(color[:3]) / 3


def _needs_edge(color, tile_fill):
    """Сливается ли маркер с клеткой под ним.

    Порог подобран по замеру. Обводка нужна, когда маркер почти сливается с
    заливкой: чёрные точки на чёрном гексе (разница 33) и белые на белом
    (27). На пустой клетке контраст 66 — маркер виден сам, обводка только
    делает его грязнее, поэтому порог ниже: 40, а не 70.
    """
    return abs(_luminance(color) - _luminance(tile_fill)) < 40


def _add_bevel(layer, cx, cy, radius, scale, fill, width, step):
    """Фаска по рёбрам: грани к свету светлее, от света темнее.

    Кольцо между контуром и сжатой копией делится на шесть трапеций по
    числу рёбер; яркость каждой считается по её нормали. Так у гекса
    появляются настоящие грани, а не только заливка.
    """
    size = layer.get_size()[0]
    r = radius * scale
    if r <= width:
        return

    factor = 1.0 - width / r
    outer = hexagon_from_steps(cx, cy, map_config.step_x * scale,
                               map_config.step_y * scale)
    inner = [(cx + (x - cx) * factor, cy + (y - cy) * factor) for x, y in outer]

    ring = pg.Surface((size, size), pg.SRCALPHA)
    for index in range(6):
        following = (index + 1) % 6
        # Нормаль ребра — от центра к его середине.
        normal_x = (outer[index][0] + outer[following][0]) / 2 - cx
        normal_y = (outer[index][1] + outer[following][1]) / 2 - cy
        length = math.sqrt(normal_x * normal_x + normal_y * normal_y) or 1
        dot = (normal_x / length) * LIGHT_X + (normal_y / length) * LIGHT_Y
        color = _shift(fill, int(round(step * dot)))
        quad = [outer[index], outer[following], inner[following], inner[index]]
        pg.draw.polygon(ring, color, quad)
        pg.draw.lines(ring, color, True, quad)

    mask = pg.Surface((size, size), pg.SRCALPHA)
    pg.draw.polygon(mask, (255, 255, 255, 255), outer)
    ring.blit(mask, (0, 0), special_flags=pg.BLEND_RGBA_MIN)
    layer.blit(ring, (0, 0))


def make_hex_sprite(radius, fill, border, scale=1.0, pad=SPRITE_PAD,
                    volume=False):
    """Собирает гекс как спрайт: заливка и, при желании, граница.

    Контур берётся из шагов сетки, а не из радиуса: только так вершины
    соседних клеток совпадают пиксель в пиксель (см. ``hexagon_from_steps``).

    radius — радиус гекса в пикселях до масштабирования (задаёт размер
    спрайта; сам контур считается из шагов);
    fill — цвет заливки клетки;
    border — цвет границы между клетками или None, если границу рисует
    карта отдельным проходом;
    pad — запас вокруг гекса, чтобы соседние спрайты не обрезали край;
    volume — добавить фаску по рёбрам (только для гексов игроков).

    Подсветки здесь нет намеренно: она рисуется отдельным слоем поверх
    клетки (см. ``make_hover_ring``). Иначе спрайт приносил бы с собой
    заливку и закрывал гекс под курсором.
    """
    size = int(2 * (radius * scale + pad)) + 2
    cx = cy = size / 2
    layer = pg.Surface((size, size), pg.SRCALPHA)

    # 1. Заливка по точному контуру клетки.
    body = hexagon_from_steps(cx, cy, map_config.step_x * scale,
                              map_config.step_y * scale)
    pg.draw.polygon(layer, fill, body)

    if volume:
        _add_bevel(layer, cx, cy, radius, scale, fill,
                   BEVEL_WIDTH * scale, BEVEL_STEP)

    # 2. Граница. На игровом поле её рисует карта отдельным проходом
    #    (border=None): там нужна одинаковая толщина на всех рёбрах, а
    #    линия внутри спрайта ложится неровно. Режим остался для заставки.
    if border:
        width = max(1, int(round(SEAM_WIDTH * scale)))
        pg.draw.polygon(layer, border, body, width)

    return layer.convert_alpha()


def make_hover_ring(radius, scale=1.0, pad=SPRITE_PAD):
    """Только кольцо подсветки, без заливки клетки.

    Отдельная функция нужна потому, что подсветка рисуется поверх уже
    готовой клетки. Если взять обычный спрайт гекса и попросить у него
    кольцо, он принесёт с собой заливку пустой клетки — и гекс под курсором
    исчезнет, сменившись серым. Здесь в слое прозрачно всё, кроме кольца.

    Кольцо двойное: тёмно-синяя кайма шире и яркий синий поверх. Кайма
    отделяет кольцо от любой заливки — на пустой серой клетке синий сам по
    себе почти не отличается от неё.
    """
    size = int(2 * (radius * scale + pad)) + 2
    cx = cy = size / 2
    layer = pg.Surface((size, size), pg.SRCALPHA)

    points = hexagon_from_steps(cx, cy, map_config.step_x * scale,
                                map_config.step_y * scale)
    edge_width = max(2, int(round(HOVER_EDGE_WIDTH * scale)))
    ring_width = max(2, int(round(HOVER_WIDTH * scale)))
    pg.draw.polygon(layer, theme['hover_edge'], points, edge_width)
    pg.draw.polygon(layer, theme['hover_glow'], points, ring_width)
    return layer.convert_alpha()


def _segment_corners(start, end, width):
    """Углы полосы заданной ширины вдоль отрезка."""
    x1, y1 = start
    x2, y2 = end
    dx, dy = x2 - x1, y2 - y1
    length = math.hypot(dx, dy)
    if length < 1e-6:
        return None
    half = width / 2
    nx, ny = -dy / length * half, dx / length * half
    return [(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
            (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)]


def draw_border_segment(layer, start, end, width, color):
    """Шов как сглаженный полигон одинаковой толщины под любым углом.

    Заливка целыми полигонами делает вертикальный шов вдвое толще
    диагонального: вертикаль занимает ровно ширину, а наклонная ложится
    «лесенкой» и теряет около четверти толщины. Именно это и читалось как
    «где-то граница толще». Сглаживание уравнивает их: разброс падает с
    60–75% до 3–4%.

    Толщину надо брать меньше двух пикселей. На двух сглаженный вертикальный
    шов занимает уже три пиксельных столбца, и разброс возвращается.
    """
    corners = _segment_corners(start, end, width)
    if corners is None:
        return
    gfxdraw.aapolygon(layer, corners, color)
    gfxdraw.filled_polygon(layer, corners, color)


def _match_dots(before, after):
    """Сопоставляет точки прежней раскладки с точками новой.

    Каждая точка ищет ближайшую свободную пару, поэтому при росте силы одна
    точка расходится на две, а остальные едут в новые позиции. Это и даёт
    «раздваивание», которое объясняет игроку прибавление силы.

    Возвращает список троек (старт, финиш, переезжает_ли): для новых точек
    старт None — они проявляются на финише; для пропавших финиш None.
    """
    if not before:
        return [(None, point, False) for point in after]

    used = set()
    pairs = []
    for start in before:
        best = None
        best_distance = None
        for index, finish in enumerate(after):
            if index in used:
                continue
            distance = math.hypot(start[0] - finish[0], start[1] - finish[1])
            if best_distance is None or distance < best_distance:
                best, best_distance = index, distance
        if best is None:
            # Точка исчезает: ей не нашлось пары в новой раскладке.
            pairs.append((start, None, False))
        else:
            used.add(best)
            pairs.append((start, after[best], True))
    # Остались точки, которым не досталось старой: они проявляются.
    for index, finish in enumerate(after):
        if index not in used:
            pairs.append((None, finish, False))
    return pairs


def _dot_positions(count, radius, dot=4):
    """Точки силы: при двух — горизонтально, дальше — по кругу.

    Горизонтальная пара читается как «два», вертикальная — как двоеточие и
    путается с продолжением линии. Поэтому двойку ставим боком.

    Для двойки разнос считается от размера самой точки, а не от радиуса
    клетки: иначе на крупном гексе точки оказывались далеко друг от друга
    и пара читалась как глаза. Для остальных количеств важен круг — там
    позиции по-прежнему привязаны к радиусу.
    """
    if count <= 0:
        return []
    if count == 1:
        return [(0.0, 0.0)]
    if count == 2:
        # spread — смещение каждой точки от центра, поэтому расстояние
        # между ними вдвое больше. Множитель задан константой: при мелких
        # точках пару приходится раздвигать сильнее, иначе две точки
        # слипаются в одну вытянутую и двойка не читается.
        spread = dot * DOT_PAIR_SPREAD
        return [(-spread, 0.0), (spread, 0.0)]
    positions = []
    for index in range(count):
        angle = 2 * math.pi * index / count - math.pi / 2
        positions.append((radius * math.cos(angle), radius * math.sin(angle)))
    return positions


def _star_sprite(size, color):
    """Готовая звезда нужного размера и цвета, из SVG в assets.

    SVG растеризуется сразу в нужный размер, а не грузится в исходные 24 px
    и потом растягивается: увеличенный растр теряет чёткость, а контур здесь
    тонкий и от этого расплывается. Иконка из Lucide (ISC, см. лицензию
    рядом), поэтому и подменяем width/height в тексте перед разбором.
    """
    key = (size, color)
    cached = _star_cache.get(key)
    if cached is not None:
        return cached
    with open(STAR_PATH, encoding='utf-8') as handle:
        svg = handle.read()
    svg = svg.replace('width="24"', 'width="%d"' % size)
    svg = svg.replace('height="24"', 'height="%d"' % size)
    icon = pg.image.load(io.BytesIO(svg.encode('utf-8')),
                         'star.svg').convert_alpha()
    # Красим силуэт: в SVG контур белый, поэтому умножение даёт нужный оттенок.
    icon.fill((*color, 255), special_flags=pg.BLEND_RGBA_MULT)
    _star_cache[key] = icon
    return icon


# Размер звезды контроля относительно радиуса гекса.
#
# История правок: 0.9 занимала почти весь центр, и на клетке не оставалось
# места для значка фигуры; 0.75 освободила угол; 0.62 и 0.55 сделали маркеры
# спокойнее, чтобы поле читалось ровнее. Дальше уменьшать не стоит: на
# большой карте звезда и так 20 px, и при меньшем размере контроль перестаёт
# отличаться формой от пары точек силы.
STAR_SIZE_RATIO = 0.55

# Радиус точки силы в пикселях при масштабе 1.0.
#
# Уменьшен вместе со звездой, но заметно слабее: звезда ушла с 0.9 до 0.55
# радиуса гекса, точки — только с 4.0 до 3.4 пикселя. Так звезда остаётся
# крупнее точки в 7–11 раз, и контроль виден издалека. Пропорциональное
# уменьшение стёрло бы разницу «звезда против двух точек».
DOT_RADIUS = 3.4

# Разнос пары точек: смещение каждой от центра в диаметрах точки.
DOT_PAIR_SPREAD = 1.25

# Насколько маркеры влияния подняты над центром клетки, в пикселях при
# масштабе 1.0. Сдвиг освобождает низ гекса под значок фигуры: звезда и
# точки уходят вверх, значок встаёт под ними.

# Зазор между маркерами влияния и значком фигуры, в пикселях при масштабе
# 1.0. Маркеры стоят над значком, а не у верха клетки: иначе в клетке
# остаётся пустая полоса между ними, и значок кажется оторванным.
MARKER_GAP = 3


def marker_lift(scale=1.0):
    """Подъём маркеров: сразу над значком фигуры.

    Считается от верха значка, а не от верха клетки: маркеры должны стоять
    вплотную к значку, иначе между ними остаётся пустая полоса.

    Группа целиком приподнята для центрирования (см. icon_group_shift):
    иначе пара «маркеры + значок» сбивалась бы к нижней грани. Верхняя
    граница — сужение гекса у вершины: выше поднять не даст форма клетки.
    """
    star_size = _star_size(map_config.radius)
    star_half = star_size / 2 - _star_pad_bottom(star_size)
    icon_top = _figure_icon_bottom(scale) - figure_icon_size(scale)
    wanted = star_half - icon_top + MARKER_GAP * scale
    limit = _marker_lift_limit() + icon_group_shift(scale)
    return int(round(min(wanted + icon_group_shift(scale), limit)))


def _star_pad_bottom(size):
    """Сколько пустых пикселей у звезды под видимым контуром.

    Иконка рисуется в квадрат заданного размера, но контур занимает не весь
    его: снизу остаётся поле. Для положения маркеров важен видимый край, а
    не граница картинки.
    """
    image = _star_sprite(size, theme['ink'])
    bottom = 0
    for y in range(image.get_height() - 1, -1, -1):
        for x in range(image.get_width()):
            if image.get_at((x, y))[3] > 20:
                bottom = y
                break
        else:
            continue
        break
    return size - 1 - bottom


def _marker_reach(scale=1.0):
    """Насколько маркеры выходят от своего центра вниз.

    Худший случай — шесть точек: они идут ниже звезды, поэтому подъём
    считается по ним, иначе точки наедут на значок.
    """
    radius = map_config.radius * scale
    return max(radius * 0.30 + _dot_radius(scale) + 2,
               _star_size(radius) / 2 + 1)


def _marker_lift_limit():
    """Наибольший подъём, при котором маркеры ещё внутри гекса.

    Гекс сужается кверху, и круг силы упирается в верхнюю вершину. Предел
    ищется один раз на карту: значения кэшируются в SpriteCache вместе с
    остальными спрайтами.
    """
    radius = map_config.radius
    reach = _marker_reach()
    step_x, step_y = map_config.step_x, map_config.step_y
    third = step_y / 3
    half_x = step_x / 2

    def half_width(y):
        distance = abs(y)
        if distance <= third:
            return half_x
        if distance >= 2 * third:
            return 0.0
        return half_x * (2 * third - distance) / third

    # Маркеры стоят кружком: верхняя точка удалена от центра круга на reach.
    # На высоте верхней точки ширина гекса должна вместить саму точку.
    dot = _dot_radius(1.0) + 2
    limit = 0
    for lift in range(int(radius), 0, -1):
        top = -lift - reach
        if top <= -radius:
            continue
        if half_width(top) >= dot:
            limit = lift
            break
    return limit




# Поправка размера значка на смещение маркеров: значок стоит на
# фиксированной высоте от низа гекса, а не от маркеров. Иначе при смене
# «звезда ↔ точки» он прыгал бы вверх-вниз.
FIGURE_ICON_GAP = 3

# Просвет между кружком и фаской. Гекс сужается книзу, поэтому круг,
# подобранный по нижней грани, всё равно касается боковых скосов. Отступ
# оставляет видимую кромку клетки нетронутой.
FIGURE_BEVELL_GAP = 3

# Оформление кружка со значком фигуры.
#
# Значок строится не на контрасте с клеткой, а на цвете: силуэт всегда
# янтарный, плашка всегда тёмная и тёплая. Так фигура опознаётся по
# единственному тёплому акценту на холодном поле, а не по тому, светлый
# кружок или тёмный — раньше значок менял вид при переходе с чёрного гекса
# на белый, и это читалось как две разные фигуры.
#
# Почему не «плашка в тон клетки»: янтарь имеет яркость 128, ровно между
# чёрной клеткой (11) и белой (178). Без плашки его контраст на белом 1.35
# — силуэт пропадает. Тёмная плашка даёт постоянные 8.3 на любой клетке.
FIGURE_BADGE_FILL = theme['figure_plate']
FIGURE_BADGE_EDGE = theme['figure_plate_edge']
FIGURE_BADGE_ICON = theme['figure_accent']


def _star_size(radius):
    """Диаметр звезды контроля для гекса заданного радиуса."""
    return max(8, int(round(radius * STAR_SIZE_RATIO)))


def _dot_radius(scale):
    """Радиус точки силы для текущего масштаба."""
    return max(3, int(round(DOT_RADIUS * scale)))


def _draw_star(layer, cx, cy, radius, color, scale):
    """Звезда контроля: контур в цвет стороны, при нужде с обводкой."""
    size = _star_size(radius)
    icon = _star_sprite(size, color)
    layer.blit(icon, (int(cx - size / 2), int(cy - size / 2)))


def draw_markers(layer, cx, cy, radius, net, tile_fill, scale=1.0, lift=0):
    """Рисует маркеры влияния чуть выше центра клетки.

    net — перевес (положительный у чёрных), tile_fill — заливка клетки под
    маркером: по ней решается, нужна ли контрастная обводка.

    Подъём маркеров нужен только когда под ними стоит значок фигуры:
    освобождает низ клетки. На клетке без значка маркеры остаются по центру,
    как и раньше — иначе поле выглядело бы съехавшим вверх.
    """
    if not net:
        return
    if lift:
        cy = cy - lift * scale

    color = marker_color(net)
    edge = None
    if _needs_edge(color, tile_fill):
        edge = theme['paper'] if net > 0 else theme['ink']

    if abs(net) >= CONTROL_AT:
        if edge:
            # Обводка — та же звезда чуть крупнее, нарисованная цветом края.
            halo_size = _star_size(radius) + 2
            halo = _star_sprite(halo_size, edge)
            # Утолщаем контур: несколько смещённых копий дают ореол.
            for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                layer.blit(halo, (int(cx - halo_size / 2 + dx * scale),
                                  int(cy - halo_size / 2 + dy * scale)))
        _draw_star(layer, cx, cy, radius, color, scale)
        return

    count = min(6, abs(net))
    marker_radius = radius * 0.30
    dot = _dot_radius(scale)
    for dx, dy in _dot_positions(count, marker_radius, dot):
        pos = (int(cx + dx), int(cy + dy))
        if edge:
            pg.draw.circle(layer, edge, pos, dot + max(1, int(round(2 * scale))))
        pg.draw.circle(layer, color, pos, dot)


def _marker_style(net, tile_fill):
    """Цвет и обводка маркеров для заданного перевеса."""
    color = marker_color(net)
    edge = None
    if _needs_edge(color, tile_fill):
        edge = theme['paper'] if net > 0 else theme['ink']
    return color, edge


def draw_marker_transition(layer, cx, cy, radius, before, after, t,
                           tile_fill, scale=1.0, lift=0):
    """Переход маркеров между двумя состояниями влияния.

    t — доля перехода от 0 до 1. Точки сопоставляются по позициям: каждая
    едет к своей новой позиции, новые проявляются, пропавшие гаснут. Так
    смена количества читается как прибавление или убывание силы, а не как
    подмена картинки.

    Переход «точки → звезда» и обратно не смешивают формы: сначала прежнее
    гаснет и проступает новое. Промежуточных состояний у звезды нет.

    Сдвиг вверх выполняется внутри draw_markers, поэтому здесь его нет:
    двойной сдвиг поднимал маркеры на время анимации, а в конце картинка
    прыгала вниз — это читалось как падение звезды.
    """
    before_star = abs(before) >= CONTROL_AT if before else False
    after_star = abs(after) >= CONTROL_AT if after else False

    # Смена формы (точки ↔ звезда): старое гаснет, новое проступает.
    if before_star != after_star:
        if t < 0.5:
            alpha = int(255 * (1 - t * 2))
            _draw_state(layer, cx, cy, radius, before, tile_fill, scale, alpha,
                        star_scale=1.0, lift=lift)
        else:
            alpha = int(255 * ((t - 0.5) * 2))
            # Новая звезда появляется чуть подросшей, точки — на месте.
            grow = 0.7 + 0.3 * ((t - 0.5) * 2) if after_star else 1.0
            _draw_state(layer, cx, cy, radius, after, tile_fill, scale, alpha,
                        star_scale=grow, lift=lift)
        return

    # Обе стороны — звёзды: просто смена цвета, гаснет и проступает.
    if before_star and after_star:
        if t < 0.5:
            _draw_state(layer, cx, cy, radius, before, tile_fill, scale,
                        int(255 * (1 - t * 2)), lift=lift)
        else:
            _draw_state(layer, cx, cy, radius, after, tile_fill, scale,
                        int(255 * ((t - 0.5) * 2)), lift=lift)
        return

    # Обе стороны — точки: переезд с раздваиванием.
    dot = _dot_radius(scale)
    marker_radius = radius * 0.30
    start_count = min(6, abs(before)) if before else 0
    end_count = min(6, abs(after)) if after else 0
    start_points = _dot_positions(start_count, marker_radius, dot)
    end_points = _dot_positions(end_count, marker_radius, dot)

    # Точки поднимаются вместе со звездой, иначе они рисовались бы в центре
    # клетки, а в конце анимации прыгали вверх к маркерам. Сдвиг тот же, что
    # в обычной отрисовке маркеров.
    dot_cy = cy - lift * scale

    # Цвет берётся у той стороны, чьих точек больше: при росте это новая
    # сторона, при убывании — прежняя.
    color, edge = _marker_style(after if end_count >= start_count else before,
                                tile_fill) if (start_count or end_count) else (
                                    theme['ink'], None)

    for start, finish, moves in _match_dots(start_points, end_points):
        if start is not None and finish is not None:
            x = start[0] + (finish[0] - start[0]) * t
            y = start[1] + (finish[1] - start[1]) * t
            _blit_dot(layer, cx + x, dot_cy + y, dot, color, edge, 255, scale)
        elif start is not None:
            # Точка гаснет.
            alpha = int(255 * (1 - t))
            _blit_dot(layer, cx + start[0], dot_cy + start[1], dot, color,
                      edge, alpha, scale)
        elif finish is not None:
            # Точка проявляется.
            alpha = int(255 * t)
            _blit_dot(layer, cx + finish[0], dot_cy + finish[1], dot, color,
                      edge, alpha, scale)


def _blit_dot(layer, x, y, dot, color, edge, alpha, scale):
    """Одна точка маркера с обводкой и прозрачностью."""
    if alpha <= 0:
        return
    radius = dot + (max(1, int(round(2 * scale))) if edge else 0)
    size = radius * 2 + 2
    surface = pg.Surface((size, size), pg.SRCALPHA)
    center = size // 2
    if edge:
        pg.draw.circle(surface, (*edge, alpha), (center, center), radius)
    pg.draw.circle(surface, (*color, alpha), (center, center), dot)
    layer.blit(surface, (int(x - center), int(y - center)))


def _draw_state(layer, cx, cy, radius, net, tile_fill, scale, alpha,
                star_scale=1.0, lift=0):
    """Рисует маркеры одного состояния с заданной прозрачностью."""
    if not net or alpha <= 0:
        return
    sprite = make_marker_sprite(radius / max(scale, 1e-6), net, tile_fill,
                                scale=scale * star_scale, lift=lift)
    sprite = sprite.copy()
    sprite.set_alpha(alpha)
    layer.blit(sprite, sprite.get_rect(center=(int(cx), int(cy))))


# Размеры кружка значка по размеру карты. Кружок должен целиком лежать во
# внутренней области гекса — внутри фаски, которая занимает BEVEL_WIDTH от
# каждого ребра. Наружу он не выходит: гекс к нижней вершине сужается, и
# круг, подобранный только по высоте, срезал бы грани.
FIGURE_ICON_SIZES = {'S': 40, 'M': 30, 'L': 25}

# Размер самого силуэта внутри кружка, в долях диаметра кружка.
#
# Значение больше 0.8 намеренно: SVG-иконка занимает не весь свой квадрат —
# по краям есть поля, и видимый контур выходит примерно 78% от запрошенного
# размера. Если заказать ровно «кружок минус два кольца», видимый силуэт
# окажется меньше и кольцо выйдет вдвое толще. Здесь подобран размер так,
# чтобы между силуэтом и ободком оставалось около трёх пикселей — зазор,
# отделяющий фигурку от края.
FIGURE_SILHOUETTE_RATIO = 0.90


def figure_icon_size(scale=1.0):
    """Диаметр кружка значка фигуры для текущей карты и масштаба."""
    size = FIGURE_ICON_SIZES.get(map_config.size, FIGURE_ICON_SIZES['M'])
    return max(10, int(round(size * scale)))


def figure_silhouette_size(scale=1.0):
    """Размер иконки внутри кружка.

    Считается от кружка, а не от карты: пропорция «силуэт к кольцу» должна
    быть одинаковой на всех размерах. Множитель больше единицы, потому что
    у SVG есть внутренние поля (см. FIGURE_SILHOUETTE_RATIO).
    """
    return max(8, int(round(figure_icon_size(scale)
                            * FIGURE_SILHOUETTE_RATIO)))


def icon_group_shift(scale=1.0):
    """Насколько поднять группу «маркеры + значок», чтобы она встала по центру.

    Значок стоит у нижней грани, маркеры — над ним. Вместе они занимают
    верхнюю часть клетки, а снизу остаётся полоса. Чтобы пара читалась как
    одно целое по центру клетки, вся группа поднимается на половину этого
    перекоса.

    Возвращает смещение в пикселях слоя вверх (положительное значение —
    поднять выше).
    """
    icon_bottom = _figure_icon_bottom(scale)
    star_size = _star_size(map_config.radius)
    # Верх группы — видимый верх звезды над значком. Подъём маркеров здесь
    # не используется: он сам зависит от группы, и получился бы цикл.
    # Высоту круга берём по звезде, а не по точкам: подъём тоже считается
    # по звезде, и обе величины должны быть согласованы.
    star_top = -(star_size / 2)
    # Верх группы — верх звёздного круга, низ — низ значка. Середина
    # отрезка и есть перекос группы относительно центра клетки: на столько
    # её и надо поднять.
    #
    # Поправка на MARKER_GAP: при подъёме маркеры остаются на прежнем
    # расстоянии от значка, поэтому фактический верх группы выше
    # рассчитанного, и без неё пара уходит вверх от центра.
    return (star_top + icon_bottom) / 2 - MARKER_GAP / 2 - 3


def _figure_icon_bottom(scale=1.0):
    """Нижняя граница значка: у внутренней кромки гекса."""
    radius = map_config.radius
    size = figure_icon_size(scale)
    lowest = _lowest_icon_center(radius * scale, size / 2)
    return lowest + size / 2


def figure_icon_center(cx, cy, radius, scale=1.0):
    """Центр значка фигуры на экране.

    Единственное место, где считается положение значка: отрисовка и
    проверка отсечения берут его отсюда. Когда формула была записана дважды,
    они разошлись — значок рисовался в одном месте, а отсекался по другому,
    и появлялся только при перерисовке клетки (при наведении на кнопки).

    Значок стоит у нижней грани гекса, а маркеры — над ним. Привязка к низу
    гекса, а не к маркерам: иначе значок висит там, куда его сдвинули
    маркеры, и в клетке остаётся пустая полоса сверху.

    По вертикали кружок ограничен внутренней областью: он не должен
    перекрывать фаску, которая идёт вдоль всех рёбер. Поэтому от нижней грани
    отнимается ширина фаски и небольшой просвет.
    """
    size = figure_icon_size(scale)
    half = size / 2
    # Насколько низко можно опустить кружок, не задев фаску. Гекс сужается
    # книзу, поэтому просто «низ минус ширина фаски» не годится: у самой
    # нижней грани ширина клетки стремится к нулю, и кружок там уже не
    # помещается. Считаем по настоящему контуру.
    #
    # От маркеров позиция не зависит: они, наоборот, считаются от значка.
    # Обратная зависимость дала бы рекурсию, а главное — значок должен
    # стоять у нижней грани независимо от того, где маркеры.
    lowest = _lowest_icon_center(radius * scale, half)
    # Поднимаем вместе с маркерами: пара «маркеры + значок» должна читаться
    # как одно целое по центру клетки, а не сбиваться к нижней грани.
    return int(cx), int(cy + lowest - icon_group_shift(scale))


def _lowest_icon_center(radius, half):
    """Самое низкое положение центра кружка внутри внутренней области гекса.

    Внутренняя область — контур минус фаска: значок не должен перекрывать
    кромку, которая идёт вдоль всех рёбер. Возвращает смещение от центра
    клетки: чем больше, тем ниже можно опустить кружок.
    """
    step_x = map_config.step_x
    step_y = map_config.step_y
    third = step_y / 3
    half_x = step_x / 2

    def half_width(y):
        distance = abs(y)
        if distance <= third:
            return half_x
        if distance >= 2 * third:
            return 0.0
        return half_x * (2 * third - distance) / third

    lowest = -radius
    # Шаг в полпикселя: точнее не нужно, а перебор дешёвый — круг считается
    # один раз на карту и кэшируется вместе со спрайтом. К ширине фаски
    # добавлен просвет: касание кромки читается как её перекрытие.
    keep = BEVEL_WIDTH + FIGURE_BEVELL_GAP
    position = radius
    while position > -radius:
        fits = True
        for index in range(48):
            angle = 2 * math.pi * index / 48
            x = half * math.cos(angle)
            y = position + half * math.sin(angle)
            if abs(x) + keep > half_width(y):
                fits = False
                break
        if fits:
            lowest = position
            break
        position -= 0.5
    return lowest


def badge_colors(tile_fill=None):
    """Цвета кружка и силуэта значка фигуры.

    Цвета постоянные: силуэт янтарный, плашка тёмная и тёплая. ``tile_fill``
    больше не влияет на выбор — раньше значок менял вид с чёрного гекса на
    белый, и одна и та же фигура читалась как две разные. Аргумент оставлен,
    чтобы вызывающий код и тесты не пришлось переписывать: цвет клетки под
    значком теперь не важен.
    """
    return FIGURE_BADGE_FILL, FIGURE_BADGE_EDGE, FIGURE_BADGE_ICON


def draw_figure_icon(layer, cx, cy, radius, figure_id, scale=1.0,
                     tile_fill=None):
    """Значок фигуры в нижней части клетки, под маркерами влияния.

    Стоит на фиксированной высоте от низа гекса: маркеры подняты вверх, и
    место под ними свободно. Привязка к низу, а не к маркерам, нужна, чтобы
    значок не прыгал при смене «звезда ↔ точки».

    Вид значка не зависит от клетки: янтарный силуэт на тёмной тёплой
    плашке. Плашка отделяет силуэт от светлого гекса, а на чёрном гексе
    сливается с ним и оставляет чистый контур.

    tile_fill принимается для совместимости и на отрисовку не влияет.
    """
    if not figure_id:
        return
    size = figure_icon_size(scale)
    half = size / 2
    fill, edge, icon_color = badge_colors(tile_fill)

    center = figure_icon_center(cx, cy, radius, scale)
    pg.draw.circle(layer, fill, center, int(half))
    pg.draw.circle(layer, edge, center, int(half), 1)

    icon = icon_image(figure_id, figure_silhouette_size(scale), icon_color)
    layer.blit(icon, icon.get_rect(center=center))



def make_marker_sprite(radius, net, tile_fill, scale=1.0, pad=SPRITE_PAD,
                       lift=0):
    """Только маркеры влияния, без заливки и границы.

    Спрайт ложится поверх клетки, поэтому в нём прозрачно всё, кроме самих
    маркеров. Размер тот же, что у гекса, — так центры совпадают.
    """
    size = int(2 * (radius * scale + pad)) + 2
    cx = cy = size / 2
    layer = pg.Surface((size, size), pg.SRCALPHA)
    draw_markers(layer, cx, cy, radius * scale, net, tile_fill, scale,
                 lift=lift)
    return layer.convert_alpha()


class SpriteCache:
    """Кэширует спрайты по (владелец, состояние, масштаб, тема, объём)."""

    # Шагов на единицу масштаба. При 20 зум 0.45 и 1.0 ложатся на разные
    # ступени, а соседние ступени отличаются на 5% — пересчёт незаметен.
    SCALE_STEPS = 20

    # Верхняя граница кэша с запасом над максимальным зумом камеры (2.2).
    MAX_SCALE = 3.0

    def __init__(self):
        self._cache = {}
        self._zone_cache = {}
        self._hover_cache = {}

    @staticmethod
    def quantize(scale):
        steps = round(scale * SpriteCache.SCALE_STEPS)
        limit = round(SpriteCache.MAX_SCALE * SpriteCache.SCALE_STEPS)
        steps = max(1, min(limit, steps))
        return steps / SpriteCache.SCALE_STEPS

    def clear(self):
        self._cache = {}
        self._zone_cache = {}
        self._hover_cache = {}

    def zone_sprite(self, net, owner=0, scale=1.0, lift=0):
        """Маркеры влияния для клетки с владельцем owner.

        owner нужен, чтобы подобрать обводку под заливку клетки: на чёрном
        гексе тёмный маркер требует светлого контура. Заливки у спрайта нет —
        клетка под ним остаётся собой.

        lift — подъём маркеров вверх. Передаётся, когда под ними стоит значок
        фигуры; без значка маркеры остаются в центре клетки.
        """
        if not net:
            return None
        quantized = self.quantize(scale)
        key = (net, owner, quantized, lift)
        cached = self._zone_cache.get(key)
        if cached is not None:
            return cached
        sprite = make_marker_sprite(map_config.radius, net,
                                    theme.tile_fill(owner), scale=quantized,
                                    lift=lift)
        self._zone_cache[key] = sprite
        return sprite

    def hex_sprite(self, owner, scale=1.0, hover=False, border=True):
        """Спрайт гекса.

        owner — 0 для пустой ячейки, 1 и 2 для игроков;
        hover — оставлен для совместимости и на отрисовку не влияет:
        подсветка теперь отдельный спрайт без заливки (см. ``hover_ring``),
        иначе она закрывала бы гекс под курсором;
        border — рисовать ли границу клетки.
        """
        quantized = self.quantize(scale)
        key = (theme.name, volume.name, owner, hover, border, quantized)
        cached = self._cache.get(key)
        if cached is not None:
            return cached

        sprite = make_hex_sprite(
            map_config.radius,
            theme.tile_fill(owner),
            theme.seam if border else None,
            scale=quantized,
            # Грани получают только гексы игроков: у пустых ячеек их нет.
            volume=volume.enabled and bool(owner),
        )
        self._cache[key] = sprite
        return sprite

    def hover_ring(self, scale=1.0):
        """Спрайт кольца подсветки — только кольцо, без заливки.

        Отдельно от ``hex_sprite``: кольцо рисуется поверх готовой клетки,
        и спрайт с заливкой закрыл бы гекс под курсором.
        """
        quantized = self.quantize(scale)
        key = (theme.name, quantized)
        cached = self._hover_cache.get(key)
        if cached is not None:
            return cached
        sprite = make_hover_ring(map_config.radius, scale=quantized)
        self._hover_cache[key] = sprite
        return sprite


cache = SpriteCache()
