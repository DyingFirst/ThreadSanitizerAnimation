# tests/test_anim_audit.py
"""Постоянный аудит: полные play-последовательности сцен без пересечений mobject-ов.

Харнесс (StubScene + _assert_clean) оставлен для аудита новых сцен (Task 6);
старые intro/race/title-сцены вырезаны в Task 5.
"""
from pathlib import Path

from manim import FadeOut, Flash

from tsan_animation.layout import _hit
from tsan_animation.parser import parse_report
from tsan_animation.runner import ExampleRun
from tsan_animation.scenes.simple_race import play_race_movie
from tsan_animation.scenes.simple_safe import play_safe_movie

FIXTURES = Path(__file__).parent / "fixtures"


class StubScene:
    """Моделирует попадание mobject-ов на сцену; Flash — transient, не остаётся.

    В конце каждого play() снимает снапшот видимых mobject-ов — аудит
    проверяет все снапшоты, а не финальное (пустое) состояние сцены.

    Ограничение: стаб не отслеживает цели ReplacementTransform (manim
    заменяет mobject, стаб сохраняет исходный) — позиции эквивалентны,
    но новые mobject-ы целей не попадают в снапшоты.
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


def test_race_movie_no_overlaps():
    run = ExampleRun(
        stdout="counter=173521\n", stderr="",
        races=parse_report((FIXTURES / "golden_apple_clang.log").read_text()),
    )
    _assert_clean(_run(lambda scene: play_race_movie(scene, run)))


def test_safe_movie_no_overlaps():
    safe = ExampleRun(stdout="counter=200000\n", stderr="", races=[])
    _assert_clean(_run(lambda scene: play_safe_movie(scene, safe)))
