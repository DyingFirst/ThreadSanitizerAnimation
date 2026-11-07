# tests/test_anim_audit.py
"""Постоянный аудит: полные play-последовательности сцен без пересечений mobject-ов."""
from pathlib import Path

import pytest
from manim import FadeOut, Flash, ReplacementTransform

from tsan_animation.layout import _hit
from tsan_animation.model import ReportMeta
from tsan_animation.parser import parse_report
from tsan_animation.scenes.intro import play_intro
from tsan_animation.scenes.race import play_race
from tsan_animation.scenes.title import play_summary, play_title

FIXTURES = Path(__file__).parent / "fixtures"


class StubScene:
    """Моделирует попадание mobject-ов на сцену; Flash — transient, не остаётся."""

    def __init__(self):
        self.mobjects = []

    def play(self, *anims, **kw):
        for a in anims:
            m = a.mobject
            if isinstance(a, FadeOut):
                if m in self.mobjects:
                    self.mobjects.remove(m)
            elif isinstance(a, Flash):
                pass
            else:
                if isinstance(a, ReplacementTransform):
                    old = a.starting_mobject
                    if old in self.mobjects:
                        self.mobjects.remove(old)
                if m not in self.mobjects:
                    self.mobjects.append(m)

    def remove(self, m):
        if m in self.mobjects:
            self.mobjects.remove(m)

    def wait(self, *a, **kw):
        pass

    def clear(self):
        self.mobjects = []


def _run(builder):
    scene = StubScene()
    builder(scene)
    return scene.mobjects


def _assert_clean(mobjects):
    for i in range(len(mobjects)):
        for j in range(i + 1, len(mobjects)):
            assert not _hit(mobjects[i], mobjects[j], 0.05), (
                f"{type(mobjects[i]).__name__} × {type(mobjects[j]).__name__}: пересекаются"
            )


def test_intro_no_overlaps():
    _assert_clean(_run(play_intro))


@pytest.mark.parametrize("fixture", [
    "golden_apple_clang.log", "race_heap.log", "long_paths.log",
])
def test_title_race_summary_no_overlaps(fixture):
    meta = ReportMeta(source=fixture, races=parse_report((FIXTURES / fixture).read_text()))
    for builder in (
        lambda s: play_title(s, meta),
        lambda s: play_race(s, meta.races[0], 1, len(meta.races)),
        lambda s: play_summary(s, meta),
    ):
        _assert_clean(_run(builder))
