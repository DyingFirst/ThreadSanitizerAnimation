"""Контракт рендера одной сцены."""
import inspect

from tsan_animation.scenes.movie import QUALITY, render


def test_render_signature():
    assert list(inspect.signature(render).parameters) == ["build", "out"]


def test_quality_constant_is_valid_manim_quality():
    from manim._config.utils import ManimConfig

    cfg = ManimConfig()  # KeyError, если значение невалидно
    cfg.quality = QUALITY
