"""Фигуры: типы гексов и их зоны влияния.

Фигура описана отдельным файлом в каталоге ``figures``. В файле только то,
что отличает одну фигуру от другой:

* ``name`` — как фигура называется в игре;
* ``power`` — список клеток, на которые она влияет.

Клетки заданы смещениями в axial-координатах относительно самой фигуры и
силой 1 или 2. Своя клетка в список не входит: фигура на себя не влияет.

Почему axial, а не offset. Offset-координаты (col, row) не переносимы: один
и тот же сдвиг в них означает разные клетки в чётном и нечётном ряду.
Axial-смещение одинаково с любой клетки поля, поэтому фигуру можно описать
один раз и поставить куда угодно.

Идентификатор фигуры — имя файла без расширения. В самом JSON его нет:
два источника правды рано или поздно разошлись бы.

Модуль не знает про pygame: только чтение и проверка данных, поэтому
проверяется тестами без окна. Движок пока не использует фигуры: сейчас
важен сам формат и то, что он проверяется до того, как появится первая
нестандартная фигура.
"""
import json
import os

from hexawar.core import hexgrid

# Корень репозитория: на уровень выше пакета hexawar.
_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FIGURE_DIR = os.path.join(_ROOT, 'figures')

# Доска редактора: гексагон этого радиуса. Фигура не может влиять дальше —
# иначе её нельзя нарисовать, а значит и проверить глазами.
BOARD_RADIUS = 10

# Пределы силы влияния. Двойка — максимум: при пороге контроля 3 одна
# фигура намеренно не может контролировать клетку, контроль складывается
# из нескольких фигур.
MIN_POWER = 1
MAX_POWER = 2


class FigureError(ValueError):
    """Данные фигуры некорректны. Сообщение — для человека."""


class Figure:
    """Фигура: имя и влияние на клетки вокруг.

    ``power`` — отображение ``(dq, dr) -> сила``. Хранится словарём, потому
    что обращения по клетке частые, а порядок задаётся отдельно.
    """

    __slots__ = ('figure_id', 'name', 'power')

    def __init__(self, figure_id, name, power):
        self.figure_id = figure_id
        self.name = name
        self.power = dict(power)

    @property
    def offsets(self):
        """Клетки влияния в устойчивом порядке: построчно, слева направо."""
        return sorted(self.power.items(), key=lambda item: (item[0][1],
                                                            item[0][0]))

    @property
    def total(self):
        """Сумма сил — для сводки в интерфейсе и тестов."""
        return sum(self.power.values())

    def __repr__(self):
        return 'Figure(%r, name=%r, cells=%d)' % (
            self.figure_id, self.name, len(self.power))


def _require(condition, message):
    if not condition:
        raise FigureError(message)


def validate(data, figure_id='?'):
    """Проверяет данные фигуры и возвращает их в приведённом виде.

    Возвращает ``(name, power)``. Бросает FigureError с понятным текстом:
    файл могут править руками, и ошибка должна объяснять, что не так.
    """
    _require(isinstance(data, dict), 'ожидался объект JSON, а не %s'
             % type(data).__name__)

    name = data.get('name')
    _require(isinstance(name, str) and name.strip() != '',
             'поле "name" должно быть непустой строкой')

    cells = data.get('power')
    _require(isinstance(cells, list), 'поле "power" должно быть списком')
    _require(bool(cells), 'фигура не влияет ни на одну клетку')

    power = {}
    for index, cell in enumerate(cells):
        where = 'клетка №%d' % (index + 1)
        _require(isinstance(cell, dict), '%s: ожидался объект' % where)

        for key in ('dq', 'dr', 'power'):
            _require(key in cell, '%s: нет поля "%s"' % (where, key))

        dq, dr, value = cell['dq'], cell['dr'], cell['power']
        for key, number in (('dq', dq), ('dr', dr)):
            _require(isinstance(number, int) and not isinstance(number, bool),
                     '%s: поле "%s" должно быть целым числом' % (where, key))
        _require(isinstance(value, int) and not isinstance(value, bool),
                 '%s: поле "power" должно быть целым числом' % where)

        _require((dq, dr) != (0, 0),
                 '%s: фигура не влияет на свою клетку, (0, 0) запрещена' % where)
        _require(MIN_POWER <= value <= MAX_POWER,
                 '%s: сила %d вне пределов %d..%d'
                 % (where, value, MIN_POWER, MAX_POWER))

        distance = hexgrid.cube_distance(0, 0, dq, dr)
        _require(distance <= BOARD_RADIUS,
                 '%s: смещение (%d, %d) дальше доски радиуса %d'
                 % (where, dq, dr, BOARD_RADIUS))

        _require((dq, dr) not in power,
                 '%s: клетка (%d, %d) указана дважды' % (where, dq, dr))
        power[(dq, dr)] = value

    return name.strip(), power


def load(path, figure_id=None):
    """Читает и проверяет один файл фигуры."""
    if figure_id is None:
        figure_id = os.path.splitext(os.path.basename(path))[0]

    try:
        with open(path, encoding='utf-8') as handle:
            data = json.load(handle)
    except OSError as error:
        raise FigureError('не удалось прочитать %s: %s' % (path, error))
    except ValueError as error:
        raise FigureError('%s: некорректный JSON (%s)' % (path, error))

    try:
        name, power = validate(data, figure_id)
    except FigureError as error:
        raise FigureError('%s: %s' % (path, error))
    return Figure(figure_id, name, power)


def load_all(directory=None):
    """Читает все фигуры каталога: ``id -> Figure``.

    Порядок обхода отсортирован по имени файла: так ошибка в данных
    воспроизводится от запуска к запуску, а не зависит от файловой системы.
    """
    directory = directory or FIGURE_DIR
    if not os.path.isdir(directory):
        return {}

    result = {}
    for filename in sorted(os.listdir(directory)):
        if not filename.endswith('.json'):
            continue
        figure = load(os.path.join(directory, filename))
        result[figure.figure_id] = figure
    return result


def warrior_power():
    """Зона обычного воина: сила 1 на шесть соседей.

    Нужна как значение по умолчанию: клетка без типа — это воин. Держим
    зону в коде, а не читаем из файла на каждый вызов: она нужна в самых
    горячих местах (пересчёт влияния при переборе ходов у ИИ).
    """
    return _WARRIOR_POWER


_WARRIOR_POWER = {(dq, dr): 1 for dq, dr in hexgrid.DIRECTIONS}

# Кэш загруженных фигур по идентификатору. Заполняется при первом обращении
# и сбрасывается, если набор перечитали: ходы ИИ пересчитывают влияние
# десятки раз, и читать JSON каждый раз было бы недопустимо.
_POWER_CACHE = {}
_CACHE_LOADED = False


def figure_power(figure_id):
    """Зона фигуры по её идентификатору; для неизвестной — зона воина."""
    global _CACHE_LOADED
    if not _CACHE_LOADED:
        for fid, figure in load_all().items():
            _POWER_CACHE[fid] = figure.power
        _CACHE_LOADED = True
    return _POWER_CACHE.get(figure_id, _WARRIOR_POWER)


def clear_cache():
    """Сбрасывает кэш зон: нужен тестам и смене набора фигур."""
    global _CACHE_LOADED
    _POWER_CACHE.clear()
    _CACHE_LOADED = False


__all__ = ['Figure', 'FigureError', 'FIGURE_DIR', 'BOARD_RADIUS',
           'MIN_POWER', 'MAX_POWER', 'load', 'load_all', 'validate',
           'warrior_power', 'figure_power', 'clear_cache']
