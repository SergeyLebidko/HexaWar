"""Снимки для README: карта в обеих темах и витрина гексов.

Отличается от smoke_render.py тем, что пишет несколько фиксированных кадров
с «живым» содержимым — такие можно класть в репозиторий.

    SDL_VIDEODRIVER=dummy python tests/make_previews.py
"""
import os
import sys

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Корень нужен для пакета hexawar и config.py, который лежит рядом с запуском.
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import pygame as pg  # noqa: E402

from hexawar.view.background import Background  # noqa: E402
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

OUT_DIR = os.path.join(ROOT, 'screenshots')


def build(size='M', theme_name='light', volume_enabled=True):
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
    renderer = Renderer(sc, Background(sc), [view, hud, showcase])
    return sc, view, hud, showcase, renderer


def save(sc, name):
    path = os.path.join(OUT_DIR, name)
    pg.image.save(sc, path)
    print('saved', path)


def main():
    pg.init()
    os.makedirs(OUT_DIR, exist_ok=True)

    # Тёмная тема — основная, поэтому и превью начинается с неё.
    sc, view, hud, showcase, renderer = build('M', 'dark', True)
    view.set_hover((11, 8))
    renderer.invalidate_all()
    renderer.draw()
    save(sc, 'preview-dark.png')

    sc, view, hud, showcase, renderer = build('M', 'light', True)
    view.set_hover((11, 8))
    renderer.invalidate_all()
    renderer.draw()
    save(sc, 'preview-light.png')

    sc, view, hud, showcase, renderer = build('S', 'dark', False)
    renderer.draw()
    save(sc, 'preview-flat.png')

    sc, view, hud, showcase, renderer = build('S', 'dark', True)
    showcase.toggle()
    renderer.invalidate_all()
    renderer.draw()
    save(sc, 'preview-showcase.png')

    pg.quit()


if __name__ == '__main__':
    main()
