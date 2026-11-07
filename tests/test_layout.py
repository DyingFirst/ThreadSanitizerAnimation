from pathlib import Path

import pytest
from manim import Arrow, Rectangle, VGroup, config

from tsan_animation.parser import parse_report
from tsan_animation.reconstruct import reconstruct_mechanism
from tsan_animation.scenes.race import race_layout

FIXTURES = Path(__file__).parent / "fixtures"


def _zones(report):
    lay = race_layout(
        report, reconstruct_mechanism(report),
        title=f"Гонка 1/1: {report.location.describe()}",
    )
    return {
        "header": lay.header,
        "lanes": lay.lane_group,
        "note": lay.note,
        "cell": lay.cell,
        "shadow": VGroup(lay.shadow_title, lay.shadow_cells),
        "verdict": lay.verdict,
        "bar": lay.bar,
        "cmp": lay.cmp,
        "panel": lay.panel,
        "prev_label": lay.prev_label,
        "cur_label": lay.cur_label,
    }


def _assert_clean(zones, name):
    items = list(zones.items())
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            (na, a), (nb, b) = items[i], items[j]
            ix = min(a.get_right()[0], b.get_right()[0]) - max(a.get_left()[0], b.get_left()[0])
            iy = min(a.get_top()[1], b.get_top()[1]) - max(a.get_bottom()[1], b.get_bottom()[1])
            assert not (ix > 0.05 and iy > 0.05), \
                f"{name}: {na} × {nb} пересекаются ({ix:.2f}×{iy:.2f})"
    fw, fh = config.frame_width / 2, config.frame_height / 2
    for n, m in items:
        assert m.get_left()[0] >= -fw - 0.05, f"{name}: {n} вышел за левый край"
        assert m.get_right()[0] <= fw + 0.05, f"{name}: {n} вышел за правый край"
        assert m.get_bottom()[1] >= -fh - 0.05, f"{name}: {n} вышел за нижний край"
        assert m.get_top()[1] <= fh + 0.05, f"{name}: {n} вышел за верхний край"


def test_layout_golden_no_overlaps():
    report = parse_report((FIXTURES / "golden_apple_clang.log").read_text())[0]
    _assert_clean(_zones(report), "golden")


def test_layout_heap_no_overlaps():
    report = parse_report((FIXTURES / "race_heap.log").read_text())[0]
    _assert_clean(_zones(report), "heap")


from tsan_animation.layout import assert_in_frame, assert_no_overlaps


def test_overlapping_rects_fail():
    a = Rectangle(width=1, height=1).move_to([0, 0, 0])
    b = Rectangle(width=1, height=1).move_to([0.9, 0, 0])  # врезается на 0.1
    with pytest.raises(AssertionError):
        assert_no_overlaps({"a": a, "b": b})


def test_separated_rects_pass():
    a = Rectangle(width=1, height=1).move_to([0, 0, 0])
    b = Rectangle(width=1, height=1).move_to([3, 0, 0])
    assert_no_overlaps({"a": a, "b": b})


def test_arrow_through_rect_fails():
    r = Rectangle(width=1, height=1).move_to([0, 0, 0])
    a = Arrow([-3, -3, 0], [3, 3, 0], buff=0)  # проходит через центр
    with pytest.raises(AssertionError):
        assert_no_overlaps({"r": r, "a": a})


def test_parallel_arrows_overlapping_bboxes_pass():
    a1 = Arrow([-2, -1, 0], [2, 1, 0], buff=0)
    a2 = Arrow([-2, -1.5, 0], [2, 0.5, 0], buff=0)  # bbox пересекаются, линии — нет
    assert_no_overlaps({"a1": a1, "a2": a2})


def test_off_frame_fails_and_in_frame_passes():
    far = Rectangle(width=1, height=1).move_to([7.5, 0, 0])
    with pytest.raises(AssertionError):
        assert_in_frame({"far": far})
    near = Rectangle(width=1, height=1).move_to([0, 0, 0])
    assert_in_frame({"near": near})


def test_long_paths_fixture_parses():
    report = parse_report((FIXTURES / "long_paths.log").read_text())[0]
    assert len(report.threads) == 6
    assert len(report.current.stack[0].file) > 60
    assert report.current.thread_label == "T6"
    assert report.previous.thread_label == "T4"
    assert len(report.summary) > 60
