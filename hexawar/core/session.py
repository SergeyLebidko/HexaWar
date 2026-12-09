"""Состояние партии: чей ход, счёт, конец игры.

Партия — это надстройка над картой и правилами. Она помнит, кто ходит,
сколько ходов сделано и закончилась ли игра, но ничего не знает про
отрисовку: благодаря этому её можно прогнать целиком в тестах, без окна.

Правила конца:

* у каждого игрока может быть ограниченное число ходов (лимит задаётся при
  создании; ``limit=None`` отключает его совсем);
* если игрок не может ходить — ход переходит противнику (пропуск);
* с лимитом игра кончается, когда он исчерпан у обоих; без лимита —
  только когда ходить не может никто. Лимит считается по сделанным ходам,
  а не по номеру хода в партии: пропуск не съедает попытку.

Очки считаются в момент окончания: свои гексы плюс пустые клетки под
своим контролем. Это же число видно в панели по ходу партии.
"""
from hexawar.core import scoring
from hexawar.core.influence import BLACK, WHITE
from hexawar.core.rules import Report, apply_placement, has_moves

# Лимит ходов на игрока по размеру карты. Чем больше поле, тем больше
# успевает поместиться гексов, поэтому лимит растёт вместе с ним.
MOVE_LIMITS = {
    'S': 25,
    'M': 40,
    'L': 60,
}

DEFAULT_LIMIT = MOVE_LIMITS['M']

# Кто ходит первым. Договорено: белые.
FIRST = WHITE


def other(owner):
    return BLACK if owner == WHITE else WHITE


class Session:
    """Партия на карте: очередь ходов, лимит и итог."""

    def __init__(self, tilemap, limit=DEFAULT_LIMIT, first=FIRST):
        self.tilemap = tilemap
        # None означает «без лимита»: партия идёт, пока есть куда ходить.
        self.limit = limit
        self.current = first
        self.moves = {BLACK: 0, WHITE: 0}
        self.over = False
        # 'playing' | 'finished' — отдельный флаг от over нужен интерфейсу,
        # чтобы отличить «ещё играем» от «уже поздно».
        self.state = 'playing'
        # Причина конца — короткая строка для карточки результатов.
        self.finish_reason = ''

        # Партия без ходов или без единой доступной клетки не начинается
        # вовсе. Иначе игрок видел бы поле, но не мог сделать ни шага.
        if self.limit_for(first) == 0:
            self._end('лимит ходов исчерпан')
        elif not has_moves(tilemap, first):
            self._end('играть некуда')

    # --- ходы ----------------------------------------------------------

    @property
    def unlimited(self):
        """Игра идёт без ограничения по числу ходов."""
        return self.limit is None

    def limit_for(self, owner):
        """Сколько ходов осталось игроку; None — если лимита нет."""
        if self.unlimited:
            return None
        return max(0, self.limit - self.moves.get(owner, 0))

    def can_play(self, owner):
        """Может ли игрок сделать ход: не кончились ходы и есть куда ставить."""
        if self.over:
            return False
        if self.limit_for(owner) == 0:
            return False
        return has_moves(self.tilemap, owner)

    def play(self, col, row):
        """Ход текущего игрока. Возвращает отчёт правил.

        Если ход невозможен, отчёт несёт причину, а состояние не меняется:
        интерфейс показывает её в подсказке.
        """
        if self.over:
            return Report(reason='партия окончена')
        if self.limit_for(self.current) == 0:
            return Report(reason='ходы кончились')

        report = apply_placement(self.tilemap, col, row, self.current)
        if not report.ok:
            return report

        self.moves[self.current] += 1
        self._advance()
        return report

    def pass_turn(self):
        """Пропустить ход: у текущего игрока нет ни одной доступной клетки."""
        if self.over:
            return
        self._advance()

    def _advance(self):
        """Передаёт ход тому, кто может играть, и закрывает партию.

        Очередь идёт по кругу, но игрок без доступных клеток или с
        исчерпанным лимитом пропускается. Двух шагов достаточно: если после
        передачи хода играть не может и противник, партия окончена.
        """
        for _ in range(2):
            self.current = other(self.current)
            if self.can_play(self.current):
                return

        if not self.unlimited and all(
                self.limit_for(side) == 0 for side in (BLACK, WHITE)):
            self._end('лимит ходов исчерпан')
        else:
            self._end('играть некуда')

    def _end(self, reason):
        self.over = True
        self.state = 'finished'
        self.finish_reason = reason

    # --- итоги ---------------------------------------------------------

    def points(self):
        """Разбивка очков обоих игроков по текущему полю.

        Возвращает Score на каждую сторону: интерфейсу нужна разбивка
        («22 гекса + 18 звёзд»), а не одно число.
        """
        return scoring.scores(self.tilemap)

    def point_totals(self):
        """Итоговые очки сторон одним числом — для панели и сравнения."""
        return scoring.totals(self.tilemap)

    def winner(self):
        """Победитель (1, 2 или 0 при ничьей) на момент вызова."""
        return scoring.winner(self.tilemap)

    def summary(self):
        """Данные для карточки результатов."""
        return {
            'points': self.points(),
            'totals': self.point_totals(),
            'winner': self.winner(),
            'reason': self.finish_reason,
            'moves': dict(self.moves),
            'limit': self.limit,
        }

    def __repr__(self):
        return 'Session(current=%d, moves=%s, over=%s)' % (
            self.current, self.moves, self.over)
