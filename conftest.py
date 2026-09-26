"""Общие фикстуры тестов. Заодно кладёт корень репозитория на sys.path."""
from pathlib import Path

import pytest
from manim import Scene, tempconfig


@pytest.fixture()
def render_scene(tmp_path):
    """Рендерит функцию build(scene) в MP4 low_quality в tmp_path. Возвращает путь к MP4."""

    def _render(build, name="part"):
        with tempconfig(
            {
                "quality": "low_quality",
                "preview": False,
                "media_dir": str(tmp_path),
                "disable_caching": True,
                "output_file": name,
            }
        ):

            class Part(Scene):
                def construct(self):
                    build(self)

            scene = Part()
            scene.render()
            return Path(scene.renderer.file_writer.movie_file_path)

    return _render
