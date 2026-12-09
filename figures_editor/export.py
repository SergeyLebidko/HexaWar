"""Сохранение фигуры: файл рядом с редактором и его проверка до записи.

Фигуры пишутся в каталог ``saved`` рядом с редактором, а не в игру: редактор
временный, и переносить готовые фигуры в ``figures/`` должен человек, а не
инструмент. Так случайный клик «Сохранить» не меняет набор фигур игры.

Модуль самостоятельный: правила те же, что в игре, но записаны здесь
заново. Редактор не импортирует пакет hexawar намеренно — он должен
удаляться целиком и ничего не тянуть за собой.

Дублирование правил осознанное и безопасное: игра проверяет данные при
загрузке, редактор — при сохранении. Ошибка в редакторе не испортит игру,
потому что игра перепроверит файл. Ошибка в игре не помешает рисовать,
потому что редактор проверяет сам.
"""
import json
import os
import re

# Куда пишутся фигуры: подкаталог рядом с редактором.
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
FIGURE_DIR = os.path.join(BASE_DIR, 'saved')

# Радиус доски: фигура не может влиять дальше.
BOARD_RADIUS = 10

MAX_POWER = 2

# Имя файла — латиница, цифры, дефис и подчёркивание. Кириллица в именах
# файлов создаёт проблемы при переносе между системами.
FILENAME_RE = re.compile(r'^[a-z0-9][a-z0-9_-]{0,63}$')


class SaveError(ValueError):
    """Фигуру нельзя сохранить; сообщение — для человека."""


def normalize_filename(text):
    """Приводит ввод к допустимому имени файла.

    Пробелы и заглавные буквы переводятся в нижний регистр и подчёркивания,
    всё постороннее выбрасывается. Так поле «Файл» можно заполнять на ходу.
    """
    text = text.strip().lower()
    text = text.replace(' ', '_')
    text = re.sub(r'[^a-z0-9_-]', '', text)
    return text[:64]


def check(name, filename, cells):
    """Проверяет фигуру перед записью.

    cells — список ``{'dq', 'dr', 'power'}``. Бросает SaveError с понятным
    текстом: редактор покажет его внизу окна, а не упадёт.
    """
    if not name or not name.strip():
        raise SaveError('Введите название фигуры.')
    if not FILENAME_RE.match(filename):
        raise SaveError('Имя файла: латиница, цифры, "-" и "_" (например, scout).')
    if not cells:
        raise SaveError('Фигура не влияет ни на одну клетку.')

    seen = set()
    for item in cells:
        where = '(%d, %d)' % (item['dq'], item['dr'])
        if (item['dq'], item['dr']) == (0, 0):
            raise SaveError('Клетка %s — центр: фигура не влияет на себя.' % where)
        if (item['dq'], item['dr']) in seen:
            raise SaveError('Клетка %s указана дважды.' % where)
        seen.add((item['dq'], item['dr']))
        if not 1 <= item['power'] <= MAX_POWER:
            raise SaveError('Сила в клетке %s вне пределов 1..%d.'
                            % (where, MAX_POWER))
    return True


def save(name, filename, cells, directory=None):
    """Записывает фигуру в ``<directory>/<filename>.json``.

    Возвращает путь. Существующий файл перезаписывается — редактор создаёт
    фигуры, а не ведёт архив версий.
    """
    directory = directory or FIGURE_DIR
    check(name, filename, cells)

    path = os.path.join(directory, filename + '.json')
    data = {'name': name.strip(), 'power': cells}

    os.makedirs(directory, exist_ok=True)
    try:
        with open(path, 'w', encoding='utf-8') as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write('\n')
    except OSError as error:
        raise SaveError('Не удалось записать %s: %s' % (path, error))
    return path
