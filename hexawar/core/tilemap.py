"""Карта: клетки, владение и обход видимой области.

Карта плоская: рельефа пока нет, у каждой клетки владелец (0 — ничей,
1 — чёрные, 2 — белые) и тип фигуры (None — обычный воин). Логика не знает
про pygame: ни спрайтов, ни цветов, только координаты и номера. Это позволит
добавить правила и ИИ без правки отрисовки.
"""
from config import map_config


class Tile:
    __slots__ = ('col', 'row', 'owner', 'figure')

    def __init__(self, col, row, owner=0, figure=None):
        self.col = col
        self.row = row
        self.owner = owner
        # Идентификатор фигуры или None для обычного воина. Воин — базовая
        # фигура, поэтому её не надо хранить отдельным значением: None
        # означает ровно «обычный гекс», и старые данные остаются валидными.
        self.figure = figure

    @property
    def coords(self):
        return self.col, self.row

    def clear(self):
        """Освобождает клетку: снимает и владельца, и фигуру."""
        self.owner = 0
        self.figure = None

    def __repr__(self):
        if self.figure:
            return 'Tile(%d, %d, owner=%d, %s)' % (
                self.col, self.row, self.owner, self.figure)
        return 'Tile(%d, %d, owner=%d)' % (self.col, self.row, self.owner)


class TileMap:
    """Прямоугольная карта в offset-координатах (раскладка odd-r)."""

    def __init__(self, cols=None, rows=None):
        self.cols = cols if cols is not None else map_config.cols
        self.rows = rows if rows is not None else map_config.rows
        # Хранение по строкам: сосед по столбцу — соседний элемент списка,
        # обход видимой области — срез строки.
        self.tiles = [[Tile(col, row) for col in range(self.cols)]
                      for row in range(self.rows)]

    def in_bounds(self, col, row):
        return 0 <= col < self.cols and 0 <= row < self.rows

    def tile(self, col, row):
        if self.in_bounds(col, row):
            return self.tiles[row][col]
        return None

    def set_owner(self, col, row, owner, figure=None):
        """Ставит владельца и тип фигуры.

        Тип сбрасывается, если владелец сменился: чужая фигура не может
        остаться на клетке после снятия. При снятии (owner=0) клетка
        освобождается целиком.
        """
        tile = self.tile(col, row)
        if tile is None:
            return False
        if tile.owner == owner and tile.figure == figure:
            return False
        if owner == 0:
            tile.clear()
            return True
        tile.owner = owner
        tile.figure = figure
        return True

    def paint(self, col, row, owner):
        """Красит клетку и возвращает список изменившихся клеток.

        Возвращается список, а не флаг: HUD и камера сами решают, что
        перерисовать, а логике не приходится знать про прямоугольники.
        """
        tile = self.tile(col, row)
        if tile is None:
            return []
        if tile.owner == owner:
            return []
        if owner == 0:
            tile.clear()
        else:
            tile.owner = owner
            tile.figure = None
        return [tile]

    def clear(self):
        for row in self.tiles:
            for tile in row:
                tile.clear()

    def demo_split(self):
        """Делит карту пополам между игроками.

        Демонстрационная раскраска: нужна, чтобы сразу видеть два цвета
        рядом на одном экране, а не красить поле вручную. Граница идёт по
        диагонали, чтобы на стыке встречались все варианты соседства.
        """
        for row in self.tiles:
            for tile in row:
                # Небольшой наклон: граница не вертикальная и не совпадает с
                # осью сетки, поэтому на ней видны гексы обоих цветов вперемешку.
                split = self.cols * 0.5 + (tile.row - self.rows * 0.5) * 0.6
                tile.owner = 1 if tile.col < split else 2

    def counts(self):
        """Сколько клеток у каждого игрока: для панели со статистикой."""
        result = {0: 0, 1: 0, 2: 0}
        for row in self.tiles:
            for tile in row:
                result[tile.owner] = result.get(tile.owner, 0) + 1
        return result

    def iter_rows(self, first_row, last_row):
        """Итератор по строкам в указанном диапазоне, обрезанном по карте."""
        start = max(0, first_row)
        stop = min(self.rows - 1, last_row)
        for row in range(start, stop + 1):
            yield row, self.tiles[row]
