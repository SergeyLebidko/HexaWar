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
from hexawar.settings import (BEVEL_STEP, BEVEL_WIDTH, SEAM_WIDTH, SPRITE_PAD)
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
                    glow=None, volume=False):
    """Собирает гекс как спрайт: заливка и, при желании, граница.

    Контур берётся из шагов сетки, а не из радиуса: только так вершины
    соседних клеток совпадают пиксель в пиксель (см. ``hexagon_from_steps``).

    radius — радиус гекса в пикселях до масштабирования (задаёт размер
    спрайта; сам контур считается из шагов);
    fill — цвет заливки клетки;
    border — цвет границы между клетками или None, если границу рисует
    карта отдельным проходом;
    pad — запас вокруг гекса под кольцо подсветки;
    glow — цвет подсветки (используется для ячейки под курсором);
    volume — добавить фаску по рёбрам (только для гексов игроков).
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

    if glow:
        # Подсветка — яркое кольцо по всей кромке. Подсвеченная клетка
        # рисуется последней, поэтому её кольцо ложится поверх соседей.
        glow_points = hexagon_from_steps(cx, cy, map_config.step_x * scale * 0.97,
                                         map_config.step_y * scale * 0.97)
        width = max(2, int(round(3 * scale)))
        pg.draw.polygon(layer, glow, glow_points, width)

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
#
# 16 px — это 24% высоты гекса на большой карте. Больше поднимать нельзя:
# круг из шести точек подойдёт к сужению у верхней вершины и выйдет за грань.
MARKER_LIFT = 16

# Поправка размера значка на смещение маркеров: значок стоит на
# фиксированной высоте от низа гекса, а не от маркеров. Иначе при смене
# «звезда ↔ точки» он прыгал бы вверх-вниз.
FIGURE_ICON_GAP = 3

# Оформление кружка со значком фигуры.
#
# Кружок обязан читаться на любой клетке: на светлой и на тёмной. Один
# постоянный цвет тут не работает — тёмный кружок сливается с чёрным гексом.
# Поэтому цвета две пары, и выбор идёт по яркости клетки под значком: на
# тёмной клетке кружок светлый с тёмным силуэтом, на светлой — наоборот.
# Это то же правило, что у маркеров влияния: они тоже подбирают цвет под
# заливку клетки.
FIGURE_BADGE_DARK_FILL = (26, 34, 44)
FIGURE_BADGE_DARK_EDGE = (150, 166, 182)
FIGURE_BADGE_DARK_ICON = (226, 240, 246)

FIGURE_BADGE_LIGHT_FILL = (232, 240, 248)
FIGURE_BADGE_LIGHT_EDGE = (96, 112, 132)
FIGURE_BADGE_LIGHT_ICON = (26, 34, 44)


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
FIGURE_ICON_SIZES = {'S': 40, 'M': 28, 'L': 23}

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


def figure_icon_center(cx, cy, radius, scale=1.0):
    """Центр значка фигуры на экране.

    Единственное место, где считается положение значка: отрисовка и
    проверка отсечения берут его отсюда. Когда формула была записана дважды,
    они разошлись — значок рисовался в одном месте, а отсекался по другому,
    и появлялся только при перерисовке клетки (при наведении на кнопки).

    Значок стоит между маркерами (они подняты на MARKER_LIFT) и нижней
    гранью гекса, вплотную под маркерами. Выше нельзя: круг наедет на точки
    силы. Отсчёт идёт от низа маркеров, а не от низа гекса — так значок
    занимает свободную полосу целиком.

    По вертикали кружок ограничен ещё и внутренней областью: он не должен
    перекрывать фаску, которая идёт вдоль всех рёбер. Поэтому центр
    поднимается от нижней грани на ширину фаски.
    """
    size = figure_icon_size(scale)
    half = size / 2
    # Низ маркеров: сдвиг вверх плюс вынос точек вниз. Худший случай —
    # шесть точек, они выходят ниже звезды. Отсчёт от переданного cy: функция
    # возвращает координату слоя, а не смещение от центра клетки.
    markers_bottom = (cy - MARKER_LIFT * scale + radius * 0.30
                      + _dot_radius(scale) + 2)
    icon_cy = markers_bottom + FIGURE_ICON_GAP * scale + half
    # Не заходим на фаску снизу: её ширина отнимается от нижней грани.
    limit = cy + radius - BEVEL_WIDTH * scale - half - 1
    return int(cx), int(min(icon_cy, limit))


def badge_colors(tile_fill):
    """Цвета кружка и силуэта для клетки с заданной заливкой.

    На тёмной клетке кружок светлый, на светлой — тёмный. Иначе значок
    сливается с полем: тёмный кружок на чёрном гексе читается как пятно без
    границы.
    """
    if _luminance(tile_fill) < 128:
        return (FIGURE_BADGE_LIGHT_FILL, FIGURE_BADGE_LIGHT_EDGE,
                FIGURE_BADGE_LIGHT_ICON)
    return (FIGURE_BADGE_DARK_FILL, FIGURE_BADGE_DARK_EDGE,
            FIGURE_BADGE_DARK_ICON)


def draw_figure_icon(layer, cx, cy, radius, figure_id, scale=1.0,
                     tile_fill=None):
    """Значок фигуры в нижней части клетки, под маркерами влияния.

    Стоит на фиксированной высоте от низа гекса: маркеры подняты вверх, и
    место под ними свободно. Привязка к низу, а не к маркерам, нужна, чтобы
    значок не прыгал при смене «звезда ↔ точки».

    tile_fill — заливка клетки под значком. По её яркости выбирается пара
    цветов: на тёмной клетке кружок светлый, на светлой тёмный. Без заливки
    берётся тёмный вариант — он годится для пустой клетки.
    """
    if not figure_id:
        return
    size = figure_icon_size(scale)
    half = size / 2
    if tile_fill is None:
        fill, edge, icon_color = (FIGURE_BADGE_DARK_FILL,
                                  FIGURE_BADGE_DARK_EDGE,
                                  FIGURE_BADGE_DARK_ICON)
    else:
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

    @staticmethod
    def quantize(scale):
        steps = round(scale * SpriteCache.SCALE_STEPS)
        limit = round(SpriteCache.MAX_SCALE * SpriteCache.SCALE_STEPS)
        steps = max(1, min(limit, steps))
        return steps / SpriteCache.SCALE_STEPS

    def clear(self):
        self._cache = {}
        self._zone_cache = {}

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
        hover — подсветка кольцом;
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
            glow=theme['hover_glow'] if hover else None,
            # Грани получают только гексы игроков: у пустых ячеек их нет.
            volume=volume.enabled and bool(owner),
        )
        self._cache[key] = sprite
        return sprite


cache = SpriteCache()
