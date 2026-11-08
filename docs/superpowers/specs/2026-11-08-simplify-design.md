# Дизайн: упрощение проекта — только MP4-анимация демо-гонки

Дата: 2026-11-08. Статус: одобрен пользователем.

## Контекст

Цель проекта изменилась: интерактивный инструмент с CLI и тремя форматами
больше не нужен. Остается **упрощённый вариант**: один скрипт
`python main.py`, который сам компилирует `examples/race_demo.c` с
`-fsanitize=thread`, ловит гонку и рендерит MP4-ролик (обучающий пролог →
заставка → сцена гонки → сводка). Источник всегда демо; логи с других
машин, ASCII/live-форматы и флаги — вырезаются.

## Решения (подтверждены выбором пользователя)

- Точка входа: скрипт `main.py` в корне (константа `OUT` сверху).
- Источник: только демо через clang (как старый `--demo`).
- Интро: всегда включено.
- Глубина: вырезание + зачистка ставшего неиспользуемым API (подход B).

## Дизайн

### 1. `main.py` (корень; сейчас файл пуст)

```python
"""Рендер анимации демо-гонки ThreadSanitizer: python main.py."""
import sys

from tsan_animation.model import ReportMeta
from tsan_animation.parser import parse_report
from tsan_animation.runner import compile_demo, run_tsan_binary
from tsan_animation.scenes.movie import render_movie

OUT = "tsan_report.mp4"  # куда положить ролик


def main() -> int:
    _, text = run_tsan_binary(compile_demo())
    races = parse_report(text)
    if not races:
        print("Гонок не найдено — нечего анимировать.", file=sys.stderr)
        return 1
    meta = ReportMeta(source="race_demo.c", races=races)
    print(f"Найдено гонок: {len(races)}; рендер (qm)…")
    print(f"Готово: {render_movie(meta, out=OUT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

### 2. Вырезается

Файлы (полностью):

- `tsan_animation/cli.py` (и `python -m tsan_animation` вместе с
  `tsan_animation/__main__.py` — точка входа теперь `main.py`)
- `tsan_animation/ascii_renderer.py` (ASCII-кадры и live-плеер)
- `tests/test_cli.py`, `tests/test_ascii.py`
- `docs/usage-guide.md` (его ядро — режимы и флаги — исчезло)

API-зачистка:

- `scenes/movie.py`: `render_movie(meta, out=None) -> Path` — интро
  всегда, качество `qm` внутри (константа модуля); параметры
  `with_intro`, `max_races`, `quality`, `media_root` уходят;
  `MovieScene.__init__(meta)` — без дополнительных параметров,
  `construct` всегда: пролог → титул → все гонки → сводка.
- `runner.py`: `run_tsan_binary(bin_path)` — без передачи аргументов
  программе (`timeout` остаётся); `compile_demo(source, out_dir)` не
  меняется (используется тестами).
- `tests/test_runner.py::test_run_passes_args_and_captures_only_stderr`
  упрощается: без `[]` в вызове, переименовать в
  `test_run_captures_only_stderr`.

### 3. Остаётся

Модули: `parser` / `model` / `reconstruct` / `runner` / `layout` /
`entities` / `theme` / `scenes/` (movie, intro, race, title) — без
изменений поведения. Тесты: 12 файлов — `test_anim_audit`, `test_entities`,
`test_layout`, `test_model`, `test_parser`, `test_reconstruct`,
`test_runner`, `test_scenes_intro`, `test_scenes_race`,
`test_scenes_title`, `test_smoke`, `test_textfit`. Раскладка без
наложений, подсветка `__tsan_*`, титул с подзаголовком «vector clocks,
happens-before-based race detection» — как есть.

### 4. Документация

`README.md` переписать коротко: что это (анимация реального отчёта TSan
из демо-примера), установка (venv, ffmpeg, clang), запуск
`python main.py` → `tsan_report.mp4`, что видно в ролике (пролог из трёх
сцен, титул, механика гонки: дорожки/shadow/часы/вердикт/WARNING, сводка),
разработка (`pytest`). Спеки и планы в `docs/superpowers/` остаются как
история. `requirements.txt`, `conftest.py`, фикстуры — без изменений.

## Приёмка

1. `.venv/bin/python -m pytest -q` — все оставшиеся тесты зелёные;
   в наборе нет тестов cli/ascii.
2. `.venv/bin/python main.py` — печатает «Найдено гонок: 1…», рендерит
   и оставляет `tsan_report.mp4` (с интро, ~90+ секунд контента).
3. Аудит наложений (`test_anim_audit`) и зонный тест зелёные —
   упрощение не регрессировало раскладку.
4. `grep -r "ascii\|--format\|cli" tsan_animation/ tests/ README.md`
   не находит живых ссылок на вырезанное (кроме истории в docs/superpowers).

## Не-цели

- Поведение сцен, раскладка, подсветка не меняются.
- Артефакты прошлых рендеров (`race_report.mp4`, `media/`, `texts/`,
  `videos/`) и пользовательские файлы (`.idea/`, `docs/defense-theses.md`)
  не трогаем.
- Реорганизация оставшихся модулей (слияние parser+model и т.п.) — нет.
