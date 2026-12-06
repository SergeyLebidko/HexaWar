#!/usr/bin/env bash
# Запуск HexaWar на Linux.
#
# Скрипт рассчитан на двойной клик из файлового менеджера: он сам переходит
# в свою папку, поэтому работает независимо от текущего каталога. При первом
# запуске создаёт окружение .venv и ставит зависимости, при следующих —
# сразу запускает игру.
#
#   ./run.sh                      обычный запуск
#   HEXAWAR_PYTHON=python3.12 ./run.sh   другой интерпретатор для окружения
#   HEXAWAR_VENV=/path/to/venv ./run.sh  другое расположение окружения
#
# Ошибки показываются в терминале и, если он недоступен (запуск двойным
# кликом), — диалогом через zenity или kdialog.

set -u

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)" || exit 1
cd -- "$SCRIPT_DIR" || exit 1

VENV_DIR="${HEXAWAR_VENV:-$SCRIPT_DIR/.venv}"
PYTHON="${HEXAWAR_PYTHON:-python3}"
VENV_PYTHON="$VENV_DIR/bin/python"

# Сообщает об ошибке так, чтобы её было видно и без терминала.
fail() {
    printf 'HexaWar: %s\n' "$1" >&2
    if command -v zenity >/dev/null 2>&1; then
        zenity --error --title="HexaWar" --text="$1" >/dev/null 2>&1
    elif command -v kdialog >/dev/null 2>&1; then
        kdialog --title "HexaWar" --error "$1" >/dev/null 2>&1
    fi
    exit 1
}

# pygame-ce требует Python 3.9 и новее. Проверка до создания окружения:
# иначе pip упадёт с менее понятным сообщением.
if ! command -v "$PYTHON" >/dev/null 2>&1; then
    fail "Не найден $PYTHON. Установите Python 3.9 или новее."
fi

if ! "$PYTHON" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)'; then
    fail "Нужен Python 3.9 или новее, а найден $("$PYTHON" -V 2>&1)."
fi

# Окружение могло остаться от другой версии Python: тогда bin/python нет
# или он не запускается, и его проще пересоздать, чем чинить. stderr
# заглушается: неудачная проверка — ожидаемый сценарий, а не ошибка игрока.
if [ -x "$VENV_PYTHON" ] && ! "$VENV_PYTHON" -c '' >/dev/null 2>&1; then
    echo "Окружение $VENV_DIR повреждено, пересоздаю."
    rm -rf -- "$VENV_DIR"
fi

if [ ! -x "$VENV_PYTHON" ]; then
    echo "Создаю окружение в $VENV_DIR..."
    "$PYTHON" -m venv "$VENV_DIR" || fail "Не удалось создать окружение $VENV_DIR."
fi

# Установка нужна только один раз; проверка импорта занимает доли секунды,
# поэтому на каждом запуске её дешевле сделать, чем хранить отметку о том,
# что зависимости уже стоят.
if ! "$VENV_PYTHON" -c 'import pygame' >/dev/null 2>&1; then
    echo "Устанавливаю зависимости..."
    "$VENV_PYTHON" -m pip install --upgrade pip --disable-pip-version-check -q \
        || fail "Не удалось обновить pip."
    "$VENV_PYTHON" -m pip install -r requirements.txt --disable-pip-version-check -q \
        || fail "Не удалось установить зависимости из requirements.txt."
fi

# Обычный pygame и pygame-ce дают один и тот же модуль pygame, поэтому
# проверяем именно сборку: иначе игра упадёт на отсутствии box_blur.
if ! "$VENV_PYTHON" -c 'import pygame; raise SystemExit(0 if getattr(pygame, "IS_CE", False) else 1)' >/dev/null 2>&1; then
    fail "В окружении установлен обычный pygame вместо pygame-ce.
Удалите его и запустите снова:
    $VENV_PYTHON -m pip uninstall -y pygame"
fi

# exec заменяет процесс скрипта игрой: не остаётся лишней оболочки, а код
# возврата игры доходит до вызывающего без искажений.
exec "$VENV_PYTHON" start.pyw "$@"