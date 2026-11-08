"""Программный рендер одной сцены в MP4."""
from __future__ import annotations

import shutil
from pathlib import Path
from typing import Callable

from manim import Scene, tempconfig

QUALITY = "medium_quality"  # 720p30


class BuiltScene(Scene):
    """Сцена, исполняющая переданный сценарий build(scene)."""

    def __init__(self, build: Callable[["BuiltScene"], None], **kwargs):
        super().__init__(**kwargs)
        self._build = build

    def construct(self) -> None:
        self._build(self)


def render(build: Callable[[Scene], None], out: str) -> Path:
    """Рендерит сцену в MP4 и копирует в out. Возвращает путь к out."""
    with tempconfig(
        {
            "quality": QUALITY,
            "preview": False,
            "media_dir": ".",
            "disable_caching": True,
            "output_file": "tsan_movie",
        }
    ):
        scene = BuiltScene(build)
        scene.render()
        mp4 = Path(scene.renderer.file_writer.movie_file_path)
    shutil.copyfile(mp4, out)
    return Path(out)
