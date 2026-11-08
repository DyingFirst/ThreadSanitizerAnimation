"""Контракт упрощённого API сборки ролика."""
import inspect
from pathlib import Path

from tsan_animation.model import ReportMeta
from tsan_animation.parser import parse_report
from tsan_animation.scenes.movie import MovieScene, render_movie

FIXTURES = Path(__file__).parent / "fixtures"


def test_render_movie_signature_simplified():
    assert list(inspect.signature(render_movie).parameters) == ["meta", "out"]


def test_movie_scene_holds_meta_and_no_flags():
    params = list(inspect.signature(MovieScene.__init__).parameters)
    assert params == ["self", "meta", "kwargs"]
    meta = ReportMeta(source="x.log", races=parse_report(
        (FIXTURES / "golden_apple_clang.log").read_text()))
    scene = MovieScene(meta=meta)
    assert scene.meta is meta
    assert not hasattr(scene, "with_intro")  # флага больше нет


def test_quality_constant_is_valid_manim_quality():
    from manim._config.utils import ManimConfig

    from tsan_animation.scenes.movie import QUALITY

    cfg = ManimConfig()  # KeyError, если значение невалидно
    cfg.quality = QUALITY
