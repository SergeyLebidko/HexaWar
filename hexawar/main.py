"""Игровой цикл.

Окно, обработка ввода и переключение режимов. Логика карты не знает про
pygame, поэтому здесь только связывание: камера, карта, HUD и витрина.
Правила игры появятся в отдельных модулях и будут вызываться из этого же
цикла, не меняя его структуру.
"""
import pygame as pg

from hexawar.core import influence as influence_core
from hexawar.core import rules
from hexawar.view.background import Background
from hexawar.view.camera import Camera
from config import map_config, load_preferences, save_preferences
from hexawar.view.hud import HUD_HEIGHT, Hud
from hexawar.view.mapview import MapView
from hexawar.view.renderer import Renderer
from hexawar.settings import FPS, H, W, WINDOW_TITLE
from hexawar.view.showcase import Showcase
from hexawar.view.sprites import cache
from hexawar.core.tilemap import TileMap

# С каким шагом двигается камера при удержании клавиш. Значение в пикселях
# экрана: при любом зуме карта едет с одинаковой скоростью под рукой.
PAN_SPEED = 9

# Во сколько раз меняется масштаб за один щелчок колеса.
ZOOM_STEP = 1.12


def apply_saved_preferences():
    """Применяет сохранённые настройки. Битый файл просто игнорируется."""
    prefs = load_preferences()
    if not prefs:
        return

    map_config.set_size(prefs.get('map_size', map_config.size))


def store_preferences():
    save_preferences({
        'map_size': map_config.size,
    })


class Game:
    """Состояние окна и связка слоёв.

    Класс появился вместо замыканий: при добавлении правил и меню локальные
    переменные функции стало бы невозможно расширять, а тестировать — тем
    более. Здесь всё состояние собрано в одном месте, а run() остаётся
    тонкой обёрткой над циклом.
    """

    def __init__(self, sc):
        self.sc = sc
        self.clock = pg.time.Clock()
        self.running = True

        self.tilemap = TileMap()
        self.camera = Camera()
        self.mapview = MapView(sc, self.tilemap, self.camera)
        self.hud = Hud(sc)
        self.camera.set_viewport(*self.hud.viewport)
        self.showcase = Showcase(sc)
        self.background = Background(sc)
        self.renderer = Renderer(sc, self.background,
                                 [self.mapview, self.hud, self.showcase])

        self.paint_owner = 1
        self.painting = False
        self.dragging = False
        self.keys = set()
        self._pending_paint = None

        self.reset_map(initial=True)

    # --- карта ---------------------------------------------------------

    def reset_map(self, initial=False):
        """Создаёт карту текущего размера и вписывает её в окно.

        Карта любого размера при переключении показывается целиком: масштаб
        подбирается так, чтобы поле вошло в видимую область. Игрок дальше
        сам приближает нужный участок колесом. Это же касается большой карты:
        увидеть поле целиком, а не кусок в масштабе 1:1, полезнее на старте.
        """
        self.tilemap = TileMap()
        width, height = map_config.width, map_config.height
        self.camera.set_map(width, height, fit=True)
        self.mapview.set_map(self.tilemap, self.camera)
        self.refresh_influence()
        self.hud.set_stats(self.camera.zoom, self.tilemap.counts(), 0)
        if not initial:
            self.renderer.invalidate_all()

    def change_size(self, size):
        if size == map_config.size:
            return
        if not map_config.set_size(size):
            return
        # Спрайты нарисованы под текущий радиус гекса; радиус постоянен, но
        # кэш всё равно сбрасываем, чтобы настройки объёма и темы применились
        # заново, если их меняли в другой сессии.
        cache.clear()
        self.reset_map()
        store_preferences()

    # --- ввод ----------------------------------------------------------

    def handle_event(self, event):
        if event.type == pg.QUIT:
            self.quit()
            return

        if event.type == pg.WINDOWEXPOSED:
            self.renderer.invalidate_all()

        if event.type == pg.KEYDOWN:
            self.keys.add(event.key)
            self._on_key_down(event)
            return
        if event.type == pg.KEYUP:
            self.keys.discard(event.key)
            return

        if event.type == pg.MOUSEMOTION:
            self._on_mouse_motion(event)
            return

        if event.type == pg.MOUSEBUTTONDOWN:
            self._on_mouse_down(event)
            return

        if event.type == pg.MOUSEBUTTONUP:
            self._on_mouse_up(event)
            return

        if event.type == pg.MOUSEWHEEL:
            self._on_wheel(event)
            return

    def _on_key_down(self, event):
        key = event.key
        if key in (pg.K_ESCAPE,):
            if self.showcase.visible:
                self.showcase.close()
                self.renderer.invalidate_all()
            else:
                self.quit()
            return

        if key == pg.K_F2:
            self.showcase.toggle()
            self.renderer.invalidate_all()
            return

        if key == pg.K_g:
            self.demo_split()
            return

        if key == pg.K_0:
            self.set_owner(0)
        elif key == pg.K_1:
            self.set_owner(1)
        elif key == pg.K_2:
            self.set_owner(2)
        elif key == pg.K_F5:
            self.change_size('S')
        elif key == pg.K_F6:
            self.change_size('M')
        elif key == pg.K_F7:
            self.change_size('L')

    def _on_mouse_motion(self, event):
        hud_changed = self.hud.set_hover(event.pos)
        if hud_changed:
            self.hud.refresh()

        if self.dragging:
            self.camera.pan(-event.rel[0], -event.rel[1])
            self.mapview.invalidate_all()
            self.mapview.set_hover(None)
            return

        if self.showcase.visible:
            return

        # Курсор над панелью не должен подсвечивать гекс: панель перекрывает
        # карту, и подсветка оказалась бы под ней.
        if event.pos[1] < HUD_HEIGHT:
            self.mapview.set_hover(None)
            self.hud.set_hint('')
            return

        if self.painting and self._pending_paint is not None:
            # При быстром движении мыши события приходят реже, чем кадры, и
            # линия между соседними точками рвётся. Закрашиваем все клетки
            # на отрезке, чтобы «карандаш» не оставлял дыр.
            tile = self._tile_under(event.pos)
            self._paint_line(self._pending_paint, tile)
            self._pending_paint = tile

        cell = self._tile_under(event.pos)
        self.mapview.set_hover(cell)
        if cell is None:
            self.hud.set_hint('')
        else:
            self.hud.set_hint(rules.describe(self.mapview.zones, cell))

    def _on_mouse_down(self, event):
        # Клики по панели не должны начинать рисование на карте. Кнопки
        # обрабатываются первыми, а остальная площадь панели перехватывается
        # целиком: иначе нажатие на пустое место шапки красило верхний гекс.
        #
        # Это делается до проверки витрины: панель остаётся видимой поверх
        # неё, и кнопкой «Витрина» экран должен закрываться так же, как
        # открывается.
        if event.pos[1] < HUD_HEIGHT:
            if event.button == pg.BUTTON_LEFT:
                action = self.hud.action_at(event.pos)
                if action is not None:
                    self._run_action(action)
            return

        if self.showcase.visible:
            return

        if event.button == pg.BUTTON_LEFT:
            self.painting = True
            self._pending_paint = self._tile_under(event.pos)
            self._paint(*event.pos)

        elif event.button == pg.BUTTON_RIGHT:
            self._erase(*event.pos)

        elif event.button == pg.BUTTON_MIDDLE:
            self.dragging = True

    def _on_mouse_up(self, event):
        if event.button == pg.BUTTON_LEFT:
            self.painting = False
            self._pending_paint = None
        elif event.button == pg.BUTTON_MIDDLE:
            self.dragging = False

    def _on_wheel(self, event):
        factor = ZOOM_STEP if event.y > 0 else 1 / ZOOM_STEP
        # Координаты курсора при событии колеса SDL не передаёт — берём
        # текущую позицию мыши.
        self.camera.zoom_at(*pg.mouse.get_pos(), factor)
        self.mapview.invalidate_all()
        self._sync_stats()

    def _run_action(self, action):
        if isinstance(action, tuple) and action[0] == 'size':
            self.change_size(action[1])
        elif isinstance(action, tuple) and action[0] == 'owner':
            self.set_owner(action[1])
        elif action == 'demo':
            self.demo_split()
        elif action == 'clear':
            self.tilemap.clear()
            # Влияние пересчитывается обязательно: иначе зоны останутся от
            # прежней расстановки, и поле покажет контроль над пустотой.
            self.refresh_influence()
            self._sync_stats()
        elif isinstance(action, tuple) and action[0] == 'zone':
            self.set_zone_style(action[1])
        elif action == 'showcase':
            self.showcase.toggle()
            self.renderer.invalidate_all()

    def set_zone_style(self, style):
        """Меняет вариант отрисовки влияния и сохраняет его в настройках."""
        self.hud.set_zone_style(style)
        self.mapview.set_zone_style(style)
        self._sync_stats()

    # --- действия ------------------------------------------------------

    def _tile_under(self, pos):
        return self.mapview.tile_at_screen(pos)

    def _paint(self, x, y):
        tile = self._tile_under((x, y))
        if tile is not None:
            self._apply_paint(*tile)

    def _erase(self, x, y):
        tile = self._tile_under((x, y))
        if tile is not None:
            self._apply_paint(*tile, owner=0)

    def _paint_line(self, start, end):
        """Закрашивает отрезок между двумя клетками."""
        from hexawar.core.hexgrid import line
        if start is None or end is None:
            return
        for col, row in line(start, end):
            self._apply_paint(col, row)

    def _apply_paint(self, col, row, owner=None):
        """Ставит или снимает гекс по правилам влияния.

        Снятие (owner=0) правилами не ограничено: игрок всегда может стереть
        свою клетку. Постановка идёт через rules.apply_placement, поэтому
        запрет на чужой контроль и снятие окружённых гексов работают
        одинаково для игрока и будущего ИИ.
        """
        owner = self.paint_owner if owner is None else owner
        if owner == 0:
            if self.tilemap.set_owner(col, row, 0):
                self.refresh_influence()
                self._sync_stats()
            return

        report = rules.apply_placement(self.tilemap, col, row, owner)
        if not report.ok:
            # Причина видна в панели: иначе клик просто «не срабатывает»
            # без объяснений.
            self.hud.set_hint(report.reason)
            return
        self.hud.set_hint('')
        self.refresh_influence()
        self._sync_stats()

    def refresh_influence(self):
        """Пересчитывает влияние и передаёт его отрисовке."""
        self.mapview.set_zones(
            influence_core.influence_map(rules.tiles_of(self.tilemap),
                                         self.tilemap.cols, self.tilemap.rows))

    def _sync_stats(self):
        self.hud.set_stats(self.camera.zoom, self.tilemap.counts(),
                           self.clock.get_fps())
        self.hud.refresh()

    def set_owner(self, owner):
        self.paint_owner = owner
        self.hud.set_owner(owner)

    def demo_split(self):
        # Демо ставит владельцев напрямую, в обход правил: иначе мгновенное
        # снятие половины гексов сделало бы кнопку бессмысленной.
        self.tilemap.demo_split()
        self.refresh_influence()
        self._sync_stats()

    def quit(self):
        store_preferences()
        self.running = False

    # --- цикл ----------------------------------------------------------

    def step(self):
        """Один кадр: обработка ввода, прокрутка камеры, отрисовка."""
        for event in pg.event.get():
            self.handle_event(event)

        self._update_pan()
        self.renderer.draw()

    def _update_pan(self):
        if self.showcase.visible:
            return
        dx = dy = 0
        if self.keys & {pg.K_LEFT, pg.K_a}:
            dx += PAN_SPEED
        if self.keys & {pg.K_RIGHT, pg.K_d}:
            dx -= PAN_SPEED
        if self.keys & {pg.K_UP, pg.K_w}:
            dy += PAN_SPEED
        if self.keys & {pg.K_DOWN, pg.K_s}:
            dy -= PAN_SPEED

        if not dx and not dy:
            return
        before = (self.camera.center_x, self.camera.center_y)
        self.camera.pan(dx, dy)
        if (self.camera.center_x, self.camera.center_y) != before:
            # Подсветка привязана к клетке, а не к экрану: при сдвиге камеры
            # старый прямоугольник остался бы висеть на прежнем месте.
            self.mapview.hover = None
            self.mapview.invalidate_all()

    def run(self):
        while self.running:
            self.step()
            self.clock.tick(FPS)


def run():
    pg.init()
    sc = pg.display.set_mode((W, H))
    pg.display.set_caption(WINDOW_TITLE)
    apply_saved_preferences()

    game = Game(sc)
    try:
        game.run()
    finally:
        pg.quit()
