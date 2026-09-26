"""Разбор текстового отчёта ThreadSanitizer v2 (stderr) — только stdlib."""
from __future__ import annotations

import logging
import re

from .model import Access, Frame, Location, RaceReport, ThreadInfo

log = logging.getLogger("tsan_animation.parser")

_BLOCK_RE = re.compile(
    r"^=+\nWARNING: ThreadSanitizer: data race \(pid=(\d+)\)\n(.*?)\n=+\n",
    re.DOTALL | re.MULTILINE,
)
_CUR_RE = re.compile(
    r"^  (Read|Write) of size (\d+) at (0x[0-9a-fA-F]+)"
    r" by (thread (T\d+)|main thread):$"
)
_PREV_RE = re.compile(
    r"^  Previous (read|write) of size (\d+) at (0x[0-9a-fA-F]+)"
    r" by (thread (T\d+)|main thread):$"
)
_GLOBAL_RE = re.compile(r"^  Location is global '([^']+)' at (0x[0-9a-fA-F]+)")
_HEAP_RE = re.compile(
    r"^  Location is heap block of size (\d+) at (0x[0-9a-fA-F]+)"
    r" allocated by (thread (T\d+)|main thread) at:$"
)
_THREAD_RE = re.compile(
    r"^  Thread (T\d+) \(tid=(\d+), (running|finished)\)"
    r" created by (main thread|thread (T\d+)) at:$"
)
_SUMMARY_RE = re.compile(r"^SUMMARY: ThreadSanitizer: data race (.+)$")
_FRAME_RE = re.compile(r"^    #(\d+) (.*)$")


def _label(who: str) -> str:
    return "main" if who == "main thread" else who.removeprefix("thread ")


def _parse_frame(idx: str, rest: str) -> Frame:
    module_off = ""
    if rest.endswith(")") and " (" in rest:
        cut = rest.rindex(" (")
        module_off = rest[cut + 2 : -1]
        rest = rest[:cut]
    parts = rest.split()
    func = parts[0] if parts else "?"
    file, line = "", None
    if len(parts) > 1:
        seg = parts[1].split(":")
        file = seg[0]
        if len(seg) > 1 and seg[1].isdigit():
            line = int(seg[1])
    return Frame(idx=int(idx), func=func, file=file, line=line, module_off=module_off)


def _frames(lines: list[str], i: int) -> tuple[list[Frame], int]:
    out: list[Frame] = []
    while i < len(lines):
        m = _FRAME_RE.match(lines[i])
        if not m:
            break
        out.append(_parse_frame(m.group(1), m.group(2)))
        i += 1
    return out, i


def _parse_block(pid: int, body: str) -> RaceReport | None:
    lines = body.split("\n")
    current: Access | None = None
    previous: Access | None = None
    location = Location(kind="unknown", name="", addr="", size=None, alloc_stack=[])
    threads: list[ThreadInfo] = []
    summary = ""
    i = 0
    while i < len(lines):
        line = lines[i]
        if m := _CUR_RE.match(line):
            stack, i = _frames(lines, i + 1)
            current = Access(
                kind=m.group(1).lower(), size=int(m.group(2)),
                addr=m.group(3), thread_label=_label(m.group(4)), stack=stack,
            )
            continue
        if m := _PREV_RE.match(line):
            stack, i = _frames(lines, i + 1)
            previous = Access(
                kind=m.group(1), size=int(m.group(2)),
                addr=m.group(3), thread_label=_label(m.group(4)), stack=stack,
            )
            continue
        if m := _GLOBAL_RE.match(line):
            location = Location(kind="global", name=m.group(1),
                                addr=m.group(2), size=None, alloc_stack=[])
            i += 1
            continue
        if m := _HEAP_RE.match(line):
            stack, i = _frames(lines, i + 1)
            location = Location(kind="heap", name="", addr=m.group(2),
                                size=int(m.group(1)), alloc_stack=stack)
            continue
        if m := _THREAD_RE.match(line):
            stack, i = _frames(lines, i + 1)
            threads.append(ThreadInfo(label=m.group(1), tid=int(m.group(2)),
                                      state=m.group(3), creator=_label(m.group(4)),
                                      stack=stack))
            continue
        if m := _SUMMARY_RE.match(line):
            summary = m.group(1)
            i += 1
            continue
        i += 1
    if current is None or previous is None:
        log.warning("неполный блок гонки пропущен (pid=%s)", pid)
        return None
    return RaceReport(pid=pid, current=current, previous=previous,
                      location=location, threads=threads, summary=summary)


def parse_report(text: str) -> list[RaceReport]:
    """Разбирает stderr-текст TSan. Возвращает список гонок.

    Непонятные/неполные блоки пропускаются с warning, никогда не бросает.
    """
    reports: list[RaceReport] = []
    for m in _BLOCK_RE.finditer(text):
        rep = _parse_block(int(m.group(1)), m.group(2))
        if rep is not None:
            reports.append(rep)
    skipped = text.count("WARNING: ThreadSanitizer") - len(reports)
    if skipped > 0:
        log.warning("пропущено предупреждений TSan (не data race/битых): %d", skipped)
    return reports
