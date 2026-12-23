"""Модель vector clock, виджеты и раскладка ролика clock_movie — без рендера, кроме одного смоука."""
import shutil
from itertools import combinations
from math import hypot
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from manim import (
    GREY_A,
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
from tsan_animation.scenes import clock_movie, clock_widgets
from tsan_animation.scenes.clock_movie import (
    BIG_BAND_ANCHOR,
    CAPTION_ANCHOR,
    CREATE_DY,
    CREATE_X,
    EPOCH_ANCHOR,
    END_PAUSE,
    FORMULA_Y,
    JOIN_DY,
    JOIN_END_DY,
    JOIN_SIDE,
    JOIN_X,
    LOOP_FIRST,
    LOOP_LAST,
    OWNERS,
    PACE,
    PROOF_FS,
    S1_PLAN,
    SEQUENCE_NAMES,
    SHADOW_ANCHOR,
    SLOT_W,
    STRIP_X,
    STRIP_Y,
    TABLE_ANCHOR,
    TABLE_LABEL,
    TIME_LIMIT,
    TITLE_FS,
    PUBLISHED_TAG,
    Timer,
    _band_access,
    _band_create,
    _band_fresh,
    _band_join,
    _code_box,
    _create_edge,
    _create_thread,
    _join_edge,
    _loop_box,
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
    LABEL_COL_W,
    PANEL_FILL,
    BigClockBand,
    Caption,
    ClockBand,
    ClockModel,
    ClockStrip,
    EpochPanel,
    InstrumentedCode,
    IterationsTable,
    ShadowRow,
    char_advance,
    code_line,
    edge_label,
    elbow_channel,
    line_glyphs,
    mono,
    table_title,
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


def _live_model() -> ClockModel:
    """main запущен и создал T1 и T2: [3 0 0], [1 1 0], [2 0 1] — состояние живой сцены после create."""
    m = _model()
    m.start("main")
    m.create("main", "T1")
    m.create("main", "T2")
    return m


def _live_movie() -> clock_movie.Movie:
    """Фильм в состоянии живой сцены после create: полоски [3 0 0] / [1 1 0] / [2 0 1], тень counter."""
    mv = make_movie(_FakeScene(), None, True)
    _reset_clocks(mv)
    for tid in ("T1", "T2"):
        _create_thread(mv, tid)
    return mv


def _instrumented_code() -> InstrumentedCode:
    """Код после S1: учебное представление LLVM IR — восемь вызовов __tsan_* на местах
    настоящего IR, counter++ развёрнут в чтение/запись (план S1)."""
    code = InstrumentedCode(RACE_DEMO.read_text().splitlines())
    scene = _FakeScene()
    for needle, action, lines, kind, _ in S1_PLAN:
        i = code.find(needle)
        if action == "replace":
            code.replace(scene, i, lines[0], kind)
        else:
            code.insert_after(scene, i, lines, kind)
    return code


def inserted_lines(code: InstrumentedCode) -> list[str]:
    return [t for t, k in zip(code.texts, code.kinds) if k == "ins"]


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


def _fills(m) -> set:
    return {g.get_fill_color().to_hex() for g in m.family_members_with_points()}


def _opacities(m) -> set:
    return {round(float(g.fill_opacity), 3) for g in m.family_members_with_points()}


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


def test_access_uses_current_epoch_and_keeps_clock():
    m = _model()
    assert m.start("main") == 1
    for _ in range(4):
        assert m.access("main") == 1
    assert m.epoch("main") == 1
    assert m.vector("main") == (1, 0, 0)
    assert not m.is_started("T1") and m.epoch("T1") == 0


def test_create_saves_parent_clock_then_increments_its_epoch():
    m = _model()
    m.start("main")
    parent, child = m.create("main", "T1")
    assert parent == {"main": (1, 2)}
    assert child == {"T1": (0, 1), "main": (0, 1)}
    assert m.vector("main") == (2, 0, 0)
    assert m.vector("T1") == (1, 1, 0)
    assert m.epoch("T1") == 1 and m.is_started("T1")
    parent, child = m.create("main", "T2")
    assert parent == {"main": (2, 3)}
    assert child == {"T2": (0, 1), "main": (0, 2)}
    assert m.vector("main") == (3, 0, 0)
    assert m.vector("T2") == (2, 0, 1)
    assert m.vector("T1") == (1, 1, 0)
    assert m.epoch("main") == 3


def test_plain_accesses_of_both_threads_keep_epochs_and_clocks():
    m = _live_model()
    before = {who: m.vector(who) for who in OWNERS}
    for _ in range(4):
        assert (m.access("T1"), m.access("T2")) == (1, 1)
    assert {who: m.vector(who) for who in OWNERS} == before
    assert all(m.epoch(who) == 1 for who in ("T1", "T2"))


def test_merge_max_returns_only_changes():
    m = _live_model()
    m.clocks["T1"]["T1"] = 5
    assert m.merge_max("main", "T1") == {"T1": (0, 5)}
    assert m.vector("main") == (3, 5, 0)
    assert m.merge_max("main", "T2") == {"T2": (0, 1)}
    assert m.vector("main") == (3, 5, 1)
    assert m.merge_max("main", "T2") == {}


def test_copy_clock_overwrites_values():
    m = _live_model()
    assert m.copy_clock("T2", "T1") == {"main": (2, 1), "T1": (0, 1), "T2": (1, 0)}
    assert m.vector("T2") == (1, 1, 0)
    assert m.copy_clock("T2", "main") == {"main": (1, 3), "T1": (1, 0)}
    assert m.vector("T2") == (3, 0, 0)
    assert m.vector("T1") == (1, 1, 0)


def test_without_synchronization_threads_do_not_know_each_other():
    m = _live_model()
    for _ in range(4):
        m.access("T1")
        m.access("T2")
    assert m.get("T2", "T1") == 0 and m.get("T1", "T2") == 0
    assert m.get("T1", "T1") == 1 and m.get("T2", "T2") == 1


def test_finish_publishes_snapshot_before_its_own_epoch_grows():
    m = _live_model()
    snapshot = m.finish("T1")
    assert snapshot == {"main": 1, "T1": 1, "T2": 0}
    assert m.epoch("T1") == 2
    assert m.vector("T1") == (1, 1, 0)
    assert m.vector("main") == (3, 0, 0)


def test_join_is_acquire_of_the_published_snapshot():
    m = _live_model()
    m.finish("T1")
    assert m.join("main", "T1") == {"T1": (0, 1)}
    assert m.vector("main") == (3, 1, 0)
    assert m.vector("T2") == (2, 0, 1) and m.get("T2", "T1") == 0
    m.finish("T2")
    assert m.join("main", "T2") == {"T2": (0, 1)}
    assert m.vector("main") == (3, 1, 1)
    assert m.join("main", "T1") == {}


@pytest.mark.parametrize(
    "text,token",
    [
        ("_Alignas(8) int counter = 0;", "counter"),
        ("    pthread_create(&t1, NULL, worker, NULL);", "worker"),
        ("    for (int i = 0; i < 4; i++) {", "int i = 0"),
        ("        int next = counter + 1;", "counter"),
        ("        counter = next;", "next"),
        ("        __tsan_read4(&counter);", "__tsan_read4"),
        ("    __tsan_func_exit();", "__tsan_func_exit"),
    ],
)
def test_line_glyphs_match_source_substring(text, token):
    start = text.index(token)
    end = start + len(token)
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


def test_race_demo_source_matches_the_assignment():
    text = RACE_DEMO.read_text()
    assert "    for (int i = 0; i < 4; i++) {" in text
    assert "_Alignas(8) int counter = 0;" in text
    assert "__tsan_" not in text
    assert "100000" not in text
    assert text.count("pthread_create") == text.count("pthread_join") == 2


def test_instrumentation_plan_fits_frame():
    code = _instrumented_code()
    assert len(code) == 30
    assert code.kinds.count("ins") == 8
    assert len(code.bars_of({"ins"})) == 8
    assert code.group().height <= 6.6
    assert code.group().width <= 6.9
    assert code.y(0) == CODE_TOP
    assert code.y(29) == pytest.approx(CODE_TOP - 29 * code.pitch)
    assert code.group().get_left()[0] == pytest.approx(BAR_X - BAR_W / 2, abs=0.01)
    assert min(r.get_left()[0] for r in code.rows) == pytest.approx(CODE_LEFT, abs=0.01)
    assert code.group().get_right()[0] <= 0.1
    assert_in_frame({"code": code.group()})
    inserted = [t.strip() for t, k in zip(code.texts, code.kinds) if k == "ins"]
    assert [t.split("(")[0] for t in inserted] == TSAN_CALLS
    main = code.find("int main(void)")
    assert code.find("__tsan_write4") < code.find("__tsan_func_exit") < main
    assert main < code.find("__tsan_read8") < code.find("__tsan_read4")
    assert not any("__tsan_read4" in t for t in code.texts[:main])
    raw = InstrumentedCode(RACE_DEMO.read_text().splitlines())
    scene = _FakeScene()
    for needle, action, lines, kind, _ in S1_PLAN:
        i = raw.find(needle)
        if action == "replace":
            assert raw.texts[i].strip() == needle and raw.kinds[i] == "src", needle
            raw.replace(scene, i, lines[0], kind)
        else:
            raw.insert_after(scene, i, lines, kind)
            assert raw.texts[i + 1:i + 1 + len(lines)] == lines, needle
            assert raw.kinds[i + 1:i + 1 + len(lines)] == [kind] * len(lines), needle
    assert raw.texts == code.texts and raw.kinds == code.kinds
    for kind, bar in zip(code.kinds, code.bars):
        assert (bar is None) == (kind == "src")


def test_instrumentation_plan_keeps_the_teaching_order():
    code = _instrumented_code()
    texts = code.texts
    worker = code.find("void *worker(void *arg) {")
    loop = code.find("    for (int i = 0; i < 4; i++) {")
    assert texts[worker + 1] == "    __tsan_func_entry(caller_pc);"
    assert texts[worker + 2] == texts[loop]
    assert texts[loop + 1:loop + 4] == [
        "        int next = counter + 1;", "        __tsan_write4(&counter);", "        counter = next;",
    ]
    assert texts[loop + 4] == "    }"
    assert texts[loop + 5:loop + 7] == ["    __tsan_func_exit();", "    return NULL;"]
    main = code.find("int main(void)")
    assert texts[main + 1] == "    __tsan_func_entry(caller_pc);"
    assert texts[main + 2:main + 4] == ["    pthread_t t1, t2;", "    pthread_create(&t1, NULL, worker, NULL);"]
    assert texts[main + 4:main + 7] == [
        "    pthread_create(&t2, NULL, worker, NULL);", "    __tsan_read8(&t1);", "    pthread_join(t1, NULL);",
    ]
    assert texts[main + 7:main + 10] == [
        "    __tsan_read8(&t2);", "    pthread_join(t2, NULL);", "    __tsan_read4(&counter);",
    ]
    assert texts[main + 10:main + 12] == ['    printf("counter=%d\\n", counter);', "    __tsan_func_exit();"]
    assert texts[-2:] == ["    return 0;", "}"]
    for line in ("        int next = counter + 1;", "        counter = next;"):
        assert code.bars[code.find(line)] is None
    assert all(code.bars[code.find(t)] is not None for t in inserted_lines(code))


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
    mv = _live_movie()
    strips = mv.strips
    lefts = {round(s.slots.get_left()[0], 6) for s in strips.values()}
    assert lefts == {round(STRIP_X + LABEL_COL_W, 6)}
    assert len(mv.model.components) == 3
    for s in strips.values():
        assert len(s.slots) == 3
        assert s.slots.width == pytest.approx(3 * SLOT_W + 2 * 0.12)
        assert s.right_point()[0] < CREATE_X["T1"]
        for comp in mv.model.components:
            assert s.digits[comp].get_center()[0] == pytest.approx(s.slot_center(comp)[0])
            assert s.digits[comp].width < s.slot_w
    assert [d.text for d in strips["main"].digits.values()] == ["3", "0", "0"]
    assert [d.text for d in strips["T1"].digits.values()] == ["1", "1", "0"]
    assert [d.text for d in strips["T2"].digits.values()] == ["2", "0", "1"]
    assert [h.text for h in strips["main"].header] == list(OWNERS)
    assert strips["T1"].tag.original_text == strips["T2"].tag.original_text == "worker"
    assert strips["main"].tag is None
    named = {"shadow": VGroup(*mv.shadow.memory_parts(), *mv.shadow.shadow_parts()),
             "epochs": VGroup(*mv.epochs.parts()), "label": mv.table_label}
    named.update({k: VGroup(*s.parts()) for k, s in strips.items()})
    assert_in_frame(named)
    assert_no_overlaps(named)
    assert mv.shadow.slots.get_bottom()[1] > mv.table_label.get_top()[1]
    assert mv.table_label.original_text == TABLE_LABEL
    code = _instrumented_code()
    named["code"] = code.group()
    assert code.group().get_right()[0] < min(s.label.get_left()[0] for s in strips.values())
    assert_in_frame(named)
    assert_no_overlaps(named)


def test_big_clock_band_takes_place_of_strips_and_lists_the_operations():
    mv = _live_movie()
    shadow = mv.shadow
    band = BigClockBand(ClockModel(OWNERS, OWNERS), anchor=BIG_BAND_ANCHOR)
    mv.band = band
    _band_fresh(mv)
    assert isinstance(band, ClockBand)
    assert band.rows == OWNERS
    assert band.max_cols == 5
    labels = [block if isinstance(block, Text) else block[0] for block in band.labels]
    assert [label.original_text for label in labels] == list(OWNERS)
    assert all(label.font_size == pytest.approx(band.LABEL_FS) for label in labels)
    assert [block[-1].original_text for block in band.labels[1:]] == ["worker", "worker"]
    for r, who in enumerate(OWNERS):
        assert band.row_y[r] == pytest.approx(mv.strips[who].slots.get_center()[1])
    assert band.cell_w == pytest.approx(mv.strips["T1"].slot_w, abs=0.1)
    assert band.MINI_H == pytest.approx(mv.strips["T1"].slot_h, abs=0.01)
    _band_create(mv, "T1")
    _band_create(mv, "T2")
    _band_access(mv, "T1")
    _band_access(mv, "T2")
    _band_join(mv, "T1")
    assert band.last() == 4
    assert [c[0].original_text for c in band.columns] == [
        "create T1", "create T2", "T1:\ncounter++", "T2:\ncounter++", "join T1",
    ]
    assert band.cell_digit(0, "T2", "T2").text == "—"
    assert _fills(band.cell_digit(0, "T1", "T1")) == {YELLOW.to_hex()}
    assert _fills(band.cell_digit(0, "T1", "main")) == {YELLOW.to_hex()}
    assert band.cell_digit(1, "T2", "T2").text == "1"
    assert band.cell_digit(1, "T2", "T1").text == "0"
    assert _fills(band.cell_digit(3, "T1", "T1")) == {thread_color("T1").to_hex()}
    assert band.cell_digit(3, "T2", "T1").text == "0"
    assert band.cell_digit(3, "T1", "T2").text == "0"
    assert band.cell_digit(4, "main", "main").text == "3"
    assert band.cell_digit(4, "main", "T1").text == "1"
    assert _fills(band.cell_digit(4, "main", "T1")) == {YELLOW.to_hex()}
    assert _fills(band.cell_digit(4, "main", "T2")) == {WHITE.to_hex()}
    assert band.cell_digit(4, "T2", "T1").text == "0"
    assert _fills(band.cell_digit(4, "T1", "T1")) == {thread_color("T1").to_hex()}
    assert band.labels[1][-1].original_text == PUBLISHED_TAG
    parts = VGroup(*band.parts())
    named = {
        "band": parts,
        "title": mono("Случай 1 — до первого join", TITLE_FS).to_corner(UP + LEFT, buff=0.4),
        "code": _instrumented_code().group(),
        "shadow": VGroup(*shadow.memory_parts(), *shadow.shadow_parts()),
        "caption": Caption(CAPTION_ANCHOR).build(
            "Синхронизации между обращениями T1 и T2 к counter нет:\n"
            "pthread_create даёт Happens-Before только от main к потоку"),
    }
    assert_in_frame(named)
    assert_no_overlaps(named)
    assert parts.get_left()[0] >= STRIP_X - 1e-6
    assert parts.get_right()[0] <= 7.1
    assert parts.get_top()[1] <= shadow.slots.get_bottom()[1] - 0.05
    assert parts.get_bottom()[1] >= -2.1
    assert band.header_label.original_text == "Изменение векторных часов"
    assert band.header_label.get_left()[0] == pytest.approx(band.x0, abs=1e-6)
    heads_top = max(c[0].get_top()[1] for c in band.columns)
    assert heads_top > band.header_y + 0.25
    assert band.header_label.get_bottom()[1] >= heads_top + 0.02
    assert band.header_label.get_top()[1] == pytest.approx(parts.get_top()[1], abs=1e-6)
    assert band.cell_w == pytest.approx(3 * band.MINI_W + 2 * band.MINI_BUFF)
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
    mv = _live_movie()
    band = BigClockBand(ClockModel(OWNERS, OWNERS), anchor=BIG_BAND_ANCHOR)
    mv.band = band
    _band_fresh(mv)
    mv.code = code = _instrumented_code()
    named = {"band": VGroup(*band.parts()), "code": code.group()}
    boxes = {}
    for name, needle in (("create t1", "pthread_create(&t1"), ("create t2", "pthread_create(&t2"),
                         ("join t1", "pthread_join(t1"), ("join t2", "pthread_join(t2")):
        boxes[name] = _code_box(mv, needle)
    boxes["loop"] = _loop_box(mv)
    assert_in_frame(named)
    assert_in_frame(boxes)
    assert_no_overlaps({"band": named["band"], **boxes})
    assert all(boxes[n].get_right()[0] < STRIP_X
               for n in ("create t1", "create t2", "join t1", "join t2", "loop"))
    assert boxes["create t1"].get_bottom()[1] > boxes["create t2"].get_top()[1]
    assert boxes["join t1"].get_bottom()[1] > boxes["join t2"].get_top()[1]
    assert boxes["create t2"].get_bottom()[1] > boxes["join t1"].get_top()[1]
    assert boxes["loop"].get_bottom()[1] > boxes["create t1"].get_top()[1]
    code_left = code.group().get_left()[0]
    assert code_left - 0.15 <= boxes["loop"].get_left()[0] <= code_left + 0.15
    for name in ("create t1", "create t2", "join t1", "join t2"):
        row = code.rows[mv.code.find({"create t1": "pthread_create(&t1", "create t2": "pthread_create(&t2",
                                      "join t1": "pthread_join(t1", "join t2": "pthread_join(t2"}[name])]
        assert boxes[name].get_center()[1] == pytest.approx(row.get_center()[1], abs=0.02)
        assert boxes[name].get_left()[0] >= row.get_left()[0] - 0.01
        assert boxes[name].get_right()[0] >= row.get_right()[0] - 0.01
        assert boxes[name].width >= row.width - 0.5


def test_digit_flip_replaces_value_in_slot():
    m = _model()
    strip = ClockStrip("T1", m, tag="worker", anchor=(STRIP_X, STRIP_Y["T1"]))
    assert [d.text for d in strip.digits.values()] == ["—", "—", "—"]
    m.start("T1")
    group = strip.flip_group("T1", 1)
    assert len(group.animations) == 2
    assert strip.digits["T1"].text == "1"
    assert strip.digits["T2"].text == "—"
    assert strip.digits["T1"].get_center()[0] == pytest.approx(strip.slot_center("T1")[0])
    assert strip.digits["T1"].get_center()[1] == pytest.approx(strip.slot_center("T1")[1])


def test_shadow_block_has_eight_bytes_and_four_cells():
    shadow = ShadowRow("counter", anchor=SHADOW_ANCHOR)
    assert shadow.n_bytes == 8 and shadow.n_data == 4 and shadow.n_slots == 4
    assert len(shadow.byte_boxes) == len(shadow.byte_texts) == 8
    assert [t.text for t in shadow.byte_texts] == ["00"] * 4 + ["—"] * 4
    assert shadow.title.original_text == "counter"
    assert shadow.neighbor_title.original_text == "соседние байты"
    assert shadow.shadow_title.original_text == "Shadow Memory"
    assert [n.original_text for n in shadow.slot_names] == ["S0", "S1", "S2", "S3"]
    assert shadow.slot_labels == [""] * 4 and shadow.slot_epochs == [0] * 4
    assert [v.text for v in shadow.slot_values] == ["—"] * 4
    assert all(m.text == "0x00" and _opacities(m) == {0.0} for m in shadow.slot_masks)
    assert np.allclose(shadow.slots.get_left()[0], shadow.byte_boxes.get_left()[0], atol=0.1)
    assert np.allclose(shadow.slots.get_right()[0], shadow.byte_boxes.get_right()[0], atol=0.1)
    xs = [s.get_center()[0] for s in shadow.slots]
    assert xs == sorted(xs)
    assert len({round(b.get_center()[1], 6) for b in shadow.byte_boxes}) == 1
    assert shadow.slots.get_top()[1] < shadow.byte_boxes.get_bottom()[1]
    assert shadow.shadow_title.get_top()[1] < shadow.byte_boxes.get_bottom()[1]
    assert shadow.brace.get_top()[1] < shadow.byte_boxes.get_bottom()[1]
    assert shadow.arrow.get_bottom()[1] > shadow.shadow_title.get_top()[1]
    assert shadow.arrow.get_top()[1] < shadow.byte_boxes.get_bottom()[1]
    assert_in_frame({"shadow": VGroup(*shadow.memory_parts(), *shadow.shadow_parts())})
    assert shadow.byte_texts_for(0) == ["00", "00", "00", "00"]
    assert shadow.byte_texts_for(1) == ["01", "00", "00", "00"]
    assert shadow.byte_texts_for(0x01020304) == ["04", "03", "02", "01"]
    with pytest.raises(AssertionError):
        shadow.cell_anims(0, "T2", 14)


def test_epoch_panel_shows_dash_until_thread_starts():
    panel = EpochPanel(anchor=EPOCH_ANCHOR)
    assert panel.title.original_text == "Логические часы (Epoch)"
    assert [l.original_text for l in panel.labels] == ["T1", "T2"]
    assert [v.text for v in panel.values.values()] == ["—", "—"]
    assert panel.epochs == {"T1": None, "T2": None}
    old = panel.values["T1"]
    center = old.get_center().copy()
    group = panel.flip_group("T1", 1)
    group.begin()
    group.finish()
    assert panel.epochs == {"T1": 1, "T2": None}
    assert panel.values["T1"].text == "e1"
    assert _fills(panel.values["T1"]) == {YELLOW.to_hex()}
    assert panel.values["T2"].text == "—"
    assert old not in panel.parts()
    assert np.allclose(panel.values["T1"].get_center(), center, atol=1e-6)
    assert np.linalg.norm(old.get_center() - center) == pytest.approx(0.25)
    assert panel.title.get_top()[1] <= EPOCH_ANCHOR[1] + 1e-6
    assert panel.title.get_left()[0] == pytest.approx(EPOCH_ANCHOR[0], abs=1e-6)


def test_epoch_panel_fits_beside_shadow_block():
    shadow = ShadowRow("counter", anchor=SHADOW_ANCHOR)
    panel = EpochPanel(anchor=EPOCH_ANCHOR)
    caption = Caption(CAPTION_ANCHOR)
    named = {
        "code": _instrumented_code().group(),
        "title": mono("shadow memory", TITLE_FS).to_corner(UP + LEFT, buff=0.4),
        "shadow": VGroup(*shadow.memory_parts(), *shadow.shadow_parts()),
        "epochs": VGroup(*panel.parts()),
        "caption": caption.build("Логические часы (Epoch): оба потока запущены и находятся в эпохе e1.\n"
                                 "Обычное обращение к памяти не увеличивает эпоху"),
    }
    assert_in_frame(named)
    assert_no_overlaps(named)
    assert VGroup(*panel.parts()).get_left()[0] >= shadow.slots.get_right()[0] + 0.2
    assert max(m.get_top()[1] for m in panel.parts()) <= EPOCH_ANCHOR[1] + 1e-6


def test_iterations_table_lists_four_iterations_with_constant_epochs():
    table = IterationsTable(anchor=TABLE_ANCHOR)
    assert [l.original_text for l in table.labels] == [
        "Итерация", "T1: counter", "T2: counter", "Epoch T1", "Epoch T2",
    ]
    assert [[c.text if isinstance(c, Text) else c[1].text for c in col] for col in table.columns] == [
        ["1", "1", "2", "e1", "e1"], ["2", "3", "4", "e1", "e1"],
        ["3", "5", "6", "e1", "e1"], ["4", "7", "8", "e1", "e1"],
    ]
    assert all(isinstance(table.cells[k], Text) and _fills(table.cells[k]) == {GREY_A.to_hex()}
               for k in range(4))
    for r, who, value_color in ((1, "T1", WHITE), (2, "T2", WHITE), (3, "T1", YELLOW), (4, "T2", YELLOW)):
        assert _fills(table.labels[r]) == {thread_color(who).to_hex()}
        for c in range(4):
            cell = table.cells[r * 4 + c]
            assert isinstance(cell, VGroup) and len(cell) == 2
            assert _fills(cell[0]) == {PANEL_FILL}
            assert _fills(cell[1]) == {value_color.to_hex()}
    assert len(table.column_anims(2)) == 5
    shadow = ShadowRow("counter", anchor=SHADOW_ANCHOR)
    parts = VGroup(*table.parts())
    named = {
        "code": _instrumented_code().group(),
        "title": mono("vector clock", TITLE_FS).to_corner(UP + LEFT, buff=0.4),
        "shadow": VGroup(*shadow.memory_parts(), *shadow.shadow_parts()),
        "table": parts,
        "caption": Caption(CAPTION_ANCHOR).build(
            "Пример чередования T1 → T2 без потери обновлений. Гонка сохраняется;\n"
            "эпохи при counter++ не меняются."),
    }
    assert_in_frame(named)
    assert_no_overlaps(named)
    assert parts.get_left()[0] == pytest.approx(TABLE_ANCHOR[0], abs=1e-6)
    assert parts.get_right()[0] <= 6.0
    assert parts.get_bottom()[1] >= -1.3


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
        shadow = ShadowRow("counter", anchor=SHADOW_ANCHOR)
        scene.add(shadow.slots)
        first = shadow.slot_values[0]
        with fast_forward(scene):
            for who in ("T1", "T1", "T2"):
                scene.play(*shadow.cell_anims(0, who, 1))
        texts = [m for m in scene.get_mobject_family_members() if isinstance(m, Text)]
        assert len(texts) == 2 * shadow.n_slots
        assert first not in texts
        assert shadow.slot_values[0] in texts and shadow.slot_masks[0] in texts
        assert shadow.slot_labels == ["T2 e1 W", "", "", ""]
        assert shadow.slot_masks[0].text == "0x0F"
        assert [v.text for v in shadow.slot_values[1:]] == ["—"] * 3
        assert all(_opacities(m) == {0.0} for m in shadow.slot_masks[1:])
        assert _opacities(shadow.slot_masks[0]) == {1.0}
        last = shadow.slot_values[0]
        assert last.get_center()[0] == pytest.approx(first.get_center()[0], abs=0.01)
        assert last.get_center()[1] == pytest.approx(first.get_center()[1], abs=0.01)
        assert last.width <= shadow.SLOT_W - 0.08
        with pytest.raises(AssertionError):
            shadow.cell_anims(0, "T1", 14)


def test_shadow_reset_returns_to_the_empty_state(tmp_path):
    with tempconfig({"media_dir": str(tmp_path), "progress_bar": "none"}):
        scene = Scene()
        shadow = ShadowRow("counter", anchor=SHADOW_ANCHOR)
        scene.add(shadow.slots, *shadow.byte_texts)
        with fast_forward(scene):
            scene.play(*shadow.cell_anims(0, "T1", 1), *shadow.set_bytes_anims(5))
            scene.play(*shadow.reset_anims())
        assert shadow.reset_anims() == []
        assert shadow.slot_labels == [""] * 4 and shadow.slot_epochs == [0] * 4
        assert shadow.value == 0
        assert [t.text for t in shadow.byte_texts] == ["00"] * 4 + ["—"] * 4
        assert [v.text for v in shadow.slot_values] == ["—"] * 4
        assert all(_opacities(m) == {0.0} for m in shadow.slot_masks)
        texts = [m for m in scene.get_mobject_family_members() if isinstance(m, Text)]
        assert len(texts) == 2 * shadow.n_slots + shadow.n_bytes
        with pytest.raises(ValueError):
            shadow.cell_epoch(0, 1)


def test_shadow_parts_track_the_current_cell_texts(tmp_path):
    with tempconfig({"media_dir": str(tmp_path), "progress_bar": "none"}):
        scene = Scene()
        shadow = ShadowRow("counter", anchor=SHADOW_ANCHOR)
        scene.add(*shadow.shadow_parts())
        stale = list(shadow.slots[0])
        with fast_forward(scene):
            scene.play(*shadow.cell_anims(0, "T2", 1))
            parts = shadow.shadow_parts()
            assert any(parts[i] is shadow.slot_values[0] for i in range(len(parts)))
            assert any(parts[i] is shadow.slot_masks[0] for i in range(len(parts)))
            assert len(parts) == len({id(p) for p in parts})
            assert all(p is not stale[1] and p is not stale[2] for p in parts)
            assert all(any(parts[i] is shadow.slot_values[k] for i in range(len(parts))) for k in (1, 2, 3))
            scene.play(*[FadeOut(m) for m in parts])
        left = [m for m in scene.get_mobject_family_members() if isinstance(m, Text)]
        assert left == []
        assert "T2 e1 W" in shadow.slot_labels


def test_fading_shadow_parts_in_keeps_the_arrow_tip_opaque(tmp_path):
    with tempconfig({"media_dir": str(tmp_path), "progress_bar": "none"}):
        scene = Scene()
        shadow = ShadowRow("counter", anchor=SHADOW_ANCHOR)
        tip = shadow.arrow.tip
        parts = shadow.shadow_parts()
        assert any(m is shadow.arrow for m in parts)
        assert not any(m is tip for m in parts)
        assert tip in shadow.arrow.get_family()
        with fast_forward(scene):
            scene.play(*[FadeIn(m) for m in parts], run_time=0.6)
        assert tip.get_fill_opacity() == 1.0
        assert np.count_nonzero(tip.points) > 0


def test_shadow_on_keeps_slot_cells_usable_when_all_animations_begin_first(tmp_path):
    with tempconfig({"media_dir": str(tmp_path), "progress_bar": "none"}):
        scene = Scene()

        def play_like_renderer(*anims, **kwargs):
            scene.compile_animation_data(*anims, **kwargs)
            for anim in scene.animations:
                anim._setup_scene(scene)
                anim.begin()
            for anim in scene.animations:
                anim.finish()
                anim.clean_up_from_scene(scene)

        scene.play = play_like_renderer
        shadow = ShadowRow("counter", anchor=SHADOW_ANCHOR)
        clock_movie._shadow_on(SimpleNamespace(scene=scene, shadow=shadow))
        box = shadow.cell_box(0)
        assert box.width == pytest.approx(ShadowRow.SLOT_W)
        assert shadow.slot_values[0].width > 0.1
        assert shadow.slot_masks[0].get_center()[1] == pytest.approx(box.get_center()[1] - 0.23)
        assert box in scene.mobjects or box in scene.get_mobject_family_members()
        play_like_renderer(*shadow.cell_anims(0, "T1", 1, True, "0x0F"))
        value, mask = shadow.slot_values[0], shadow.slot_masks[0]
        assert shadow.slot_labels[0] == "T1 e1 W" and value.width > 0.5
        assert mask.text == "0x0F" and mask.width > 0.3
        assert value.get_center()[1] == pytest.approx(box.get_center()[1] + 0.03)
        assert mask.get_center()[1] == pytest.approx(box.get_center()[1] - 0.23)
        assert mask.get_center()[1] < value.get_center()[1] - 0.2


def test_cell_epoch_points_at_the_epoch_glyphs_of_the_cell(tmp_path):
    with tempconfig({"media_dir": str(tmp_path), "progress_bar": "none"}):
        scene = Scene()
        shadow = ShadowRow("counter", anchor=SHADOW_ANCHOR)
        scene.add(shadow.slots)
        targets = []
        with fast_forward(scene):
            for i, tid, epoch in ((0, "T1", 1), (0, "T2", 1)):
                anims = shadow.cell_anims(i, tid, epoch)
                targets.append(anims[0].mobject)
                scene.play(*anims)
        assert shadow.slot_labels == ["T2 e1 W", "", "", ""]
        assert shadow.slot_epochs == [1, 0, 0, 0]
        glyphs = shadow.cell_epoch(0, 1)
        ref = mono("e1", 13, YELLOW)
        assert len(glyphs) == len(ref) == 2
        assert [g.width for g in glyphs] == pytest.approx([g.width for g in ref], abs=1e-3)
        assert glyphs[0] is shadow.slot_values[0][2] and glyphs[1] is shadow.slot_values[0][3]
        for glyph in glyphs:
            assert _fills(glyph) == {YELLOW.to_hex()}
        xs = [g.get_center()[0] for g in glyphs]
        assert xs == sorted(xs)
        for i, epoch in ((0, 2), (1, 1), (2, 1)):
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
    """Весь фильм всухую: раскладка, тайминг, стрелки, подписи, полоса часов, состояния модели и shadow."""
    spawned, captions, titles, bands, shadow_log, hides = [], [], [], [], [], []
    boxes, epochs, tags, flips = [], [], [], []
    snaps, hidden = {}, set()
    state = SimpleNamespace(section=SEQUENCE_NAMES[0], in_hide=False)
    real_edge_in = clock_movie._edge_in
    real_title_show = clock_movie.Title.show
    real_show, real_hide = Caption.show, Caption.hide
    real_hide_anims = Caption.hide_anims
    real_band_hide, real_band_reset = ClockBand.hide_anims, ClockBand.reset_anims
    real_band_tag, real_strip_tag = ClockBand.set_tag_anims, ClockStrip.set_tag
    real_cells, real_cell_epoch = ShadowRow.cell_anims, ShadowRow.cell_epoch
    real_bytes, real_flip = ShadowRow.set_bytes_anims, EpochPanel.flip_group
    real_hl_target, real_hl_rows = InstrumentedCode.hl_target, InstrumentedCode.hl_rows_target
    real_fade_out, real_fade_in = clock_movie.FadeOut, clock_movie.FadeIn

    def heads(band):
        return [c[0].original_text for c in band.columns]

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

    def title_show(self, scene, text, *args, **kwargs):
        titles.append((state.section, text))
        return real_title_show(self, scene, text, *args, **kwargs)

    def show(self, scene, text, *args, **kwargs):
        captions.append((state.section, text))
        return real_show(self, scene, text, *args, **kwargs)

    def hide(self, scene, *args, **kwargs):
        hides.append((state.section, caption_text(self)))
        state.in_hide = True
        try:
            return real_hide(self, scene, *args, **kwargs)
        finally:
            state.in_hide = False

    def hide_anims(self):
        if self.current is not None and not state.in_hide:
            hides.append((state.section, caption_text(self)))
        return real_hide_anims(self)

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

    def band_tag(self, who, text, *args, **kwargs):
        tags.append((state.section, "band", who, text))
        return real_band_tag(self, who, text, *args, **kwargs)

    def strip_tag(self, scene, text, *args, **kwargs):
        tags.append((state.section, "strip", self.owner, text))
        return real_strip_tag(self, scene, text, *args, **kwargs)

    def cells(self, i, tid, epoch, is_write=True, mask="0x0F", *args, **kwargs):
        shadow_log.append((state.section, "cell", i, tid, epoch, "W" if is_write else "R", mask))
        return real_cells(self, i, tid, epoch, is_write, mask, *args, **kwargs)

    def cell_epoch(self, i, epoch):
        epochs.append((state.section, i, epoch, self.slot_labels[i]))
        return real_cell_epoch(self, i, epoch)

    def set_bytes(self, value, *args, **kwargs):
        shadow_log.append((state.section, "bytes", self.value, value))
        return real_bytes(self, value, *args, **kwargs)

    def flip_group(self, who, epoch, *args, **kwargs):
        flips.append((state.section, who, epoch))
        return real_flip(self, who, epoch, *args, **kwargs)

    def hl_target(self, i, start=0, end=None, color=YELLOW):
        boxes.append(SimpleNamespace(section=state.section, line=self.texts[i].strip(),
                                     color=color, band=mv.band is not None, rows=False))
        return real_hl_target(self, i, start, end, color)

    def hl_rows_target(self, first, last, color=YELLOW):
        boxes.append(SimpleNamespace(section=state.section, line=self.texts[first].strip(),
                                     color=color, band=mv.band is not None, rows=True,
                                     last=self.texts[last].strip()))
        return real_hl_rows(self, first, last, color)

    class SpyTimer(Timer):
        def mark(self, name):
            Timer.mark(self, name)
            if name not in SEQUENCE_NAMES:
                state.section = None
                return
            snaps[name] = {
                "vectors": {who: list(mv.model.vector(who)) for who in OWNERS},
                "digits": {who: [d.text for d in mv.strips[who].digits.values()] for who in OWNERS},
                "epochs": None if mv.epochs is None else {who: v.text for who, v in mv.epochs.values.items()},
                "band": mv.band is not None,
                "shadow": list(mv.shadow.slot_labels),
                "value": mv.shadow.value,
                "tags": {who: (s.tag.original_text if s.tag is not None else None)
                         for who, s in mv.strips.items()},
                "code": list(mv.code.texts),
            }
            idx = SEQUENCE_NAMES.index(name) + 1
            state.section = SEQUENCE_NAMES[idx] if idx < len(SEQUENCE_NAMES) else None

    clock_movie._edge_in = edge_in
    clock_movie.Title.show = title_show
    Caption.show, Caption.hide = show, hide
    Caption.hide_anims = hide_anims
    ClockBand.hide_anims, ClockBand.reset_anims = band_hide, band_reset
    ClockBand.set_tag_anims, ClockStrip.set_tag = band_tag, strip_tag
    ShadowRow.cell_anims, ShadowRow.cell_epoch = cells, cell_epoch
    ShadowRow.set_bytes_anims, EpochPanel.flip_group = set_bytes, flip_group
    InstrumentedCode.hl_target, InstrumentedCode.hl_rows_target = hl_target, hl_rows_target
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
        clock_movie.Title.show = real_title_show
        Caption.show, Caption.hide = real_show, real_hide
        Caption.hide_anims = real_hide_anims
        ClockBand.hide_anims, ClockBand.reset_anims = real_band_hide, real_band_reset
        ClockBand.set_tag_anims, ClockStrip.set_tag = real_band_tag, real_strip_tag
        ShadowRow.cell_anims, ShadowRow.cell_epoch = real_cells, real_cell_epoch
        ShadowRow.set_bytes_anims, EpochPanel.flip_group = real_bytes, real_flip
        InstrumentedCode.hl_target, InstrumentedCode.hl_rows_target = real_hl_target, real_hl_rows
        clock_movie.FadeOut, clock_movie.FadeIn = real_fade_out, real_fade_in
    timer.mark("total")
    return SimpleNamespace(scene=scene, mv=mv, marks=dict(timer.marks), spawned=spawned,
                           captions=captions, titles=titles, bands=bands, shadow_log=shadow_log,
                           hides=hides, snaps=snaps, boxes=boxes, epochs=epochs, tags=tags,
                           flips=flips)


def _first_section(dry_movie, needle: str) -> str:
    mentions = [s for s in SEQUENCE_NAMES
                if any(needle in text for section, text in dry_movie.captions if section == s)]
    assert mentions, needle
    return mentions[0]


def _captions(dry_movie, section: str) -> list[str]:
    return [text for sec, text in dry_movie.captions if sec == section]


def _dedup_boxes(dry_movie) -> list:
    seen, previous = [], None
    for b in dry_movie.boxes:
        key = (b.section, b.line, b.color, b.rows)
        if key != previous:
            seen.append(b)
        previous = key
    return seen


def test_full_movie_dry_run_keeps_layout_and_fits_time_limit(dry_movie):
    marks = dry_movie.marks
    assert dry_movie.scene.renderer.num_plays == 0
    assert [n for n in marks if n != "total"] == SEQUENCE_NAMES
    times = [marks[n] for n in (*SEQUENCE_NAMES, "total")]
    assert all(b > a for a, b in zip(times, times[1:]))
    assert all(b - a <= 95.0 for a, b in zip(times, times[1:]))
    assert TIME_LIMIT == 255.0
    assert times[-1] + RENDER_OVERHEAD <= TIME_LIMIT
    assert marks["total"] == pytest.approx(marks["S5"] + END_PAUSE * PACE)


def test_titles_follow_the_concepts_and_the_three_cases(dry_movie):
    assert dry_movie.titles == [
        ("S1", "Инструментация"), ("S2", "shadow memory"), ("S3", "vector clock"),
        ("S4", "create → join"), ("S4", "Случай 1 — до первого join"),
        ("S4", "Случай 2 — один join"), ("S4", "Случай 3 — два join"), ("S5", "Итог"),
    ]


def test_code_on_screen_after_s1_is_the_instrumented_teaching_view(dry_movie):
    assert dry_movie.snaps["S1"]["code"] == _instrumented_code().texts
    assert dry_movie.snaps["S5"]["code"] == dry_movie.snaps["S1"]["code"]
    assert dry_movie.snaps["S1"]["code"].count("        counter++;") == 0


def test_each_concept_is_introduced_before_it_is_used(dry_movie):
    assert [_first_section(dry_movie, needle) for needle in (
        "__tsan_func_entry", "shadow memory", "S0", "Epoch", "Vector Clock", "create T1",
        "Happens-Before", "release")] == ["S1", "S1", "S2", "S2", "S3", "S3", "S4", "S4"]
    assert all("join" not in text and "Happens-Before" not in text for text in _captions(dry_movie, "S2"))
    assert all("join" not in text for text in _captions(dry_movie, "S3"))
    banned = ("тик", "квант", "событи", "100000", " +1", "матриц", "счетчик", "счётчик")
    for section, text in dry_movie.captions:
        assert not any(word in text for word in banned), (section, text)
    for section, text in dry_movie.titles:
        assert not any(word in text for word in banned), (section, text)


APPROVED_CAPTIONS = [
    ("S1", "Компилятор clang -fsanitize=thread вставляет вызовы TSan в программу"),
    ("S1", "__tsan_func_entry — вход потока в функцию"),
    ("S1", "counter++ разделён на чтение и запись:\nint next = counter + 1; — вычисляется новое значение"),
    ("S1", "__tsan_write4 — обращение к shadow memory перед записью 4 байт counter"),
    ("S1", "Сама запись counter = next выполняется после __tsan_write4"),
    ("S1", "__tsan_func_exit — выход из функции перед return"),
    ("S1", "main инструментируется так же: вход в функцию"),
    ("S1", "__tsan_read8 — pthread_join читает указатель t1 (8 байт)"),
    ("S1", "__tsan_read4 — чтение counter перед printf"),
    ("S1", "На экране — учебное представление LLVM IR: вызовы __tsan_*\n"
           "расставляет компилятор, а не программист"),
    ("S2", "counter занимает 4 байта, а не 8. Прочерки — содержимое соседних байтов\n"
           "не рассматривается"),
    ("S2", "counter расположен в начале восьмибайтового блока:\n"
           "_Alignas(8) задаёт выравнивание его адреса по границе 8 байт"),
    ("S2", "8 байт памяти → 16 байт Shadow Memory.\n"
           "S0–S3 — записи о доступах к блоку."),
    ("S2", "S0–S3 — пустые записи до первого отслеживаемого обращения.\n"
           "Каждая запись — 4 байта; все четыре относятся к одному блоку"),
    ("S2", "Логические часы (Epoch): оба потока запущены и находятся в эпохе e1.\n"
           "Обычное обращение к памяти не увеличивает эпоху"),
    ("S2", "int next = counter + 1; — T1 вычисляет новое значение,\n"
           "в памяти counter всё ещё 0"),
    ("S2", "__tsan_write4: в свободную запись S0 попадает «T1 e1 W»,\n"
           "0x0F — битовая маска первых четырёх байтов блока"),
    ("S2", "counter = next; — только теперь память обновляется:\n"
           "01 00 00 00 (little-endian: младший байт первым)"),
    ("S2", "T1: counter = 1, epoch = e1. При следующем обычном обращении\n"
           "значение эпохи не увеличивается автоматически"),
    ("S2", "T2 пишет в тот же counter без синхронизации с T1: его запись\n"
           "конфликтует с записью T1 в S0 — сравнение эпох в сцене «Итог»"),
    ("S2", "Дальше каждый поток повторяет запись ещё три раза: S0 хранит последнюю\n"
           "запись об обращении, эпохи T1 и T2 остаются e1"),
    ("S3", "Каждый поток имеет свой Vector Clock — вектор эпох,\n"
           "по одной ячейке на каждый поток"),
    ("S3", "main стартует с эпохи e1: [1 0 0]. T1 и T2 ещё не запущены — прочерки.\n"
           "Строка — чей вектор часов. Столбец — чья эпоха известна потоку"),
    ("S3", "create T1: TSan сохраняет clock main [1 0 0] для нового потока,\n"
           "затем увеличивает эпоху main"),
    ("S3", "T1 начинает с сохранённого вектора main и собственной эпохи e1: [1 1 0]"),
    ("S3", "create T2: TSan сохраняет clock main [2 0 0] для нового потока,\n"
           "затем увеличивает эпоху main"),
    ("S3", "T2 начинает с сохранённого вектора main и собственной эпохи e1: [2 0 1]"),
    ("S3", "Четыре итерации каждого потока: counter растёт,\n"
           "эпохи T1 и T2 при counter++ не меняются"),
    ("S3", "Пример чередования T1 → T2 без потери обновлений. Гонка сохраняется;\n"
           "эпохи при counter++ не меняются."),
    ("S3", "Отсутствие синхронизации приводит к расхождению clock"),
    ("S4", "Happens-Before при create: T1 начинает с сохранённого вектора clock main"),
    ("S4", "Аналогично для T2"),
    ("S4", "Итерация counter++ — обычные чтение и запись: counter растёт,\n"
           "векторные часы потоков не меняются"),
    ("S4", "Четыре итерации каждого потока: часы разошлись,\n"
           "потоки не синхронизированы между собой"),
    ("S4", "join: main ждёт завершения T1. При завершении поток делает release вектора\n"
           "[1, 1, 0] до увеличения своей эпохи"),
    ("S4", "join: max([3, 0, 0], [1, 1, 0]) = [3, 1, 0].\n"
           "Happens-Before: все записи T1 раньше дальнейших действий main"),
    ("S4", "T2 не получает эпоху T1: T2.clock[T1] = 0"),
    ("S4", "join: main ждёт завершения T2. При завершении поток делает release вектора\n"
           "[2, 0, 1] до увеличения своей эпохи"),
    ("S4", "join: max([3, 1, 0], [2, 0, 1]) = [3, 1, 1].\n"
           "Happens-Before: все записи T2 раньше дальнейших действий main"),
    ("S4", "Чтение counter в printf синхронизировано с обоими потоками,\n"
           "но join не устраняет уже возникшую гонку между T1 и T2"),
    ("S4", "Синхронизации между обращениями T1 и T2 к counter нет:\n"
           "pthread_create даёт Happens-Before только от main к потоку"),
    ("S4", "T2.clock[T1] = 0 и T1.clock[T2] = 0: потоки не знают эпохи друг друга"),
    ("S4", "Один join: main ждёт только T1, T2 продолжает работать"),
    ("S4", "join: max([3, 0, 0], [1, 1, 0]) = [3, 1, 0].\n"
           "При завершении T1 делает release вектора до увеличения своей эпохи"),
    ("S4", "T2 не получает эпоху T1: T2.clock[T1] = 0 — обращения T1 и T2 к counter\n"
           "остаются без синхронизации"),
    ("S4", "Два join: main ждёт и T1, и T2 — состояние памяти и часов сброшено"),
    ("S4", "join T1: max([3, 0, 0], [1, 1, 0]) = [3, 1, 0]"),
    ("S4", "join T2: max([3, 1, 0], [2, 0, 1]) = [3, 1, 1].\n"
           "Два join не устраняют уже возникшую гонку между T1 и T2"),
    ("S5", "T2 пишет в counter: TSan сравнивает сохранённую эпоху записи S0 (1)\n"
           "с T2.clock[T1] = 0 — 0 < 1 → отсутствует Happens-Before"),
]


def test_captions_match_the_approved_wording(dry_movie):
    assert dry_movie.captions == APPROVED_CAPTIONS
    assert len(_captions(dry_movie, "S5")) == 1
    assert dry_movie.hides[-3:] == [("S5", _captions(dry_movie, "S4")[-1]), ("S5", None),
                                    ("S5", _captions(dry_movie, "S5")[-1])]
    assert ("S1", "__tsan_read8 — pthread_join читает указатель t1 (8 байт)") in dry_movie.hides
    assert ("S1", "__tsan_read4 — чтение counter перед printf") in dry_movie.hides


def test_clock_band_lists_the_operations_of_each_case(dry_movie):
    assert [(b.section, b.kind, b.heads) for b in dry_movie.bands] == [
        ("S4", "reset", ["create T1", "create T2", "T1:\ncounter++", "T2:\ncounter++"]),
        ("S4", "reset", ["create T1", "create T2", "T1:\ncounter++", "join T1", "T2:\ncounter++"]),
        ("S4", "hide", ["create T1", "create T2", "join T1", "join T2"]),
    ]
    assert all(b.section not in ("S1", "S2", "S3", "S5") for b in dry_movie.bands)
    s4 = _captions(dry_movie, "S4")
    assert s4[10] == "Синхронизации между обращениями T1 и T2 к counter нет:\npthread_create даёт Happens-Before только от main к потоку"
    assert s4[11] == "T2.clock[T1] = 0 и T1.clock[T2] = 0: потоки не знают эпохи друг друга"
    assert s4[12] == "Один join: main ждёт только T1, T2 продолжает работать"
    assert s4[15] == "Два join: main ждёт и T1, и T2 — состояние памяти и часов сброшено"
    assert _captions(dry_movie, "S3")[-1] == "Отсутствие синхронизации приводит к расхождению clock"


def test_all_time_bands_are_big_and_replace_the_strips(dry_movie):
    assert [(b.section, b.kind) for b in dry_movie.bands] == [
        ("S4", "reset"), ("S4", "reset"), ("S4", "hide")]
    assert all(b.big and b.on_strips for b in dry_movie.bands)
    assert all(b.strips_hidden and b.edges_hidden for b in dry_movie.bands)


def test_code_boxes_follow_the_narrated_lines(dry_movie):
    creates = ["pthread_create(&t1, NULL, worker, NULL);",
               "pthread_create(&t2, NULL, worker, NULL);"]
    joins = ["pthread_join(t1, NULL);", "pthread_join(t2, NULL);"]
    seen = _dedup_boxes(dry_movie)
    s1 = [b for b in seen if b.section == "S1"]
    assert [b.line for b in s1] == [
        "void *worker(void *arg) {", "counter++;", "int next = counter + 1;", "__tsan_write4(&counter);",
        "}", "int main(void) {", creates[1], joins[0], joins[1], 'printf("counter=%d\\n", counter);',
    ]
    assert all(b.color == YELLOW and not b.rows and not b.band for b in s1)
    in_band = [b for b in seen if b.section == "S4" and b.band and not b.rows]
    assert [b.line for b in in_band] == [*creates, *creates, joins[0], *creates, *joins]
    assert all(b.color == YELLOW for b in in_band)
    band_rows = [b for b in seen if b.rows and b.band]
    assert [(b.section, b.line, b.last) for b in band_rows] == [
        ("S4", LOOP_FIRST, LOOP_LAST), ("S4", LOOP_FIRST, LOOP_LAST),
    ]
    assert all(b.color == YELLOW for b in band_rows)
    rows = [(b.section, b.line, b.last, b.color) for b in seen if b.rows and not b.band]
    assert rows == [("S4", LOOP_FIRST, LOOP_LAST, YELLOW), ("S5", LOOP_FIRST, LOOP_LAST, YELLOW),
                    ("S5", LOOP_FIRST, LOOP_LAST, RACE_RED)]
    live = [b for b in seen if b.section == "S4" and not b.band and not b.rows]
    assert [b.line for b in live] == [*creates, *joins, 'printf("counter=%d\\n", counter);']
    assert all(b.color == YELLOW for b in live)
    final = [(b.line, b.color) for b in seen if b.section == "S5" and not b.rows]
    assert final == [
        ("__tsan_write4(&counter);", thread_color("T2")), (creates[0], RACE_RED), (creates[1], RACE_RED),
    ]


def test_summary_links_the_formula_epoch_to_the_shadow_cells(dry_movie):
    assert dry_movie.epochs == [("S5", 0, 1, "T1 e1 W")]
    assert dry_movie.snaps["S5"]["shadow"] == ["T1 e1 W", "", "", ""]
    assert dry_movie.snaps["S5"]["value"] == 1
    assert dry_movie.snaps["S5"]["vectors"] == {"main": [3, 0, 0], "T1": [1, 1, 0], "T2": [2, 0, 1]}


def test_live_clocks_follow_each_section(dry_movie):
    snaps = dry_movie.snaps
    idle = {"main": [1, 0, 0], "T1": [0, 0, 0], "T2": [0, 0, 0]}
    live = {"main": [3, 0, 0], "T1": [1, 1, 0], "T2": [2, 0, 1]}
    assert snaps["S1"]["vectors"] == idle and snaps["S2"]["vectors"] == idle
    assert snaps["S1"]["digits"] == snaps["S2"]["digits"] == {who: [] for who in OWNERS}
    assert snaps["S1"]["epochs"] == {"T1": "—", "T2": "—"} and snaps["S2"]["epochs"] is None
    assert snaps["S3"]["vectors"] == live and snaps["S5"]["vectors"] == live
    assert snaps["S4"]["vectors"] == {"main": [3, 1, 1], "T1": [1, 1, 0], "T2": [2, 0, 1]}
    assert snaps["S4"]["vectors"]["T2"][1] == 0 < snaps["S4"]["vectors"]["T1"][1]
    for section in ("S3", "S4", "S5"):
        assert snaps[section]["digits"] == {
            who: [str(v) for v in snaps[section]["vectors"][who]] for who in OWNERS
        }
        assert snaps[section]["band"] is False
    assert all(snaps[s]["band"] is False for s in SEQUENCE_NAMES)
    assert snaps["S1"]["shadow"] == ["", "", "", ""] and snaps["S1"]["value"] == 0
    assert snaps["S2"]["shadow"] == snaps["S3"]["shadow"] == ["T1 e1 W", "", "", ""]
    assert snaps["S2"]["value"] == snaps["S3"]["value"] == 2
    assert snaps["S4"]["shadow"] == ["", "", "", ""] and snaps["S4"]["value"] == 0
    worker = {"main": None, "T1": "worker", "T2": "worker"}
    assert snaps["S1"]["tags"] == snaps["S2"]["tags"] == snaps["S3"]["tags"] == worker
    assert snaps["S4"]["tags"] == {**worker, "T1": PUBLISHED_TAG, "T2": PUBLISHED_TAG}
    assert snaps["S5"]["tags"] == worker


def test_shadow_memory_is_written_only_by_tracked_accesses(dry_movie):
    cells = [e for e in dry_movie.shadow_log if e[1] == "cell"]
    assert cells == [
        ("S2", "cell", 0, "T1", 1, "W", "0x0F"), ("S4", "cell", 0, "T1", 1, "W", "0x0F"),
        ("S4", "cell", 0, "T1", 1, "W", "0x0F"), ("S5", "cell", 0, "T1", 1, "W", "0x0F"),
    ]
    bytes_log = [(e[0], e[2], e[3]) for e in dry_movie.shadow_log if e[1] == "bytes"]
    assert bytes_log == [
        ("S2", 0, 1), ("S2", 1, 2),
        ("S4", 2, 0), *[("S4", a, a + 1) for a in range(0, 8)],
        ("S4", 8, 0), ("S4", 0, 1), ("S4", 1, 2), ("S4", 2, 0),
        ("S5", 0, 1),
    ]
    assert dry_movie.flips == [("S2", "T1", 1), ("S2", "T2", 1)]
    assert dry_movie.tags == [
        ("S4", "strip", "T1", PUBLISHED_TAG), ("S4", "strip", "T2", PUBLISHED_TAG),
        ("S4", "band", "T1", PUBLISHED_TAG), ("S4", "band", "T1", PUBLISHED_TAG),
        ("S4", "band", "T2", PUBLISHED_TAG),
    ]


def test_summary_section_clears_the_last_caption_before_the_replay(dry_movie):
    last = _captions(dry_movie, "S4")[-1]
    assert dry_movie.hides[-3:] == [("S5", last), ("S5", None), ("S5", _captions(dry_movie, "S5")[-1])]
    assert dry_movie.snaps["S5"]["value"] == 1 and dry_movie.snaps["S4"]["value"] == 0
    assert dry_movie.shadow_log[-1] == ("S5", "bytes", 0, 1)


def test_summary_section_hides_the_verdict_caption_before_the_proof_panel(dry_movie):
    verdict = _captions(dry_movie, "S5")[-1]
    assert dry_movie.hides[-1] == ("S5", verdict)
    assert dry_movie.mv.caption.current is None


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
    widgets = Path(clock_widgets.__file__).read_text(encoding="utf-8")
    for gone in ("INTERLEAVING", "_replay_unsynced", "def _lanes", "atomic", "Механизм",
                 "def s1_code", "def s6_", "def s7_", "def s8_", "def s9_", "def s10_",
                 "EventCounter", "def tick", "_band_tick", "_write_shadow", "_tick_shadow",
                 "T1 +1", "квант", "100000", "матриц"):
        assert gone not in source, gone
    assert "\nBAND_ANCHOR =" not in source
    for gone in ("EventCounter", "def tick", "_band_tick", "T1 +1", "квант", "матриц"):
        assert gone not in widgets, gone
    assert source.count("Happens-Before") == 4
    assert "Happens-before" not in source and "race condition" not in source
    for name in ("s6_happens_before", "s7_atomic", "s8_race", "s9_mechanism", "s10_check"):
        assert not hasattr(clock_movie, name), name
    assert not hasattr(clock_widgets, "EventCounter")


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


def test_default_output_is_eighth_variant():
    assert render_v2.DEFAULT_OUT == Path("video/08_Tsan.mp4")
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
