from pathlib import Path

from tsan_animation.parser import parse_report
from tsan_animation.reconstruct import reconstruct_mechanism

FIXTURES = Path(__file__).parent / "fixtures"


def golden_report():
    return parse_report((FIXTURES / "golden_apple_clang.log").read_text())[0]


def test_steps_sequence():
    steps = reconstruct_mechanism(golden_report())
    assert [s.kind for s in steps] == [
        "access_prev", "shadow_write", "access_cur", "clock_check", "verdict",
    ]


def test_shadow_and_clock_semantics():
    r = golden_report()
    steps = reconstruct_mechanism(r, prev_epoch=7)
    sw = steps[1].shadow
    assert sw.tid == r.previous.thread_label  # в shadow — предыдущий доступ
    assert sw.epoch == 7
    assert sw.rw == ("W" if r.previous.kind == "write" else "R")
    cc = steps[3]
    assert cc.clock == {r.previous.thread_label: 0}
    assert cc.ordered is False          # 7 > 0 → не упорядочен
    assert cc.access is r.current       # часы показываем потока текущего доступа
    assert steps[4].verdict == "RACE"
    assert steps[0].access is r.previous
    assert steps[2].access is r.current
