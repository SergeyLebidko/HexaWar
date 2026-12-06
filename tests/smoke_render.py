"""Headless-проверка отрисовки: собирает кадры без окна и сохраняет PNG.

Запуск:

    SDL_VIDEODRIVER=dummy python tests/smoke_render.py

Скрипт не заменяет тесты математики: он ловит ошибки, которые видны только
при сборке спрайтов и кадров (например, несовпадение аргументов или цвет,
который нельзя нарисовать).
"""
import os
import sys

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Корень нужен для пакета hexawar и config.py, который лежит рядом с запуском.
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import pygame as pg  # noqa: E402

OUT_DIR = os.path.join(ROOT, 'screenshots')
os.makedirs(OUT_DIR, exist_ok=True)

from hexawar.view.camera import Camera  # noqa: E402
from config import map_config, volume  # noqa: E402
from hexawar.view.hud import HUD_HEIGHT, Hud  # noqa: E402
from hexawar.view.mapview import MapView  # noqa: E402
from hexawar.view.renderer import Renderer  # noqa: E402
from hexawar.settings import W, H  # noqa: E402
from hexawar.view.showcase import Showcase  # noqa: E402
from hexawar.view.sprites import cache  # noqa: E402
from hexawar.theme import THEMES, theme  # noqa: E402
from hexawar.core.tilemap import TileMap  # noqa: E402
from hexawar.view.background import Background  # noqa: E402


def build(size='S', theme_name='light', volume_enabled=True):
    map_config.set_size(size)
    theme.current = THEMES[theme_name]
    volume.set(volume_enabled)
    cache.clear()
    sc = pg.display.set_mode((W, H))
    tilemap = TileMap()
    tilemap.demo_split()
    camera = Camera()
    camera.set_viewport(0, HUD_HEIGHT, W, H)
    camera.set_map(map_config.width, map_config.height, fit=(size == 'S'))
    if size != 'S':
        camera.zoom = 1.0
        camera.clamp()
    view = MapView(sc, tilemap, camera)
    hud = Hud(sc)
    hud.set_stats(camera.zoom, tilemap.counts(), 60)
    hud.set_owner(1)
    showcase = Showcase(sc)
    background = Background(sc)
    renderer = Renderer(sc, background, [view, hud, showcase])
    renderer.draw()
    return sc, view, hud, showcase, renderer


def save(sc, name):
    path = os.path.join(OUT_DIR, name)
    pg.image.save(sc, path)
    print('saved', path)


def main():
    pg.init()

    sc, view, hud, showcase, renderer = build('S', 'light', True)
    save(sc, 'smoke-light-small.png')

    # Наведение: подсветка должна появиться без полной перерисовки.
    view.set_hover((4, 4))
    renderer.draw()
    save(sc, 'smoke-light-hover.png')

    sc, view, hud, showcase, renderer = build('S', 'dark', True)
    save(sc, 'smoke-dark-small.png')

    sc, view, hud, showcase, renderer = build('M', 'light', True)
    save(sc, 'smoke-light-medium.png')

    sc, view, hud, showcase, renderer = build('L', 'dark', True)
    save(sc, 'smoke-dark-large.png')

    sc, view, hud, showcase, renderer = build('S', 'light', False)
    save(sc, 'smoke-light-flat.png')

    sc, view, hud, showcase, renderer = build('S', 'light', True)
    showcase.toggle()
    renderer.invalidate_all()
    renderer.draw()
    save(sc, 'smoke-showcase.png')

    pg.quit()
    print('ok')


if __name__ == '__main__':
    main()
