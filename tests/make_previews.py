"""Снимки для README: карта и панель.

Запуск:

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

from config import map_config  # noqa: E402
from hexawar.core.tilemap import TileMap  # noqa: E402
from hexawar.settings import H, W  # noqa: E402
from hexawar.view.background import Background  # noqa: E402
from hexawar.view.camera import Camera  # noqa: E402
from hexawar.view.hud import HUD_HEIGHT, Hud  # noqa: E402
from hexawar.view.mapview import MapView, ZoneOverlay  # noqa: E402
from hexawar.view.palette import (Palette, PaletteToggle,  # noqa: E402
                                  ResetViewButton, palette_figures)
from hexawar.view.start_screen import StartScreen  # noqa: E402
from hexawar.view.renderer import Renderer  # noqa: E402
from hexawar.view.sprites import cache  # noqa: E402

OUT_DIR = os.path.join(ROOT, 'screenshots')


def build(size='M'):
    map_config.set_size(size)
    cache.clear()

    sc = pg.display.set_mode((W, H))
    tilemap = TileMap()
    tilemap.demo_split()
    # На превью показываем сильные фигуры: иначе не видно ни значков на
    # поле, ни того, что палитра ими пользуется. Набор берётся из каталога,
    # поэтому новая фигура попадёт на снимок сама.
    from hexawar.core.figures import load_all
    strong = [fid for fid in load_all() if fid != 'warrior']
    spots = ((6, 4), (8, 6), (7, 8), (5, 6), (9, 4), (7, 5))
    for cell, figure_id in zip(spots, strong):
        tilemap.set_owner(cell[0], cell[1], 2, figure_id)

    # Камера всегда вписывает карту — так же, как это делает игра при
    # переключении размера. Превью должны совпадать с тем, что видит игрок.
    camera = Camera()
    camera.set_viewport(0, HUD_HEIGHT, W, H)
    camera.set_map(map_config.width, map_config.height, fit=True)

    view = MapView(sc, tilemap, camera)
    hud = Hud(sc)
    hud.set_stats(tilemap.counts())
    from hexawar.core.scoring import Score
    hud.set_session(2, {1: Score(6, 3), 2: Score(4, 1)}, 1, 40, False)
    # Палитра и кнопки вида: игрок видит их на любом кадре, значит превью
    # без них показывало бы не то, что есть в игре.
    palette = Palette(sc, palette_figures())
    # Показываем остатки, как в партии: иначе превью выглядело бы иначе.
    from hexawar.core.session import default_figure_limits
    limits = default_figure_limits(map_config.size)
    palette.set_left({fid: (None if fid == 'warrior' else limits[fid])
                      for fid in limits})
    palette.open()
    # Слой зоны влияния — тот же, что в игре: без него превью не показало бы
    # подсветку зоны под курсором.
    overlay = ZoneOverlay(sc, tilemap, camera)
    renderer = Renderer(sc, Background(sc),
                        [view, overlay, hud, palette, PaletteToggle(sc),
                         ResetViewButton(sc)])
    return sc, view, hud, renderer, overlay


def save(sc, name):
    path = os.path.join(OUT_DIR, name)
    pg.image.save(sc, path)
    print('saved', path)


def main():
    pg.init()
    os.makedirs(OUT_DIR, exist_ok=True)

    sc, view, hud, renderer, overlay = build('M')
    # Курсор над фигурой: на снимке видно и кольцо, и подсветку её зоны
    # влияния. Берём не первую попавшуюся, а фигуру с компактной зоной:
    # у пулемёта тридцать клеток врозь, и на превью это читается как шум.
    spots = ((6, 4), (8, 6), (7, 8), (5, 6), (9, 4), (7, 5))
    for cell in spots:
        tile = view.tilemap.tiles[cell[1]][cell[0]]
        if tile.figure == 'officer':
            view.set_hover(cell)
            overlay.set_preview((cell, tile.figure))
            break
    else:
        view.set_hover((7, 6))
    renderer.invalidate_all()
    renderer.draw()
    save(sc, 'preview-dark.png')

    sc, view, hud, renderer, overlay = build('L')
    renderer.invalidate_all()
    renderer.draw()
    save(sc, 'preview-large.png')

    # Экран новой партии: видно выбор размера, стороны и переключатель
    # лимита ходов.
    sc, view, hud, renderer, overlay = build('M')
    screen = StartScreen(sc)
    screen.open()
    renderer.layers.append(screen)
    renderer.invalidate_all()
    renderer.draw()
    save(sc, 'preview-start.png')

    pg.quit()


if __name__ == '__main__':
    main()
