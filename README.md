# tsan_animation — анимация гонки данных ThreadSanitizer

Компилирует `examples/race_demo.c` с `-fsanitize=thread`, ловит **настоящую**
гонку (два потока без синхронизации инкрементируют `counter`) и рендерит
MP4-ролик: обучающий пролог → заставка → сцена гонки → сводка. Учебный
проект по реверс-инжинирингу (TSan v2, happens-before).

## Установка

```bash
python3.14 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

Нужны `ffmpeg` в PATH (`brew install ffmpeg`) и `clang` с
`-fsanitize=thread` (на macOS входит в Xcode CLT).

## Запуск

```bash
.venv/bin/python main.py
```

Скрипт сам соберёт демо, отчитается «Найдено гонок: 1», отрендерит
(720p, ~минута) и оставит `tsan_report.mp4`. Имя файла — константа
`OUT` в `main.py`.

## Что видно в ролике

1. **Пролог** (~30 с): «1. Сборка с инструментацией» — как clang вставляет
   `__tsan_write8`; «2. Теневая память» — 4 shadow-ячейки на 8 байт;
   «3. Векторные часы (vector clocks)» — happens-before через мьютекс.
2. **Заставка** — источник, pid, число гонок; подзаголовок «vector clocks,
   happens-before-based race detection».
3. **Сцена гонки** (данные — только реальные, из отчёта): дорожки потоков
   с tid; оба конфликтующих доступа со стеками `файл:строка`; shadow-грид
   `(TID, E, R/W)`; проверка векторных часов `E > clock[TID]`; вердикт
   **DATA RACE** и настоящий текст `WARNING` со стеками.
4. **Сводка** — таблица всех гонок.
   В examples/ лежит и no_race_demo.c — тот же счётчик под мьютексом: TSan молчит.

## Разработка

```bash
.venv/bin/python -m pytest -v   # парсер, реконструкция, раскладка, смоуки
```

Структура: `parser.py`/`runner.py`/`reconstruct.py` — логика без manim;
`layout.py` — подписи/подгонка ширины/проверка коллизий;
`entities.py`/`scenes/` — визуализация; `main.py` — вход. Раскладка сцен
проверяется автоматическим тестом на пересечения (стрелки — как отрезки).
Спеки и планы — в `docs/superpowers/`.
