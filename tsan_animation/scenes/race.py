"""Динамическая сцена одной гонки (строится из RaceReport)."""
from __future__ import annotations

from manim import (
    DOWN,
    FadeIn,
    FadeOut,
    Flash,
    Indicate,
    LEFT,
    ORIGIN,
    ReplacementTransform,
    RIGHT,
    Scene,
    Text,
    UP,
    VGroup,
    Arrow,
    Create,
    Write,
    YELLOW,
    ITALIC,
)

from ..entities import clock_bar, memory_cell, report_panel, shadow_entry, thread_lane
from ..model import Access, RaceReport
from ..reconstruct import reconstruct_mechanism
from ..theme import RACE_RED, thread_color


def _fade_all(scene: Scene) -> None:
    scene.play(*[FadeOut(m) for m in scene.mobjects])
    scene.clear()


def _short_loc(acc: Access) -> str:
    if acc.stack:
        f = acc.stack[0]
        if f.line is not None:
            return f"{f.file}:{f.line}"
        return f.file or acc.addr
    return acc.addr


def _report_lines(report: RaceReport) -> list[str]:
    def head(a: Access, mark: str) -> str:
        who = "main thread" if a.thread_label == "main" else f"thread {a.thread_label}"
        return f"{mark}{a.kind.capitalize()} of size {a.size} at {a.addr} by {who}:"

    lines = [
        "WARNING: ThreadSanitizer: data race",
        head(report.current, "") + f"   ← {_short_loc(report.current)}",
        head(report.previous, "Previous ") + f"   ← {_short_loc(report.previous)}",
        f"Location: {report.location.describe()}",
    ]
    if report.summary:
        lines.append(f"SUMMARY: {report.summary}")
    return lines


def play_race(scene: Scene, report: RaceReport, index: int, total: int) -> None:
    header = Text(
        f"Гонка {index}/{total}: {report.location.describe()}",
        font_size=30,
    ).to_edge(UP, buff=0.3)
    scene.play(Write(header))

    # --- дорожки потоков: main + все из отчёта + участники доступов ---
    labels: list[str] = []
    for lbl in (
        ["main"]
        + [report.previous.thread_label, report.current.thread_label]
        + [t.label for t in report.threads]
    ):
        if lbl not in labels:
            labels.append(lbl)
    lanes: dict[str, VGroup] = {}
    lane_group = VGroup()
    for lbl in labels:
        info = next((t for t in report.threads if t.label == lbl), None)
        sub = f"tid={info.tid}" if info and info.tid else ("создатель" if lbl == "main" else "")
        lane = thread_lane(lbl, sub)
        lanes[lbl] = lane
        lane_group.add(lane)
    lane_group.arrange(DOWN, buff=0.5).to_edge(LEFT, buff=0.6).shift(DOWN * 0.8)
    note = Text(
        "потоки и стеки — из реального отчёта TSan; механика ниже — иллюстрация",
        font_size=16, slant=ITALIC,
    ).next_to(lane_group, DOWN, buff=0.25)
    scene.play(*[Create(l) for l in lane_group], Write(note))

    # --- ячейка памяти и 4 shadow-ячейки ---
    cell = memory_cell(report.location.name or report.location.addr, report.location.addr)
    cell.next_to(lane_group, RIGHT, buff=1.4)
    shadow_title = Text("shadow (4 ячейки на 8 байт)", font_size=18)
    cells = VGroup(*[shadow_entry(None, None, None) for _ in range(4)]).arrange(RIGHT, buff=0.12)
    shadow = VGroup(shadow_title, cells).arrange(DOWN, buff=0.2)
    shadow.next_to(cell, DOWN, buff=0.8)
    scene.play(FadeIn(cell), FadeIn(shadow))
    scene.wait(0.4)

    # --- механика по шагам реконструкции ---
    bar = cmp_text = verdict = None
    for st in reconstruct_mechanism(report):
        if st.kind == "access_prev":
            acc = st.access
            arrow = Arrow(
                lanes[acc.thread_label].get_right(), cell.get_left(),
                color=thread_color(acc.thread_label), buff=0.08,
            )
            lbl = Text(f"{acc.kind}×{acc.size} @ {_short_loc(acc)}", font_size=18)
            lbl.next_to(arrow, UP, buff=0.05)
            scene.play(Create(arrow), Write(lbl))
        elif st.kind == "shadow_write":
            new_cell = shadow_entry(st.shadow.tid, st.shadow.epoch, st.shadow.rw)
            scene.play(ReplacementTransform(cells[0], new_cell))
            cells[0].become(new_cell)
        elif st.kind == "access_cur":
            acc = st.access
            arrow = Arrow(
                lanes[acc.thread_label].get_right(), cell.get_left() + DOWN * 0.15,
                color=thread_color(acc.thread_label), buff=0.08,
            )
            lbl = Text(f"{acc.kind}×{acc.size} @ {_short_loc(acc)}", font_size=18)
            lbl.next_to(arrow, DOWN, buff=0.05)
            scene.play(Create(arrow), Write(lbl), Indicate(cell, color=YELLOW))
        elif st.kind == "clock_check":
            bar = clock_bar(
                f"clock {st.access.thread_label}", st.clock,
            ).to_corner(DOWN + LEFT, buff=0.5)
            cmp_text = Text(
                f"E={st.shadow.epoch} > clock[{st.shadow.tid}]=0"
                f" → не упорядочен (нет happens-before)",
                font_size=20, color=YELLOW,
            ).next_to(bar, RIGHT, buff=0.4)
            scene.play(FadeIn(bar), Write(cmp_text))
        elif st.kind == "verdict":
            verdict = Text("DATA RACE", font_size=44, color=RACE_RED)
            verdict.next_to(cell, UP, buff=0.4)
            scene.play(Write(verdict), Flash(verdict.get_center(), color=RACE_RED))
        scene.wait(0.4)

    # --- реальный текст отчёта ---
    panel = report_panel(_report_lines(report)).to_corner(UP + RIGHT, buff=0.7)
    scene.play(FadeIn(panel, shift=RIGHT * 0.3))
    scene.wait(2.0)
    _fade_all(scene)
