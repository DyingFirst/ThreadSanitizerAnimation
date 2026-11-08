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
    print(f"Найдено гонок: {len(races)}; рендер (720p)…")
    print(f"Готово: {render_movie(meta, out=OUT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
