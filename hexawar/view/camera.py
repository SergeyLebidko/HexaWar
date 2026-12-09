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
        """Не даёт обзору выйти за карту; маленькую карту центрирует.

        Центр привязывается к целому пикселю. Иначе у карты с нечётной
        шириной (большая — 1219 px) центр приходится на полпикселя, и все
        клетки на экране сдвигаются на 0.5 px. Заливка и границы тогда
        ложатся на разные доли пикселя, и шов снова становится неровным.
        Сдвиг центра на полпикселя незаметен, а ровность границ возвращает.
        """
        half_w = self.view_width / 2 / self.zoom
        half_h = self.view_height / 2 / self.zoom

        if self.map_width <= half_w * 2:
            self.center_x = self.map_width / 2
        else:
            self.center_x = max(half_w, min(self.map_width - half_w, self.center_x))

        if self.map_height <= half_h * 2:
            self.center_y = self.map_height / 2
        else:
            self.center_y = max(half_h, min(self.map_height - half_h, self.center_y))

        self.center_x = round(self.center_x)
        self.center_y = round(self.center_y)
