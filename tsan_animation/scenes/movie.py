"""Сборка всех частей в один ролик и программный рендер."""
from __future__ import annotations

import shutil
from pathlib import Path

from manim import Scene, tempconfig

from ..model import ReportMeta
from .intro import play_intro
from .race import play_race
from .title import play_summary, play_title

_QUALITY = {"ql": "low_quality", "qm": "medium_quality"}


class MovieScene(Scene):
    def __init__(
        self,
        meta: ReportMeta,
        with_intro: bool = False,
        max_races: int | None = None,
        **kwargs,
    ):
        super().__init__(**kwargs)
        self.meta = meta
        self.with_intro = with_intro
        races = meta.races if max_races is None else meta.races[:max_races]
        self.races = races

    def construct(self) -> None:
        if self.with_intro:
            play_intro(self)
        play_title(self, self.meta)
        total = len(self.races)
        for i, report in enumerate(self.races, 1):
            play_race(self, report, index=i, total=total)
        play_summary(self, self.meta)


def render_movie(
    meta: ReportMeta,
    with_intro: bool = False,
    max_races: int | None = None,
    quality: str = "qm",
    out: str | None = None,
    media_root: str = ".",
) -> Path:
    """Рендерит ролик; при out — копирует результат туда и возвращает его путь."""
    with tempconfig(
        {
            "quality": _QUALITY[quality],
            "preview": False,
            "media_dir": media_root,
            "disable_caching": True,
            "output_file": "tsan_movie",
        }
    ):
        scene = MovieScene(meta=meta, with_intro=with_intro, max_races=max_races)
        scene.render()
        mp4 = Path(scene.renderer.file_writer.movie_file_path)
    if out:
        shutil.copyfile(mp4, out)
        return Path(out)
    return mp4
