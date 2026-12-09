"""Модель vector clock, виджеты и раскладка ролика clock_movie — без рендера, кроме одного смоука."""
from pathlib import Path

import pytest
from manim import ORANGE, Text, VGroup

from tsan_animation.layout import assert_in_frame, assert_no_overlaps
from tsan_animation.runner import RACE_DEMO
from tsan_animation.scenes.clock_movie import (
    BAND_ANCHOR,
    CAPTION_ANCHOR,
    FORMULA_Y,
    OWNERS,
    PACE,
    SEQUENCE_NAMES,
    _lanes,
    play_clock_movie,
)
from tsan_animation.scenes.clock_widgets import (
    BAR_W,
    BAR_X,
    CODE_FS,
    CODE_LEFT,
    CODE_TOP,
    Caption,
    ClockBand,
    ClockModel,
    ClockStrip,
    InstrumentedCode,
    ShadowRow,
    char_advance,
    code_line,
    line_glyphs,
)
from tsan_animation.scenes.syntax import VSCODE, tokenize
import render_v2


class _FakeScene:
    def __init__(self):
        self.added = []
        self.plays = []

    def play(self, *args, **kwargs):
        self.plays.append((args, kwargs))

    def add(self, *mobjects):
        self.added.extend(mobjects)

    def remove(self, *mobjects):
        for m in mobjects:
            if m in self.added:
                self.added.remove(m)


def _model() -> ClockModel:
    return ClockModel(OWNERS, OWNERS + ("atomic",))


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
    assert m.copy_clock("atomic", "T1") == {"T1": (0, 2)}
    assert m.vector("atomic") == (0, 2, 0)
    assert m.copy_clock("atomic", "main") == {"main": (0, 1), "T1": (2, 0)}
    assert m.vector("atomic") == (1, 0, 0)


def test_without_synchronization_clock_does_not_advance():
    m = _model()
    for _ in range(5):
        m.tick("T1")
    m.tick("T2")
    assert m.get("T2", "T1") == 0
    assert m.get("T2", "T1") < m.get("T1", "T1")


def test_atomic_release_acquire_establishes_happens_before():
    m = _model()
    m.tick("main")
    m.copy_clock("T1", "main")
    m.copy_clock("T2", "main")
    for _ in range(3):
        m.tick("T1")
    m.tick("T2")
    assert m.copy_clock("atomic", "T1") == {"main": (0, 1), "T1": (0, 3)}
    assert m.vector("atomic") == (1, 3, 0)
    assert m.merge_max("T2", "atomic") == {"T1": (0, 3)}
    assert m.get("T2", "T1") == m.get("T1", "T1")
    m.tick("T2")
    assert m.get("atomic", "T2") < m.get("T2", "T2")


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
        ("_Atomic int counter = 0;", 12, 19),
        ("        atomic_fetch_add(&counter, 1, memory_order_acq_rel);", 8, 24),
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
    plan = [
        ("void *worker(void *arg) {", ["    __tsan_func_entry(caller_pc);"]),
        ("for (int i = 0;", ["        __tsan_read4(&counter);", "        __tsan_write4(&counter);"]),
        ("return NULL;", ["    __tsan_func_exit();"]),
        ("int main(void) {", ["    __tsan_func_entry(caller_pc);"]),
        ("pthread_join(t2, NULL);", ["    __tsan_read4(&counter);"]),
        ("return 0;", ["    __tsan_func_exit();"]),
    ]
    for needle, lines in plan:
        code.insert_after(scene, code.find(needle), lines)
    assert len(code) == 26
    assert code.kinds.count("ins") == 7
    assert len(code.bars_of({"ins"})) == 7
    assert code.group().height <= 6.5
    assert code.group().width <= 6.9
    assert code.y(0) == CODE_TOP
    assert code.y(25) == pytest.approx(CODE_TOP - 25 * code.pitch)
    assert code.group().get_left()[0] == pytest.approx(BAR_X - BAR_W / 2, abs=0.01)
    assert min(r.get_left()[0] for r in code.rows) == pytest.approx(CODE_LEFT, abs=0.01)
    assert code.group().get_right()[0] <= 0.1
    assert_in_frame({"code": code.group()})
    assert code.find("__tsan_read4") < code.find("__tsan_write4")
    for kind, bar in zip(code.kinds, code.bars):
        assert (bar is None) == (kind == "src")


def test_gutter_bars_follow_rows_through_edits():
    scene = _FakeScene()
    code = InstrumentedCode(RACE_DEMO.read_text().splitlines())
    code.insert_after(scene, 0, ["#include <stdatomic.h>"], kind="atomic")
    code.replace(scene, code.find("int counter = 0;"), "_Atomic int counter = 0;", kind="atomic")
    code.insert_after(scene, code.find("for (int i = 0;"), ["        atomic_fetch_add(&counter, 1);"],
                      kind="atomic")
    code.remove_where(scene, {"atomic"})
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


def test_atomic_block_keeps_instrumentation_and_fits_frame():
    scene = _FakeScene()
    code = InstrumentedCode(RACE_DEMO.read_text().splitlines())
    for needle, lines in [
        ("void *worker(void *arg) {", ["    __tsan_func_entry(caller_pc);"]),
        ("for (int i = 0;", ["        __tsan_read4(&counter);", "        __tsan_write4(&counter);"]),
        ("return NULL;", ["    __tsan_func_exit();"]),
        ("int main(void) {", ["    __tsan_func_entry(caller_pc);"]),
        ("pthread_join(t2, NULL);", ["    __tsan_read4(&counter);"]),
        ("return 0;", ["    __tsan_func_exit();"]),
    ]:
        code.insert_after(scene, code.find(needle), lines)
    code.replace(scene, code.find("int counter = 0;"), "_Atomic int counter = 0;", kind="atomic")
    code.insert_after(scene, code.find("#include <stdio.h>"), ["#include <stdatomic.h>"], kind="atomic")
    i = code.find("for (int i = 0;")
    code.replace(scene, i, "    for (int i = 0; i < 100000; i++) {", kind="atomic")
    code.insert_after(scene, i, ["        atomic_fetch_add(&counter, 1, memory_order_acq_rel);"],
                      kind="atomic")
    code.insert_after(scene, code.find("__tsan_write4"), ["    }"], kind="atomic")
    assert len(code) == 29
    assert code.kinds.count("atomic") == 5
    assert len(code.bars_of({"ins", "atomic"})) == 12
    assert code.group().height <= 6.75
    assert code.group().get_bottom()[1] >= -3.85
    assert code.group().get_right()[0] <= 0.1
    assert code.group().get_left()[0] == pytest.approx(BAR_X - BAR_W / 2, abs=0.01)
    assert min(r.get_left()[0] for r in code.rows) == pytest.approx(CODE_LEFT, abs=0.01)
    assert_in_frame({"code": code.group()})
    assert "counter++" not in "".join(code.texts)
    assert code.texts.count("    }") == 1
    assert code.texts[code.find("__tsan_write4") + 1] == "    }"


def test_race_revert_restores_plain_loop_without_bar():
    scene = _FakeScene()
    code = InstrumentedCode(RACE_DEMO.read_text().splitlines())
    for needle, lines in [
        ("void *worker(void *arg) {", ["    __tsan_func_entry(caller_pc);"]),
        ("for (int i = 0;", ["        __tsan_read4(&counter);", "        __tsan_write4(&counter);"]),
        ("return NULL;", ["    __tsan_func_exit();"]),
        ("int main(void) {", ["    __tsan_func_entry(caller_pc);"]),
        ("pthread_join(t2, NULL);", ["    __tsan_read4(&counter);"]),
        ("return 0;", ["    __tsan_func_exit();"]),
    ]:
        code.insert_after(scene, code.find(needle), lines)
    code.replace(scene, code.find("int counter = 0;"), "_Atomic int counter = 0;", kind="atomic")
    code.insert_after(scene, code.find("#include <stdio.h>"), ["#include <stdatomic.h>"], kind="atomic")
    i = code.find("for (int i = 0;")
    code.replace(scene, i, "    for (int i = 0; i < 100000; i++) {", kind="atomic")
    code.insert_after(scene, i, ["        atomic_fetch_add(&counter, 1, memory_order_acq_rel);"],
                      kind="atomic")
    code.insert_after(scene, code.find("__tsan_write4"), ["    }"], kind="atomic")
    code.replace(scene, code.find("_Atomic int counter = 0;"), "int counter = 0;")
    code.remove_where(scene, {"atomic"})
    code._place_all()
    code.insert_after(scene, code.find("__tsan_read4") - 1,
                      ["    for (int i = 0; i < 100000; i++) counter++;"], kind="src")
    assert len(code) == 26
    assert set(code.kinds) == {"src", "ins"}
    assert len(code.bars_of({"ins"})) == 7
    loop = code.rows[code.find("counter++")]
    assert code.bars[code.find("counter++")] is None
    assert loop.get_center()[1] == pytest.approx(code.y(code.find("counter++")))
    assert code.group().height <= 6.5


def test_strips_share_slot_grid_and_stay_in_frame():
    m = _model()
    ys = {"main": 0.45, "T1": -0.35, "T2": -1.15, "atomic": -2.1}
    strips = {
        name: ClockStrip(name, m, with_header=(name == "main"),
                         **({"tag": "worker"} if name in ("T1", "T2") else {}),
                         **({"color": ORANGE} if name == "atomic" else {}),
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
        for k, s in strips.items() if k != "atomic"
    })
    named["header"] = strips["main"].header
    assert_in_frame(named)
    assert_no_overlaps(named)
    assert strips["main"].header.get_top()[1] < shadow.cells.get_bottom()[1]
    named = {"T2": VGroup(*strips["T2"].parts()), "atomic": VGroup(*strips["atomic"].parts())}
    assert_no_overlaps(named)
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
    assert len(shadow.bytes) == 8
    assert len(shadow.cells) == 4
    pair_w = 2 * shadow.bytes[0].width + shadow.gap
    for cell in shadow.cells:
        assert cell.width == pytest.approx(pair_w, abs=0.05)
    assert shadow.cells.get_left()[0] == pytest.approx(shadow.bytes.get_left()[0], abs=0.05)
    assert shadow.cells.get_right()[0] == pytest.approx(shadow.bytes.get_right()[0], abs=0.05)
    assert_in_frame({"bytes": shadow.bytes, "cells": shadow.cells, "title": shadow.title})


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


def test_interleaving_lanes_fit_between_strips_and_caption():
    lanes, boxes, counter = _lanes()
    t2 = ClockStrip("T2", _model(), tag="worker", anchor=(0.6, -1.15))
    named = {"lanes": lanes, "counter": counter, "T2": VGroup(*t2.parts())}
    assert_in_frame(named)
    assert_no_overlaps(named)
    assert lanes.get_bottom()[1] > -3.1
    assert counter.get_right()[0] <= 7.0
    assert set(boxes) == {"T1", "T2"}
    assert [b[1][1].text for b in boxes["T1"]] == ["read5", "+1", "write6"]
    assert [b[1][0].text for b in boxes["T1"]] == ["1", "3", "5"]
    assert [b[1][0].text for b in boxes["T2"]] == ["2", "4", "6"]
    assert counter[2].text == "5"


def test_sequence_names():
    assert SEQUENCE_NAMES == ["S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8", "S9", "S10"]


def test_fast_forward_applies_animations_without_renderer(tmp_path):
    from manim import Circle, FadeIn, FadeOut, Scene, tempconfig

    from tsan_animation.scenes.clock_movie import fast_forward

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


def test_paced_slows_play_and_wait_by_pace():
    from manim import Circle, FadeIn, RIGHT

    from tsan_animation.scenes.clock_movie import paced

    scene = _FakeScene()
    scene.wait = lambda duration: duration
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
        assert scene.wait(0.3) == 0.6
        assert scene.wait() == 2.0
    assert scene.play == real_play
    assert scene.wait == real_wait
    assert PACE == 2.0


def test_shadow_cell_updates_replace_text_without_layering(tmp_path):
    from manim import Scene, tempconfig

    from tsan_animation.scenes.clock_movie import fast_forward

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


def test_full_movie_dry_run_keeps_layout(tmp_path):
    from manim import Scene, tempconfig

    from tsan_animation.scenes.clock_movie import fast_forward

    with tempconfig({"media_dir": str(tmp_path), "progress_bar": "none"}):
        scene = Scene()
        with fast_forward(scene):
            play_clock_movie(scene, None, checks=True)
        assert scene.renderer.num_plays == 0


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
        render_v2.main(["--only", "S11"])
    with pytest.raises(SystemExit):
        render_v2.main(["--only", "S1,S11"])


def test_default_output_is_second_variant():
    assert render_v2.DEFAULT_OUT == Path("video/02_Tsan.mp4")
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
    code.replace(scene, 0, "_Atomic int counter = 0;", kind="atomic")
    assert code.texts == ["_Atomic int counter = 0;"]
    assert code.kinds == ["atomic"]
    assert code.rows[0].chars[0].fill_opacity == 0
    assert code.rows[0] in scene.added
    assert code.bars[0] is not None
