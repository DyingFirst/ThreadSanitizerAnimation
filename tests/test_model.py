from tsan_animation.model import (
    Access,
    Frame,
    Location,
    RaceReport,
    ReportMeta,
    ThreadInfo,
)


def _frame(**kw):
    base = dict(idx=0, func="worker", file="race_demo.c", line=5,
                module_off="race_demo:arm64+0x1000006b4")
    base.update(kw)
    return Frame(**base)


def test_frame_defaults():
    f = _frame(line=None, file="<null>")
    assert f.line is None and f.file == "<null>"


def test_location_describe():
    g = Location(kind="global", name="counter", addr="0x000104a88000",
                 size=None, alloc_stack=[])
    assert g.describe() == "global 'counter' @ 0x000104a88000"
    h = Location(kind="heap", name="", addr="0x7d48000c8060", size=8,
                 alloc_stack=[_frame()])
    assert h.describe() == "heap[8B] @ 0x7d48000c8060"


def test_report_meta_pid():
    acc = Access(kind="write", size=4, addr="0x1", thread_label="T1", stack=[])
    rep = RaceReport(pid=4242, current=acc, previous=acc,
                     location=Location("unknown", "", "", None, []),
                     threads=[], summary="")
    meta = ReportMeta(source="x.log", races=[rep])
    assert meta.pid == 4242
    assert ReportMeta(source="x.log", races=[]).pid is None


def test_thread_info_fields():
    t = ThreadInfo(label="T1", tid=222299427, state="running",
                   creator="main", stack=[])
    assert (t.label, t.creator, t.state) == ("T1", "main", "running")
