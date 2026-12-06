"""Темы оформления.

Все цвета интерфейса собраны здесь, чтобы переключение темы не требовало
перекрашивать объекты игры: карта хранит номер игрока, а конкретный оттенок
берётся из активной темы в момент отрисовки.

Игроки в текущем прототипе — чёрный и белый. Чистые чёрный и белый годятся
только для иконок: объёмный гекс с полностью чёрной заливкой не имеет ни
блика, ни читаемой кромки. Поэтому здесь лежат слегка подкрашенные оттенки,
а различимость граней обеспечивают обводка и фаска.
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

    # Пустая ячейка
    'empty_fill': (226, 231, 241),
    'empty_border': (196, 203, 217),

    # Чёрный игрок: почти чёрная заливка со светлой кромкой, иначе на тёмной
    # теме гекс сливается с фоном.
    'black_fill': (38, 41, 48),
    'black_border': (146, 154, 174),

    # Белый игрок: светлая заливка с заметно более тёмной кромкой. На светлом
    # фоне почти белый гекс иначе теряет силуэт, поэтому кромка контрастнее,
    # чем у пустой ячейки.
    'white_fill': (252, 252, 254),
    'white_border': (92, 99, 118),

    # Подсветка ячейки под курсором
    'hover_glow': (74, 158, 255),

    # Тень гекса
    'sprite_shadow': 70,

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

    'empty_fill': (62, 69, 89),
    'empty_border': (96, 106, 132),

    # Чёрный игрок в тёмной теме чуть светлее фона, кромка — заметно светлее,
    # иначе гекс растворяется в подложке.
    'black_fill': (26, 28, 34),
    'black_border': (170, 178, 198),

    'white_fill': (238, 240, 246),
    'white_border': (124, 131, 150),

    'hover_glow': (96, 174, 255),

    'sprite_shadow': 110,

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

# Игроки: номер игрока -> ключи цветов в теме. Пустая ячейка — отдельная
# пара ключей, потому что это не игрок, а базовое состояние карты.
PLAYER_KEYS = {
    1: ('black_fill', 'black_border'),
    2: ('white_fill', 'white_border'),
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

    def tile_colors(self, owner):
        """Заливка и обводка гекса по владельцу (0 — пустой, 1 и 2 — игроки)."""
        if owner in PLAYER_KEYS:
            fill_key, border_key = PLAYER_KEYS[owner]
            return self.current[fill_key], self.current[border_key]
        return self.current['empty_fill'], self.current['empty_border']


theme = ThemeManager()
