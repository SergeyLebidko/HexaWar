"""Камера: положение карты в окне.

Зума больше нет: масштаб всегда 1.0, а размер гекса задаётся геометрией
карты (см. `config.py`). Так вершины всех клеток ложатся на целые пиксели,
и границы выходят ровными — при дробном масштабе шов тоньше на одних
рёбрах и толще на других.

Камера хранит центр обзора в координатах карты. Карта меньше видимой
области центрируется и не прокручивается: край не уезжает в пустоту,
поэтому клик по пустому месту не может «потерять» поле.
"""
import pygame as pg

from hexawar.settings import H, W

# Какая доля поля обязана оставаться в окне при сдвиге. Поле можно уводить
# под панель и за края, но не дальше: иначе игрок «терял» бы карту и не
# понимал, куда она делась.
KEEP_VISIBLE = 2 / 3


class Camera:
    def __init__(self):
        self.center_x = 0.0
        self.center_y = 0.0
        self.map_width = 0.0
        self.map_height = 0.0

        # Видимая область окна: полоса сверху занята панелью. Координаты в
        # пикселях экрана.
        self.view_top = 0
        self.view_bottom = H
        self.view_left = 0
        self.view_right = W

    def set_viewport(self, left, top, right, bottom):
        """Задаёт область окна, доступную карте."""
        self.view_left = left
        self.view_top = top
        self.view_right = right
        self.view_bottom = bottom
        self.clamp()

    @property
    def zoom(self):
        """Масштаб всегда единица: зума нет.

        Свойство осталось, потому что масштаб участвует в формулах перевода
        координат и в отрисовке. Когда масштаб был переменным, границы
        клеток выходили неровными: дробный шаг сетки ложился на пиксели
        по-разному. Теперь масштаб фиксирован, а размер поля задаётся
        геометрией карты.
        """
        return 1.0

    @property
    def view_width(self):
        return self.view_right - self.view_left

    @property
    def view_height(self):
        return self.view_bottom - self.view_top

    def set_map(self, width, height, fit=False):
        """Привязывает камеру к новой карте и центрирует её.

        fit оставлен для совместимости вызовов: поле всегда рисуется в
        масштабе 1.0, поэтому подгонять нечего — размер гекса уже подобран
        в геометрии карты так, чтобы поле влезло в окно.
        """
        self.map_width = width
        self.map_height = height
        self.center_x = width / 2
        self.center_y = height / 2
        self.clamp()

    def world_to_screen(self, x, y):
        return ((x - self.center_x) * self.zoom + (self.view_left + self.view_right) / 2,
                (y - self.center_y) * self.zoom + (self.view_top + self.view_bottom) / 2)

    def screen_to_world(self, x, y):
        return ((x - (self.view_left + self.view_right) / 2) / self.zoom + self.center_x,
                (y - (self.view_top + self.view_bottom) / 2) / self.zoom + self.center_y)

    def visible_world_rect(self):
        """Прямоугольник карты, попадающий в видимую область."""
        left, top = self.screen_to_world(self.view_left, self.view_top)
        right, bottom = self.screen_to_world(self.view_right, self.view_bottom)
        return pg.Rect(int(left) - 2, int(top) - 2,
                       int(right - left) + 4, int(bottom - top) + 4)

    def pan(self, dx, dy):
        """Сдвигает обзор на смещение в пикселях экрана."""
        self.center_x += dx / self.zoom
        self.center_y += dy / self.zoom
        self.clamp()

    def clamp(self):
        """Держит обзор так, чтобы поле не ушло из вида целиком.

        Поле можно двигать в любую сторону, даже под панель и за края окна:
        это нужно, чтобы освободить место для палитры фигур. Ограничение
        одно — в окне должно оставаться видно не меньше доли поля
        (``KEEP_VISIBLE``). По каждой оси отдельно: так проще проверить и
        понятнее, чем считать видимую площадь.

        Центр привязывается к целому пикселю. Иначе у карты с нечётной
        шириной центр приходится на полпикселя, и все клетки на экране
        сдвигаются на 0.5 px. Заливка и границы тогда ложатся на разные
        доли пикселя, и шов снова становится неровным. Сдвиг центра на
        полпикселя незаметен, а ровность границ возвращает.
        """
        self.center_x = self._clamp_axis(self.center_x, self.map_width,
                                         self.view_left, self.view_right)
        self.center_y = self._clamp_axis(self.center_y, self.map_height,
                                         self.view_top, self.view_bottom)

    def _clamp_axis(self, center, size, view_start, view_end):
        """Ограничивает центр обзора по одной оси.

        Считаем в координатах экрана: где стоит поле и сколько его видно
        при заданном центре. Разрешено всё, при чём видимая часть не меньше
        ``KEEP_VISIBLE`` от размера поля.
        """
        if size <= 0:
            return center

        middle = (view_start + view_end) / 2
        # Левый край поля на экране при текущем центре обзора.
        left = middle - center

        # Уводить можно, пока видимая часть не меньше доли поля. Крайние
        # положения левого края: при сдвиге влево от поля остаётся keep,
        # при сдвиге вправо — тот же кусок должен начинаться до конца окна.
        keep = size * KEEP_VISIBLE
        min_left = view_start + keep - size
        max_left = view_end - keep

        if min_left > max_left:
            # Поле меньше, чем нужно оставить видимым: держим по центру.
            left = middle - size / 2
        else:
            left = max(min_left, min(max_left, left))

        return round(middle - left)
