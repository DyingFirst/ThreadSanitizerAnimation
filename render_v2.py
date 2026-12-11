"""Рендер ролика «vector clock»: python render_v2.py --quality draft --only S1,S2."""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

from manim import tempconfig

from tsan_animation.runner import RACE_DEMO, run_example
from tsan_animation.scenes.clock_movie import SEQUENCE_NAMES, play_clock_movie
from tsan_animation.scenes.movie import BuiltScene

QUALITY_PRESETS = {
    "draft": dict(quality="low_quality", frame_rate=15, pixel_width=854, pixel_height=480),
    "final": dict(quality="high_quality", frame_rate=60, pixel_width=1920, pixel_height=1080),
}
DEFAULT_OUT = Path("video/04_Tsan.mp4")


def render_movie(out: Path, quality: str = "draft", only=None, *, compile_demo: bool = True,
                 checks: bool = True, media_dir: str | Path = "media") -> Path:
    run = run_example(RACE_DEMO) if compile_demo else None
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempconfig({
        **QUALITY_PRESETS[quality],
        "preview": False,
        "media_dir": str(media_dir),
        "disable_caching": True,
        "output_file": out.stem,
    }):
        scene = BuiltScene(lambda s: play_clock_movie(s, run, only=only, checks=checks))
        scene.render()
        produced = Path(scene.renderer.file_writer.movie_file_path)
    if produced.resolve() != out.resolve():
        shutil.copyfile(produced, out)
    return out


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--quality", choices=sorted(QUALITY_PRESETS), default="draft")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--only", default="", help=f"Subset of {','.join(SEQUENCE_NAMES)}")
    parser.add_argument("--no-compile", action="store_true")
    parser.add_argument("--no-checks", action="store_true")
    args = parser.parse_args(argv)

    only = [name.strip() for name in args.only.split(",") if name.strip()] or None
    unknown = sorted(set(only or []) - set(SEQUENCE_NAMES))
    if unknown:
        parser.error(f"--only: unknown sequences {unknown}; expected subset of "
                     f"{','.join(SEQUENCE_NAMES)}")
    if args.quality == "final" and args.no_compile:
        parser.error("--quality final needs the real clang run; drop --no-compile")

    out = render_movie(args.out, args.quality, only, compile_demo=not args.no_compile,
                       checks=not args.no_checks)
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
