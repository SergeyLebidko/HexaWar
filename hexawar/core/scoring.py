"""Подсчёт очков партии.

Правило простое и проверяемое глазами по полю:

* каждый свой гекс даёт 1 очко;
* каждая своя звезда даёт 2 очка.

Звезда стоит на клетке, которую игрок контролирует, — перевес влияния 3 и
больше в его пользу (см. core/influence.py). Неважно, пустая клетка под
звездой или на ней стоит свой гекс: клетка со своим гексом внутри своей же
зоны даёт 1 за гекс и 2 за звезду, то есть 3 очка.

Звезда на чужом гексе тоже возможна: гекс принадлежит противнику, а влияние
вокруг сильнее у этого игрока. Тогда противник получает 1 за свой гекс, а
звезду забирает тот, чьё влияние сильнее. Очки сторон считаются независимо,
поэтому «двойной счёт» одной клетки — это нормально.

Модуль не знает про pygame: на вход подаётся карта и номера фракций, на
выходе — числа. Поэтому счёт проверяется тестами без окна, и его же
переиспользует ИИ, оценивая свои ходы.
"""
from hexawar.core.influence import BLACK, CONTROL_THRESHOLD, WHITE, influence_map

# Сколько очков даёт один свой гекс и одна своя звезда.
HEX_POINTS = 1
STAR_POINTS = 2


class Score:
    """Разбивка очков игрока: гексы, звёзды и сумма.

    Отдельный класс, а не кортеж: интерфейсу нужна разбивка («22 гекса + 18
    звёзд»), а логике — итог. Так одно и то же значение не приходится
    раскладывать в двух местах по-разному.
    """

    __slots__ = ('hexes', 'stars')

    def __init__(self, hexes=0, stars=0):
        self.hexes = hexes
        self.stars = stars

    @property
    def hex_points(self):
        return self.hexes * HEX_POINTS

    @property
    def star_points(self):
        return self.stars * STAR_POINTS

    @property
    def total(self):
        return self.hex_points + self.star_points

    def __eq__(self, other):
        if not isinstance(other, Score):
            return NotImplemented
        return self.hexes == other.hexes and self.stars == other.stars

    def __repr__(self):
        return 'Score(hexes=%d, stars=%d, total=%d)' % (
            self.hexes, self.stars, self.total)


def influence_of(tilemap):
    """Карта влияния для текущего положения на поле."""
    from hexawar.core.rules import tiles_of
    return influence_map(tiles_of(tilemap), tilemap.cols, tilemap.rows)


def score_with(tilemap, influence, owner):
    """Разбивка очков игрока при готовой карте влияния.

    Отдельная функция нужна ИИ: он перебирает ходы и считает счёт много раз
    на одном и том же поле, а пересчёт влияния — самая дорогая часть.
    """
    hexes = 0
    stars = 0
    for row, tiles in enumerate(tilemap.tiles):
        for col, tile in enumerate(tiles):
            if tile.owner == owner:
                hexes += 1
            entry = influence.get((col, row))
            if entry is not None and entry.controlled_by(owner):
                stars += 1
    return Score(hexes, stars)


def score(tilemap, owner):
    """Разбивка очков игрока на текущем поле."""
    return score_with(tilemap, influence_of(tilemap), owner)


def scores(tilemap):
    """Разбивка очков обоих игроков одним проходом по карте влияния."""
    influence = influence_of(tilemap)
    return {
        BLACK: score_with(tilemap, influence, BLACK),
        WHITE: score_with(tilemap, influence, WHITE),
    }


def totals(tilemap):
    """Итоговые очки обоих игроков — то, что нужно для победителя и панели."""
    points = scores(tilemap)
    return {BLACK: points[BLACK].total, WHITE: points[WHITE].total}


def winner(tilemap):
    """Кто победил: номер фракции или 0 при ничьей.

    Возвращается номер, а не строка: подписи для интерфейса — дело
    отрисовки, а логике нужен однозначный ответ.
    """
    points = totals(tilemap)
    black, white = points[BLACK], points[WHITE]
    if black == white:
        return 0
    return BLACK if black > white else WHITE


__all__ = ['score', 'scores', 'score_with', 'influence_of', 'totals',
           'winner', 'Score', 'HEX_POINTS', 'STAR_POINTS',
           'CONTROL_THRESHOLD']
