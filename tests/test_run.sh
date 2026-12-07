#!/usr/bin/env bash
# Проверка run.sh: сценарии запуска, которые ломались в жизни.
#
#   bash tests/test_run.sh
#
# Самый важный сценарий — третий: Debian и Ubuntu ставят Python без
# ensurepip, и `python3 -m venv` оставляет каталог без pip. Именно на этом
# запуск падал с сообщением «Не удалось обновить pip».
#
# Все окружения создаются во временном каталоге: рабочий .venv проекта
# не трогается. Реальная установка pygame-ce выполняется один раз (третий
# сценарий), остальные подставляют заглушку модуля pygame — так тест
# остаётся быстрым.

set -u

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)" || exit 1
WORK="$(mktemp -d)" || exit 1
trap 'rm -rf -- "$WORK"' EXIT

# Диалоги zenity в тестах не нужны: они ждут нажатия кнопки.
unset DISPLAY WAYLAND_DISPLAY

# Пробник вместо игры: печатает маркер и выходит. Нужен, чтобы проверить
# весь путь run.sh до exec, не открывая окно.
PROBE="$WORK/probe.py"
printf 'import sys\nprint("PROBE-OK", sys.version_info[0])\n' > "$PROBE"

failures=0
checks=0

ok() {
    checks=$((checks + 1))
    printf 'ok   %s\n' "$1"
}

bad() {
    checks=$((checks + 1))
    failures=$((failures + 1))
    printf 'FAIL %s\n     %s\n' "$1" "${2:-}"
}

# run <venv> <python> [доп. переменные...] — запускает run.sh и складывает
# вывод в $WORK/out, код возврата в $STATUS.
STATUS=0
run() {
    local venv="$1" python="$2"
    shift 2
    STATUS=0
    env -u DISPLAY -u WAYLAND_DISPLAY \
        HEXAWAR_VENV="$venv" HEXAWAR_PYTHON="$python" \
        HEXAWAR_ENTRY="$PROBE" "$@" \
        "$ROOT/run.sh" > "$WORK/out" 2>&1 || STATUS=$?
}

expect_status() {
    local name="$1" want="$2"
    if [ "$STATUS" -eq "$want" ]; then
        ok "$name: код $want"
    else
        bad "$name: код $want" "получен $STATUS; вывод: $(tr '\n' '|' < "$WORK/out")"
    fi
}

expect_text() {
    local name="$1" text="$2"
    if grep -qF -- "$text" "$WORK/out"; then
        ok "$name: «$text»"
    else
        bad "$name: «$text»" "вывод: $(tr '\n' '|' < "$WORK/out")"
    fi
}

expect_no_text() {
    local name="$1" text="$2"
    if grep -qF -- "$text" "$WORK/out"; then
        bad "$name: не должно быть «$text»" "вывод: $(tr '\n' '|' < "$WORK/out")"
    else
        ok "$name: нет «$text»"
    fi
}

# Заглушка pygame в окружении: позволяет проверить проверку версии, не
# устанавливая настоящий пакет.
put_stub_pygame() {
    local venv="$1" ce="$2"
    local site
    site="$("$venv/bin/python" -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])')" || return 1
    mkdir -p "$site/pygame"
    if [ "$ce" = 'yes' ]; then
        {
            printf 'version = type("V", (), {"ver": "2.5.8"})()\n'
            printf 'IS_CE = True\n'
            printf 'class T:\n'
            printf '    @staticmethod\n'
            printf '    def box_blur(*args, **kwargs):\n'
            printf '        pass\n'
            printf 'transform = T()\n'
        } > "$site/pygame/__init__.py"
    else
        {
            printf 'version = type("V", (), {"ver": "2.1.0"})()\n'
            printf 'IS_CE = False\n'
            printf 'transform = object()\n'
        } > "$site/pygame/__init__.py"
    fi
}

echo '== 1. Нет интерпретатора'
run "$WORK/v1" 'python-которого-нет'
expect_status 'нет python' 1
expect_text 'нет python' 'Не найден python-которого-нет'
if [ -e "$WORK/v1" ]; then
    bad 'нет python: окружение не создаётся'
else
    ok 'нет python: окружение не создаётся'
fi

echo
echo '== 2. Слишком старый Python'
OLD="$WORK/old-python"
{
    printf '#!/bin/bash\n'
    printf 'if [ "${1:-}" = "-V" ]; then echo "Python 3.8.10"; exit 0; fi\n'
    printf 'if [ "${1:-}" = "-c" ]; then exit 1; fi\n'
    printf 'exit 0\n'
} > "$OLD"
chmod +x "$OLD"
run "$WORK/v2" "$OLD"
expect_status 'старый python' 1
expect_text 'старый python' 'Нужен Python 3.9 или новее'

echo
echo '== 3. Окружение без pip (случай Debian без python3-venv)'
# Собираем ровно то, что оставляет упавший `python3 -m venv`: рабочий
# интерпретатор, но без pip.
VENV3="$WORK/v3"
python3 -m venv --without-pip "$VENV3" >/dev/null 2>&1
if [ ! -x "$VENV3/bin/python" ]; then
    bad 'подготовка venv без pip' 'не удалось создать окружение'
else
    run "$VENV3" python3
    expect_status 'venv без pip' 0
    expect_text 'venv без pip' 'В окружении нет pip, восстанавливаю'
    expect_text 'venv без pip' 'PROBE-OK'
    if "$VENV3/bin/python" -m pip --version >/dev/null 2>&1; then
        ok 'venv без pip: pip восстановлен'
    else
        bad 'venv без pip: pip восстановлен'
    fi
    if "$VENV3/bin/python" -c 'import pygame' >/dev/null 2>&1; then
        ok 'venv без pip: зависимости установлены'
    else
        bad 'venv без pip: зависимости установлены'
    fi
fi

echo
echo '== 4. Рабочее окружение: повторной установки нет'
VENV4="$WORK/v4"
python3 -m venv --without-pip "$VENV4" >/dev/null 2>&1
put_stub_pygame "$VENV4" yes
run "$VENV4" python3
expect_status 'готовое окружение' 0
expect_text 'готовое окружение' 'PROBE-OK'
expect_no_text 'готовое окружение' 'Устанавливаю зависимости'
expect_no_text 'готовое окружение' 'Создаю окружение'

echo
echo '== 5. Вместо pygame-ce обычный pygame'
VENV5="$WORK/v5"
python3 -m venv --without-pip "$VENV5" >/dev/null 2>&1
put_stub_pygame "$VENV5" no
run "$VENV5" python3
expect_status 'обычный pygame' 1
expect_text 'обычный pygame' 'Игра требует pygame-ce'

echo
echo '== 6. Сломанный интерпретатор окружения пересоздаётся'
VENV6="$WORK/v6"
python3 -m venv --without-pip "$VENV6" >/dev/null 2>&1
# Подменяем интерпретатор на заведомо нерабочий файл: так выглядит venv
# от другой версии Python. Сначала удаляем симлинк: запись в него запрещена
# правами и превратила бы проверку в проверку самой себя.
rm -f -- "$VENV6/bin/python"
printf '#!/nonexistent\n' > "$VENV6/bin/python"
chmod +x "$VENV6/bin/python"
run "$VENV6" python3
expect_status 'битый venv' 0
expect_text 'битый venv' 'пересоздаю'
expect_text 'битый venv' 'PROBE-OK'

echo
echo '== 7. Нет pip и нет сети: понятная подсказка про пакет'
# Интерпретатор без site-packages: системного pip не видно. curl и wget
# подменены на «сеть недоступна».
NOPIP="$WORK/nopip-python"
printf '#!/bin/bash\nexec %s -S "$@"\n' "$(command -v python3)" > "$NOPIP"
chmod +x "$NOPIP"
NETLESS="$WORK/netless"
mkdir -p "$NETLESS"
for tool in curl wget; do
    printf '#!/bin/bash\nexit 1\n' > "$NETLESS/$tool"
    chmod +x "$NETLESS/$tool"
done
run "$WORK/v7" "$NOPIP" "PATH=$NETLESS:$PATH"
expect_status 'без pip и сети' 1
expect_text 'без pip и сети' 'ensurepip'
expect_text 'без pip и сети' 'apt install python3'

echo
if [ "$failures" -eq 0 ]; then
    printf 'Все проверки пройдены (%d)\n' "$checks"
    exit 0
fi
printf 'Провалено %d из %d\n' "$failures" "$checks"
exit 1
