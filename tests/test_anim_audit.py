# tests/test_anim_audit.py
"""Постоянный аудит: полные play-последовательности сцен без пересечений mobject-ов."""
from pathlib import Path

import pytest
from manim import FadeOut, Flash

from tsan_animation.layout import _hit
from tsan_animation.model import ReportMeta
from tsan_animation.parser import parse_report
from tsan_animation.scenes.intro import play_intro
from tsan_animation.scenes.race import play_race
from tsan_animation.scenes.title import play_summary, play_title

FIXTURES = Path(__file__).parent / "fixtures"


class StubScene:
    """Моделирует попадание mobject-ов на сцену; Flash — transient, не остаётся.

    В конце каждого play() снимает снапшот видимых mobject-ов — аудит
    проверяет все снапшоты, а не финальное (пустое) состояние сцены.
    """

    def __init__(self):
        self.mobjects = []
        self.snapshots = []

    def _add(self, m):
        # Пропускаем mobject-ы, уже входящие в семейство отслеживаемых
        # (например, ребёнок группы при ReplacementTransform).
        if any(m in tracked.get_family() for tracked in self.mobjects):
            return
        if m not in self.mobjects:
            self.mobjects.append(m)

    def play(self, *anims, **kw):
        for a in anims:
            m = a.mobject
            if isinstance(a, FadeOut):
                if m in self.mobjects:
                    self.mobjects.remove(m)
            elif isinstance(a, Flash):
                pass
            else:
                self._add(m)
        self.snapshots.append(list(self.mobjects))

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
    return scene


def _assert_clean(scene):
    assert scene.snapshots, "аудит не увидел ни одного play()"
    for snapshot in scene.snapshots:
        for i in range(len(snapshot)):
            for j in range(i + 1, len(snapshot)):
                assert not _hit(snapshot[i], snapshot[j], 0.05), (
                    f"{type(snapshot[i]).__name__} × {type(snapshot[j]).__name__}: "
                    "пересекаются"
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
