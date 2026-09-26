"""Реконструкция механики детектирования для визуализации (эпохи иллюстративны)."""
from __future__ import annotations

from dataclasses import dataclass

from .model import Access, RaceReport


@dataclass(frozen=True)
class ShadowCell:
    tid: str   # "T1"
    epoch: int  # например 5
    rw: str     # "W" | "R"


@dataclass(frozen=True)
class MechStep:
    kind: str  # access_prev | shadow_write | access_cur | clock_check | verdict
    access: Access | None = None
    shadow: ShadowCell | None = None
    clock: dict[str, int] | None = None
    ordered: bool | None = None
    verdict: str | None = None


def reconstruct_mechanism(report: RaceReport, prev_epoch: int = 5) -> list[MechStep]:
    """Строит шаги: предыдущий доступ → запись shadow → текущий доступ →
    проверка часов → вердикт. Эпохи иллюстративны (в логе их нет)."""
    shadow = ShadowCell(
        tid=report.previous.thread_label,
        epoch=prev_epoch,
        rw="W" if report.previous.kind == "write" else "R",
    )
    return [
        MechStep(kind="access_prev", access=report.previous),
        MechStep(kind="shadow_write", shadow=shadow),
        MechStep(kind="access_cur", access=report.current),
        MechStep(
            kind="clock_check", shadow=shadow, access=report.current,
            clock={report.previous.thread_label: 0},
            ordered=prev_epoch <= 0,
        ),
        MechStep(kind="verdict", verdict="RACE"),
    ]
