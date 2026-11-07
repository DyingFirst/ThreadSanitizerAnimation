"""Заставка ролика и сводная таблица гонок."""
from __future__ import annotations

from manim import (
    DOWN,
    FadeIn,
    FadeOut,
    GREY_A,
    LaggedStart,
    LEFT,
    ORIGIN,
    RIGHT,
    Scene,
    Text,
    UP,
    VGroup,
    Write,
    YELLOW,
)

from ..layout import fit_text, short_loc
from ..model import ReportMeta


def _fade_all(scene: Scene) -> None:
    scene.play(*[FadeOut(m) for m in scene.mobjects])
    scene.clear()


def play_title(scene: Scene, meta: ReportMeta) -> None:
    rows = [
        Text("ThreadSanitizer", font_size=48),
        fit_text("vector clocks, happens-before-based race detection",
                 20, 11.0, color=GREY_A),
        Text("анимация отчёта", font_size=28),
        Text(f"источник: {meta.source}", font_size=22),
    ]
    if meta.pid is not None:
        rows.append(Text(f"pid: {meta.pid}", font_size=22))
    rows.append(Text(f"обнаружено гонок: {len(meta.races)}", font_size=26, color=YELLOW))
    group = VGroup(*rows).arrange(DOWN, buff=0.35).move_to(ORIGIN)
    scene.play(Write(rows[0]))
    scene.play(*[FadeIn(r, shift=DOWN * 0.3) for r in rows[1:]])
    scene.wait(1.2)
    _fade_all(scene)


def _race_where(meta: ReportMeta, i: int) -> str:
    r = meta.races[i]
    if r.current.stack and r.current.stack[0].line is not None:
        f = r.current.stack[0]
        return short_loc(f"{f.file}:{f.line}")
    return r.summary or "-"


def summary_table(meta: ReportMeta) -> VGroup:
    header = VGroup(
        Text("#", font_size=20),
        Text("место", font_size=20),
        Text("доступы", font_size=20),
        Text("потоки", font_size=20),
        Text("код", font_size=20),
    ).arrange(RIGHT, buff=0.6)
    rows = [header]
    for i, r in enumerate(meta.races, 1):
        row = VGroup(
            Text(str(i), font_size=20),
            Text(r.location.describe(), font_size=20),
            Text(f"{r.previous.kind}×{r.current.kind}", font_size=20),
            Text(f"{r.previous.thread_label} / {r.current.thread_label}", font_size=20),
            Text(_race_where(meta, i - 1), font_size=20),
        ).arrange(RIGHT, buff=0.6)
        rows.append(row)
    table = VGroup(*rows).arrange(DOWN, buff=0.25, aligned_edge=LEFT)
    if table.width > 12.6:
        table.scale_to_fit_width(12.6)
    if table.height > 6.0:
        table.scale(6.0 / table.height)
    return table


def play_summary(scene: Scene, meta: ReportMeta) -> None:
    title = Text("Сводка гонок", font_size=34).to_edge(UP, buff=0.5)
    table = summary_table(meta)
    table.next_to(title, DOWN, buff=0.6)
    table.to_edge(RIGHT, buff=0.8)
    scene.play(Write(title))
    scene.play(LaggedStart(*[FadeIn(r, shift=RIGHT * 0.3) for r in table], lag_ratio=0.25))
    scene.wait(2.0)
    _fade_all(scene)
