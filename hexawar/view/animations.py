"""Анимации появления и исчезновения гексов и маркеров влияния.

Главное решение, отличающее эту версию от прежних попыток: **клетку всегда
рисует карта**, а не отдельный слой. Слой анимаций не перекрывает карту и не
скрывает клетки — он лишь подсказывает, как их нарисовать в этот момент.

Почему так. Раньше анимируемую клетку карта пропускала, а рисовал слой
анимаций. Два места рисования одной клетки неизбежно расходились на кадре
завершения: карта уже не рисовала, слой уже не рисовал — на 16 мс в клетке
оставался фон, и это читалось как моргание. Теперь источника отрисовки один,
и такого кадра не бывает по построению.

Анимации хранят только логическое состояние — кто, что и как давно началось.
Параметры отрисовки (зум, спрайты) карта подставляет сама, поэтому модуль не
знает ни про камеру, ни про кэш спрайтов.
"""
import pygame as pg

# Длительности в миллисекундах. Появление короче исчезновения: приятнее,
# когда фигура встаёт быстро, а уходит неспешно.
HEX_APPEAR_MS = 180
HEX_VANISH_MS = 220
MARKER_MS = 320
STAR_MS = 200

# С какого и до какого масштаба растёт гекс. Не с нуля: клетка, сжатая в
# точку, появляется рывком.
HEX_MIN_SCALE = 0.2


def _is_star(net):
    """Звезда ли на клетке: тот же порог, что и в правилах."""
    from hexawar.core.influence import CONTROL_THRESHOLD
    return abs(net) >= CONTROL_THRESHOLD


def _same_look(before, after):
    """Выглядят ли маркеры одинаково — тогда анимация не нужна.

    Рисунок маркеров зависит не от числа влияния, а от того, что нарисовано:
    звезда это или N точек. Поэтому 3 -> 4 у звезды — та же звезда, и
    перерисовывать её незачем. Без этой проверки звезда гасла и проступала
    заново при каждом усилении влияния рядом, и это читалось как моргание.
    """
    if _is_star(before) or _is_star(after):
        # Звезда: значение имеет и сторона — чёрная или белая.
        if _is_star(before) and _is_star(after):
            return (before > 0) == (after > 0)
        return False
    # Точки: рисуется ровно min(6, |net|) штук, сторона — цвет.
    if (before > 0) != (after > 0):
        return False
    return min(6, abs(before)) == min(6, abs(after))


class HexAnimation:
    """Гекс растёт при постановке и сжимается при снятии."""

    __slots__ = ('cell', 'owner', 'appearing', 'start', 'duration')

    def __init__(self, cell, owner, appearing, now):
        self.cell = cell
        self.owner = owner
        self.appearing = appearing
        self.start = now
        self.duration = HEX_APPEAR_MS if appearing else HEX_VANISH_MS

    def progress(self, now):
        if self.duration <= 0:
            return 1.0
        return min(1.0, (now - self.start) / self.duration)

    def finished(self, now):
        return now - self.start >= self.duration

    def scale(self, now):
        """Масштаб гекса: при появлении растёт, при снятии убывает."""
        t = self.progress(now)
        if self.appearing:
            return HEX_MIN_SCALE + (1.0 - HEX_MIN_SCALE) * t
        return 1.0 - (1.0 - HEX_MIN_SCALE) * t


class MarkerAnimation:
    """Переход маркеров: точки переезжают и появляются, звезда растёт.

    Хранятся только прежнее и новое значения перевеса. Как именно их
    сопоставить и нарисовать, решает отрисовка: логике незачем знать про
    координаты точек.
    """

    __slots__ = ('cell', 'before', 'after', 'start', 'duration')

    def __init__(self, cell, before, after, now):
        self.cell = cell
        self.before = before
        self.after = after
        self.start = now
        self.duration = MARKER_MS

    def progress(self, now):
        """Доля перехода от 0 до 1.

        Ограничена снизу нулём: маркеры клетки могут ждать окончания
        анимации гекса, и до этого момента разность отрицательная. Без
        нижней границы из неё получалась отрицательная прозрачность и
        отрисовка падала.
        """
        if self.duration <= 0:
            return 1.0
        return max(0.0, min(1.0, (now - self.start) / self.duration))

    def finished(self, now):
        return now - self.start >= self.duration


class Animator:
    """Набор идущих анимаций и их продвижение по времени.

    Время берётся из `pygame.time.get_ticks`, а не из кадров: длительность
    тогда не зависит от частоты кадров. На 30 FPS анимация просто получит
    вдвое меньше шагов, но не станет вдвое длиннее.
    """

    def __init__(self):
        self.hexes = {}
        self.markers = {}

    def clear(self):
        self.hexes = {}
        self.markers = {}

    @property
    def busy(self):
        return bool(self.hexes or self.markers)

    # --- запуск --------------------------------------------------------

    def appear_hex(self, cell, owner):
        self.hexes[cell] = HexAnimation(cell, owner, True,
                                        pg.time.get_ticks())
        # Маркеры на этой клетке рисуются сразу в конечном виде: две
        # анимации на одной клетке спорят друг с другом.
        self.markers.pop(cell, None)

    def vanish_hex(self, cell, owner):
        self.hexes[cell] = HexAnimation(cell, owner, False,
                                        pg.time.get_ticks())
        self.markers.pop(cell, None)

    def set_markers(self, cell, before, after):
        """Смена маркеров: счёт точек, звезда или пустая клетка.

        Анимация нужна только когда меняется НАРИСОВАННОЕ: звезда появилась
        или пропала, число точек изменилось, сторона сменилась. Усиление
        влияния у уже имеющейся звезды визуально ничего не меняет, и
        анимация там была бы лишним морганием.

        Если на клетке идёт анимация гекса, маркеры ждут её окончания:
        звезда не должна проступать сквозь ещё не исчезнувший гекс.
        """
        if _same_look(before, after):
            return
        animation = MarkerAnimation(cell, before, after, pg.time.get_ticks())
        if cell in self.hexes:
            # Начало отложим до момента, когда гекс доиграет.
            animation.start += self.hexes[cell].duration
        self.markers[cell] = animation

    # --- чтение состояния для отрисовки --------------------------------

    def hex_state(self, cell, now=None):
        """(владелец, масштаб) или None, если гекс не анимируется."""
        animation = self.hexes.get(cell)
        if animation is None:
            return None
        now = pg.time.get_ticks() if now is None else now
        return animation.owner, animation.scale(now)

    def marker_state(self, cell, now=None):
        """(было, стало, доля перехода) или None."""
        animation = self.markers.get(cell)
        if animation is None:
            return None
        now = pg.time.get_ticks() if now is None else now
        return animation.before, animation.after, animation.progress(now)

    # --- продвижение ---------------------------------------------------

    def advance(self):
        """Убирает завершённые анимации и возвращает затронутые клетки.

        Завершённые тоже попадают в список: последний кадр нужно
        перерисовать обычным путём, иначе на клетке останется недорисованный
        промежуточный спрайт.
        """
        if not self.busy:
            return set()
        now = pg.time.get_ticks()
        touched = set()

        for cell, animation in list(self.hexes.items()):
            touched.add(cell)
            if animation.finished(now):
                del self.hexes[cell]
                # Маркеры этой клетки ждали окончания гекса — сдвигаем их
                # начало, если отложенное время ещё не наступило.
                marker = self.markers.get(cell)
                if marker is not None and marker.start > now:
                    marker.start = now

        for cell, animation in list(self.markers.items()):
            touched.add(cell)
            if animation.finished(now):
                del self.markers[cell]

        return touched
