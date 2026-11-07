"""Динамическая сцена одной гонки: зонная раскладка + анимация MechStep-ов."""
from __future__ import annotations

from dataclasses import dataclass

from manim import (
    DOWN,
    FadeIn,
    FadeOut,
    Flash,
    Indicate,
    ITALIC,
    LEFT,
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
)

from ..entities import clock_bar, memory_cell, report_panel, shadow_entry, thread_lane
from ..layout import fit_text, short_loc, wrap_lines
from ..model import Access, RaceReport
from ..reconstruct import MechStep, ShadowCell, reconstruct_mechanism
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


@dataclass
class RaceLayout:
    header: Text
    lane_group: VGroup
    lanes: dict
    note: Text
    cell: VGroup
    shadow_title: Text
    shadow_cells: VGroup
    filled_cell: VGroup
    prev_arrow: Arrow
    prev_label: Text
    cur_arrow: Arrow
    cur_label: Text
    bar: VGroup
    cmp: VGroup
    verdict: Text
    panel: VGroup


_PANEL_MAX_ROWS = 7


def race_layout(report: RaceReport, steps: list[MechStep],
                title: str = "Гонка") -> RaceLayout:
    """Раскладка без наложений: дорожки — колонка сверху-слева; центр —
    ячейка со shadow-гридом справа от неё (коридор дорожки→ячейка свободен
    для стрелок); подписи доступов — столбиком над ячейкой (цвет = поток);
    вердикт под центром; часы — низ-лево; панель отчёта — низ-право,
    с переносом строк. play_race передаёт полный заголовок «Гонка i/N: …»,
    тесты — тоже (чтобы проверялась реальная ширина)."""
    clock_step = next(s for s in steps if s.kind == "clock_check")
    shadow_step = next(s for s in steps if s.kind == "shadow_write")
    sc: ShadowCell = shadow_step.shadow

    # левая колонка: дорожки, якорь — верхний-левый угол (растут вниз)
    labels: list[str] = []
    for lbl in (
        ["main"]
        + [report.previous.thread_label, report.current.thread_label]
        + [t.label for t in report.threads]
    ):
        if lbl not in labels:
            labels.append(lbl)
    compact = len(labels) > 4  # плотно и без подписей — чтобы уместиться в кадр
    lanes: dict = {}
    lane_group = VGroup()
    for lbl in labels:
        info = next((t for t in report.threads if t.label == lbl), None)
        sub = ""
        if not compact:
            sub = f"tid={info.tid}" if info and info.tid else ("создатель" if lbl == "main" else "")
        lane = thread_lane(lbl, sub, height=0.5 if compact else 0.7)
        lanes[lbl] = lane
        lane_group.add(lane)
    lane_group.arrange(DOWN, buff=0.12 if compact else 0.5)
    lane_group.to_edge(UP, buff=0.9).to_edge(LEFT, buff=0.5)
    note = Text(
        "потоки и стеки — из отчёта TSan; механика — иллюстрация",
        font_size=13, slant=ITALIC,
    ).next_to(lane_group, DOWN, buff=0.15).align_to(lane_group, LEFT)

    # центр: ячейка + shadow-грид справа от неё
    cell = memory_cell(
        report.location.name or report.location.addr, report.location.addr,
    ).move_to([-1.0, 1.5, 0])
    shadow_cells = VGroup(
        *[shadow_entry(None, None, None) for _ in range(4)],
    ).arrange_in_grid(rows=2, cols=2, buff=0.12)
    shadow_title = Text("shadow (4 ячейки на 8 байт)", font_size=18)
    shadow = VGroup(shadow_title, shadow_cells).arrange(DOWN, buff=0.15)
    shadow.next_to(cell, RIGHT, buff=0.7)
    filled_cell = shadow_entry(sc.tid, sc.epoch, sc.rw)
    filled_cell.move_to(shadow_cells[0])

    # подписи доступов — столбиком над ячейкой, цвет = цвет потока
    prev_acc, cur_acc = report.previous, report.current
    prev_label = fit_text(
        f"{prev_acc.kind}×{prev_acc.size} @ {short_loc(_short_loc(prev_acc))}",
        18, 3.2, color=thread_color(prev_acc.thread_label),
    )
    cur_label = fit_text(
        f"{cur_acc.kind}×{cur_acc.size} @ {short_loc(_short_loc(cur_acc))}",
        18, 3.2, color=thread_color(cur_acc.thread_label),
    )
    VGroup(prev_label, cur_label).arrange(
        DOWN, buff=0.12, aligned_edge=LEFT,
    ).next_to(cell, UP, buff=0.25)

    # стрелки: коридор дорожки → ячейка, входы разведены по вертикали
    prev_arrow = Arrow(
        lanes[prev_acc.thread_label].get_right(), cell.get_left() + UP * 0.3,
        color=thread_color(prev_acc.thread_label), buff=0.08,
    )
    cur_arrow = Arrow(
        lanes[cur_acc.thread_label].get_right(), cell.get_left() + DOWN * 0.3,
        color=thread_color(cur_acc.thread_label), buff=0.08,
    )

    # вердикт — под центром (ячейка + shadow)
    verdict = Text("DATA RACE", font_size=44, color=RACE_RED)
    verdict.next_to(VGroup(cell, shadow), DOWN, buff=0.4)

    # нижняя полоса: часы + проверка
    bar = clock_bar(
        f"clock {clock_step.access.thread_label}", clock_step.clock,
    ).to_corner(DOWN + LEFT, buff=0.4)
    cmp = VGroup(
        Text(f"E={sc.epoch} > clock[{sc.tid}]=0", font_size=18, color=YELLOW),
        Text("→ не упорядочен (нет happens-before)", font_size=18, color=YELLOW),
    ).arrange(DOWN, buff=0.08).next_to(bar, RIGHT, buff=0.5)

    # панель отчёта: низ-право, строки с переносом, ограничение по строкам
    wrapped = [ln for line in _report_lines(report) for ln in wrap_lines(line, 34)]
    rows = wrapped[:_PANEL_MAX_ROWS] + (["…"] if len(wrapped) > _PANEL_MAX_ROWS else [])
    panel = report_panel(rows, font_size=12)
    panel.to_edge(RIGHT, buff=0.35).to_edge(DOWN, buff=0.3)

    return RaceLayout(
        header=fit_text(title, 30, 13.0).to_edge(UP, buff=0.3),
        lane_group=lane_group, lanes=lanes, note=note, cell=cell,
        shadow_title=shadow_title, shadow_cells=shadow_cells,
        filled_cell=filled_cell, prev_arrow=prev_arrow, prev_label=prev_label,
        cur_arrow=cur_arrow, cur_label=cur_label, bar=bar, cmp=cmp,
        verdict=verdict, panel=panel,
    )


def play_race(scene: Scene, report: RaceReport, index: int, total: int) -> None:
    steps = reconstruct_mechanism(report)
    lay = race_layout(
        report, steps, title=f"Гонка {index}/{total}: {report.location.describe()}",
    )

    scene.play(Write(lay.header))
    scene.play(*[Create(l) for l in lay.lane_group], Write(lay.note))
    scene.play(FadeIn(lay.cell), FadeIn(lay.shadow_title), FadeIn(lay.shadow_cells))
    scene.wait(0.4)

    for st in steps:
        if st.kind == "access_prev":
            scene.play(Create(lay.prev_arrow), Write(lay.prev_label))
        elif st.kind == "shadow_write":
            scene.play(ReplacementTransform(lay.shadow_cells[0], lay.filled_cell))
            lay.shadow_cells[0].become(lay.filled_cell)
            scene.remove(lay.filled_cell)
        elif st.kind == "access_cur":
            scene.play(Create(lay.cur_arrow), Write(lay.cur_label), Indicate(lay.cell, color=YELLOW))
        elif st.kind == "clock_check":
            scene.play(FadeIn(lay.bar), Write(lay.cmp))
        elif st.kind == "verdict":
            scene.play(Write(lay.verdict), Flash(lay.verdict.get_center(), color=RACE_RED))
        scene.wait(0.4)

    scene.play(FadeIn(lay.panel, shift=RIGHT * 0.3))
    scene.wait(2.0)
    _fade_all(scene)
