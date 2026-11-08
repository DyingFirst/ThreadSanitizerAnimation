"""Сборка всех частей в один ролик и программный рендер."""
from __future__ import annotations

import shutil
from pathlib import Path

from manim import Scene, tempconfig

from ..model import ReportMeta
from .intro import play_intro
from .race import play_race
from .title import play_summary, play_title

QUALITY = "medium_quality"  # 720p — финальное качество


class MovieScene(Scene):
    """Пролог → заставка → все гонки → сводка. Интро — всегда."""

    def __init__(self, meta: ReportMeta, **kwargs):
        super().__init__(**kwargs)
        self.meta = meta

    def construct(self) -> None:
        play_intro(self)
        play_title(self, self.meta)
        for i, report in enumerate(self.meta.races, 1):
            play_race(self, report, index=i, total=len(self.meta.races))
        play_summary(self, self.meta)


def render_movie(meta: ReportMeta, out: str | None = None) -> Path:
    """Рендерит ролик (с интро, качество QUALITY); при out — копирует туда."""
    with tempconfig(
        {
            "quality": QUALITY,
            "preview": False,
            "media_dir": ".",
            "disable_caching": True,
            "output_file": "tsan_movie",
        }
    ):
        scene = MovieScene(meta=meta)
        scene.render()
        mp4 = Path(scene.renderer.file_writer.movie_file_path)
    if out:
        shutil.copyfile(mp4, out)
        return Path(out)
    return mp4
