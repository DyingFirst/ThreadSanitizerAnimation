# tsan_animation — анимация отчётов ThreadSanitizer

Строит видео-анимацию (MP4) гонок данных **по реальным результатам работы
ThreadSanitizer**: дорожки потоков, конфликтующие доступы со стеками из
отчёта, механика детектирования (shadow memory, векторные часы) и текст
WARNING. Учебный проект по реверс-инжинирингу (TSan v2, happens-before).

## Установка

```bash
python3.14 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

Нужен `ffmpeg` в PATH (`brew install ffmpeg`). Для режимов `--run`/`--demo` —
clang с `-fsanitize=thread` (на macOS: `clang -fsanitize=thread` работает).

## Использование

```bash
# по готовому логу (снятым на любой машине, например на Linux):
.venv/bin/python -m tsan_animation --log race.log --intro -q qm -o race.mp4

# прогнать свой TSan-бинарник (аргументы после --):
.venv/bin/python -m tsan_animation --run ./my_bench -- -n 4

# встроенное демо: компилирует examples/race_demo.c и анимирует его гонку
.venv/bin/python -m tsan_animation --demo
```

Флаги: `--intro` (обучающий пролог ~90 c), `--max-races N`, `-q ql|qm`
(черновик/финал), `-o OUT.mp4` (по умолчанию `tsan_report.mp4`),
`--format mp4|ascii|live` (видео / ASCII-файл / live в терминале),
`--fps N` (кадров/с для `--format live`, по умолчанию `3`).

Как снять лог на другой машине:

```bash
clang -fsanitize=thread -g -o prog prog.c   # или gcc
./prog 2>race.log                            # гонки пишутся в stderr
```

## ASCII и live-версии

Та же анимация в текстовых форматах (без manim-видео):

```bash
# кадры в текстовый файл (рамки-разделители с номерами кадров)
.venv/bin/python -m tsan_animation --demo --format ascii -o race_report.txt

# «кино» прямо в терминале: кадры перерисовываются на месте (Ctrl+C — выход)
.venv/bin/python -m tsan_animation --demo --format live --fps 3
```

Для live нужен терминал от ~100 колонок. Флаг `-q` в текстовых форматах
игнорируется (с предупреждением).

## Что показывает анимация

1. **Заставка** — источник, pid, число гонок; подзаголовок
   «vector clocks, happens-before-based race detection».
2. **Для каждой гонки** — дорожки потоков (создание из отчёта), оба
   конфликтующих доступа (`файл:строка` из стеков), теневая память
   (4 ячейки `(TID, E, R/W)` на 8 байт), проверка `E ≤ clock[TID]`,
   вердикт DATA RACE и реальный текст WARNING со стеками.
3. **Сводка** — таблица всех гонок.

## Разработка

```bash
.venv/bin/python -m pytest -v   # все тесты, включая рендер-смоуки
```

Структура: `parser.py`/`runner.py`/`reconstruct.py` — логика без manim;
`entities.py`/`scenes/` — визуализация; `layout.py` — текстовые подписи,
подгонка ширины, проверка коллизий; `cli.py` — связка.
