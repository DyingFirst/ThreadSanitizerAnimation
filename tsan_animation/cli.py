"""CLI: tsan_animation — анимация отчётов ThreadSanitizer."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .model import ReportMeta
from .parser import parse_report
from .runner import compile_demo, run_tsan_binary
from .scenes.movie import render_movie


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="tsan_animation",
        description="Анимация гонок данных из отчётов ThreadSanitizer (manim).",
    )
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--log", metavar="FILE", help="готовый stderr-лог TSan")
    src.add_argument("--run", metavar="BIN", help="запустить TSan-бинарник")
    src.add_argument("--demo", action="store_true",
                     help="скомпилировать и прогнать examples/race_demo.c")
    p.add_argument("run_args", nargs=argparse.REMAINDER, default=[],
                   help=argparse.SUPPRESS)  # аргументы после '--' для --run
    p.add_argument("--intro", action="store_true",
                   help="добавить обучающий пролог (~90 c)")
    p.add_argument("--max-races", type=int, default=None, metavar="N",
                   help="анимировать только первые N гонок")
    p.add_argument("-q", dest="quality", choices=["ql", "qm"], default="qm",
                   help="качество: ql=480p15 (черновик), qm=720p60 (финал)")
    p.add_argument("-o", "--output", default="tsan_report.mp4", metavar="OUT",
                   help="итоговый MP4 (по умолчанию tsan_report.mp4)")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    run_args = args.run_args[1:] if args.run_args and args.run_args[0] == "--" else args.run_args

    try:
        if args.log:
            source = Path(args.log).name
            text = Path(args.log).read_text()
        elif args.run:
            source = Path(args.run).name
            _, text = run_tsan_binary(args.run, run_args)
        else:  # --demo
            source = "race_demo.c"
            binary = compile_demo()
            _, text = run_tsan_binary(binary)
    except FileNotFoundError as exc:
        path = args.log or args.run
        what = "Файл лога" if args.log else "Бинарник"
        print(f"{what} не найден: {path} ({exc.strerror})", file=sys.stderr)
        return 1

    races = parse_report(text)
    if not races:
        print("Гонок не найдено — нечего анимировать.", file=sys.stderr)
        return 1

    meta = ReportMeta(source=source, races=races)
    print(f"Источник: {source}; найдено гонок: {len(races)}; рендер ({args.quality})…")
    out = render_movie(
        meta, with_intro=args.intro, max_races=args.max_races,
        quality=args.quality, out=args.output,
    )
    print(f"Готово: {out}")
    return 0
