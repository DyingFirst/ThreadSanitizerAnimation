from pathlib import Path

from manim import VGroup, config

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
