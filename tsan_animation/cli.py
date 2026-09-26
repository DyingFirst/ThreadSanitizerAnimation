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
    p.add_argument("--format", choices=["mp4", "ascii", "live"], default="mp4",
                   help="формат вывода: mp4-видео | ascii-кадры в файл | live в терминале")
    p.add_argument("--fps", type=float, default=3.0, metavar="N",
                   help="кадров в секунду для --format live (по умолчанию 3)")
    p.add_argument("-q", dest="quality", choices=["ql", "qm"], default=None,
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

    if args.format == "mp4":
        quality = args.quality or "qm"
        print(f"Источник: {source}; найдено гонок: {len(races)}; рендер ({quality})…")
        out = render_movie(
            meta, with_intro=args.intro, max_races=args.max_races,
            quality=quality, out=args.output,
        )
        print(f"Готово: {out}")
        return 0

    if args.quality is not None:
        print(f"предупреждение: -q {args.quality} игнорируется для --format {args.format}",
              file=sys.stderr)

    if args.format == "ascii":
        from .ascii_renderer import render_ascii_frames
        races = meta.races if args.max_races is None else meta.races[: args.max_races]
        frames = render_ascii_frames(
            ReportMeta(source=meta.source, races=races), with_intro=args.intro,
        )
        out_path = Path(args.output)
        if out_path.name == "tsan_report.mp4":
            out_path = out_path.with_name("race_report.txt")
        with out_path.open("w", encoding="utf-8") as fh:
            for i, frame in enumerate(frames, 1):
                fh.write(f"\n{'━' * 30} кадр {i}/{len(frames)} {'━' * 30}\n")
                fh.write(frame + "\n")
        print(f"Готово: {len(frames)} кадров → {out_path}")
        return 0

    # live
    from .ascii_renderer import play_frames, render_ascii_frames
    races = meta.races if args.max_races is None else meta.races[: args.max_races]
    frames = render_ascii_frames(
        ReportMeta(source=meta.source, races=races), with_intro=args.intro,
    )
    if args.output != "tsan_report.mp4":
        print("предупреждение: -o игнорируется для --format live", file=sys.stderr)
    play_frames(frames, fps=args.fps)
    return 0
