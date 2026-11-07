from pathlib import Path

from tsan_animation.ascii_renderer import MAX_WIDTH, render_ascii_frames
from tsan_animation.model import ReportMeta
from tsan_animation.parser import parse_report

FIXTURES = Path(__file__).parent / "fixtures"


def _meta(name="golden_apple_clang.log"):
    races = parse_report((FIXTURES / name).read_text())
    return ReportMeta(source=name, races=races)


def _all_lines(frames):
    return [ln for f in frames for ln in f.split("\n")]


def test_deterministic_and_width():
    a = render_ascii_frames(_meta())
    b = render_ascii_frames(_meta())
    assert a == b
    assert a, "кадры не пусты"
    for ln in _all_lines(a):
        assert len(ln) <= MAX_WIDTH


def test_race_content():
    meta = _meta()
    frames = render_ascii_frames(meta)
    joined = "\n".join(frames)
    prev = meta.races[0].previous
    assert "WARNING: ThreadSanitizer: data race" in joined
    assert "D A T A   R A C E" in joined
    assert f"({prev.thread_label},5,W)" in joined          # в shadow — предыдущий доступ
    assert f"E=5 > clock[{prev.thread_label}]=0" in joined
    assert "обнаружено гонок: 1" in joined
    assert "race_demo.c" in joined                          # стек из отчёта


def test_intro_frames_added():
    plain = render_ascii_frames(_meta())
    with_intro = render_ascii_frames(_meta(), with_intro=True)
    assert len(with_intro) > len(plain)
    assert "__tsan_write8" in "\n".join(with_intro)


def test_two_races_summary():
    frames = render_ascii_frames(_meta("two_races.log"))
    joined = "\n".join(frames)
    assert "обнаружено гонок: 2" in joined
    assert "'a'" in joined and "'b'" in joined


def test_ascii_titles_updated():
    frames = render_ascii_frames(_meta(), with_intro=True)
    joined = "\n".join(frames)
    assert "1. Сборка с инструментацией" in joined
    assert "3. Векторные часы (vector clocks) и happens-before" in joined
    assert "vector clocks, happens-before-based race detection" in joined
