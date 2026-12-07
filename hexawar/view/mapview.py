"""Отрисовка карты.

Слой рисует только те гексы, которые попали в видимую область (и в грязный
прямоугольник слоя), поэтому большая карта стоит столько же, сколько
маленькая: за кадр блитится примерно столько гексов, сколько влезает на экран.

Камера переводит координаты карты в экранные; спрайты берутся из кэша по
текущему масштабу. Так как зум у камеры квантован, кэш всегда попадает, а
соседние гексы не расходятся на доли пикселя.

Порядок отрисовки: сначала пустые клетки с зонами влияния, потом гексы
игроков, потом граница контроля. Граница идёт последней, иначе соседние
гексы перекрыли бы её своими гранями.
"""
import pygame as pg

from config import map_config
from hexawar.core.hexgrid import pixel_to_offset
from hexawar.view import influence_view
from hexawar.view.renderer import Layer
from hexawar.view.sprites import cache


class MapView(Layer):
    def __init__(self, sc, tilemap, camera):
        Layer.__init__(self, sc)
        self.tilemap = tilemap
        self.camera = camera
        self.hover = None
        self.zones = {}
        self.zone_style = 'fill+dots'

    def set_zone_style(self, style):
        """Меняет вариант отрисовки влияния и просит перерисовать карту."""
        if style == self.zone_style:
            return
        self.zone_style = style
        self.invalidate_all()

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

        hover_tile = None
        for row, tiles in tilemap.iter_rows(first_row, last_row):
            for col in range(first_col, last_col + 1):
                if self.hover == (col, row):
                    # Подсвеченную клетку рисуем последней: соседние гексы
                    # наезжают на неё своей тенью и срезают кольцо.
                    hover_tile = tiles[col]
                    continue
                self._draw_tile(tiles[col], rect, options)

        if hover_tile is not None:
            self._draw_tile(hover_tile, rect, options, hover=True)

        # Граница контроля — поверх гексов: иначе соседние спрайты срежут её
        # своими гранями и от линии останутся обрывки. Вариант C рисуется
        # без границы: он показывает только заливку.
        if self.zone_style in ('fill-outline', 'fill+dots', 'fill+bars'):
            influence_view.draw_control_outline(
                self.surface, self, rect, first_col, last_col,
                first_row, last_row)

    def _draw_tile(self, tile, rect, options, hover=False):
        if tile.owner:
            sprite = cache.hex_sprite(tile.owner, hover=hover, **options)
        elif hover:
            # Пустая клетка под курсором остаётся с кольцом, но сохраняет
            # заливку зоны: иначе подсветка «съедала» бы влияние.
            sprite = cache.hex_sprite(0, hover=True, **options)
        else:
            net = influence_view.net_at(self.zones, tile.col, tile.row)
            sprite = cache.zone_sprite(net, self.zone_style,
                                       scale=self.camera.zoom)
        x, y = self.screen_center(tile.col, tile.row)
        # Выравнивание в целые пиксели: иначе у соседних гексов появляются
        # разные зазоры из-за округления.
        left = int(x - sprite.get_width() / 2)
        top = int(y - sprite.get_height() / 2)
        area = pg.Rect(left, top, *sprite.get_size())
        if not rect.colliderect(area):
            return
        self.surface.blit(sprite, (left, top))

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
