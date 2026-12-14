"""Игровой цикл.

Окно, обработка ввода и переключение режимов. Логика партии живёт в
core/session.py и не знает про pygame, поэтому здесь только связывание:
камера, карта, HUD, экраны и таймер хода компьютера.

Порядок партии: экран выбора размера → игра. Ходят по очереди, первыми
белые (игрок), чёрными играет компьютер. Клик по клетке — ход; после него
компьютер думает короткую паузу, чтобы его ход было видно.
"""
import pygame as pg

from hexawar.core import ai
from hexawar.core import influence as influence_core
from hexawar.core import rules
from hexawar.core import scoring
from hexawar.core.influence import BLACK, WHITE
from hexawar.core.session import (MOVE_LIMITS, Session,
                                  default_figure_limits)
from hexawar.core.tilemap import TileMap
from hexawar.view.animations import Animator
from hexawar.view.background import Background
from hexawar.view.camera import Camera
from hexawar.view.hud import HUD_HEIGHT, Hud
from hexawar.view.mapview import MapView, ZoneOverlay
from hexawar.view.palette import (Palette, PaletteToggle, ResetViewButton,
                                  palette_figures)
from hexawar.view.renderer import Renderer
from hexawar.view.result_screen import ResultScreen
from hexawar.view.start_screen import StartScreen
from hexawar.settings import FPS, H, W, WINDOW_TITLE
from hexawar.view.sprites import cache
from config import map_config, load_preferences, save_preferences

# С каким шагом двигается камера при удержании клавиш. Значение в пикселях
# экрана: при любом зуме карта едет с одинаковой скоростью под рукой.
PAN_SPEED = 9

# Сколько миллисекунд «думает» компьютер. Пауза нужна не для расчётов
# (перебор занимает десятые доли секунды), а чтобы игрок заметил ход.
AI_DELAY_MS = 350

# Стороны по умолчанию: человек играет белыми. Сторону можно поменять на
# экране новой партии — тогда эти значения переопределяются на объекте игры.
HUMAN = WHITE
COMPUTER = BLACK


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
    """Состояние окна и связка слоёв."""

    def __init__(self, sc):
        self.sc = sc
        self.clock = pg.time.Clock()
        self.running = True

        self.tilemap = TileMap()
        self.camera = Camera()
        self.mapview = MapView(sc, self.tilemap, self.camera)
        # Зона влияния — отдельным слоем выше карты: так сдвиг курсора не
        # заставляет перерисовывать гексы под ней.
        self.zone_overlay = ZoneOverlay(sc, self.tilemap, self.camera)
        self.hud = Hud(sc)
        self.camera.set_viewport(*self.hud.viewport)
        # Аниматор не рисует сам: карта спрашивает у него параметры кадра,
        # поэтому здесь достаточно передать его карте.
        self.animator = Animator()
        self.mapview.set_animator(self.animator)
        self.start_screen = StartScreen(sc)
        self.result_screen = ResultScreen(sc)
        # Палитра фигур и её кнопки плавают над полем. Порядок слоёв важен:
        # панель должна быть выше карты, иначе её закроют гексы.
        self.palette = Palette(sc, palette_figures())
        self.palette_toggle = PaletteToggle(sc)
        self.reset_view_button = ResetViewButton(sc)
        self.background = Background(sc)
        self.renderer = Renderer(sc, self.background,
                                 [self.mapview, self.zone_overlay, self.hud,
                                  self.palette,
                                  self.palette_toggle, self.reset_view_button,
                                  self.start_screen, self.result_screen])

        self.session = None
        # За кого играет человек; компьютер получает другую сторону.
        self.human_side = HUMAN
        self.computer_side = COMPUTER
        self.dragging = False
        self.keys = set()
        # Сколько миллисекунд осталось до ответного хода компьютера.
        self._ai_delay = 0

        self.reset_map(initial=True)

    # --- партия --------------------------------------------------------

    def new_game(self, size, human_side=None, limit_moves=True):
        """Начинает новую партию выбранного размера.

        human_side — за кого играет человек; компьютер получает другую
        сторону. Белые всегда ходят первыми, поэтому если человек выбрал
        чёрных, первый ход делает компьютер.

        limit_moves=False отключает ограничение по ходам: партия тогда идёт,
        пока ходить есть куда обоим.
        """
        if human_side in (BLACK, WHITE):
            self.human_side = human_side
        self.computer_side = BLACK if self.human_side == WHITE else WHITE
        if not map_config.set_size(size):
            return
        cache.clear()
        self.reset_map()
        limit = MOVE_LIMITS.get(size, MOVE_LIMITS['M']) if limit_moves else None
        self.session = Session(self.tilemap, limit=limit,
                               figure_limits=default_figure_limits(size))
        self.start_screen.close()
        self.result_screen.visible = False
        self._ai_delay = 0
        store_preferences()
        self._sync_session()
        self.renderer.invalidate_all()
        # Если первым вдруг ходит компьютер — не ждём клика.
        self._schedule_ai_if_needed()

    def reset_map(self, initial=False):
        """Создаёт карту текущего размера и вписывает её в окно."""
        self.tilemap = TileMap()
        width, height = map_config.width, map_config.height
        self.camera.set_map(width, height, fit=True)
        self.mapview.set_map(self.tilemap, self.camera)
        self.zone_overlay.set_map(self.tilemap, self.camera)
        self.refresh_influence()
        self.hud.set_stats(self.tilemap.counts())
        if not initial:
            self.renderer.invalidate_all()

    def _sync_session(self):
        """Передаёт состояние партии в панель и на карту."""
        session = self.session
        if session is None:
            return
        self.refresh_influence()
        points = session.points()
        # Показываем ходы того, чья сейчас очередь: у сторон лимиты считаются
        # независимо, и общий номер хода в партии путал бы. Без лимита
        # ограничивать номер нечем — он растёт свободно.
        current_moves = session.moves.get(session.current, 0) + 1
        if session.limit is None:
            move_number = current_moves
        else:
            move_number = min(current_moves, session.limit)
        self.hud.set_session(session.current, points,
                             move_number, session.limit, session.over)
        self.hud.set_stats(self.tilemap.counts())
        self.hud.refresh()
        self._sync_palette()

    def _sync_palette(self):
        """Передаёт в палитру остатки фигур того, чей сейчас ход.

        Игроку показываются его собственные остатки: чужие он не тратит.
        Воин не ограничен, поэтому его остаток — None.
        """
        session = self.session
        if session is None:
            return
        side = self.human_side
        left = {}
        for figure_id, _, _, _ in self.palette.figures:
            if figure_id == 'warrior':
                left[figure_id] = None
            else:
                left[figure_id] = session.figure_left_for(side, figure_id)
        self.palette.set_left(left)

    def _finish(self):
        """Показывает итоги оконченной партии."""
        self.hud.set_hint('')
        self.result_screen.open(self.session.summary())
        self.renderer.invalidate_all()

    def _schedule_ai_if_needed(self):
        """Ставит паузу перед ходом компьютера, если сейчас его очередь."""
        session = self.session
        if session is None or session.over:
            return
        if session.current != self.computer_side:
            return
        self._ai_delay = AI_DELAY_MS

    def _tick_ai(self, dt_ms):
        """Отсчитывает паузу и делает ход компьютера."""
        session = self.session
        if session is None or session.over:
            return
        if session.current != self.computer_side:
            self._ai_delay = 0
            return
        self._ai_delay -= dt_ms
        if self._ai_delay > 0:
            return
        self._ai_delay = 0
        self._computer_move()

    def _computer_move(self):
        session = self.session
        side = self.computer_side
        # Перебираем не только клетки, но и типы фигур: у них разные зоны,
        # поэтому лучшая клетка для воина не обязательно лучшая для пушки.
        # Остатки передаются, чтобы ИИ берёг редкие фигуры.
        # 'warrior' в палитре — это обычный воин, а в движке он записан как
        # None. Приводим к одному виду, иначе воин считался бы ограниченной
        # фигурой и получал цену.
        figures = [fid for fid in self.palette_types()
                   if fid != 'warrior'
                   and session.figure_available(side, fid)]
        left = {None: None}
        for fid in figures:
            left[fid] = session.figure_left_for(side, fid)

        choice = ai.choose_turn(self.tilemap, side, figures=figures,
                                left=left,
                                moves_left=session.limit_for(side))
        before = dict(self.mapview.zones)
        if choice is None:
            # Ходить некуда — пропускаем ход. Партия закончится сама,
            # если пропуск случится и у игрока.
            session.pass_turn()
            self._after_turn(None, before)
        else:
            (col, row), figure = choice
            report = session.play(col, row, figure)
            self._after_turn(report, before)

    def palette_types(self):
        """Идентификаторы всех фигур, которые умеет ставить игра.

        Берутся из палитры: там уже собраны фигуры из каталога figures с
        их подписями, и другого списка типов в игре нет.
        """
        return [entry[0] for entry in self.palette.figures]

    def _after_turn(self, report=None, before_zones=None):
        """Общие действия после любого хода: анимации, обновление, конец."""
        self._sync_session()
        self._start_animations(report, before_zones)
        # Под курсором мог оказаться другой гекс: ход его поставил или снял,
        # значит и зона предпросмотра изменилась.
        self._refresh_zone_preview()
        self.renderer.invalidate_all()
        if self.session.over:
            self._finish()
        else:
            self._schedule_ai_if_needed()

    def _human_move(self, col, row):
        """Ход игрока по клику."""
        session = self.session
        if session is None or session.over:
            return
        if session.current != self.human_side:
            self.hud.set_hint('сейчас ход компьютера')
            return
        figure = self._selected_figure()
        before = dict(self.mapview.zones)
        report = session.play(col, row, figure)
        if not report.ok:
            self.hud.set_hint(report.reason)
            return
        self.hud.set_hint('')
        self._after_turn(report, before)

    def _selected_figure(self):
        """Какая фигура поставится кликом по клетке; None — обычный воин.

        При закрытой палитре ставится только воин. Панель — единственное
        место, где выбирают тип, и когда её не видно, выбранная в ней фигура
        не должна срабатывать: игрок закрыл панель и ждёт простого хода, а не
        траты последней гаубицы. Выбор при этом не сбрасывается — открыв
        панель снова, игрок увидит прежнюю фигуру.
        """
        if not self.palette.visible:
            return None
        figure_id = self.palette.selected
        if figure_id == 'warrior':
            return None
        return figure_id

    def _start_animations(self, report, before_zones):
        """Сообщает аниматору, что изменилось после хода.

        Три вещи: поставленный гекс растёт, снятые сжимаются, а у клеток со
        сменой влияния маркеры переходят из прежнего состояния в новое.
        """
        if self.session is None:
            return

        if report is not None and report.placed:
            col, row = report.placed
            tile = self.tilemap.tile(col, row)
            self.animator.appear_hex((col, row), tile.owner)

        for cell in (report.removed if report else []):
            # Владелец уже стёрт, поэтому цвет берём у того, кто ходил:
            # правила снимают только чужие гексы.
            owner = 2 if self.session.current == 1 else 1
            self.animator.vanish_hex(cell, owner)

        if before_zones is None:
            return

        from hexawar.view import influence_view
        for row, tiles in enumerate(self.tilemap.tiles):
            for tile in tiles:
                cell = (tile.col, tile.row)
                was = influence_view.net_at(before_zones, *cell)
                now = influence_view.net_at(self.mapview.zones, *cell)
                self.animator.set_markers(cell, was, now)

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
        if key == pg.K_ESCAPE:
            # Открытая палитра закрывается первой: игрок ждёт этого, а не
            # выхода из игры.
            if self.palette.visible:
                self.palette.close()
                self.renderer.invalidate_all()
                return
            if self.result_screen.visible or self.start_screen.visible:
                # Из карточки итогов Esc возвращает к выбору размера: так
                # проще начать заново, чем искать кнопку.
                self.result_screen.visible = False
                self.start_screen.open()
                self.renderer.invalidate_all()
            elif self.session is not None and self.session.over:
                self.start_screen.open()
                self.renderer.invalidate_all()
            else:
                self.quit()
            return

    def _on_mouse_motion(self, event):
        # Экраны перекрывают карту, поэтому наведение обрабатывается ими
        # первыми — иначе подсветка кнопок «под» карточкой не работала бы.
        for screen in (self.result_screen, self.start_screen):
            if screen.visible:
                if screen.set_hover(event.pos):
                    return
                break
        else:
            changed = any(layer.set_hover(event.pos) for layer in
                          (self.palette_toggle, self.reset_view_button,
                           self.palette))
            if self.hud.set_hover(event.pos):
                changed = True
            if changed:
                self.renderer.invalidate_all()

        if self.dragging:
            self.camera.pan(-event.rel[0], -event.rel[1])
            self.mapview.invalidate_all()
            self.mapview.set_hover(None)
            return

        if self._blocked():
            return

        # Курсор над палитрой не подсвечивает клетку под ней: панель
        # перекрывает карту, и подсветка была бы не видна.
        if self.palette.visible and self.palette.panel_rect.collidepoint(event.pos):
            self.mapview.set_hover(None)
            return

        # Курсор над панелью не должен подсвечивать гекс: панель перекрывает
        # карту, и подсветка оказалась бы под ней.
        if event.pos[1] < HUD_HEIGHT:
            self.mapview.set_hover(None)
            self.hud.set_hint('')
            return

        # Подсказку о влиянии не показываем: она и так видна по точкам и
        # звёздам в клетках, а строка нужна для сообщений о запрещённом ходе.
        # Сообщение снимается при новом наведении, иначе оно залипает.
        self.hud.set_hint('')
        cell = self._tile_under(event.pos)
        self.mapview.set_hover(cell)
        self.zone_overlay.set_preview(self._zone_preview_for(cell))

    def _zone_preview_for(self, cell):
        """Что показать в предпросмотре зоны под курсором.

        На занятой клетке — фигуру, что там стоит: игроку полезно видеть, на
        что влияет своя фигура и чем угрожает чужая. На пустой — ту, что
        выбрана в палитре: это предпросмотр будущего хода.

        Возвращает (клетка, тип фигуры) или None, если показывать нечего.
        """
        if cell is None:
            return None
        tile = self.tilemap.tile(*cell)
        if tile is None:
            return None
        figure = tile.figure if tile.owner else self._selected_figure()
        return (cell, figure)

    def _refresh_zone_preview(self):
        """Пересчитывает зону под курсором, не дожидаясь движения мыши.

        Нужна, когда меняется выбранная фигура: клетка под курсором та же,
        а зона у неё уже другая.
        """
        cell = self.mapview.hover
        if cell is None:
            return
        self.mapview.set_hover(cell)
        self.zone_overlay.set_preview(self._zone_preview_for(cell))
        self.renderer.invalidate_all()

    def _blocked(self):
        """Перекрыт ли доступ к карте открытым экраном."""
        return self.start_screen.visible or self.result_screen.visible

    def _on_mouse_down(self, event):
        if event.button != pg.BUTTON_LEFT:
            # Правая кнопка двигает поле: так его можно увести из-под
            # палитры. Средняя оставлена на тот же случай — привычка из
            # браузеров, и обе работают одинаково.
            if (event.button in (pg.BUTTON_RIGHT, pg.BUTTON_MIDDLE)
                    and not self._blocked()):
                self.dragging = True
            return

        # Экраны получают клик первыми: под ними карта, и без этого клик по
        # карточке ставил бы гекс в клетку под ней.
        for screen in (self.result_screen, self.start_screen):
            if screen.visible:
                action = screen.action_at(event.pos)
                if action is not None:
                    self._run_action(action)
                return

        # Кнопки у краёв и палитра лежат поверх карты: клик по ним не
        # должен ставить гекс в клетку под ними.
        for layer in (self.palette_toggle, self.reset_view_button,
                      self.palette):
            action = layer.action_at(event.pos)
            if action is not None:
                self._run_action(action)
                return

        # Панель перехватывает клики целиком: иначе нажатие на пустое место
        # шапки ставило бы гекс в верхнюю клетку.
        if event.pos[1] < HUD_HEIGHT:
            action = self.hud.action_at(event.pos)
            if action is not None:
                self._run_action(action)
            return

        cell = self._tile_under(event.pos)
        if cell is not None:
            self._human_move(*cell)

    def _on_mouse_up(self, event):
        if event.button in (pg.BUTTON_RIGHT, pg.BUTTON_MIDDLE):
            self.dragging = False

    def _on_wheel(self, event):
        # Зума больше нет: размер гекса подобран так, чтобы поле влезало в
        # окно, и масштаб фиксирован. Колесо ничего не делает.
        return

    def _run_action(self, action):
        if isinstance(action, tuple) and action[0] == 'size':
            self.start_screen.select_size(action[1])
        elif isinstance(action, tuple) and action[0] == 'side':
            self.start_screen.select_side(action[1])
        elif action == 'toggle_limit':
            self.start_screen.toggle_limit()
        elif action == 'toggle_palette':
            self.palette.toggle()
            # Закрытая панель меняет фигуру по умолчанию на воина, значит и
            # предпросмотр зоны под курсором должен смениться сразу.
            self._refresh_zone_preview()
            self.renderer.invalidate_all()
        elif action == 'reset_view':
            self.camera.set_map(map_config.width, map_config.height)
            self.mapview.invalidate_all()
            self.renderer.invalidate_all()
        elif isinstance(action, tuple) and action[0] == 'pick':
            if self.palette.select(action[1]):
                # Курсор стоит на месте, но предпросмотр зоны уже другой:
                # без этого пришлось бы шевельнуть мышью, чтобы увидеть
                # зону вновь выбранной фигуры.
                self._refresh_zone_preview()
        elif action == 'start':
            self.new_game(self.start_screen.selected,
                          self.start_screen.human_side,
                          self.start_screen.limit_moves)
        elif action == 'new_game':
            # Из карточки итогов и из панели — сначала выбор размера.
            self.result_screen.visible = False
            self.start_screen.open()
            self.renderer.invalidate_all()

    # --- действия ------------------------------------------------------

    def _tile_under(self, pos):
        return self.mapview.tile_at_screen(pos)

    def refresh_influence(self):
        """Пересчитывает влияние и передаёт его отрисовке.

        Считает через rules.influence_of: там же учитываются зоны фигур.
        Отдельный расчёт по владельцам показывал бы у офицера силу 1 вместо
        2, и картинка расходилась бы с правилами.
        """
        self.mapview.set_zones(rules.influence_of(self.tilemap))

    def _sync_stats(self):
        self.hud.set_stats(self.tilemap.counts())
        self.hud.refresh()

    def quit(self):
        store_preferences()
        self.running = False

    # --- цикл ----------------------------------------------------------

    def step(self):
        """Один кадр: обработка ввода, таймер компьютера, отрисовка."""
        for event in pg.event.get():
            self.handle_event(event)

        self._tick_ai(self.clock.get_time())
        self._update_pan()
        # Анимации живут по времени, а не по кадрам: длительность не зависит
        # от частоты. Завершённые клетки перерисовываются обычным путём.
        for cell in self.animator.advance():
            self.mapview.repaint_tile(*cell)
        self.renderer.draw()

    def _update_pan(self):
        if self._blocked():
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
