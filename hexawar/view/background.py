"""Фон окна: диагональный градиент, виньетка и мелкий шум.

Фон статичен, поэтому строится один раз на каждую тему и дальше только
блитится. Готовые варианты кэшируются по имени темы: переключение туда-сюда
не пересчитывает картинку заново.
"""
import random

import pygame as pg

from hexawar.view.renderer import Layer
from hexawar.settings import BACKGROUND_STEP
from hexawar.theme import theme

# Шум фона берёт случайность из отдельного генератора, чтобы не сбивать
# общий поток случайных чисел игры при переключении темы.
visual_random = random.Random()


class Background(Layer):
    """Статичный фон: градиент, виньетка и мелкий шум."""

    STEP = BACKGROUND_STEP

    def __init__(self, sc):
        Layer.__init__(self, sc)
        self.surface = pg.Surface(self.size).convert()
        self._cache = {}
        self.rebuild()
        self.update_flag = False

    def rebuild(self):
        """Переключает фон на активную тему, собирая её при первом обращении."""
        name = theme.name
        base = self._cache.get(name)
        if base is None:
            base = self._build_theme()
            self._cache[name] = base
        self.surface = base

    def _build_theme(self):
        width, height = self.size
        top = theme['background_top']
        bottom = theme['background_bottom']

        # Градиент считается на маленькой картинке и растягивается.
        sw, sh = 64, 64
        small = pg.Surface((sw, sh)).convert()
        for y in range(sh):
            for x in range(sw):
                t = (x * 0.6 + y) / (sw * 0.6 + sh)
                small.set_at((x, y), (
                    int(top[0] + (bottom[0] - top[0]) * t),
                    int(top[1] + (bottom[1] - top[1]) * t),
                    int(top[2] + (bottom[2] - top[2]) * t),
                ))
        base = pg.transform.smoothscale(small, (width, height)).convert()

        # Виньетка: края чуть темнее центра.
        vw, vh = 90, 60
        vig = pg.Surface((vw, vh)).convert()
        vig_color = theme['vignette']
        for y in range(vh):
            for x in range(vw):
                dx = (x - vw / 2) / (vw / 2)
                dy = (y - vh / 2) / (vh / 2)
                d = min(1.0, (dx * dx + dy * dy) ** 0.5)
                amount = int(vig_color[0] * (d ** 2.4))
                vig.set_at((x, y), (amount, amount, amount))
        base.blit(pg.transform.smoothscale(vig, (width, height)), (0, 0),
                  special_flags=pg.BLEND_RGB_SUB)

        # Шум: убирает полосы и придаёт поверхности зернистость.
        low, high = theme['background_noise']
        columns = (width + self.STEP - 1) // self.STEP
        rows = (height + self.STEP - 1) // self.STEP
        span = high - low + 1
        raw = visual_random.randbytes(columns * rows)
        # Один байт на ячейку вместо трёх: шум серый, каналы совпадают.
        # Значения сразу индексируют палитру, поэтому заводим ровно span цветов.
        data = bytes(byte % span for byte in raw)
        grey = pg.image.frombuffer(data, (columns, rows), 'P')
        grey.set_palette([(low + i, low + i, low + i) for i in range(span)] +
                         [(0, 0, 0)] * (256 - span))
        noise = pg.transform.scale(grey.convert(), (width, height))
        flag = pg.BLEND_RGBA_MIN if theme['background_noise_mode'] == 'min' else pg.BLEND_RGBA_ADD
        base.blit(noise, (0, 0), special_flags=flag)

        return base

    def redraw(self, rect):
        # Фон неизменен: перерисовывать нечего.
        pass
