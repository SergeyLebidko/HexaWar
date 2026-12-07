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
#   HEXAWAR_ENTRY=probe.py ./run.sh      что запускать вместо start.pyw
#
# Ошибки показываются в терминале и, если он недоступен (запуск двойным
# кликом), — диалогом через zenity или kdialog.
#
# Debian и Ubuntu ставят Python без ensurepip, пока не установлен пакет
# python3-venv. Тогда `python3 -m venv` падает, оставляя полуготовый каталог
# без pip. Скрипт это распознаёт, создаёт окружение через --without-pip и
# ставит pip сам: из системной установки, а если её нет — из bootstrap.pypa.io.

set -u

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)" || exit 1
cd -- "$SCRIPT_DIR" || exit 1

VENV_DIR="${HEXAWAR_VENV:-$SCRIPT_DIR/.venv}"
PYTHON="${HEXAWAR_PYTHON:-python3}"
VENV_PYTHON="$VENV_DIR/bin/python"
# Что запускать после проверок. Переменная нужна тестам: они подставляют
# пробник вместо игры, чтобы проверять весь путь запуска без окна.
ENTRY="${HEXAWAR_ENTRY:-start.pyw}"

# Диалог возможен только в графической сессии: в терминале и в тестах
# zenity всё равно некуда рисовать окно.
show_dialog() {
    [ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ] || return 0
    if command -v zenity >/dev/null 2>&1; then
        zenity --error --title="HexaWar" --text="$1" >/dev/null 2>&1
    elif command -v kdialog >/dev/null 2>&1; then
        kdialog --title "HexaWar" --error "$1" >/dev/null 2>&1
    fi
}

# Сообщает об ошибке так, чтобы её было видно и без терминала. %b нужен,
# чтобы многострочные сообщения переносились и в терминале, и в диалоге.
fail() {
    printf 'HexaWar: %b\n' "$1" >&2
    # Здесь %b раскрыт, поэтому zenity получает настоящие переводы строк.
    local text
    text=$(printf '%b' "$1")
    show_dialog "$text"
    exit 1
}

# Подсказка про системный пакет: без него ensurepip недоступен, и venv
# молча получается без pip.
missing_venv_hint() {
    local apt_pkg
    apt_pkg=$("$PYTHON" -c 'import sys; print("python%d.%d-venv" % sys.version_info[:2])' 2>/dev/null) \
        || apt_pkg='python3-venv'
    printf 'Не удалось подготовить pip в окружении.\n\nВ системе не хватает модуля ensurepip — обычно это пакет %s.\nУстановите его и запустите снова:\n    sudo apt install %s' \
        "$apt_pkg" "$apt_pkg"
}

# Окружение считается рабочим, если его интерпретатор запускается. Наличие
# pip здесь не проверяется: играть можно и без него, а восстановление pip
# требуется только для установки зависимостей.
venv_runs() {
    [ -x "$VENV_PYTHON" ] || return 1
    "$VENV_PYTHON" -c '' >/dev/null 2>&1
}

pygame_importable() {
    "$VENV_PYTHON" -c 'import pygame' >/dev/null 2>&1
}

pygame_is_ce() {
    "$VENV_PYTHON" -c 'import pygame; raise SystemExit(0 if (getattr(pygame, "IS_CE", False) and hasattr(pygame.transform, "box_blur")) else 1)' >/dev/null 2>&1
}

# pip нужен только для установки зависимостей. Сначала пробуем взять его из
# системной установки того же интерпретатора: это работает без сети и без
# sudo. Если системного pip нет — скачиваем get-pip.py.
bootstrap_pip_from_system() {
    local src site entry
    src=$("$PYTHON" -c 'import os, pip; print(os.path.dirname(os.path.dirname(pip.__file__)))' 2>/dev/null) \
        || return 1
    [ -n "$src" ] && [ -d "$src/pip" ] || return 1

    site=$("$VENV_PYTHON" -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])' 2>/dev/null) \
        || return 1
    [ -n "$site" ] || return 1

    mkdir -p -- "$site" || return 1
    for entry in pip pip-*.dist-info pip-*.egg-info; do
        [ -e "$src/$entry" ] || continue
        cp -R -- "$src/$entry" "$site/" || return 1
    done
    "$VENV_PYTHON" -m pip --version >/dev/null 2>&1
}

bootstrap_pip_from_network() {
    local url='https://bootstrap.pypa.io/get-pip.py'
    local tmp file
    command -v curl >/dev/null 2>&1 || command -v wget >/dev/null 2>&1 || return 1

    tmp=$(mktemp -d) || return 1
    file="$tmp/get-pip.py"
    if command -v curl >/dev/null 2>&1; then
        curl -fsSL --connect-timeout 15 "$url" -o "$file" || { rm -rf -- "$tmp"; return 1; }
    else
        wget -q --timeout=15 "$url" -O "$file" || { rm -rf -- "$tmp"; return 1; }
    fi
    "$VENV_PYTHON" "$file" -q >/dev/null 2>&1
    local status=$?
    rm -rf -- "$tmp"
    [ "$status" -eq 0 ] || return 1
    "$VENV_PYTHON" -m pip --version >/dev/null 2>&1
}

ensure_pip() {
    "$VENV_PYTHON" -m pip --version >/dev/null 2>&1 && return 0

    echo "В окружении нет pip, восстанавливаю..."
    if bootstrap_pip_from_system; then
        echo "pip взят из системной установки Python."
        return 0
    fi
    echo "Системного pip нет, скачиваю с bootstrap.pypa.io..."
    if bootstrap_pip_from_network; then
        echo "pip установлен."
        return 0
    fi
    fail "$(missing_venv_hint)"
}

create_venv() {
    echo "Создаю окружение в $VENV_DIR..."
    rm -rf -- "$VENV_DIR"

    if "$PYTHON" -m venv "$VENV_DIR" >/dev/null 2>&1; then
        return 0
    fi

    # ensurepip недоступен: первый вариант уже мог оставить полуготовый
    # каталог, поэтому начинаем заново и собираем окружение без pip.
    rm -rf -- "$VENV_DIR"
    if ! "$PYTHON" -m venv --without-pip "$VENV_DIR" >/dev/null 2>&1; then
        fail "Не удалось создать окружение $VENV_DIR.\n\n$(missing_venv_hint)"
    fi
    ensure_pip
}

# pygame-ce требует Python 3.9 и новее. Проверка до создания окружения:
# иначе pip упадёт с менее понятным сообщением.
if ! command -v "$PYTHON" >/dev/null 2>&1; then
    fail "Не найден $PYTHON. Установите Python 3.9 или новее."
fi

if ! "$PYTHON" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)'; then
    fail "Нужен Python 3.9 или новее, а найден $("$PYTHON" -V 2>&1)."
fi

# Окружение могло остаться от другой версии Python, от прерванной установки
# или от неудачного `python3 -m venv` без ensurepip. Неработающий
# интерпретатор проще пересоздать, чем чинить. stderr заглушается: неудачная
# проверка — ожидаемый сценарий, а не ошибка игрока.
if [ ! -x "$VENV_PYTHON" ] || ! venv_runs; then
    if [ -e "$VENV_DIR" ]; then
        echo "Окружение $VENV_DIR не запускается, пересоздаю."
        rm -rf -- "$VENV_DIR"
    fi
    create_venv
fi

# Установка нужна только один раз; проверка импорта занимает доли секунды,
# поэтому на каждом запуске её дешевле сделать, чем хранить отметку о том,
# что зависимости уже стоят.
if ! pygame_importable; then
    # pip мог отсутствовать в этом окружении изначально (например, venv
    # собран без ensurepip), поэтому восстанавливаем его перед установкой.
    ensure_pip
    echo "Устанавливаю зависимости..."
    # Обновление pip необязательно: системный pip 22 спокойно ставит
    # pygame-ce. Раньше падение этого шага обрывало запуск.
    if ! "$VENV_PYTHON" -m pip install --upgrade pip --disable-pip-version-check -q >/dev/null 2>&1; then
        echo "Не удалось обновить pip, продолжаю с текущей версией."
    fi
    "$VENV_PYTHON" -m pip install -r requirements.txt --disable-pip-version-check -q \
        || fail "Не удалось установить зависимости из requirements.txt."
fi

# Обычный pygame и pygame-ce дают один и тот же модуль pygame, поэтому
# проверяем именно сборку: иначе игра упадёт на отсутствии box_blur.
if ! pygame_is_ce; then
    fail "Игра требует pygame-ce >= 2.5, а в окружении другой pygame.
Исправление:
    $VENV_PYTHON -m pip uninstall -y pygame
    $VENV_PYTHON -m pip install -r requirements.txt"
fi

# exec заменяет процесс скрипта игрой: не остаётся лишней оболочки, а код
# возврата игры доходит до вызывающего без искажений.
exec "$VENV_PYTHON" "$ENTRY" "$@"
