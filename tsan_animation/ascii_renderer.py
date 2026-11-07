"""ASCII-рендер анимации гонок (без manim) и live-плеер в терминале."""
from __future__ import annotations

import sys
import time
from typing import IO

from .model import ReportMeta
from .reconstruct import reconstruct_mechanism

MAX_WIDTH = 100


def _wrap(text: str, width: int = MAX_WIDTH - 4) -> list[str]:
    """Перенос длинной строки по словам."""
    if len(text) <= width:
        return [text]
    words, lines, cur = text.split(), [], ""
    for w in words:
        if cur and len(cur) + 1 + len(w) > width:
            lines.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    if cur:
        lines.append(cur)
    return lines or [""]


def _box(lines: list[str]) -> list[str]:
    w = max((len(l) for l in lines), default=0)
    return [
        "┌" + "─" * (w + 2) + "┐",
        *["│ " + l.ljust(w) + " │" for l in lines],
        "└" + "─" * (w + 2) + "┘",
    ]


def _frame(title: str, body: list[str]) -> str:
    body = [ln for l in body for ln in _wrap(l)]
    w = max([len(title)] + [len(l) for l in body])
    sep = "═" * min(w, MAX_WIDTH)
    return "\n".join([sep, title.center(min(w, MAX_WIDTH)), sep, *body])


def _report_loc(acc) -> str:
    if acc.stack:
        f = acc.stack[0]
        return f"{f.file}:{f.line}" if f.line is not None else f.file
    return acc.addr


def _report_lines(report) -> list[str]:
    def head(a, mark):
        who = "main thread" if a.thread_label == "main" else f"thread {a.thread_label}"
        return (f"{mark}{a.kind.capitalize()} of size {a.size} at {a.addr} by {who}:"
                f"  ← {_report_loc(a)}")

    lines = [
        "WARNING: ThreadSanitizer: data race",
        head(report.current, ""),
        head(report.previous, "Previous "),
        f"Location: {report.location.describe()}",
    ]
    if report.summary:
        lines.append(f"SUMMARY: {report.summary}")
    return lines


def _intro_frames() -> list[str]:
    return [
        _frame("1. Сборка с инструментацией", _box([
            "clang -fsanitize=thread вставляет перед каждым доступом к памяти",
            "вызовы runtime TSan: __tsan_read8 / __tsan_write8.",
        ])),
        _frame("2. Теневая память (shadow memory)", _box([
            "1 гранул app-памяти (8 байт) → 4 shadow-ячейки",
            "ячейка = (TID, E, R/W): кто, в какую эпоху, чем трогал последним",
        ])),
        _frame("3. Векторные часы (vector clocks) и happens-before", _box([
            "доступ упорядочен (старый) ⇔ E ≤ clock[TID]",
            "unlock(m): release — m.clock ← clock потока",
            "lock(m): acquire — clock потока ← merge с m.clock",
            "без lock: E=5 > clock[T1]=0 → не упорядочен → DATA RACE",
        ])),
    ]


def _race_frames(report, index: int, total: int) -> list[str]:
    head = f"Гонка {index}/{total}: {report.location.describe()}"
    cell = report.location.name or report.location.addr
    lanes = [f"{t.label} (tid={t.tid}, {t.state}) — создан {t.creator}"
             for t in report.threads] + ["main — создатель потоков"]
    frames = [_frame(head, _box(lanes))]
    steps = reconstruct_mechanism(report)
    # Shadow хранит ПРЕДЫДУЩИЙ доступ (report.previous), текущий
    # (report.current) проверяется против него — синхронно с reconstruct/manim.
    prev = report.previous
    cur = report.current
    for st in steps:
        if st.kind == "access_prev":
            frames.append(_frame(head, _box([
                f"{prev.thread_label} ── {prev.kind}×{prev.size} ──> [ {cell} @ {prev.addr} ]",
                f"место: {_report_loc(prev)}",
            ])))
        elif st.kind == "shadow_write":
            sc = st.shadow
            row = " ".join(["(—,—,—)"] * 3 + [f"({sc.tid},{sc.epoch},{sc.rw})"])
            frames.append(_frame(head, _box(["shadow (4 ячейки на 8 байт):", row])))
        elif st.kind == "access_cur":
            frames.append(_frame(head, _box([
                f"{prev.thread_label} ── {prev.kind}×{prev.size} ──> [ уже в shadow ]",
                f"{cur.thread_label} ── {cur.kind}×{cur.size} ──> [ {cell} ]",
                f"место: {_report_loc(cur)}",
            ])))
        elif st.kind == "clock_check":
            sc = st.shadow
            clock = st.clock or {}
            frames.append(_frame(head, _box([
                f"clock {cur.thread_label} = {sc.tid}:0",
                f"E={sc.epoch} > clock[{sc.tid}]={clock.get(sc.tid, 0)} → не упорядочен (нет happens-before)",
            ])))
        elif st.kind == "verdict":
            frames.append(_frame(head, _box(["!!!" + "  D A T A   R A C E  " + "!!!"])))
    frames.append(_frame(head, _box(_report_lines(report))))
    return frames


def _summary_frame(meta: ReportMeta) -> str:
    rows = ["#  место  |  доступы  |  потоки  |  код"]
    for i, r in enumerate(meta.races, 1):
        rows.append(
            f"{i}  {r.location.describe()}  |  {r.previous.kind}×{r.current.kind}"
            f"  |  {r.previous.thread_label} / {r.current.thread_label}"
            f"  |  {_report_loc(r.current)}"
        )
    return _frame("Сводка гонок", _box(rows))


def render_ascii_frames(meta: ReportMeta, with_intro: bool = False) -> list[str]:
    """Детерминированный список ASCII-кадров полного ролика."""
    frames: list[str] = []
    if with_intro:
        frames += _intro_frames()
    title_body = [
        "vector clocks, happens-before-based race detection",
        f"источник: {meta.source}",
    ]
    if meta.pid is not None:
        title_body.append(f"pid: {meta.pid}")
    title_body.append(f"обнаружено гонок: {len(meta.races)}")
    frames.append(_frame("ThreadSanitizer — анимация отчёта", _box(title_body)))
    for i, r in enumerate(meta.races, 1):
        frames += _race_frames(r, i, len(meta.races))
    frames.append(_summary_frame(meta))
    return frames


def play_frames(frames: list[str], fps: float = 3.0, stream: IO | None = None) -> None:
    """Проигрывает кадры «кино» в терминале; выход по Ctrl+C."""
    out = stream or sys.stdout
    delay = 1.0 / fps if fps > 0 else 0.0
    try:
        for f in frames:
            out.write("\033[H\033[2J" + f + "\n")
            out.flush()
            time.sleep(delay)
    except KeyboardInterrupt:
        pass
