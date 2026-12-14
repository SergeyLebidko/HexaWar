"""Отрисовка карты.

Слой рисует только те гексы, которые попали в видимую область (и в грязный
прямоугольник слоя), поэтому большая карта стоит столько же, сколько
маленькая: за кадр блитится примерно столько гексов, сколько влезает на экран.

Камера переводит координаты карты в экранные. Зума нет, поэтому центры
клеток всегда попадают в целые пиксели — от этого зависят ровные границы.

Прорисовка идёт в три прохода. Первый — сами клетки: пустые и гексы
игроков. Второй — границы, одной заранее собранной картинкой. Третий —
маркеры влияния поверх них. Так маркеры видны и на пустых клетках, и на
гексах: раньше у зон была своя заливка, и влияние на гексе показать было
нечем.

Анимации не добавляют проходов и не скрывают клетки: карта всегда рисует
клетку сама, а у аниматора спрашивает лишь параметры — масштаб растущего
гекса и долю перехода маркеров. Так у клетки один источник отрисовки, и
кадра «ни карта, ни анимация» не бывает при любых переходах.

Границы не запекаются в спрайт клетки, а рисуются отдельным проходом.
Заливка спрайта — целый полигон по контуру; если бы каждая клетка несла
ещё и свою границу, общая граница получала бы две линии. Вместо этого все
рёбра карты собираются в множество (каждое ровно один раз) и рисуются
сглаженными линиями. Сглаживание здесь принципиально: несглаженный полигон
на диагонали теряет около четверти толщины, и вертикальные рёбра кажутся
вдвое толще наклонных.

Клетка под курсором отличается только рамкой: маркеры и заливка остаются
прежними, поэтому подсветка не стирает информацию о влиянии.
"""
import pygame as pg

from config import map_config
from hexawar.core.hexgrid import pixel_to_offset
from hexawar.view import influence_view
from hexawar.core.hexshape import hex_edge_points, hexagon_from_steps
from hexawar.settings import SEAM_WIDTH
from hexawar.view import sprites
from hexawar.view.renderer import Layer
from hexawar.theme import theme
from hexawar.view.sprites import cache


class MapView(Layer):
    def __init__(self, sc, tilemap, camera):
        Layer.__init__(self, sc)
        self.tilemap = tilemap
        self.camera = camera
        self.hover = None
        self.zones = {}
        # Аниматор подставляется игрой; без него карта рисует как обычно.
        self.animator = None
        # Сетка границ: собирается один раз на карту и только блитится.
        self._border_image = None
        self._border_key = None

    def set_animator(self, animator):
        """Подключает аниматор: карта спрашивает у него параметры кадра."""
        self.animator = animator

    def set_zones(self, zones):
        """Принимает рассчитанное влияние и перерисовывает карту."""
        self.zones = zones or {}
        self.invalidate_all()

    def set_map(self, tilemap, camera):
        self.tilemap = tilemap
        self.camera = camera
        self.hover = None
        self.invalidate_all()

    def screen_center(self, col, row):
        """Экранные координаты центра клетки."""
        # Координаты клетки в пикселях карты считает config: там же лежит
        # геометрия раскладки. Так отрисовка и попадание мышью используют
        # одну и ту же формулу.
        x, y = map_config.tile_center(col, row)
        return self.camera.world_to_screen(x, y)

    def tile_at_screen(self, pos):
        """Клетка под точкой экрана или None."""
        x, y = self.camera.screen_to_world(*pos)
        col, row = pixel_to_offset(x - map_config.radius,
                                   y - map_config.radius,
                                   map_config.radius)
        if self.tilemap.in_bounds(col, row):
            return col, row
        return None

    def visible_range(self, rect):
        """Диапазон столбцов и рядов, попадающий в прямоугольник экрана."""
        world = pg.Rect(
            self.camera.screen_to_world(rect.left, rect.top),
            (rect.width / self.camera.zoom, rect.height / self.camera.zoom),
        )
        step_x = map_config.step_x
        step_y = map_config.step_y
        radius = map_config.radius
        # Запас в один гекс: у спрайта есть тень, и он может чуть выступать
        # за пределы своего прямоугольника.
        first_row = int((world.top - radius) // step_y) - 1
        last_row = int((world.bottom - radius) // step_y) + 1
        # По столбцам запас больше: нечётные ряды сдвинуты вправо на полшага,
        # и в левом верхнем/правом нижнем углу диапазон иначе срезается.
        first_col = int((world.left - radius) // step_x) - 2
        last_col = int((world.right - radius) // step_x) + 2
        return first_col, last_col, first_row, last_row

    def redraw(self, rect):
        self.surface.fill((0, 0, 0, 0), rect)
        tilemap = self.tilemap
        first_col, last_col, first_row, last_row = self.visible_range(rect)
        first_col = max(0, first_col)
        last_col = min(tilemap.cols - 1, last_col)
        options = dict(scale=self.camera.zoom)

        for row, tiles in tilemap.iter_rows(first_row, last_row):
            for col in range(first_col, last_col + 1):
                self._draw_tile(tiles[col], rect, options)

        # Второй проход: границы клеток. Отдельно от заливок, потому что
        # граница должна быть одинаковой толщины на всех рёбрах, а запечённая
        # в спрайт линия ложится неровно при дробных координатах.
        self._draw_borders(rect)

        # Третий проход: маркеры влияния поверх всех клеток. Отдельным
        # проходом, потому что иначе соседний гекс перекрыл бы маркеры
        # своей заливкой.
        for row, tiles in tilemap.iter_rows(first_row, last_row):
            for col in range(first_col, last_col + 1):
                self._draw_markers(tiles[col], rect)

        # Четвёртый проход: подсветка под курсором. Именно последним — сетка
        # швов рисуется целым проходом после клеток и иначе перерезает кольцо
        # пополам серой линией.
        self._draw_hover(rect, options)

    def _draw_hover(self, rect, options):
        """Синее кольцо вокруг клетки под курсором.

        Отдельный проход поверх швов и маркеров: кольцо должно быть целым на
        любом соседстве. Рисуется спрайтом из кэша, поэтому стоит столько же,
        сколько обычная клетка.
        """
        if self.hover is None:
            return
        col, row = self.hover
        if not self.tilemap.in_bounds(col, row):
            return
        x, y = self.screen_center(col, row)
        sprite = cache.hex_sprite(0, hover=True, border=False, **options)
        self._blit(sprite, x, y, rect)

    def _draw_tile(self, tile, rect, options, hover=False):
        state = None
        if self.animator is not None:
            state = self.animator.hex_state((tile.col, tile.row))

        if state is None:
            sprite = cache.hex_sprite(tile.owner, hover=hover, border=False,
                                      **options)
            x, y = self.screen_center(tile.col, tile.row)
            self._blit(sprite, x, y, rect)
            return

        owner, factor = state
        # Подложка — пустая клетка: гекс растёт из неё, поэтому фон под
        # растущим спрайтом не просвечивает.
        empty = cache.hex_sprite(0, border=False, **options)
        x, y = self.screen_center(tile.col, tile.row)
        self._blit(empty, x, y, rect)
        if factor <= 0.01:
            return
        sprite = cache.hex_sprite(owner, border=False, **options)
        image = sprites.scaled_sprite(sprite, factor)
        self._blit(image, x, y, rect)

    def _draw_borders(self, rect):
        """Границы клеток одним блитом заранее собранной сетки.

        Сетка не зависит ни от владельцев клеток, ни от анимаций, поэтому её
        можно нарисовать один раз на карту и потом только класть на место.
        Это важно: сглаженные полигоны на каждую клетку стоили бы около 20 мс
        на кадр, а готовый блит — доли миллисекунды.
        """
        surface = self._border_surface()
        if surface is None:
            return
        left, top = self._border_origin()
        # Источник обрезаем сами: блит с исходным прямоугольником, уходящим
        # в отрицательные координаты, молча не рисует ничего.
        source = rect.move(-left, -top).clip(surface.get_rect())
        if source.width <= 0 or source.height <= 0:
            return
        self.surface.blit(surface, (source.left + left, source.top + top),
                          source)

    def _border_origin(self):
        """Куда класть сетку границ: экранная точка начала координат карты."""
        return self.camera.world_to_screen(0, 0)

    def _border_surface(self):
        """Сетка границ в координатах карты, собранная один раз.

        Каждое геометрическое ребро рисуется ровно один раз. Считать «свои»
        рёбра по клетке и отдельно дорисовывать край оказалось ненадёжно:
        на стыке крайней клетки с соседом ребро попадало в обе категории и
        выходило двойным. Здесь рёбра сначала собираются в множество, и
        повтор уже невозможен по построению.
        """
        key = (map_config.size, self.tilemap.cols, self.tilemap.rows,
               theme.name)
        if self._border_key == key:
            return self._border_image

        width = int(map_config.width) + 4
        height = int(map_config.height) + 4
        image = pg.Surface((width, height), pg.SRCALPHA)
        # Предзаливка цветом шва с нулевой альфой. Без неё сглаженные края
        # получаются темнее: gfxdraw на прозрачной поверхности записывает
        # цвет, уже умноженный на альфу, и полупрозрачный пиксель выглядит
        # почти чёрным. Из-за этого диагональные рёбра казались толще
        # вертикальных — ровно та неровность, которую надо было убрать.
        image.fill(theme.seam + (0,))
        edges = set()
        for row in range(self.tilemap.rows):
            for col in range(self.tilemap.cols):
                x, y = map_config.tile_center(col, row)
                points = hexagon_from_steps(x, y, map_config.step_x,
                                            map_config.step_y)
                # Округление до целых: вершины всех клеток ложатся на одну
                # пиксельную сетку, и стыки совпадают без ступенек.
                points = [(int(round(px)), int(round(py))) for px, py in points]
                for index in range(6):
                    start, end = hex_edge_points(points, index)
                    # Ключ не зависит от направления: сосед обходит то же
                    # ребро в обратную сторону.
                    edges.add(frozenset((start, end)))

        for edge in sorted(tuple(sorted(e)) for e in edges):
            start, end = edge
            sprites.draw_border_segment(image, start, end,
                                        SEAM_WIDTH, theme.seam)

        self._border_image = image.convert_alpha()
        self._border_key = key
        return self._border_image

    def _blit(self, sprite, x, y, rect):
        """Кладёт спрайт по центру клетки, если он пересекает грязную область."""
        left = int(x - sprite.get_width() / 2)
        top = int(y - sprite.get_height() / 2)
        if not rect.colliderect(pg.Rect(left, top, *sprite.get_size())):
            return
        self.surface.blit(sprite, (left, top))

    def _draw_markers(self, tile, rect):
        """Маркеры влияния и значок фигуры.

        Маркеры рисуются выше центра, значок — под ними, у нижней грани.
        Порядок важен: значок не должен наезжать на маркеры, и наоборот —
        поэтому оба рисуются в одном проходе, а не в разных слоях.
        """
        cell = (tile.col, tile.row)
        net = influence_view.net_at(self.zones, *cell)
        x, y = self.screen_center(tile.col, tile.row)
        scale = self.camera.zoom

        state = None
        if self.animator is not None:
            state = self.animator.marker_state(cell)

        # Подъём нужен только когда под маркерами стоит значок: без него
        # маркеры остаются в центре клетки, как раньше.
        lift = sprites.marker_lift(scale) if tile.figure else 0

        if state is None:
            if net:
                sprite = cache.zone_sprite(net, tile.owner, scale=scale,
                                           lift=lift)
                if sprite is not None:
                    self._blit(sprite, x, y, rect)
            self._draw_figure_badge(tile, x, y, rect, scale)
            return

        before, after, t = state
        # Переход рисуется прямо в слое карты: точки переезжают, звезда
        # проявляется. Это дешевле, чем собирать промежуточный спрайт, и не
        # требует второго прохода.
        self.surface.set_clip(rect)
        try:
            sprites.draw_marker_transition(
                self.surface, x, y, map_config.radius * scale,
                before, after, t, theme.tile_fill(tile.owner), scale=scale,
                lift=lift)
            self._draw_figure_badge(tile, x, y, rect, scale)
        finally:
            self.surface.set_clip(None)

    def _draw_figure_badge(self, tile, x, y, rect, scale):
        """Значок типа фигуры у нижней грани гекса.

        У воина значка нет: это базовая фигура, и значок на каждом гексе
        превратился бы в шум. Отсутствие значка и означает «обычный гекс».
        """
        if not tile.figure:
            return
        radius = map_config.radius * scale
        size = sprites.figure_icon_size(scale)
        # Положение берётся из той же функции, что и при рисовании: иначе
        # проверка отсечения считает по одной формуле, а рисуется по другой.
        cx, cy = sprites.figure_icon_center(x, y, radius, scale)
        half = size / 2
        area = pg.Rect(cx - int(half) - 1, cy - int(half) - 1,
                       size + 2, size + 2)
        if not rect.colliderect(area):
            return
        sprites.draw_figure_icon(self.surface, x, y, radius, tile.figure,
                                 scale=scale,
                                 tile_fill=theme.tile_fill(tile.owner))

    def center_world(self, col, row):
        """Центр клетки в координатах карты — нужен отрисовке границы."""
        return map_config.tile_center(col, row)

    def screen_from_world(self, point):
        return self.camera.world_to_screen(*point)

    def set_hover(self, cell):
        """Меняет подсвеченную клетку, перерисовывая только обе.

        Принимает клетку целиком — (col, row) или None, если курсор ушёл с
        карты. Так вызывающему коду не нужно разбирать её на координаты, и
        порядок аргументов не может перепутаться.

        Сравнение с прежней клеткой нужно, чтобы не инвалидировать карту на
        каждое движение мыши: подсветка — единственное, что меняется при
        простом движении курсора.
        """
        if cell is not None and not self.tilemap.in_bounds(*cell):
            cell = None
        if self.hover == cell:
            return
        for old in (self.hover, cell):
            if old is None:
                continue
            x, y = self.screen_center(*old)
            size = map_config.radius * 2 * self.camera.zoom + 60
            self.invalidate(pg.Rect(int(x - size / 2), int(y - size / 2),
                                    int(size), int(size)))
        self.hover = cell

    def repaint_tile(self, col, row):
        """Просит перерисовать одну клетку после смены владельца."""
        x, y = self.screen_center(col, row)
        size = map_config.radius * 2 * self.camera.zoom + 60
        self.invalidate(pg.Rect(int(x - size / 2), int(y - size / 2),
                                int(size), int(size)))
