from pathlib import Path

import pytest
from manim import Arrow, Rectangle, VGroup

from tsan_animation.layout import assert_in_frame, assert_no_overlaps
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
        "prev_arrow": lay.prev_arrow,
        "cur_arrow": lay.cur_arrow,
    }


def _assert_clean(zones, name):
    assert_no_overlaps(zones)
    assert_in_frame(zones)


@pytest.mark.parametrize("fixture", ["golden_apple_clang.log", "race_heap.log",
                                     "long_paths.log"])
def test_layout_no_overlaps(fixture):
    report = parse_report((FIXTURES / fixture).read_text())[0]
    _assert_clean(_zones(report), fixture)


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


def test_filled_cell_placed_on_grid_slot():
    report = parse_report((FIXTURES / "golden_apple_clang.log").read_text())[0]
    lay = race_layout(report, reconstruct_mechanism(report), title="t")
    cx, cy = lay.filled_cell.get_center()[:2]
    sx, sy = lay.shadow_cells[0].get_center()[:2]
    assert abs(cx - sx) < 0.01 and abs(cy - sy) < 0.01
