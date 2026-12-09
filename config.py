"""Конфигурация игры: размеры карт и сохранение настроек.

Файл лежит в корне репозитория рядом с запуском: это данные игрока, а не
часть пакета. Модули пакета читают его как `from config import ...`, потому
что корень добавлен в sys.path в hexawar/__init__.py.
"""
import json
import os

# Корень репозитория: на уровень выше пакета hexawar.
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PREFS_PATH = os.path.join(BASE_DIR, 'preferences.json')

# Три варианта карты. Зума больше нет: поле всегда одного размера и
# вписывается в окно целиком. Поэтому геометрия у каждого размера своя —
# чем больше клеток, тем мельче гекс.
#
# Шаги по X и по Y подобраны ЦЕЛЫМИ и согласованными:
#
#   шаг по X чётный      — нечётные ряды сдвинуты на полшага, и половина
#                          тоже должна быть целой;
#   шаг по Y кратен трём — вершина гекса лежит на 2/3 шага, а боковые — на
#                          1/3, и оба числа должны быть целыми.
#
# Вместе это даёт главное: все вершины всех клеток попадают в целые пиксели.
# При дробной геометрии заливка и граница ложились на разные доли пикселя, и
# шов на одних рёбрах выходил вдвое толще, чем на других, — та самая
# неровность границ.
#
#   S   9x8   шаг  104/90  радиус 60  поле 1004x750
#   M  14x11  шаг   76/66  радиус 44  поле 1114x748
#   L  19x14  шаг   62/54  радиус 36  поле 1219x774
MAP_SIZES = {
    'S': {'cols': 9, 'rows': 8, 'step_x': 104, 'step_y': 90},
    'M': {'cols': 14, 'rows': 11, 'step_x': 76, 'step_y': 66},
    'L': {'cols': 19, 'rows': 14, 'step_x': 62, 'step_y': 54},
}

DEFAULT_SIZE = 'M'

# Радиус гекса выводится из шага по Y: по вертикали ряды стоят ровно в
# полтора радиуса друг от друга, иначе соседние гексы не сцепятся.
STEP_Y_FACTOR = 1.5


class MapConfig:
    """Текущий размер карты: число гексов и геометрия их раскладки."""

    def __init__(self, size=DEFAULT_SIZE):
        self._size = size if size in MAP_SIZES else DEFAULT_SIZE

    @property
    def size(self):
        return self._size

    def set_size(self, size):
        if size in MAP_SIZES:
            self._size = size
            return True
        return False

    @property
    def radius(self):
        """Радиус гекса, выведенный из шага по вертикали.

        Шаг целый, поэтому и радиус получается целым или полуцелым: иначе
        границы клеток ложились бы на дробные пиксели и выглядели неровно.
        """
        return self.step_y / STEP_Y_FACTOR

    @property
    def cols(self):
        return MAP_SIZES[self._size]['cols']

    @property
    def rows(self):
        return MAP_SIZES[self._size]['rows']

    @property
    def step_x(self):
        """Расстояние между центрами гексов в соседних столбцах (целое)."""
        return MAP_SIZES[self._size]['step_x']

    @property
    def step_y(self):
        """Расстояние между центрами гексов в соседних рядах (целое)."""
        return MAP_SIZES[self._size]['step_y']

    @property
    def width(self):
        """Ширина карты в пикселях: от левого края до правого с учётом сдвига
        нечётных рядов."""
        return self.step_x * (self.cols - 0.5) + 2 * self.radius

    @property
    def height(self):
        """Высота карты в пикселях: от верхнего края до нижнего."""
        return 2 * self.radius + self.step_y * (self.rows - 1)

    @property
    def size_px(self):
        return int(self.width), int(self.height)

    def tile_center(self, col, row):
        """Центр гекса в координатах карты.

        Гекс с центром (0, 0) занимает пиксели от -radius до +radius, поэтому
        вся карта сдвинута на радиус вправо и вниз: её левый верхний угол —
        начало координат.
        """
        x = self.step_x * (col + 0.5 * (row & 1))
        y = self.step_y * row
        return x + self.radius, y + self.radius

    def tile_at(self, x, y):
        """Гекс под точкой в координатах карты или None за пределами карты."""
        from hexawar.core.hexgrid import pixel_to_offset
        col, row = pixel_to_offset(x - self.radius, y - self.radius, self.radius)
        if 0 <= col < self.cols and 0 <= row < self.rows:
            return col, row
        return None


map_config = MapConfig()


class VolumeConfig:
    """Параметры объёма гексов (грани по рёбрам).

    Объём больше не переключается: гексы игроков всегда объёмные, пустые
    клетки всегда плоские. Класс остался ради единого места, где объём можно
    выключить целиком (например, из тестов) и где лежит ключ кэша спрайтов.
    """

    def __init__(self, enabled=True):
        self.enabled = enabled

    @property
    def name(self):
        return 'volume' if self.enabled else 'flat'

    def set(self, enabled):
        self.enabled = bool(enabled)


volume = VolumeConfig()


def load_preferences():
    """Читает сохранённые настройки. Битый файл не должен ронять игру."""
    try:
        with open(PREFS_PATH, encoding='utf-8') as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return None

    if not isinstance(data, dict):
        return None
    return data


def save_preferences(data):
    """Сохраняет настройки. Ошибка записи не критична для игры."""
    try:
        with open(PREFS_PATH, 'w', encoding='utf-8') as handle:
            json.dump(data, handle, indent=2, ensure_ascii=False)
        return True
    except OSError:
        return False
