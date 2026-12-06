"""Камера: прокрутка и зум карты.

Камера хранит центр обзора в координатах карты и масштаб. Перевод
«world -> screen» — это масштабирование вокруг центра видимой области, а не
всего окна: верхнюю полосу занимает панель интерфейса, и карта не должна
прятаться под ней. Обратный перевод — деление.

Карта меньше видимой области центрируется и не прокручивается: край не
уезжает в пустоту, поэтому клик по пустому месту не может «потерять» поле.

Масштаб квантуется кэшем спрайтов, поэтому плавный зум не пересчитывает
картинки на каждый пиксель колеса.
"""
import pygame as pg

from hexawar.settings import H, W

# Пределы зума. Ниже 0.45 гексы становятся неразличимы, выше 2.2 спрайт
# занимает четверть экрана и сетка теряет смысл.
MIN_ZOOM = 0.45
MAX_ZOOM = 2.2


class Camera:
    def __init__(self):
        self.center_x = 0.0
        self.center_y = 0.0
        self.zoom = 1.0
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
    def view_width(self):
        return self.view_right - self.view_left

    @property
    def view_height(self):
        return self.view_bottom - self.view_top

    def set_map(self, width, height, fit=False):
        """Привязывает камеру к новой карте.

        fit=True подбирает масштаб так, чтобы карта целиком влезла в видимую
        область. Так показывается маленькая карта: она не должна выглядеть
        крошечным островком посреди пустого экрана.
        """
        self.map_width = width
        self.map_height = height
        if fit:
            self.zoom = self.fit_zoom()
        self.center_x = width / 2
        self.center_y = height / 2
        self.clamp()

    def fit_zoom(self):
        """Масштаб, при котором карта влезает в видимую область с полями."""
        if not self.map_width or not self.map_height:
            return 1.0
        # Небольшие поля, чтобы гексы не прилипали к краям панели.
        available_w = self.view_width - 60
        available_h = self.view_height - 60
        return min(available_w / self.map_width,
                   available_h / self.map_height,
                   MAX_ZOOM)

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

    def zoom_at(self, screen_x, screen_y, factor):
        """Меняет масштаб, оставляя точку под курсором на месте.

        Без этого зум «уводил» бы карту к центру экрана, и при приближении
        к краю игрок терял бы то место, куда смотрел.
        """
        world_x, world_y = self.screen_to_world(screen_x, screen_y)
        new_zoom = max(MIN_ZOOM, min(MAX_ZOOM, self.zoom * factor))
        if abs(new_zoom - self.zoom) < 1e-6:
            return
        self.zoom = new_zoom
        # После смены масштаба хотим, чтобы world-точка осталась на экране там
        # же: решаем уравнение world_to_screen(world) = screen.
        self.center_x = world_x - (screen_x - (self.view_left + self.view_right) / 2) / self.zoom
        self.center_y = world_y - (screen_y - (self.view_top + self.view_bottom) / 2) / self.zoom
        self.clamp()

    def clamp(self):
        """Не даёт обзору выйти за карту; маленькую карту центрирует."""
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
