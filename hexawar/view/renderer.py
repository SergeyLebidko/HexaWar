"""Слои отрисовки и сборка кадра.

Идея взята из Hexagon: каждый слой держит полноэкранную поверхность и помнит
только ту область, которая изменилась с прошлого кадра. Статичный кадр тогда
не стоит ничего, а при движении камеры перерисовывается лишь нужная часть.

Карта тоже слой: при прокрутке он инвалидируется целиком, но гексы рисуются
только те, что попали в грязный прямоугольник, поэтому даже большая карта не
замедляет кадр.
"""
import pygame as pg

from hexawar.settings import W, H


def merge_rects(rects):
    """Объединяет пересекающиеся прямоугольники, чтобы не перерисовывать одну
    и ту же область дважды. Список обычно очень короткий (слоёв немного),
    поэтому квадратичная сложность не важна."""
    merged = []
    for rect in rects:
        rect = pg.Rect(rect)
        index = 0
        while index < len(merged):
            if merged[index].colliderect(rect):
                rect = merged.pop(index).union(rect)
                index = 0
            else:
                index += 1
        merged.append(rect)
    return merged


class Layer:
    """Базовый слой отрисовки."""

    def __init__(self, sc, size=None):
        self.sc = sc
        self.size = size or (W, H)
        self.surface = pg.Surface(self.size, pg.SRCALPHA).convert_alpha()
        self.surface.fill((0, 0, 0, 0))
        # Слой рождается полностью грязным: иначе первый кадр его пропустит,
        # и на экране останется один фон.
        self.dirty_rect = self.surface.get_rect()
        self.update_flag = True

    @property
    def bounds(self):
        """Область, которую слой может занимать."""
        return self.surface.get_rect()

    def invalidate(self, rect=None):
        """Помечает область как требующую перерисовки."""
        if rect is None:
            rect = self.bounds
        rect = pg.Rect(rect)
        # Пустой прямоугольник объединять нельзя: он тянет результат к (0, 0).
        if rect.width <= 0 or rect.height <= 0:
            return
        self.dirty_rect = rect if self.dirty_rect is None else self.dirty_rect.union(rect)
        self.update_flag = True

    def update(self):
        """Продвигает анимации слоя. Вызывается каждый кадр."""
        return None

    def redraw(self, rect):
        """Перерисовывает содержимое слоя внутри указанной области."""
        raise NotImplementedError

    def render(self):
        """Перерисовывает изменившуюся область и возвращает её или None."""
        if self.dirty_rect is None:
            self.update_flag = False
            return None

        rect = self.dirty_rect
        self.dirty_rect = None
        self.update_flag = False
        # Обрезка критична: полупрозрачные элементы (тени, свечение) при
        # повторной отрисовке вне области накапливали бы альфу.
        self.surface.set_clip(rect)
        try:
            self.redraw(rect)
        finally:
            self.surface.set_clip(None)
        return rect

    def invalidate_all(self):
        self.invalidate(self.bounds)


class Renderer:
    """Собирает кадр из слоёв, перерисовывая только изменившиеся области."""

    def __init__(self, sc, background, layers):
        self.sc = sc
        self.background = background
        self.layers = layers
        self.full_redraw_pending = True

    def draw(self):
        for layer in self.layers:
            layer.update()

        rects = [rect for rect in (layer.render() for layer in self.layers)
                 if rect is not None]
        if not rects and not self.full_redraw_pending:
            return

        if self.full_redraw_pending:
            # Первый кадр и выход окна из-под другого окна: собираем всё заново.
            self.full_redraw_pending = False
            self.sc.blit(self.background.surface, (0, 0))
            for layer in self.layers:
                self.sc.blit(layer.surface, (0, 0))
            pg.display.update()
            return

        for rect in merge_rects(rects):
            self.sc.blit(self.background.surface, rect.topleft, rect)
            for layer in self.layers:
                self.sc.blit(layer.surface, rect.topleft, rect)

        pg.display.update(rects)

    def invalidate_all(self):
        """Полная перерисовка: нужна при смене темы и выходе окна из-под другого."""
        self.full_redraw_pending = True
        self.background.invalidate()
        for layer in self.layers:
            layer.invalidate_all()
