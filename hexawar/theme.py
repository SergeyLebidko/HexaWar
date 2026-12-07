"""Темы оформления.

Все цвета интерфейса собраны здесь, чтобы переключение темы не требовало
перекрашивать объекты игры: карта хранит номер игрока, а конкретный оттенок
берётся из активной темы в момент отрисовки.

Игроки в текущем прототипе — чёрный и белый. Чистые чёрный и белый годятся
только для иконок: объёмный гекс с полностью чёрной заливкой не имеет ни
блика, ни читаемой кромки. Поэтому здесь лежат слегка подкрашенные оттенки,
а различимость граней обеспечивает фаска и общий шов между клетками.
"""

LIGHT = {
    'name': 'light',

    # Фон окна
    'background_top': (246, 246, 250),
    'background_bottom': (236, 238, 246),
    'background_noise': (244, 250),
    'background_noise_mode': 'min',
    'vignette': (16, 16, 20),

    # Тень под всей картой
    'map_shadow': (30, 40, 70, 26),

    # Шов между гексами. Он один на общую границу, поэтому цвет общий для
    # всех клеток, а не по владельцу: иначе граница чёрного и белого гексов
    # зависела бы от того, кто рисуется первым.
    'seam': (205, 211, 224),

    # Пустая ячейка
    'empty_fill': (226, 231, 241),

    # Чёрный игрок: почти чёрная заливка. На светлой теме силуэт держит
    # контраст с подложкой, на тёмной — фаска и шов.
    'black_fill': (38, 41, 48),

    # Белый игрок: почти белая заливка, отделённая от фона швом и фаской.
    'white_fill': (252, 252, 254),

    # Подсветка ячейки под курсором
    'hover_glow': (74, 158, 255),

    # Текст
    'text_primary': (44, 54, 82),
    'text_secondary': (130, 142, 168),
    'text_shadow': (150, 170, 210),

    # Панели
    'panel_fill': (252, 253, 255, 240),
    'panel_border': (214, 220, 234, 255),
    'panel_shadow': (24, 32, 56, 60),

    # Кнопки
    'button_primary': (74, 158, 255),
    'button_primary_hover': (52, 138, 240),
    'button_primary_text': (255, 255, 255),
    'button_secondary': (236, 239, 247),
    'button_secondary_hover': (224, 229, 240),
    'button_secondary_text': (74, 86, 116),
    'button_border': (205, 212, 228),
}

DARK = {
    'name': 'dark',

    'background_top': (34, 38, 50),
    'background_bottom': (24, 27, 37),
    'background_noise': (28, 38),
    'background_noise_mode': 'add',
    'vignette': (10, 10, 14),

    'map_shadow': (0, 0, 0, 90),

    # Шов — это тёмный оттенок пустой ячейки, а не отдельный цвет: так он
    # одинаково мягко ложится и на пустые, и на белые гексы, и не спорит с
    # разницей между заливками игроков. Совсем тёмный шов здесь превращался
    # бы в чёрную сетку поверх поля.
    'seam': (44, 50, 68),

    'empty_fill': (62, 69, 89),

    # Чёрный игрок в тёмной теме чуть светлее фона — силуэт держат шов и
    # светлая фаска.
    'black_fill': (26, 28, 34),

    'white_fill': (238, 240, 246),

    'hover_glow': (96, 174, 255),

    'text_primary': (232, 238, 250),
    'text_secondary': (126, 140, 170),
    'text_shadow': (70, 90, 130),

    'panel_fill': (44, 50, 68, 240),
    'panel_border': (78, 88, 112, 255),
    'panel_shadow': (0, 0, 0, 110),

    'button_primary': (96, 174, 255),
    'button_primary_hover': (122, 190, 255),
    'button_primary_text': (18, 24, 38),
    'button_secondary': (62, 70, 92),
    'button_secondary_hover': (78, 88, 114),
    'button_secondary_text': (226, 233, 246),
    'button_border': (88, 98, 124),
}

THEMES = {'light': LIGHT, 'dark': DARK}

# Оформление по умолчанию — тёмное, как в Hexagon: интерфейс игры задуман
# тёмным, а светлая тема остаётся вариантом для тех, кому удобнее.
DEFAULT_THEME = 'dark'

# Игроки: номер игрока -> ключ заливки в теме. Пустая ячейка — отдельный
# ключ, потому что это не игрок, а базовое состояние карты.
PLAYER_KEYS = {
    1: 'black_fill',
    2: 'white_fill',
}

PLAYER_NAMES = {1: 'Чёрные', 2: 'Белые'}


class ThemeManager:
    """Хранит активную тему и уведомляет об её смене."""

    def __init__(self, name=DEFAULT_THEME):
        self.current = THEMES[name]

    @property
    def name(self):
        return self.current['name']

    def toggle(self):
        self.current = DARK if self.current is LIGHT else LIGHT
        return self.current

    def __getitem__(self, key):
        return self.current[key]

    def tile_fill(self, owner):
        """Заливка гекса по владельцу (0 — пустой, 1 и 2 — игроки)."""
        if owner in PLAYER_KEYS:
            return self.current[PLAYER_KEYS[owner]]
        return self.current['empty_fill']

    @property
    def seam(self):
        """Цвет шва между клетками — общий для всего поля."""
        return self.current['seam']


theme = ThemeManager()
