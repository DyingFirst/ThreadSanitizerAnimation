"""Модели данных отчёта ThreadSanitizer (чистые dataclass-ы, без manim)."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Frame:
    """Кадр стека: '#0 worker race_demo.c:5 (mod+0x…)'."""

    idx: int
    func: str
    file: str
    line: int | None
    module_off: str


@dataclass(frozen=True)
class Access:
    kind: str  # "read" | "write"
    size: int
    addr: str
    thread_label: str  # "T1", "T2", … или "main"
    stack: list[Frame] = field(default_factory=list)


@dataclass(frozen=True)
class Location:
    kind: str  # "global" | "heap" | "stack" | "unknown"
    name: str
    addr: str
    size: int | None
    alloc_stack: list[Frame] = field(default_factory=list)

    def describe(self) -> str:
        if self.kind == "global":
            return f"global '{self.name}' @ {self.addr}"
        if self.kind == "heap":
            return f"heap[{self.size}B] @ {self.addr}"
        if self.addr:
            return f"{self.kind} @ {self.addr}"
        return self.kind


@dataclass(frozen=True)
class ThreadInfo:
    label: str  # "T1", "T2", …
    tid: int | None
    state: str  # "running" | "finished" | ""
    creator: str  # "main" | "T1" | …
    stack: list[Frame] = field(default_factory=list)


@dataclass(frozen=True)
class RaceReport:
    pid: int | None
    current: Access
    previous: Access
    location: Location
    threads: list[ThreadInfo] = field(default_factory=list)
    summary: str = ""


@dataclass(frozen=True)
class ReportMeta:
    source: str  # имя лога или бинарника
    races: list[RaceReport] = field(default_factory=list)

    @property
    def pid(self) -> int | None:
        return self.races[0].pid if self.races else None
