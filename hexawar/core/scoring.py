"""Подсчёт очков партии.

Очки считаются по итоговому положению: свои гексы и пустые клетки, которые
игрок контролирует. Контроль — это перевес влияния 3 и больше, то же правило,
что и при постановке гексов (см. core/influence.py).

Модуль не знает про pygame: на вход подаётся карта и номера фракций, на
выходе — числа. Поэтому счёт проверяется тестами без окна, и его же
переиспользует ИИ, оценивая свои ходы.
"""
from hexawar.core.influence import BLACK, CONTROL_THRESHOLD, WHITE, influence_map


def influence_of(tilemap):
    """Карта влияния для текущего положения на поле."""
    from hexawar.core.rules import tiles_of
    return influence_map(tiles_of(tilemap), tilemap.cols, tilemap.rows)


def score_with(tilemap, influence, owner):
    """Очки игрока при готовой карте влияния.

    Отдельная функция нужна ИИ: он перебирает ходы и считает счёт много раз
    на одном и том же поле, а пересчёт влияния — самая дорогая часть.
    """
    total = 0
    for row, tiles in enumerate(tilemap.tiles):
        for col, tile in enumerate(tiles):
            if tile.owner == owner:
                total += 1
                continue
            if tile.owner:
                # Чужой гекс очков не приносит, даже если клетка в зоне
                # влияния: считаются только свои гексы и пустая земля.
                continue
            entry = influence.get((col, row))
            if entry is None or not entry.controlled_by(owner):
                continue
            total += 1
    return total


def score(tilemap, owner):
    """Очки игрока на текущем поле."""
    return score_with(tilemap, influence_of(tilemap), owner)


def scores(tilemap):
    """Очки обоих игроков одним проходом по карте влияния."""
    influence = influence_of(tilemap)
    return {
        BLACK: score_with(tilemap, influence, BLACK),
        WHITE: score_with(tilemap, influence, WHITE),
    }


def winner(tilemap):
    """Кто победил: номер фракции или 0 при ничьей.

    Возвращается номер, а не строка: подписи для интерфейса — дело
    отрисовки, а логике нужен однозначный ответ.
    """
    points = scores(tilemap)
    black, white = points[BLACK], points[WHITE]
    if black == white:
        return 0
    return BLACK if black > white else WHITE


__all__ = ['score', 'scores', 'score_with', 'influence_of', 'winner',
           'CONTROL_THRESHOLD']
