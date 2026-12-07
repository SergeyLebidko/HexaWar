"""Конфигурация игры: размеры карт и сохранение настроек.

Файл лежит в корне репозитория рядом с запуском: это данные игрока, а не
часть пакета. Модули пакета читают его как `from config import ...`, потому
что корень добавлен в sys.path в hexawar/__init__.py.
"""
import json
import os
from math import sqrt

# Корень репозитория: на уровень выше пакета hexawar.
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PREFS_PATH = os.path.join(BASE_DIR, 'preferences.json')

# Радиус гекса в пикселях. Постоянен для всех размеров карты: масштаб
# меняется зумом камеры, а не радиусом. Так спрайты рисуются один раз и
# переиспользуются при любом зуме.
HEX_RADIUS = 44

# Три варианта карты. Маленькая влезает в окно целиком, средняя и большая
# требуют прокрутки камерой.
#
# Карты намеренно «квадратнее» окна: по горизонтали гексы упакованы плотнее,
# поэтому при равной площади ширина карты в пикселях меньше высоты. Это
# оставляет запас на шапку интерфейса и не заставляет прокручивать поле
# боком ради нескольких лишних столбцов.
#
#   S  9x8   ≈  736x550   помещается в окно 1400x900 целиком
#   M 15x14  ≈ 1193x946   прокрутка по вертикали, по ширине почти влезает
#   L 21x20  ≈ 1650x1342  прокрутка по обеим осям
MAP_SIZES = {
    'S': {'cols': 9, 'rows': 8},
    'M': {'cols': 15, 'rows': 14},
    'L': {'cols': 21, 'rows': 20},
}

DEFAULT_SIZE = 'M'

# Расстояние между центрами соседних гексов по горизонтали и вертикали для
# pointy-top гексов. По вертикали ряды стоят в полтора радиуса друг от друга:
# так соседние гексы сцепляются без щелей.
STEP_X_FACTOR = sqrt(3)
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
        return HEX_RADIUS

    @property
    def cols(self):
        return MAP_SIZES[self._size]['cols']

    @property
    def rows(self):
        return MAP_SIZES[self._size]['rows']

    @property
    def step_x(self):
        """Расстояние между центрами гексов в соседних столбцах."""
        return STEP_X_FACTOR * self.radius

    @property
    def step_y(self):
        """Расстояние между центрами гексов в соседних рядах."""
        return STEP_Y_FACTOR * self.radius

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
    """Объёмные гексы: включены или выключены.

    Объём рисуется в спрайты при их сборке, поэтому переключение требует
    пересобрать кэш — это происходит один раз, а не каждый кадр.
    """

    def __init__(self, enabled=True):
        self.enabled = enabled

    @property
    def name(self):
        return 'volume' if self.enabled else 'flat'

    def toggle(self):
        self.enabled = not self.enabled
        return self.enabled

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
