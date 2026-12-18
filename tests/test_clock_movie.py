"""Модель vector clock, виджеты и раскладка ролика clock_movie — без рендера, кроме одного смоука."""
import shutil
from itertools import combinations
from math import hypot
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from manim import (
    GREY_B,
    ORANGE,
    RIGHT,
    YELLOW,
    Arc,
    ArrowTriangleFilledTip,
    Circle,
    config,
    FadeIn,
    FadeOut,
    LEFT,
    Line,
    Scene,
    Text,
    UP,
    VGroup,
    Wait,
    WHITE,
    tempconfig,
)
from manim.utils.bezier import bezier

import render_v2
from tsan_animation.layout import _bbox, _seg_rect, _seg_seg, assert_in_frame, assert_no_overlaps
from tsan_animation.runner import RACE_DEMO, fallback_ir, instrumented_ir, run_example
from tsan_animation.scenes import clock_movie
from tsan_animation.scenes.clock_movie import (
    BAND_ANCHOR,
    BIG_BAND_ANCHOR,
    CAPTION_ANCHOR,
    COUNTER_ANCHOR,
    CREATE_DY,
    CREATE_X,
    END_PAUSE,
    FORMULA_Y,
    JOIN_DY,
    JOIN_END_DY,
    JOIN_SIDE,
    JOIN_X,
    OWNERS,
    PACE,
    PROOF_FS,
    SEQUENCE_NAMES,
    SHADOW_ANCHOR,
    STRIP_X,
    STRIP_Y,
    TIME_LIMIT,
    TITLE_FS,
    Timer,
    _create_edge,
    _join_edge,
    _reset_clocks,
    _run,
    fast_forward,
    make_movie,
    measure_movie,
    paced,
    play_clock_movie,
)
from tsan_animation.scenes.clock_widgets import (
    BAR_W,
    BAR_X,
    CODE_FS,
    CODE_LEFT,
    CODE_TOP,
    EDGE_BUFF,
    EDGE_LABEL_BUFF,
    EDGE_TIP,
    INS_COLOR,
    BigClockBand,
    Caption,
    ClockBand,
    ClockModel,
    ClockStrip,
    EventCounter,
    InstrumentedCode,
    ShadowRow,
    char_advance,
    code_line,
    edge_label,
    elbow_channel,
    line_glyphs,
    mono,
    term_panel,
)
from tsan_animation.scenes.simple_race import (
    counter_line,
    created_by_lines,
    proof_lines,
    report_lines,
)
from tsan_animation.scenes.syntax import VSCODE, tokenize
from tsan_animation.theme import RACE_RED, thread_color

RENDER_OVERHEAD = 5.5


class _FakeScene:
    def __init__(self):
        self.added = []
        self.plays = []
        self.waits = []

    def play(self, *args, **kwargs):
        self.plays.append((args, kwargs))

    def wait(self, duration=1.0):
        self.waits.append(duration)

    def add(self, *mobjects):
        self.added.extend(mobjects)

    def remove(self, *mobjects):
        for m in mobjects:
            if m in self.added:
                self.added.remove(m)


def _model() -> ClockModel:
    return ClockModel(OWNERS, OWNERS)


def _live_movie() -> clock_movie.Movie:
    """Фильм в состоянии после сброса часов: полоски main/T1/T2 со слотами, тень counter."""
    mv = make_movie(_FakeScene(), None, True)
    _reset_clocks(mv)
    return mv


S1_PLAN = [
    ("void *worker(void *arg) {", ["    __tsan_func_entry(caller_pc);"]),
    ("for (int i = 0;", ["        __tsan_write4(&counter);"]),
    ("return NULL;", ["    __tsan_func_exit();"]),
    ("int main(void) {", ["    __tsan_func_entry(caller_pc);"]),
    ("pthread_create(&t2, NULL, worker, NULL);", ["    __tsan_read8(&t1);"]),
    ("pthread_join(t1, NULL);", ["    __tsan_read8(&t2);"]),
    ("pthread_join(t2, NULL);", ["    __tsan_read4(&counter);"]),
    ("return 0;", ["    __tsan_func_exit();"]),
]


def _instrumented_code() -> InstrumentedCode:
    """Код после S1: восемь вставок __tsan_* на своих местах (как в LLVM IR clang)."""
    code = InstrumentedCode(RACE_DEMO.read_text().splitlines())
    scene = _FakeScene()
    for needle, lines in S1_PLAN:
        code.insert_after(scene, code.find(needle), lines)
    return code


def _path(m) -> list[tuple[float, float]]:
    """Плотная ломаная «чернил» линии или дуги; прочие mobject-ы дают пустой список."""
    if not isinstance(m, (Line, Arc)):
        return []
    pts = np.asarray(m.points, dtype=float)
    if len(pts) < 4:
        return [(float(pts[0][0]), float(pts[0][1])), (float(pts[-1][0]), float(pts[-1][1]))]
    out = []
    samples = np.linspace(0.0, 1.0, 9).reshape(-1, 1)
    for k in range(0, len(pts) - 3, 4):
        out += [(float(p[0]), float(p[1])) for p in bezier(pts[k:k + 4])(samples)]
    return out


def _segments(points) -> list[tuple]:
    return list(zip(points, points[1:]))


def _ink(m) -> list[tuple]:
    """Отрезки всех линий и дуг mobject-а (группы)."""
    return [seg for part in m.get_family() if isinstance(part, (Line, Arc))
            for seg in _segments(_path(part))]


def _cross(a, b) -> bool:
    """Пересекаются ли две ломаные (отрезок за отрезком, точно)."""
    return any(_seg_seg(p, q, r, s) for p, q in a for r, s in b)


def _pt_seg(p, a, b) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    span = dx * dx + dy * dy
    t = 0.0 if span == 0.0 else min(1.0, max(0.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / span))
    return hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


def _pt_rect_gap(p, rect) -> float:
    return hypot(max(rect[0] - p[0], 0.0, p[0] - rect[1]),
                 max(rect[2] - p[1], 0.0, p[1] - rect[3]))


def _seg_rect_gap(a, b, rect, samples: int = 400) -> float:
    """Зазор от отрезка до прямоугольника; 0 — при пересечении или касании."""
    if _seg_rect(a, b, (rect[0] - 0.5, rect[1] + 0.5, rect[2] - 0.5, rect[3] + 0.5)):
        for k in range(samples + 1):
            t = k / samples
            if _pt_rect_gap((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t), rect) == 0.0:
                return 0.0
    corners = [(rect[0], rect[2]), (rect[1], rect[2]), (rect[1], rect[3]), (rect[0], rect[3])]
    sides = list(zip(corners, corners[1:] + corners[:1]))
    return min([_pt_seg(a, c, d) for c, d in sides] + [_pt_seg(b, c, d) for c, d in sides]
               + [_pt_seg(c, a, b) for c in corners])


def _ink_rect_gap(segments, rect) -> float:
    return min(_seg_rect_gap(p, q, rect) for p, q in segments)


def _ink_gap(a, b, samples: int = 200) -> float:
    """Минимальное расстояние между двумя ломаными (0 — при пересечении или касании)."""
    if _cross(a, b):
        return 0.0
    best = float("inf")
    for left, right in ((a, b), (b, a)):
        for p, q in left:
            for k in range(samples + 1):
                t = k / samples
                pt = (p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t)
                best = min(best, min(_pt_seg(pt, r, s) for r, s in right))
    return best


def _rect_gap(a, b) -> float:
    return max(0.0, a[0] - b[1], b[0] - a[1], a[2] - b[3], b[2] - a[3])


def _clash(a, b, margin: float) -> bool:
    """Пересечение «чернил» a и b либо сближение «чернил»/рамок ближе margin."""
    pa, pb = _ink(a), _ink(b)
    if pa and pb:
        return _ink_gap(pa, pb) < margin
    if pa:
        return _ink_rect_gap(pa, _bbox(b)) < margin
    if pb:
        return _ink_rect_gap(pb, _bbox(a)) < margin
    return _rect_gap(_bbox(a), _bbox(b)) < margin


def _name(m) -> str:
    text = getattr(m, "text", None)
    head = f"{type(m).__name__}({text[:16]})" if text else type(m).__name__
    return f"{head}@({m.get_x():.2f},{m.get_y():.2f})"


def _assert_clear(part, named: dict, margin: float = 0.03) -> None:
    """Ни один элемент part не касается ни одного элемента named ближе margin."""
    for own in part.family_members_with_points():
        for name, group in named.items():
            for leaf in group.family_members_with_points():
                assert not _clash(own, leaf, margin), f"{_name(own)} × {name}:{_name(leaf)}"


def _stage_hits(scene, part, margin: float = 0.03) -> list[str]:
    """Имена mobject-ов на сцене, к которым part подходит ближе margin."""
    leaves = {}
    for top in scene.mobjects:
        for leaf in top.family_members_with_points():
            leaves[id(leaf)] = leaf
    for own in part.family_members_with_points():
        leaves.pop(id(own), None)
    hits = set()
    for own in part.family_members_with_points():
        for leaf in leaves.values():
            if _clash(own, leaf, margin):
                hits.add(_name(leaf))
    return sorted(hits)


def _edges_of(mv, with_join: bool = True) -> dict:
    edges = {f"create {t}": _create_edge(mv, t) for t in ("T1", "T2")}
    if with_join:
        edges.update({f"join {t}": _join_edge(mv, t) for t in ("T1", "T2")})
    return edges


def _edge_points(mv) -> tuple[dict, dict, dict, dict]:
    """Старты, концы, стороны и каналы всех create/join-стрелок по константам раскладки."""
    starts = {**{f"create {t}": mv.strips["main"].right_point(CREATE_DY[t]) for t in ("T1", "T2")},
              **{f"join {t}": mv.strips[t].left_point(JOIN_DY[t]) for t in ("T1", "T2")}}
    targets = {**{f"create {t}": mv.strips[t].right_point(0.12) for t in ("T1", "T2")},
               **{f"join {t}": mv.strips["main"].left_point(JOIN_END_DY[t]) for t in ("T1", "T2")}}
    sides = {**{f"create {t}": "right" for t in ("T1", "T2")},
             **{f"join {t}": JOIN_SIDE[t] for t in ("T1", "T2")}}
    channels = {**{f"create {t}": CREATE_X[t] for t in ("T1", "T2")},
                **{f"join {t}": JOIN_X[t] for t in ("T1", "T2")}}
    return starts, targets, sides, channels


def _assert_elbows(mv, edges: dict, text: str = "hb") -> None:
    starts, targets, sides, channels = _edge_points(mv)
    inks = {name: _ink(edge) for name, edge in edges.items()}
    for a, b in combinations(edges, 2):
        assert not _cross(inks[a], inks[b]), f"{a} × {b}: пересекаются"
        for part_a in edges[a]:
            for part_b in edges[b]:
                assert not _clash(part_a, part_b, 0.03), \
                    f"{a}:{_name(part_a)} × {b}:{_name(part_b)}"
    zones = {t: VGroup(*mv.strips[t].parts()) for t in OWNERS}
    for name, edge in edges.items():
        tid = name[-2:]
        lines = [m for m in edge if isinstance(m, Line)]
        tip = next(m for m in edge if isinstance(m, ArrowTriangleFilledTip))
        label = edge_label(edge)
        x, y = elbow_channel(edge)
        color = thread_color(tid).to_hex()
        assert len(lines) == 3
        assert np.allclose(lines[0].get_start()[:2], starts[name][:2], atol=1e-6)
        assert x == pytest.approx(channels[name])
        assert {m.get_stroke_color().to_hex() for m in lines} == {color}
        assert tip.get_fill_color().to_hex() == color
        assert np.allclose(tip.tip_point[:2], targets[name][:2], atol=1e-6)
        assert np.linalg.norm(tip.tip_point[:2] - tip.get_center()[:2]) <= EDGE_TIP
        assert label.text == text
        assert {g.get_fill_color().to_hex() for g in label.family_members_with_points()} == {color}
        assert abs(label.get_center()[1] - y) < 1e-6
        low, high = sorted((lines[0].get_start()[1], lines[-1].get_end()[1]))
        assert low + 0.1 < y < high - 0.1
        box = _bbox(label)
        if sides[name] == "right":
            assert box[0] >= x
        else:
            assert box[1] <= x
        assert _ink_rect_gap(inks[name], box) >= EDGE_LABEL_BUFF - 0.01
        for zone_name, zone in zones.items():
            _assert_clear(VGroup(*lines, tip), {zone_name: zone}, margin=0.03)
        near = mv.strips["main"] if name.startswith("create") else mv.strips[tid]
        far = mv.strips[tid] if name.startswith("create") else mv.strips["main"]
        near_box = _bbox(near.slots if name.startswith("create") else near.label)
        far_box = _bbox(far.slots if name.startswith("create") else far.label)
        assert _ink_rect_gap(_ink(lines[0]), near_box) == pytest.approx(EDGE_BUFF, abs=0.005)
        assert _rect_gap(_bbox(tip), far_box) == pytest.approx(EDGE_BUFF, abs=0.005)
        reach = np.linalg.norm(lines[-1].get_end()[:2] - tip.tip_point[:2])
        assert 0.0 < reach <= EDGE_TIP
        assert_in_frame({name: VGroup(*edge)})


def test_tick_increments_only_own_component():
    m = _model()
    assert m.tick("T1") == 1
    assert m.tick("T1") == 2
    assert m.vector("T1") == (0, 2, 0)
    assert m.vector("T2") == (0, 0, 0)
    assert m.vector("main") == (0, 0, 0)


def test_merge_max_returns_only_changes():
    m = _model()
    m.tick("T1")
    m.tick("T1")
    m.tick("T2")
    assert m.merge_max("main", "T1") == {"T1": (0, 2)}
    assert m.vector("main") == (0, 2, 0)
    assert m.merge_max("main", "T2") == {"T2": (0, 1)}
    assert m.vector("main") == (0, 2, 1)
    assert m.merge_max("main", "T2") == {}


def test_copy_clock_overwrites_lower_values():
    m = _model()
    m.tick("main")
    m.tick("T1")
    m.tick("T1")
    assert m.copy_clock("T2", "T1") == {"T1": (0, 2)}
    assert m.vector("T2") == (0, 2, 0)
    assert m.copy_clock("T2", "main") == {"main": (0, 1), "T1": (2, 0)}
    assert m.vector("T2") == (1, 0, 0)


def test_without_synchronization_clock_does_not_advance():
    m = _model()
    for _ in range(5):
        m.tick("T1")
    m.tick("T2")
    assert m.get("T2", "T1") == 0
    assert m.get("T2", "T1") < m.get("T1", "T1")


def test_join_merges_thread_clock_into_main():
    m = _model()
    m.tick("main")
    m.copy_clock("T1", "main")
    m.copy_clock("T2", "main")
    for _ in range(4):
        m.tick("T1")
    for _ in range(2):
        m.tick("T2")
    assert m.merge_max("main", "T1") == {"T1": (0, 4)}
    assert m.merge_max("main", "T2") == {"T2": (0, 2)}
    assert m.vector("main") == (1, 4, 2)


@pytest.mark.parametrize(
    "text,start,end",
    [
        ("int counter = 0;", 4, 11),
        ("    pthread_create(&t1, NULL, worker, NULL);", 26, 32),
        ("    for (int i = 0; i < 100000; i++) counter++;", 35, 44),
        ("        __tsan_read4(&counter);", 8, 20),
        ("    __tsan_func_exit();", 4, 20),
    ],
)
def test_line_glyphs_match_source_substring(text, start, end):
    line = code_line(text)
    glyphs = line_glyphs(line, start, end)
    adv = char_advance(CODE_FS)
    reference = Text(text[start:end], font="Menlo", font_size=CODE_FS)
    assert len(glyphs.submobjects) == len(text[start:end].replace(" ", ""))
    assert glyphs.width == pytest.approx(reference.width, abs=0.01)
    anchor_bearing = (adv - line.chars[0].width) / 2
    first_bearing = (adv - reference.chars[0].width) / 2
    expected_left = line.get_left()[0] - anchor_bearing + (start + 1) * adv + first_bearing
    assert glyphs.get_left()[0] == pytest.approx(expected_left, abs=0.003 + 0.0005 * start)


@pytest.mark.parametrize(
    "text,token,kind",
    [
        ("#include <stdio.h>", "#include", "preproc"),
        ("#include <stdio.h>", "<stdio.h>", "include"),
        ("int counter = 0;", "int", "keyword"),
        ("_Atomic int counter = 0;", "_Atomic", "keyword"),
        ("    pthread_t t1, t2;", "pthread_t", "type"),
        ("    pthread_create(&t1, NULL, worker, NULL);", "pthread_create", "func"),
        ("        __tsan_write4(&counter);", "__tsan_write4", "func"),
        ("        atomic_fetch_add(&counter, 1, memory_order_acq_rel);", "atomic_fetch_add", "func"),
        ("        atomic_fetch_add(&counter, 1, memory_order_acq_rel);", "memory_order_acq_rel", "const"),
        ("    return NULL;", "NULL", "keyword"),
        ("int counter = 0;", "0", "number"),
        ("int counter = 0;", "counter", "ident"),
        ("int counter = 0;", "=", "punct"),
        ('    printf("counter = %d\\n", counter);', '"counter = %d\\n"', "string"),
    ],
)
def test_tokenizer_classifies_tokens(text, token, kind):
    start = text.index(token)
    tokens = {(text[s:e], k) for s, e, k in tokenize(text)}
    assert (token, kind) in tokens


@pytest.mark.parametrize(
    "text",
    RACE_DEMO.read_text().splitlines()
    + ["_Atomic int counter = 0;", "        atomic_fetch_add(&counter, 1, memory_order_acq_rel);"],
)
def test_tokenizer_spans_cover_line_without_spaces(text):
    tokens = tokenize(text)
    assert tokens or not text, repr(text)
    pos = 0
    for s, e, k in tokens:
        assert 0 <= s < e <= len(text)
        assert s >= pos
        assert text[s:e].strip() == text[s:e]
        assert k in VSCODE
        pos = e
    assert set(text) - {c for s, e, _ in tokens for c in text[s:e]} <= {" "}


def test_code_line_paints_vscode_palette():
    line = code_line("    pthread_create(&t1, NULL, worker, NULL);")
    plain = line.plain

    def painted(line, token):
        start = line.plain.index(token)
        return {g.get_fill_color().to_hex()
                for g in line_glyphs(line, start, start + len(token))}

    assert painted(line, "pthread_create") == {VSCODE["func"]}
    assert painted(line, "NULL") == {VSCODE["keyword"]}
    assert painted(line, "t1") == {VSCODE["ident"]}
    assert line.chars[0].fill_opacity == 0
    hdr = code_line("#include <stdio.h>")
    assert painted(hdr, "#include") == {VSCODE["preproc"]}
    assert painted(hdr, "<stdio.h>") == {VSCODE["include"]}
    decl = code_line("    pthread_t t1, t2;")
    assert painted(decl, "pthread_t") == {VSCODE["type"]}
    assert painted(code_line("_Atomic int counter = 0;"), "_Atomic") == {VSCODE["keyword"]}
    assert painted(code_line("    return 0;"), "0") == {VSCODE["number"]}


def test_instrumentation_plan_fits_frame():
    scene = _FakeScene()
    code = InstrumentedCode(RACE_DEMO.read_text().splitlines())
    for needle, lines in S1_PLAN:
        code.insert_after(scene, code.find(needle), lines)
    assert len(code) == 27
    assert code.kinds.count("ins") == 8
    assert len(code.bars_of({"ins"})) == 8
    assert code.group().height <= 6.5
    assert code.group().width <= 6.9
    assert code.y(0) == CODE_TOP
    assert code.y(26) == pytest.approx(CODE_TOP - 26 * code.pitch)
    assert code.group().get_left()[0] == pytest.approx(BAR_X - BAR_W / 2, abs=0.01)
    assert min(r.get_left()[0] for r in code.rows) == pytest.approx(CODE_LEFT, abs=0.01)
    assert code.group().get_right()[0] <= 0.1
    assert_in_frame({"code": code.group()})
    inserted = [t.strip() for t, k in zip(code.texts, code.kinds) if k == "ins"]
    assert [t.split("(")[0] for t in inserted] == [
        "__tsan_func_entry", "__tsan_write4", "__tsan_func_exit", "__tsan_func_entry",
        "__tsan_read8", "__tsan_read8", "__tsan_read4", "__tsan_func_exit",
    ]
    assert code.texts[code.find("__tsan_write4") - 1].startswith("    for (int i = 0;")
    main = code.find("int main(void)")
    assert code.find("__tsan_write4") < code.find("__tsan_func_exit") < main
    assert main < code.find("__tsan_read8") < code.find("__tsan_read4")
    assert not any("__tsan_read4" in t for t in code.texts[:main])
    for needle, lines in S1_PLAN:
        i = code.find(needle)
        assert code.texts[i + 1:i + 1 + len(lines)] == lines, needle
    for kind, bar in zip(code.kinds, code.bars):
        assert (bar is None) == (kind == "src")


def test_gutter_bars_follow_rows_through_edits():
    scene = _FakeScene()
    code = InstrumentedCode(RACE_DEMO.read_text().splitlines())
    code.insert_after(scene, 0, ["#include <stdatomic.h>"], kind="extra")
    code.replace(scene, code.find("int counter = 0;"), "_Atomic int counter = 0;", kind="extra")
    code.insert_after(scene, code.find("for (int i = 0;"), ["        atomic_fetch_add(&counter, 1);"],
                      kind="extra")
    code.remove_where(scene, {"extra"})
    code._place_all()
    code.insert_after(scene, 2, ["    __tsan_func_entry(caller_pc);"])
    bars = [b for b in code.bars if b is not None]
    assert len(bars) == 1
    assert bars
    for i, (row, bar) in enumerate(zip(code.rows, code.bars)):
        if bar is None:
            assert code.kinds[i] == "src"
            continue
        assert code.kinds[i] != "src"
        assert bar.get_center()[1] == pytest.approx(row.get_center()[1], abs=1e-6)
        assert bar.width == pytest.approx(BAR_W)
        assert bar.get_right()[0] < row.get_left()[0]
        assert bar in code.group().submobjects
    for i in range(1, len(code.rows)):
        assert code.rows[i].get_center()[1] < code.rows[i - 1].get_center()[1]


def test_make_respects_font_size():
    code = InstrumentedCode(["int counter = 0;"], font_size=11)
    assert code.rows[0].font_size == pytest.approx(11)
    assert code.rows[0].width < code_line("int counter = 0;").width
    assert code.rows[0].plain == "int counter = 0;"
    code = InstrumentedCode([""])
    assert code.rows[0].plain == ""
    assert code.rows[0].font_size == pytest.approx(CODE_FS)


def test_strips_share_slot_grid_and_stay_in_frame():
    m = _model()
    ys = {"main": 0.45, "T1": -0.35, "T2": -1.15}
    strips = {
        name: ClockStrip(name, m, with_header=(name == "main"),
                         **({"tag": "worker"} if name in ("T1", "T2") else {}),
                         anchor=(0.6, y))
        for name, y in ys.items()
    }
    lefts = {round(s.slots.get_left()[0], 6) for s in strips.values()}
    assert len(lefts) == 1
    assert len(m.components) == 3
    for s in strips.values():
        assert len(s.slots) == 3
        assert 2.5 <= s.slots.width <= 3.2
        assert s.right_point()[0] <= 5.3
        for comp in m.components:
            assert s.digits[comp].get_center()[0] == pytest.approx(s.slot_center(comp)[0])
            assert s.digits[comp].width < s.slot_w
    shadow = ShadowRow("counter", anchor=(0.5, 2.5))
    named = {"shadow": shadow.bytes, "cells": shadow.cells}
    named.update({
        k: VGroup(s.label, *s.slots, *s.digits.values(), *([s.tag] if s.tag else []))
        for k, s in strips.items()
    })
    named["header"] = strips["main"].header
    assert_in_frame(named)
    assert_no_overlaps(named)
    assert strips["main"].header.get_top()[1] < shadow.cells.get_bottom()[1]
    code = InstrumentedCode(RACE_DEMO.read_text().splitlines())
    assert code.group().get_right()[0] < min(s.label.get_left()[0] for s in strips.values())


def test_clock_band_fits_zone_and_caps_columns():
    m = _model()
    band = ClockBand(m, anchor=BAND_ANCHOR)
    t2 = ClockStrip("T2", m, tag="worker", anchor=(0.6, -1.15))
    for _ in range(band.max_cols):
        band.column({"T1": {"T1"}}, "T1 +1")
    parts = VGroup(*band.parts())
    assert len(band.columns) == 5
    assert parts.get_right()[0] <= 7.0
    assert parts.get_bottom()[1] >= -3.1
    assert parts.get_top()[1] <= VGroup(*t2.parts()).get_bottom()[1] - 0.1
    assert parts.get_left()[0] >= 0.5
    assert_in_frame({"band": parts})
    with pytest.raises(AssertionError):
        band.column({}, "sixth")
    assert band.last() == 4
    digit = band.cell_digit(4, "T2", "T1")
    assert digit.text == "0"
    band.reset_anims()
    assert len(band.columns) == 0


def test_big_clock_band_takes_place_of_strips():
    m = _model()
    strips = {
        name: ClockStrip(name, m, with_header=(name == "main"),
                         **({"tag": "worker"} if name in ("T1", "T2") else {}),
                         anchor=(STRIP_X, STRIP_Y[name]))
        for name in OWNERS
    }
    shadow = ShadowRow("counter", anchor=SHADOW_ANCHOR)
    m.tick("main")
    m.copy_clock("T1", "main")
    m.copy_clock("T2", "main")
    band = BigClockBand(m, anchor=BIG_BAND_ANCHOR)
    assert isinstance(band, ClockBand)
    assert band.rows == OWNERS
    assert band.max_cols == 5
    labels = [block if isinstance(block, Text) else block[0] for block in band.labels]
    assert [label.text for label in labels] == list(OWNERS)
    assert all(label.font_size == pytest.approx(band.LABEL_FS) for label in labels)
    assert [block[-1].text for block in band.labels[1:]] == ["worker", "worker"]
    for r, who in enumerate(OWNERS):
        assert band.row_y[r] == pytest.approx(strips[who].slots.get_center()[1])
    assert band.cell_w == pytest.approx(strips["T1"].slot_w, abs=0.03)
    assert band.MINI_H == pytest.approx(strips["T1"].slot_h, abs=0.01)
    band.column({"T1": {"main"}, "T2": {"main"}}, "create", ORANGE)
    for who in ("T1", "T2", "T1", "T2"):
        m.tick(who)
        band.column({who: {who}}, f"{who} +1", thread_color(who))
    assert band.last() == 4
    assert [c[0].original_text for c in band.columns] == ["create", "T1 +1", "T2 +1", "T1 +1", "T2 +1"]
    assert band.cell_digit(4, "T2", "T1").text == "0"
    assert band.cell_digit(4, "T1", "T2").text == "0"
    assert band.cell_digit(4, "T1", "T1").text == "2"
    assert band.cell_digit(4, "T2", "T2").text == "2"
    parts = VGroup(*band.parts())
    named = {
        "band": parts,
        "title": mono("vector clock", TITLE_FS).to_corner(UP + LEFT, buff=0.4),
        "code": _instrumented_code().group(),
        "shadow": VGroup(*shadow.memory_parts(), *shadow.shadow_parts()),
        "caption": Caption(CAPTION_ANCHOR).build(
            "Рассмотрим ситуацию №1: Синхронизация между потоками отсутствует"),
    }
    assert_in_frame(named)
    assert_no_overlaps(named)
    assert parts.get_left()[0] >= STRIP_X - 1e-6
    assert parts.get_right()[0] <= 7.0
    assert parts.get_top()[1] <= shadow.cells.get_bottom()[1] - 0.3
    assert parts.get_bottom()[1] >= -1.5
    assert band.header_label.get_right()[0] <= band.columns[0][0].get_left()[0]
    for col in band.columns:
        assert col[0].get_left()[0] >= band.x0 - 0.05
        assert col[0].get_right()[0] <= parts.get_right()[0] + 1e-6
        assert len(col) == 4
        for cell in col[1:]:
            assert len(cell[1]) == 3
    with pytest.raises(AssertionError):
        band.column({}, "sixth")
    band.hide_anims()
    assert len(band.columns) == 0


def test_big_band_code_boxes_stay_in_frame_and_clear_the_band():
    m = _model()
    band = BigClockBand(m, anchor=BIG_BAND_ANCHOR)
    m.tick("main")
    m.copy_clock("T1", "main")
    m.copy_clock("T2", "main")
    band.column({"T1": {"main"}, "T2": {"main"}}, "create", ORANGE)
    m.tick("T1")
    band.column({"T1": {"T1"}}, "T1 +1", thread_color("T1"))
    changes = m.merge_max("main", "T1")
    band.column({"main": set(changes)}, "join", ORANGE)
    m.tick("T2")
    band.column({"T2": {"T2"}}, "T2 +1", thread_color("T2"))
    changes = m.merge_max("main", "T2")
    band.column({"main": set(changes)}, "join", ORANGE)
    code = _instrumented_code()
    named = {"band": VGroup(*band.parts())}
    for name, needle in (("create t1", "pthread_create(&t1"), ("create t2", "pthread_create(&t2"),
                         ("join t1", "pthread_join(t1"), ("join t2", "pthread_join(t2")):
        named[name] = code.hl_target(code.find(needle))
    assert_in_frame(named)
    assert_no_overlaps(named)
    assert all(named[n].get_right()[0] < STRIP_X for n in ("create t1", "create t2", "join t1", "join t2"))
    assert named["create t1"].get_bottom()[1] > named["create t2"].get_top()[1]
    assert named["join t1"].get_bottom()[1] > named["join t2"].get_top()[1]
    assert named["create t2"].get_bottom()[1] > named["join t1"].get_top()[1]


def test_digit_flip_replaces_value_in_slot():
    m = _model()
    strip = ClockStrip("T1", m, anchor=(0.6, -0.35))
    m.tick("T1")
    group = strip.flip_group("T1", 1)
    assert len(group.animations) == 2
    assert strip.digits["T1"].text == "1"
    assert strip.digits["T2"].text == "0"
    assert strip.digits["T1"].get_center()[0] == pytest.approx(strip.slot_center("T1")[0])


def test_shadow_cells_cover_two_bytes_each():
    shadow = ShadowRow("counter", anchor=(0.5, 2.5))
    assert shadow.n_bytes == 4
    assert shadow.n_cells == 2
    assert len(shadow.bytes) == 4
    assert len(shadow.cells) == 2
    assert len(shadow.links) == 4
    pair_w = 2 * shadow.bytes[0].width + shadow.gap
    for cell in shadow.cells:
        assert cell.width == pytest.approx(pair_w, abs=0.05)
    assert shadow.cells.get_left()[0] == pytest.approx(shadow.bytes.get_left()[0], abs=0.05)
    assert shadow.cells.get_right()[0] == pytest.approx(shadow.bytes.get_right()[0], abs=0.05)
    assert shadow.cells.get_top()[1] < shadow.bytes.get_bottom()[1]
    assert_in_frame({"bytes": shadow.bytes, "cells": shadow.cells, "title": shadow.title})
    wide = ShadowRow("counter", n_bytes=8, anchor=(0.5, 2.5))
    assert len(wide.bytes) == 8 and len(wide.cells) == 4


def test_event_counter_counts_per_thread_and_flips_value():
    counter = EventCounter(anchor=COUNTER_ANCHOR)
    assert counter.counts == {"T1": 0, "T2": 0}
    old = counter.values["T1"]
    center = old.get_center().copy()
    group = counter.flip_group("T1", counter.bump("T1"))
    group.begin()
    group.finish()
    assert counter.counts == {"T1": 1, "T2": 0}
    assert counter.values["T1"].text == "e1"
    assert counter.values["T2"].text == "e0"
    assert old not in counter.parts()
    assert np.allclose(counter.values["T1"].get_center(), center, atol=1e-6)
    assert np.linalg.norm(old.get_center() - center) == pytest.approx(0.25)
    assert counter.title.get_top()[1] <= COUNTER_ANCHOR[1] + 1e-6
    assert counter.title.get_left()[0] == pytest.approx(COUNTER_ANCHOR[0], abs=1e-6)


def test_event_counter_fits_beside_shadow_cells():
    shadow = ShadowRow("counter", anchor=SHADOW_ANCHOR)
    counter = EventCounter(anchor=COUNTER_ANCHOR)
    caption = Caption(CAPTION_ANCHOR)
    named = {
        "code": _instrumented_code().group(),
        "title": mono("shadow memory", TITLE_FS).to_corner(UP + LEFT, buff=0.4),
        "shadow": VGroup(*shadow.memory_parts(), *shadow.shadow_parts()),
        "counter": VGroup(*counter.parts()),
        "caption": caption.build("e (epoch) - номер события потока. Каждый поток имеет свой счетчик,\n"
                                 "считающий каждую итерацию инкремента counter"),
    }
    assert_in_frame(named)
    assert_no_overlaps(named)
    assert min(m.get_left()[0] for m in counter.parts()) >= shadow.cells.get_right()[0] + 0.3
    assert np.allclose(shadow.cells.get_right()[0], shadow.bytes.get_right()[0], atol=0.05)
    assert max(m.get_top()[1] for m in counter.parts()) <= COUNTER_ANCHOR[1] + 1e-6


def test_caption_limits_lines_and_width_and_stays_above_frame_bottom():
    caption = Caption(CAPTION_ANCHOR)
    one = caption.build("counter — общая переменная обоих потоков")
    assert len(one) == 1
    assert one.get_top()[1] == pytest.approx(CAPTION_ANCHOR[1], abs=1e-6)
    assert one.get_left()[0] == pytest.approx(CAPTION_ANCHOR[0], abs=1e-6)
    two = caption.build("первая строка пояснения\nвторая строка пояснения")
    assert len(two) == 2
    assert two.get_bottom()[1] >= -3.8
    assert two.get_top()[1] < FORMULA_Y - 0.3
    assert two.get_left()[0] == pytest.approx(CAPTION_ANCHOR[0], abs=1e-6)
    with pytest.raises(AssertionError):
        caption.build("одна\nдве\nтри")
    with pytest.raises(AssertionError):
        caption.build("x" * 80)
    scene = _FakeScene()
    shown = caption.show(scene, "текст")
    assert caption.current is shown
    assert scene.plays[0][0][0].mobject is shown
    assert caption.parts() == [shown]
    caption.show(scene, "другой текст")
    assert len(scene.plays) == 2
    caption.hide(scene)
    assert caption.parts() == []


def test_strip_edge_points_hug_slot_row_and_label():
    strip = ClockStrip("T1", _model(), tag="worker", anchor=(STRIP_X, STRIP_Y["T1"]))
    assert strip.right_point()[0] == pytest.approx(strip.slots.get_right()[0] + EDGE_BUFF)
    assert strip.right_point()[1] == pytest.approx(strip.slots.get_center()[1])
    assert strip.right_point(0.12)[1] == pytest.approx(strip.slots.get_center()[1] + 0.12)
    assert strip.left_point()[0] == pytest.approx(strip.label.get_left()[0] - EDGE_BUFF)
    assert strip.left_point()[1] == pytest.approx(strip.label.get_center()[1])
    bare = ClockStrip("main", _model(), with_slots=False, anchor=(STRIP_X, STRIP_Y["main"]))
    assert bare.right_point()[0] == pytest.approx(bare.label.get_right()[0] + EDGE_BUFF)
    assert bare.right_point()[1] == pytest.approx(bare.label.get_center()[1])


def test_create_and_join_edges_never_cross_and_keep_labels_beside():
    mv = _live_movie()
    edges = _edges_of(mv)
    _assert_elbows(mv, edges)
    tips = {name: next(m for m in edge if isinstance(m, ArrowTriangleFilledTip))
            for name, edge in edges.items()}
    assert _rect_gap(_bbox(tips["join T1"]), _bbox(tips["join T2"])) >= 0.03
    named = {name: edge_label(edge) for name, edge in edges.items()}
    named["zone"] = VGroup(*[m for t in OWNERS for m in mv.strips[t].parts()],
                           *mv.shadow.memory_parts(), *mv.shadow.shadow_parts())
    named["code"] = mv.code.group()
    assert_no_overlaps(named)


def test_only_create_edges_in_check_scene_never_cross():
    mv = _live_movie()
    _assert_elbows(mv, _edges_of(mv, with_join=False))


def test_sequence_names():
    assert SEQUENCE_NAMES == ["S1", "S2", "S3", "S4", "S5"]


def test_fast_forward_applies_animations_without_renderer(tmp_path):
    with tempconfig({"media_dir": str(tmp_path), "progress_bar": "none"}):
        scene = Scene()
        circle = Circle()
        real_play, real_wait = scene.play, scene.wait
        with fast_forward(scene):
            scene.play(FadeIn(circle))
            scene.wait(1.0)
            assert circle in scene.mobjects
            scene.play(FadeOut(circle))
        assert circle not in scene.mobjects
        assert scene.play == real_play
        assert scene.wait == real_wait
        assert scene.renderer.num_plays == 0
        assert scene.renderer.time == 0


def test_shadow_cell_updates_replace_text_without_layering(tmp_path):
    with tempconfig({"media_dir": str(tmp_path), "progress_bar": "none"}):
        scene = Scene()
        shadow = ShadowRow("counter", anchor=(0.5, 2.5))
        scene.add(shadow.cells)
        first = shadow.cell_texts[0]
        with fast_forward(scene):
            for who, epoch in (("T1", 1), ("T1", 2), ("T2", 1)):
                scene.play(*shadow.cell_anims(0, who, epoch))
        texts = [m for m in scene.get_mobject_family_members() if isinstance(m, Text)]
        assert len(texts) == shadow.n_cells
        assert shadow.cell_texts[0] is first
        last = shadow.cell_anims(0, "T2", 1)[0].target_mobject
        assert len(first) == len(last)
        assert first.width == pytest.approx(last.width, abs=0.01)
        wide = shadow.cell_anims(0, "T1", 10)[0].target_mobject
        assert wide.width <= shadow.cells[0][0].width - 0.14 + 1e-6


def test_cell_epoch_points_at_the_epoch_glyphs_of_the_cell(tmp_path):
    with tempconfig({"media_dir": str(tmp_path), "progress_bar": "none"}):
        scene = Scene()
        shadow = ShadowRow("counter", anchor=SHADOW_ANCHOR)
        scene.add(shadow.cells)
        targets = []
        steps = ((0, "T1", 2, True), (1, "T1", 3, True), (0, "main", 1, False))
        with fast_forward(scene):
            for i, tid, epoch, is_write in steps:
                anims = shadow.cell_anims(i, tid, epoch, is_write)
                targets.append(anims[0].target_mobject)
                scene.play(*anims)
        assert shadow.cell_labels == ["main e1 R", "T1 e3 W"]
        glyphs = shadow.cell_epoch(0, 1)
        assert glyphs[0] is shadow.cell_texts[0][4] and glyphs[1] is shadow.cell_texts[0][5]
        for glyph, expected in zip(glyphs, targets[2][4:6]):
            assert np.allclose(glyph.get_center(), expected.get_center(), atol=1e-6)
            assert glyph.get_fill_color().to_hex() == YELLOW.to_hex()
        for glyph, expected in zip(shadow.cell_epoch(1, 3), targets[1][2:4]):
            assert np.allclose(glyph.get_center(), expected.get_center(), atol=1e-6)
        xs = [g.get_center()[0] for g in shadow.cell_epoch(1, 3)]
        assert xs == sorted(xs)
        for i, epoch in ((0, 3), (1, 1), (1, 2)):
            with pytest.raises(ValueError):
                shadow.cell_epoch(i, epoch)


def test_paced_slows_play_by_pace():
    scene = _FakeScene()
    real_play, real_wait = scene.play, scene.wait
    circle = Circle()
    with paced(scene):
        anim = FadeIn(circle)
        scene.play(anim)
        assert anim.run_time == pytest.approx(PACE)
        anim = FadeIn(circle)
        scene.play(anim, run_time=0.5)
        assert scene.plays[-1][1]["run_time"] == pytest.approx(1.0)
        builder = circle.animate.shift(RIGHT)
        assert builder.anim_args.get("run_time", 1.0) == 1.0
        scene.play(builder)
        assert builder.anim_args["run_time"] == pytest.approx(PACE)
        scene.wait(0.3)
        assert scene.waits == [0.3]
    assert scene.play == real_play
    assert scene.wait == real_wait
    assert PACE == 2.0


def test_paced_slows_waits_because_scene_wait_plays_wait(tmp_path):
    with tempconfig({"media_dir": str(tmp_path), "progress_bar": "none"}):
        scene = Scene()
        played = []
        scene.play = lambda *anims, **kwargs: played.append((anims, kwargs))
        with paced(scene):
            scene.wait(0.3)
        assert len(played) == 1
        (anim,), _ = played[0]
        assert isinstance(anim, Wait)
        assert anim.run_time == pytest.approx(0.3 * PACE)


@pytest.fixture(scope="module")
def dry_movie(tmp_path_factory):
    """Весь фильм всухую: раскладка, тайминг, стрелки, подписи, полоса времени, состояния часов."""
    spawned, captions, bands, writes, hides = [], [], [], [], []
    boxes, epochs = [], []
    snaps, hidden = {}, set()
    state = SimpleNamespace(section=SEQUENCE_NAMES[0])
    real_edge_in = clock_movie._edge_in
    real_show, real_hide = Caption.show, Caption.hide
    real_band_hide, real_band_reset = ClockBand.hide_anims, ClockBand.reset_anims
    real_cells, real_cell_epoch = ShadowRow.cell_anims, ShadowRow.cell_epoch
    real_hl_target = InstrumentedCode.hl_target
    real_fade_out, real_fade_in = clock_movie.FadeOut, clock_movie.FadeIn

    def heads(band):
        return [c[0].text for c in band.columns]

    def fade_out(mobject, *args, **kwargs):
        hidden.update(id(m) for m in mobject.get_family())
        return real_fade_out(mobject, *args, **kwargs)

    def fade_in(mobject, *args, **kwargs):
        hidden.difference_update(id(m) for m in mobject.get_family())
        return real_fade_in(mobject, *args, **kwargs)

    def caption_text(caption):
        if caption.current is None:
            return None
        return "\n".join(row.original_text for row in caption.current)

    def edge_in(mv, edge):
        spawned.append(SimpleNamespace(
            edge=[m.copy() for m in edge], hits=_stage_hits(mv.scene, VGroup(*edge))))
        return real_edge_in(mv, edge)

    def show(self, scene, text, *args, **kwargs):
        captions.append((state.section, text))
        return real_show(self, scene, text, *args, **kwargs)

    def hide(self, scene, *args, **kwargs):
        hides.append((state.section, caption_text(self)))
        return real_hide(self, scene, *args, **kwargs)

    def band_event(band, kind):
        strips = clock_movie._strip_parts(mv)
        edges = [m for e in mv.edges for m in e]
        bands.append(SimpleNamespace(
            section=state.section, kind=kind, heads=heads(band),
            big=type(band) is BigClockBand,
            on_strips=all(band.row_y[r] == pytest.approx(mv.strips[who].slots.get_center()[1])
                          for r, who in enumerate(band.rows)),
            strips_hidden=bool(strips) and all(id(m) in hidden for m in strips),
            edges_hidden=bool(edges) and all(id(m) in hidden for m in edges),
        ))
        return (real_band_hide if kind == "hide" else real_band_reset)(band)

    def band_hide(self):
        return band_event(self, "hide")

    def band_reset(self):
        return band_event(self, "reset")

    def cells(self, i, tid, epoch, is_write=True):
        writes.append((state.section, i, tid, epoch, "W" if is_write else "R"))
        return real_cells(self, i, tid, epoch, is_write)

    def cell_epoch(self, i, epoch):
        epochs.append((state.section, i, epoch, self.cell_labels[i]))
        return real_cell_epoch(self, i, epoch)

    def hl_target(self, i, start=0, end=None, color=YELLOW):
        boxes.append(SimpleNamespace(section=state.section, line=self.texts[i].strip(),
                                     color=color, band=mv.band is not None))
        return real_hl_target(self, i, start, end, color)

    class SpyTimer(Timer):
        def mark(self, name):
            Timer.mark(self, name)
            if name not in SEQUENCE_NAMES:
                state.section = None
                return
            snaps[name] = {
                "vectors": {who: list(mv.model.vector(who)) for who in OWNERS},
                "digits": {who: [d.text for d in mv.strips[who].digits.values()] for who in OWNERS},
                "counter": mv.counter is not None,
                "band": mv.band is not None,
                "shadow": list(mv.shadow.cell_labels),
            }
            idx = SEQUENCE_NAMES.index(name) + 1
            state.section = SEQUENCE_NAMES[idx] if idx < len(SEQUENCE_NAMES) else None

    clock_movie._edge_in = edge_in
    Caption.show, Caption.hide = show, hide
    ClockBand.hide_anims, ClockBand.reset_anims = band_hide, band_reset
    ShadowRow.cell_anims, ShadowRow.cell_epoch = cells, cell_epoch
    InstrumentedCode.hl_target = hl_target
    clock_movie.FadeOut, clock_movie.FadeIn = fade_out, fade_in
    try:
        with tempconfig({"media_dir": str(tmp_path_factory.mktemp("dry-media")),
                         "progress_bar": "none"}):
            scene = Scene()
            mv = make_movie(scene, None, True)
            timer = SpyTimer()
            with fast_forward(scene, timer):
                _run(mv, None, timer)
    finally:
        clock_movie._edge_in = real_edge_in
        Caption.show, Caption.hide = real_show, real_hide
        ClockBand.hide_anims, ClockBand.reset_anims = real_band_hide, real_band_reset
        ShadowRow.cell_anims, ShadowRow.cell_epoch = real_cells, real_cell_epoch
        InstrumentedCode.hl_target = real_hl_target
        clock_movie.FadeOut, clock_movie.FadeIn = real_fade_out, real_fade_in
    timer.mark("total")
    return SimpleNamespace(scene=scene, mv=mv, marks=dict(timer.marks), spawned=spawned,
                           captions=captions, bands=bands, writes=writes, hides=hides,
                           snaps=snaps, boxes=boxes, epochs=epochs)


def _first_section(dry_movie, needle: str) -> str:
    mentions = [s for s in SEQUENCE_NAMES
                if any(needle in text for section, text in dry_movie.captions if section == s)]
    assert mentions, needle
    return mentions[0]


def _captions(dry_movie, section: str) -> list[str]:
    return [text for sec, text in dry_movie.captions if sec == section]


def test_full_movie_dry_run_keeps_layout_and_fits_time_limit(dry_movie):
    marks = dry_movie.marks
    assert dry_movie.scene.renderer.num_plays == 0
    assert [n for n in marks if n != "total"] == SEQUENCE_NAMES
    times = [marks[n] for n in (*SEQUENCE_NAMES, "total")]
    assert all(b > a for a, b in zip(times, times[1:]))
    assert all(b - a <= 85.0 for a, b in zip(times, times[1:]))
    assert TIME_LIMIT == 255.0
    assert times[-1] + RENDER_OVERHEAD <= TIME_LIMIT
    assert marks["total"] == pytest.approx(marks["S5"] + END_PAUSE * PACE)


def test_each_concept_is_introduced_before_it_is_used(dry_movie):
    order = [_first_section(dry_movie, needle) for needle in (
        "событи", "epoch", "Vector Clock", "тик", "create", "Happens-before", "join")]
    assert order == ["S1", "S2", "S3", "S3", "S3", "S4", "S4"]
    assert _first_section(dry_movie, "счетчик") == "S2"
    assert _first_section(dry_movie, "синхронизац") == "S3"
    assert _first_section(dry_movie, "ситуацию №2") == "S4"
    assert all("join" not in text for text in _captions(dry_movie, "S3"))
    assert all("Happens-before" not in text for text in _captions(dry_movie, "S3"))


APPROVED_CAPTIONS = [
    ("S1", "Вставка вызовов TSan компилятором в программу"),
    ("S1", "__tsan_func_entry: Вход потока в функцию"),
    ("S1", "__tsan_write4 - событие записи counter"),
    ("S1", "__tsan_func_exit - выход из функции"),
    ("S1", "__tsan_read4 - событие чтения counter перед printf"),
    ("S2", "counter занимает 4 байта"),
    ("S2", "Shadow memory используется как служебная память TSan"),
    ("S2", "Каждые 2 байта памяти приходится 1 ячейка Shadow memory"),
    ("S2", "Counter занимает первые 4 байта (байты 0–3),\nShadow memory занимает ячейки 0 и 1"),
    ("S2", "e (epoch) - номер события потока. Каждый поток имеет свой счетчик,\n"
           "считающий каждую итерацию инкремента counter"),
    ("S2", "__tsan_write4 от потока T1 пишет в Shadow memory «T1 e1 W»"),
    ("S2", "У T2 свой счетчик,\nячейка Shadow memory помнит только последнее обращение"),
    ("S3", "Каждый поток имеет свой Vector Clock,\nпо одной ячейке счетчика событий «e» на каждый"),
    ("S3", "main T1 T2 - подсчет событий (тиков) каждого потока"),
    ("S3", "Посредством create наследуется clock родителя потоками"),
    ("S3", "Представим кванты времени в виде столбцов"),
    ("S3", "Рассмотрим ситуацию №1: Синхронизация между потоками отсутствует"),
    ("S3", "Отсутствие синхронизации приводит к расхождению clock"),
    ("S4", "Happens-before при create - T1 начинает с копии clock main"),
    ("S4", "Аналогично для T2"),
    ("S4", "Событие потока представляется итерацией counter++, сопровождаемой\n"
           "записью в Shadow memory и тик в свою ячейку счетчика событий"),
    ("S4", "Видим расхождение, поскольку потоки не синхронизированы"),
    ("S4", "join выглядит как блокировка main и ожидание завершения потока T1"),
    ("S4", "после join clock перелистываются на [1 7 0]"),
    ("S4", "Happens-before показывает, что все записи T1\nраньше дальнейших действий main"),
    ("S4", "Аналогично для T2"),
    ("S4", "после join clock перелистываются на [1 7 4]"),
    ("S4", "Happens-before показывает, что все записи T2\n"
           "теперь так же раньше дальнейших действий main"),
    ("S4", "Происходит чтение printf'ом переменной counter,\nrace condition = false после двух join"),
    ("S4", "Рассмотрим ситуацию №2 с одной синхронизацией"),
    ("S4", "join выглядит так, что main вбирает clock T1 и принимает значение [1 1 0]"),
    ("S4", "T2 в свою очередь продолжает без синхронизации, тик T1 ему не виден"),
    ("S4", "Рассмотрим ситуацию №3 - несколько синхронизаций"),
    ("S4", "main принимает значение clock обоих потоков"),
]


def test_captions_match_the_approved_wording(dry_movie):
    assert dry_movie.captions == APPROVED_CAPTIONS
    assert ("S1", "__tsan_func_exit - выход из функции") in dry_movie.hides
    assert _captions(dry_movie, "S5") == []


def test_time_band_moves_from_vector_clock_section_to_join_section(dry_movie):
    assert [(b.section, b.heads) for b in dry_movie.bands] == [
        ("S3", ["create", "T1+1", "T2+1", "T1+1", "T2+1"]),
        ("S4", ["create", "T1+1", "T2+1", "join", "T2+1"]),
        ("S4", ["create", "T1+1", "join", "T2+1", "join"]),
    ]
    assert all(b.section not in ("S1", "S2", "S5") for b in dry_movie.bands)
    s4 = _captions(dry_movie, "S4")
    assert s4[0] == "Happens-before при create - T1 начинает с копии clock main"
    assert s4[1] == "Аналогично для T2"
    assert s4[-1] == "main принимает значение clock обоих потоков"
    assert _captions(dry_movie, "S3")[-1] == "Отсутствие синхронизации приводит к расхождению clock"


def test_all_time_bands_are_big_and_replace_the_strips(dry_movie):
    assert [(b.section, b.kind) for b in dry_movie.bands] == [
        ("S3", "hide"), ("S4", "reset"), ("S4", "hide")]
    assert all(b.big and b.on_strips for b in dry_movie.bands)
    assert all(b.strips_hidden and b.edges_hidden for b in dry_movie.bands[1:])


def test_big_band_highlights_create_and_join_lines_of_the_code(dry_movie):
    in_band = [b for b in dry_movie.boxes if b.section == "S4" and b.band]
    creates = ["pthread_create(&t1, NULL, worker, NULL);",
               "pthread_create(&t2, NULL, worker, NULL);"]
    assert [b.line for b in in_band] == [
        *creates, "pthread_join(t1, NULL);",
        *creates, "pthread_join(t1, NULL);", "pthread_join(t2, NULL);",
    ]
    assert all(b.color == YELLOW for b in in_band)
    assert len([b for b in dry_movie.boxes if b.section == "S4" and not b.band]) == 6


def test_summary_links_the_formula_epoch_to_the_shadow_cells(dry_movie):
    assert dry_movie.epochs == [("S5", 0, 3, "T1 e3 W"), ("S5", 1, 3, "T1 e3 W")]
    assert dry_movie.snaps["S5"]["shadow"] == ["T1 e3 W", "T1 e3 W"]
    assert dry_movie.snaps["S5"]["vectors"]["T1"] == [1, 3, 0]


def test_live_clocks_follow_each_section(dry_movie):
    snaps = dry_movie.snaps
    zero = {who: [0, 0, 0] for who in OWNERS}
    assert snaps["S1"]["vectors"] == zero and snaps["S2"]["vectors"] == zero
    assert snaps["S2"]["counter"] is False
    assert snaps["S3"]["band"] is False and snaps["S4"]["band"] is False
    assert snaps["S3"]["vectors"] == {"main": [1, 0, 0], "T1": [1, 2, 0], "T2": [1, 0, 2]}
    assert snaps["S4"]["vectors"] == {"main": [1, 7, 4], "T1": [1, 7, 0], "T2": [1, 0, 4]}
    assert snaps["S5"]["vectors"] == {"main": [1, 0, 0], "T1": [1, 3, 0], "T2": [1, 0, 1]}
    assert snaps["S5"]["vectors"]["T2"][1] < snaps["S5"]["vectors"]["T1"][1]
    assert snaps["S1"]["digits"] == snaps["S2"]["digits"] == {who: [] for who in OWNERS}
    for section in ("S3", "S4", "S5"):
        assert snaps[section]["digits"] == {
            who: [str(v) for v in snaps[section]["vectors"][who]] for who in OWNERS
        }


def test_shadow_section_uses_its_own_event_counter(dry_movie):
    s2 = [(i, tid, epoch, op) for section, i, tid, epoch, op in dry_movie.writes if section == "S2"]
    assert len(s2) == 10
    assert [w for w in s2 if w[0] == 0] == [
        (0, "T1", 1, "W"), (0, "T1", 2, "W"), (0, "T1", 3, "W"), (0, "T2", 1, "W"), (0, "main", 1, "R")]
    assert [w[1:] for w in s2 if w[0] == 1] == [w[1:] for w in s2 if w[0] == 0]
    assert dry_movie.writes[0][0] == "S2"
    assert all(epoch >= 1 for *_, epoch, _ in dry_movie.writes)


def test_summary_section_clears_the_last_caption_before_the_replay(dry_movie):
    last = _captions(dry_movie, "S4")[-1]
    assert dry_movie.hides[-2:] == [("S5", last), ("S5", None)]
    assert dry_movie.snaps["S5"]["counter"] is False


def test_every_arrow_enters_a_clear_stage_and_never_crosses(dry_movie):
    spawned = dry_movie.spawned
    assert len(spawned) == 6
    groups = (["create T1", "create T2", "join T1", "join T2"], ["create T1", "create T2"])
    for rec, names in zip(spawned, [n for group in groups for n in group]):
        assert rec.hits == [], (names, rec.hits)
    offset = 0
    for group in groups:
        edges = {name: spawned[offset + k].edge for k, name in enumerate(group)}
        offset += len(group)
        inks = {name: _ink(VGroup(*edge)) for name, edge in edges.items()}
        for a, b in combinations(edges, 2):
            assert not _cross(inks[a], inks[b]), f"{a} × {b}"
            for part_a in edges[a]:
                for part_b in edges[b]:
                    assert not _clash(part_a, part_b, 0.03), \
                        f"{a}:{_name(part_a)} × {b}:{_name(part_b)}"
        labels = [edge_label(edge) for edge in edges.values()]
        tips = [next(m for m in edge if isinstance(m, ArrowTriangleFilledTip))
                for edge in edges.values()]
        assert _rect_gap(_bbox(tips[-1]), _bbox(tips[-2])) >= 0.03
        named = {f"edge{k}": VGroup(*edge) for k, edge in enumerate(edges.values())}
        assert_in_frame(named)
        assert_no_overlaps({f"label{k}": m for k, m in enumerate(labels)})


def test_measure_movie_reports_section_marks_and_total(monkeypatch):
    def fake_run(mv, only, timer=None):
        timer.add(1.5)
        timer.mark("S1")
        timer.add(2.5)

    monkeypatch.setattr(clock_movie, "_run", fake_run)
    marks = measure_movie(None, checks=False)
    assert marks == {"S1": 1.5, "total": 4.0}


def test_removed_sections_are_absent():
    source = Path(clock_movie.__file__).read_text(encoding="utf-8")
    for gone in ("INTERLEAVING", "_replay_unsynced", "def _lanes", "atomic", "Механизм",
                 "def s1_code", "def s6_", "def s7_", "def s8_", "def s9_", "def s10_"):
        assert gone not in source, gone
    assert source.count("Happens-before") == 3
    assert source.count("race condition = false") == source.count("race condition") == 1
    for name in ("s6_happens_before", "s7_atomic", "s8_race", "s9_mechanism", "s10_check"):
        assert not hasattr(clock_movie, name), name


def test_quality_presets_are_valid_manim_config():
    from manim._config.utils import ManimConfig

    for preset in render_v2.QUALITY_PRESETS.values():
        cfg = ManimConfig()
        for key, value in preset.items():
            setattr(cfg, key, value)
    final = render_v2.QUALITY_PRESETS["final"]
    assert (final["pixel_width"], final["pixel_height"], final["frame_rate"]) == (1920, 1080, 60)
    draft = render_v2.QUALITY_PRESETS["draft"]
    assert (draft["pixel_width"], draft["frame_rate"]) == (854, 15)


def test_final_requires_real_compile():
    with pytest.raises(SystemExit):
        render_v2.main(["--quality", "final", "--no-compile"])


def test_only_rejects_unknown_sequences():
    with pytest.raises(SystemExit):
        render_v2.main(["--only", "S6"])
    with pytest.raises(SystemExit):
        render_v2.main(["--only", "S1,S6"])


def test_default_output_is_seventh_variant():
    assert render_v2.DEFAULT_OUT == Path("video/07_Tsan.mp4")
    assert render_v2.DEFAULT_OUT.suffix == ".mp4"


def test_play_clock_movie_signature():
    import inspect

    params = inspect.signature(play_clock_movie).parameters
    assert list(params) == ["scene", "run", "only", "checks"]
    assert params["only"].default is None
    assert params["checks"].default is True


def test_s1_renders_mp4(render_scene):
    def build(scene):
        play_clock_movie(scene, None, only=["S1"], checks=True)

    mp4 = render_scene(build, name="clock_s1")
    assert mp4.exists()
    assert mp4.suffix == ".mp4"
    assert mp4.stat().st_size > 10_000


@pytest.mark.skipif(shutil.which("clang") is None, reason="clang недоступен")
def test_report_panel_fits_beside_instrumented_code():
    run = run_example(RACE_DEMO)
    lines = ["$ clang -fsanitize=thread -g race_demo.c && ./a.out", counter_line(run),
             *report_lines(run), *created_by_lines(run)]
    summary = next((ln for ln in run.stderr.splitlines() if ln.startswith("SUMMARY")), None)
    assert summary is not None
    lines.append(summary)
    assert len(lines) == 8
    assert lines[2].startswith("WARNING: ThreadSanitizer: data race")
    assert "created by main thread at:" in lines[5] and "created by main thread at:" in lines[6]
    assert all("race_demo.c:" in ln for ln in lines[5:7])
    term = term_panel(lines, font_size=13, colors={0: GREY_B, 2: RACE_RED})
    term.to_edge(RIGHT, buff=0.35).set_y(0.4)
    code = _instrumented_code()
    title = mono("Итог", TITLE_FS).to_corner(UP + LEFT, buff=0.4)
    named = {"terminal": term, "code": code.group(), "title": title}
    assert_in_frame(named)
    assert_no_overlaps(named)
    assert term.get_left()[0] >= code.group().get_right()[0] + 0.3
    assert term.get_right()[0] == pytest.approx(config.frame_width / 2 - 0.35, abs=1e-6)
    assert term.get_center()[1] == pytest.approx(0.4, abs=1e-6)
    assert {g.get_fill_color().to_hex() for g in term[1][0].family_members_with_points()} == \
        {GREY_B.to_hex()}
    assert {g.get_fill_color().to_hex() for g in term[1][2].family_members_with_points()} == \
        {RACE_RED.to_hex()}
    for row in term[1][1:]:
        assert row.get_left()[0] == pytest.approx(term[1][1].get_left()[0], abs=1e-6)
        assert row.width <= term[0].width - 0.2


TSAN_CALLS = [
    "__tsan_func_entry", "__tsan_write4", "__tsan_func_exit",
    "__tsan_func_entry", "__tsan_read8", "__tsan_read8", "__tsan_read4", "__tsan_func_exit",
]


def _tsan_calls(lines: list[str]) -> list[str]:
    return [ln.split("@")[1].split("(")[0] for ln in lines if "__tsan_" in ln]


def _proof_colors(lines: list[str]) -> dict:
    colors = {}
    for k, ln in enumerate(lines):
        if "__tsan_" in ln:
            colors[k] = INS_COLOR
        elif k == 0 or ln.strip() == "...":
            colors[k] = GREY_B
    return colors


def _proof_panel(lines: list[str]) -> VGroup:
    return term_panel(lines, font_size=PROOF_FS, colors=_proof_colors(lines), buff=0.04).to_edge(
        RIGHT, buff=0.35,
    ).set_y(0.0)


def test_proof_panel_from_saved_ir_fits_beside_code():
    lines = proof_lines(fallback_ir())
    assert lines[0] == "$ clang -fsanitize=thread -O0 -S -emit-llvm race_demo.c"
    assert _tsan_calls(lines) == TSAN_CALLS
    assert [ln for ln in lines if ln.startswith("define ")] == [
        "define ptr @worker(ptr noundef %0) #0 {", "define i32 @main() #0 {",
    ]
    stripped = [ln.strip() for ln in lines]
    worker = stripped[:stripped.index("}") + 1]
    assert "__tsan_read4" not in worker
    write4 = worker.index("call void @__tsan_write4(ptr @counter)")
    assert worker[write4 - 1].startswith("%") and worker[write4 + 1].startswith("store i32")
    assert "call void @__tsan_func_exit()" in worker[-3:]
    assert stripped[-1] == "}"
    assert 24 <= len(lines) <= 32
    assert max(len(ln) for ln in lines) <= 56
    panel = _proof_panel(lines)
    code = _instrumented_code()
    named = {"proof": panel, "code": code.group(),
             "title": mono("Итог", TITLE_FS).to_corner(UP + LEFT, buff=0.4)}
    assert_in_frame(named)
    assert_no_overlaps(named)
    assert panel.get_left()[0] >= code.group().get_right()[0] + 0.3
    assert panel.get_right()[0] == pytest.approx(config.frame_width / 2 - 0.35, abs=1e-6)
    assert panel.get_center()[1] == pytest.approx(0.0, abs=1e-6)
    rows = panel[1]
    assert len(rows) == len(lines)
    for row in rows[1:]:
        assert row.get_left()[0] == pytest.approx(rows[1].get_left()[0], abs=1e-6)
        assert row.width <= panel[0].width - 0.2
    fills = [{g.get_fill_color().to_hex() for g in row.family_members_with_points()}
             for row in rows]
    assert all(fills[k] == {INS_COLOR.to_hex()} for k, ln in enumerate(lines) if "__tsan_" in ln)
    assert all(fills[k] == {GREY_B.to_hex()} for k, ln in enumerate(lines)
               if k == 0 or ln.strip() == "...")
    assert all(fills[k] == {WHITE.to_hex()} for k, ln in enumerate(lines)
               if k and "__tsan_" not in ln and ln.strip() != "...")
    ins = [k for k, kind in enumerate(code.kinds) if kind == "ins"]
    calls = [row.text for row in rows[1:] if "__tsan_" in row.text]
    assert len(ins) == len(calls) == 8
    assert [code.texts[k].strip().split("(")[0] for k in ins] == _tsan_calls(calls)


@pytest.mark.skipif(shutil.which("clang") is None, reason="clang недоступен")
def test_proof_lines_come_from_real_clang_output():
    live = proof_lines(instrumented_ir())
    saved = proof_lines(fallback_ir())
    assert _tsan_calls(live) == TSAN_CALLS
    assert len(live) == len(saved)
    assert [ln for ln in live if "__tsan_" in ln] == [ln for ln in saved if "__tsan_" in ln]
    stripped = [ln.strip() for ln in live]
    worker = stripped[:stripped.index("}") + 1]
    write4 = worker.index("call void @__tsan_write4(ptr @counter)")
    assert worker[write4 - 1].startswith("%") and worker[write4 + 1].startswith("store i32")
    assert "__tsan_read4" not in worker
    live_panel = _proof_panel(live)
    assert_in_frame({"proof": live_panel, "code": _instrumented_code().group()})
    assert_no_overlaps({"proof": live_panel, "code": _instrumented_code().group(),
                        "title": mono("Итог", TITLE_FS).to_corner(UP + LEFT, buff=0.4)})


def test_code_line_keeps_plain_text_and_hidden_anchor():
    line = code_line("a b")
    assert isinstance(line, Text)
    assert line.plain == "a b"
    assert len(line.chars) == 3
    assert line.plain.count(" ") == 1


def test_type_in_swaps_wrappers_for_rows_and_keeps_anchor_hidden():
    scene = _FakeScene()
    code = InstrumentedCode(["int counter = 0;", "", "    counter++;"])
    code.type_in(scene)
    assert scene.added == [code.rows[0], code.rows[2]]
    for m in code.rows:
        if m.plain:
            assert m.chars[0].fill_opacity == 0
            assert m.chars[0].stroke_opacity == 0
            assert code._wrapper(m) is not None
            assert m.chars[0] not in code._wrapper(m).submobjects
        else:
            assert m.plain == ""
            assert code._wrapper(m) is None


def test_insert_after_reveals_only_glyphs():
    scene = _FakeScene()
    code = InstrumentedCode(["int main(void) {", "    return 0;", "}"])
    new = code.insert_after(scene, 0, ["    __tsan_func_entry(caller_pc);"])
    assert new == [code.rows[1]]
    assert scene.added == new
    assert new[0].chars[0].fill_opacity == 0
    assert new[0].plain == "    __tsan_func_entry(caller_pc);"
    assert code.kinds[1] == "ins"
    assert code.bars[1] is not None
    assert code.texts[:3] == [
        "int main(void) {", "    __tsan_func_entry(caller_pc);", "    return 0;",
    ]


def test_replace_keeps_anchor_hidden_and_updates_kind():
    scene = _FakeScene()
    code = InstrumentedCode(["int counter = 0;"])
    code.replace(scene, 0, "volatile int counter = 0;", kind="fixed")
    assert code.texts == ["volatile int counter = 0;"]
    assert code.kinds == ["fixed"]
    assert code.rows[0].chars[0].fill_opacity == 0
    assert code.rows[0] in scene.added
    assert code.bars[0] is not None
