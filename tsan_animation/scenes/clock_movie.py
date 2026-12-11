from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from typing import Callable

from manim import (
    DEFAULT_WAIT_TIME,
    AddTextLetterByLetter,
    Animation,
    Circumscribe,
    FadeIn,
    FadeOut,
    Flash,
    GREEN,
    GrowFromCenter,
    Indicate,
    LaggedStart,
    LEFT,
    ORANGE,
    RIGHT,
    Scene,
    UP,
    VGroup,
    WHITE,
    YELLOW,
)

from ..layout import assert_in_frame, assert_no_overlaps
from ..runner import ExampleRun, RACE_DEMO
from ..theme import GREY_B, MAIN_COLOR, RACE_RED, thread_color
from .clock_widgets import (
    ClockBand,
    ClockModel,
    ClockStrip,
    Caption,
    InstrumentedCode,
    ShadowRow,
    chip,
    edge_label,
    elbow_edge,
    mono,
    term_panel,
)
from .simple_race import counter_line, created_by_lines, report_lines

STRIP_X = 0.6
STRIP_Y = {"main": 0.45, "T1": -0.35, "T2": -1.15}
BAND_ANCHOR = (STRIP_X, -1.62)
FORMULA_Y = -2.75
CAPTION_ANCHOR = (0.5, -3.3)
SHADOW_ANCHOR = (0.5, 2.5)
TITLE_FS = 30
TICK_RT = 0.4
MERGE_RT = 0.45
PACE = 2.0
END_PAUSE = 0.8
TIME_LIMIT = 239.0
OWNERS = ("main", "T1", "T2")
CREATE_X = {"T1": 5.05, "T2": 5.55}
CREATE_DY = {"T1": -0.27, "T2": 0.13}
JOIN_X = {"T1": 0.26, "T2": -0.20}
JOIN_DY = {"T1": -0.10, "T2": 0.0}
JOIN_END_DY = {"T1": -0.11, "T2": 0.11}
JOIN_SIDE = {"T1": "right", "T2": "left"}


@dataclass
class Movie:
    scene: Scene
    run: ExampleRun | None
    checks: bool
    code: InstrumentedCode
    model: ClockModel
    strips: dict
    shadow: ShadowRow
    title: "Title"
    edges: list
    caption: Caption
    band: ClockBand | None = None
    chip: VGroup | None = None


class Title:
    def __init__(self) -> None:
        self.current = None

    def show(self, scene: Scene, text: str) -> None:
        if self.current is not None:
            scene.play(FadeOut(self.current, shift=UP * 0.2), run_time=0.3)
        t = mono(text, TITLE_FS).to_corner(UP + LEFT, buff=0.4)
        scene.play(AddTextLetterByLetter(t, time_per_char=0.05, run_time=0.05 * len(text) + 0.2))
        self.current = t


def make_movie(scene: Scene, run: ExampleRun | None, checks: bool) -> Movie:
    code = InstrumentedCode(RACE_DEMO.read_text().splitlines())
    model = ClockModel(OWNERS, OWNERS)
    strips = {
        "main": ClockStrip("main", model, with_slots=False,
                           anchor=(STRIP_X, STRIP_Y["main"])),
        "T1": ClockStrip("T1", model, tag="worker", with_slots=False,
                         anchor=(STRIP_X, STRIP_Y["T1"])),
        "T2": ClockStrip("T2", model, tag="worker", with_slots=False,
                         anchor=(STRIP_X, STRIP_Y["T2"])),
    }
    shadow = ShadowRow("counter", anchor=SHADOW_ANCHOR)
    return Movie(scene, run, checks, code, model, strips, shadow, Title(), [],
                 Caption(CAPTION_ANCHOR))


def _check(mv: Movie, **named) -> None:
    if not mv.checks:
        return
    named = {k: v for k, v in named.items() if v is not None}
    if mv.chip is not None:
        named["chip"] = mv.chip
    if mv.edges:
        assert_in_frame({**named, "edges": _V(*[m for e in mv.edges for m in e])})
        for k, e in enumerate(mv.edges):
            named[f"edge{k}"] = edge_label(e)
    assert_in_frame(named)
    assert_no_overlaps(named)


def _V(*parts) -> VGroup:
    return VGroup(*[p for p in parts if p is not None])


def _fly(scene: Scene, fly, target, run_time: float = 0.6) -> None:
    scene.add(fly)
    scene.play(fly.animate.move_to(target), run_time=run_time)
    scene.remove(fly)


def _create_edge(mv: Movie, tid: str) -> VGroup:
    return elbow_edge(mv.strips["main"].right_point(CREATE_DY[tid]), CREATE_X[tid],
                      mv.strips[tid].right_point(0.12), color=thread_color(tid))


def _join_edge(mv: Movie, tid: str) -> VGroup:
    return elbow_edge(
        mv.strips[tid].left_point(JOIN_DY[tid]), JOIN_X[tid],
        mv.strips["main"].left_point(JOIN_END_DY[tid]), side=JOIN_SIDE[tid],
        color=thread_color(tid),
    )


def _edge_in(mv: Movie, edge: VGroup) -> list:
    mv.edges.append(edge)
    return [FadeIn(m) for m in edge]


def _merge(scene: Scene, strip: ClockStrip, changes: dict, run_time: float = MERGE_RT) -> None:
    if not changes:
        return
    scene.play(*strip.merge_groups(changes), run_time=run_time)
    scene.play(*strip.set_digit_color_anims(WHITE), run_time=0.3)


def _strip_parts(mv: Movie) -> list:
    return [m for s in mv.strips.values() for m in s.parts()]


def _right_zone(mv: Movie) -> VGroup:
    parts = mv.shadow.memory_parts() + mv.shadow.shadow_parts()
    parts += _strip_parts(mv)
    if mv.band is not None:
        parts += mv.band.parts()
    return _V(*parts)


def _cap(mv: Movie, text: str, color=WHITE, t2c: dict | None = None) -> VGroup:
    return mv.caption.show(mv.scene, text, color, t2c)


def _write_shadow(mv: Movie, who: str, epoch: int, is_write: bool = True) -> None:
    scene, shadow = mv.scene, mv.shadow
    scene.play(*shadow.cell_anims(0, who, epoch, is_write),
               *shadow.cell_anims(1, who, epoch, is_write),
               *shadow.flash_bytes_anims(0, 4, thread_color(who)), run_time=0.45)
    scene.play(*shadow.unflash_bytes_anims(), run_time=0.25)


def _tick_shadow(mv: Movie, who: str, run_time: float = 0.5) -> int:
    strip = mv.strips[who]
    epoch = mv.model.tick(who)
    mv.scene.play(strip.flip_group(who, epoch, strip.color, run_time),
                  *mv.shadow.cell_anims(0, who, epoch), *mv.shadow.cell_anims(1, who, epoch),
                  *mv.shadow.flash_bytes_anims(0, 4, thread_color(who)), run_time=run_time)
    mv.scene.play(*mv.shadow.unflash_bytes_anims(), run_time=0.2)
    return epoch


def _vector(model: ClockModel, who: str) -> str:
    return "[" + " ".join(str(v) for v in model.vector(who)) + "]"


def _reset_clocks(mv: Movie) -> None:
    scene = mv.scene
    mv.caption.hide(scene)
    scene.play(FadeOut(_right_zone(mv)),
               *[FadeOut(m) for e in mv.edges for m in e], run_time=0.6)
    mv.edges.clear()
    mv.model = ClockModel(OWNERS, OWNERS)
    mv.strips = {
        name: ClockStrip(name, mv.model, with_slots=True, with_header=(name == "main"),
                         tag="" if name == "main" else "worker", anchor=(STRIP_X, STRIP_Y[name]))
        for name in OWNERS
    }
    mv.shadow = ShadowRow("counter", anchor=SHADOW_ANCHOR)
    zone = [m for s in mv.strips.values() for m in s.parts()] + mv.shadow.memory_parts()
    scene.play(*[FadeIn(m, shift=RIGHT * 0.2) for m in zone], run_time=0.6)


def _shadow_on(mv: Movie, run_time: float = 0.8) -> None:
    mv.scene.play(*[GrowFromCenter(c) for c in mv.shadow.cells],
                  *[FadeIn(m) for m in mv.shadow.links], run_time=run_time)


def s1_instrumentation(mv: Movie) -> None:
    scene, code = mv.scene, mv.code
    mv.title.show(scene, "Инструментация")
    _cap(mv, "программа на C: два потока одновременно увеличивают общий counter")
    code.type_in(scene)
    tool = chip("clang -fsanitize=thread").next_to(mv.title.current, RIGHT, buff=0.5)
    mv.chip = tool
    _cap(mv, "clang -fsanitize=thread: компилятор вставляет вызовы TSan в программу")
    scene.play(FadeIn(tool, shift=RIGHT * 0.2), run_time=0.5)

    plan = [
        ("void *worker(void *arg) {", ["    __tsan_func_entry(caller_pc);"],
         "__tsan_func_entry: TSan узнаёт о входе потока в функцию"),
        ("for (int i = 0;", ["        __tsan_read4(&counter);", "        __tsan_write4(&counter);"],
         "__tsan_read4 / __tsan_write4: TSan узнаёт о чтении и записи 4 байт counter"),
        ("return NULL;", ["    __tsan_func_exit();"], "__tsan_func_exit: выход из функции worker"),
        ("int main(void) {", ["    __tsan_func_entry(caller_pc);"],
         "в main — те же вставки: TSan узнаёт о входе в main"),
        ("pthread_join(t2, NULL);", ["    __tsan_read4(&counter);"],
         "перед printf — чтение counter: __tsan_read4"),
        ("return 0;", ["    __tsan_func_exit();"], "__tsan_func_exit: выход из main"),
    ]
    for needle, lines, text in plan:
        i = code.find(needle)
        code.highlight(scene, i)
        _cap(mv, text)
        code.insert_after(scene, i, lines)
        scene.wait(0.3)

    bars = code.bars_of({"ins"})
    scene.play(LaggedStart(*[Indicate(b, color=ORANGE, scale_factor=2.4) for b in bars],
                           lag_ratio=0.2), Circumscribe(tool, color=ORANGE, run_time=1.6))
    _cap(mv, "оранжевая полоска слева — строка добавлена компилятором, а не нами")
    code.hide_highlight(scene)
    scene.wait(0.6)
    _check(mv, code=code.group(), title=mv.title.current, caption=_V(*mv.caption.parts()))


def s2_shadow(mv: Movie) -> None:
    scene, code, shadow = mv.scene, mv.code, mv.shadow
    mv.title.show(scene, "shadow memory")
    i = code.find("int counter = 0;")
    code.highlight(scene, i, 4, 11)
    _cap(mv, "память программы: counter занимает 4 байта — 00 00 00 00")
    scene.play(*[FadeIn(m, shift=RIGHT * 0.3) for m in shadow.memory_parts()], run_time=0.6)
    scene.play(*shadow.flash_bytes_anims(0, 4, GREY_B), run_time=0.5)
    _cap(mv, "shadow memory: служебная память TSan — «тень» памяти программы")
    cells = list(shadow.cells)
    others = list(shadow.links)
    scene.play(*[GrowFromCenter(c) for c in cells], *[FadeIn(m) for m in others],
               *shadow.unflash_bytes_anims(), run_time=0.9)
    _cap(mv, "на каждые 8 байт памяти — 4 shadow-ячейки: кто и когда их трогал")
    scene.wait(0.6)
    _cap(mv, "counter занимает байты 0–3 → его тень: ячейки 0 и 1")
    scene.play(Indicate(shadow.cells[0], color=YELLOW), Indicate(shadow.cells[1], color=YELLOW),
               run_time=0.8)

    code.highlight(scene, code.find("__tsan_write4"))
    _cap(mv, "__tsan_write4 от T1: TSan пишет в тень «T1 e1 W»", t2c={"T1": thread_color("T1")})
    _write_shadow(mv, "T1", mv.model.tick("T1"))
    _cap(mv, "T1 — кто трогал, e1 — epoch T1 (счётчик его событий), W — запись")
    scene.wait(0.8)
    _cap(mv, "новая итерация T1 — epoch растёт, ячейка перелистывается: «T1 e2 W»")
    _write_shadow(mv, "T1", mv.model.tick("T1"))
    scene.wait(0.3)
    _write_shadow(mv, "T1", mv.model.tick("T1"))
    _cap(mv, "теперь пишет T2 — ячейка помнит последнее обращение: «T2 e1 W»",
         t2c={"T2": thread_color("T2")})
    _write_shadow(mv, "T2", mv.model.tick("T2"))
    i = code.find("__tsan_read4")
    code.highlight(scene, i)
    _cap(mv, "чтение тоже попадает в тень: R — чтение, «T2 e2 R»")
    _write_shadow(mv, "T2", mv.model.tick("T2"), is_write=False)
    code.hide_highlight(scene)
    scene.wait(0.6)
    _check(mv, code=code.group(), title=mv.title.current, caption=_V(*mv.caption.parts()),
           memory=_V(*shadow.memory_parts()), cells=_V(*shadow.shadow_parts()))


def s3_vector_clock(mv: Movie) -> None:
    scene, code, model = mv.scene, mv.code, mv.model
    mv.title.show(scene, "vector clock")
    main, t1, t2 = mv.strips["main"], mv.strips["T1"], mv.strips["T2"]

    i = code.find("int main(void)")
    code.highlight(scene, i)
    _cap(mv, "у каждого потока — свой vector clock: по одной ячейке на каждый поток")
    scene.play(*[FadeIn(m, shift=RIGHT * 0.3) for m in main.parts()], *main.expand_anims(),
               run_time=0.8)
    scene.play(*main.add_header(), run_time=0.4)
    _cap(mv, "main T1 T2 — сколько событий (тиков) каждого потока видел этот поток")
    scene.wait(0.6)
    _cap(mv, "tick: событие потока — своя ячейка +1, чужие не трогает")
    scene.play(main.tick_group(TICK_RT))
    for tid in ("T1", "T2"):
        i = code.find(f"pthread_create(&{tid.lower()}")
        code.highlight(scene, i)
        strip = mv.strips[tid]
        scene.play(*[FadeIn(m, shift=RIGHT * 0.3) for m in strip.parts()], *strip.expand_anims(),
                   run_time=0.6)
        fly = main.digit_copy("main")
        _fly(scene, fly, strip.slot_center("main"))
        _merge(scene, strip, model.copy_clock(tid, "main"))
    _cap(mv, "create: поток наследует clock родителя — T1 и T2 начинают с [1 0 0]")
    scene.wait(0.6)

    band = ClockBand(model, anchor=BAND_ANCHOR)
    mv.band = band
    scene.play(*band.create_anims(), run_time=0.6)
    _cap(mv, "полоса времени: один столбец = один квант; в нём clock всех потоков")
    scene.play(*band.record_anims({"T1": {"main"}, "T2": {"main"}}, "create", ORANGE), run_time=0.5)

    _cap(mv, "случай 1: синхронизации нет — тики T1 и T2 чередуются по квантам")
    i = code.find("counter++")
    start = code.text(i).index("counter++")
    code.highlight(scene, i, start, start + 9)
    for strip in (t1, t2, t1, t2):
        scene.play(strip.tick_group(TICK_RT),
                   *band.record_anims({strip.owner: {strip.owner}}, f"{strip.owner} +1",
                                      thread_color(strip.owner)), run_time=TICK_RT)
    k = band.last()
    _cap(mv, "чужие ячейки стоят на 0: T2.clock[T1] = 0 и T1.clock[T2] = 0\nпотоки слепы друг к другу")
    scene.play(Indicate(band.cell_digit(k, "T2", "T1"), color=RACE_RED),
               Indicate(band.cell_digit(k, "T1", "T2"), color=RACE_RED),
               Indicate(t2.slot("T1"), color=WHITE), run_time=0.9)
    scene.wait(0.6)

    scene.play(*[s.animate.set_opacity(0.3) for s in _strip_parts(mv)], *band.reset_anims(),
               run_time=0.5)
    m2 = ClockModel(OWNERS, OWNERS)
    band.model = m2
    _cap(mv, "случай 2: одна синхронизация — join")
    m2.tick("main")
    m2.copy_clock("T1", "main")
    m2.copy_clock("T2", "main")
    scene.play(*band.record_anims({"T1": {"main"}, "T2": {"main"}}, "create", ORANGE), run_time=0.5)
    m2.tick("T1")
    scene.play(*band.record_anims({"T1": {"T1"}}, "T1 +1", thread_color("T1")), run_time=0.5)
    m2.tick("T2")
    scene.play(*band.record_anims({"T2": {"T2"}}, "T2 +1", thread_color("T2")), run_time=0.5)
    ch = m2.merge_max("main", "T1")
    scene.play(*band.record_anims({"main": set(ch)}, "join", ORANGE), run_time=0.6)
    _cap(mv, f"join: main ждёт T1 и вбирает его clock: main ← max(main, T1) = {_vector(m2, 'main')}")
    scene.play(Indicate(band.cell_digit(band.last(), "main", "T1"), color=YELLOW), run_time=0.8)
    m2.tick("T2")
    scene.play(*band.record_anims({"T2": {"T2"}}, "T2 +1", thread_color("T2")), run_time=0.5)
    _cap(mv, "T2 продолжает вслепую: T2.clock[T1] = 0 — тик T1 он не видел")
    scene.play(Indicate(band.cell_digit(band.last(), "T2", "T1"), color=RACE_RED), run_time=0.8)
    scene.wait(0.6)

    scene.play(*band.reset_anims(), run_time=0.5)
    m3 = ClockModel(OWNERS, OWNERS)
    band.model = m3
    _cap(mv, "случай 3: несколько синхронизаций — create и два join")
    m3.tick("main")
    m3.copy_clock("T1", "main")
    m3.copy_clock("T2", "main")
    scene.play(*band.record_anims({"T1": {"main"}, "T2": {"main"}}, "create", ORANGE), run_time=0.5)
    m3.tick("T1")
    scene.play(*band.record_anims({"T1": {"T1"}}, "T1 +1", thread_color("T1")), run_time=0.5)
    ch = m3.merge_max("main", "T1")
    scene.play(*band.record_anims({"main": set(ch)}, "join", ORANGE), run_time=0.5)
    m3.tick("T2")
    scene.play(*band.record_anims({"T2": {"T2"}}, "T2 +1", thread_color("T2")), run_time=0.5)
    ch = m3.merge_max("main", "T2")
    scene.play(*band.record_anims({"main": set(ch)}, "join", ORANGE), run_time=0.5)
    _cap(mv, "join ×2: main вбирает clock обоих потоков —\nmain.clock[T1] и main.clock[T2] догнали")
    k = band.last()
    scene.play(Indicate(band.cell_digit(k, "main", "T1"), color=GREEN),
               Indicate(band.cell_digit(k, "main", "T2"), color=GREEN), run_time=0.8)
    scene.wait(0.5)
    scene.play(*band.hide_anims(), *[s.animate.set_opacity(1.0) for s in _strip_parts(mv)],
               run_time=0.6)
    mv.band = None
    _cap(mv, "итог: без синхронизации часы расходятся; join их сводят")
    code.hide_highlight(scene)
    scene.wait(0.6)
    _check(mv, code=code.group(), title=mv.title.current, caption=_V(*mv.caption.parts()),
           zone=_right_zone(mv))


def s4_join(mv: Movie) -> None:
    scene, code, model = mv.scene, mv.code, mv.model
    mv.title.show(scene, "create → join")
    main, t1, t2 = mv.strips["main"], mv.strips["T1"], mv.strips["T2"]

    for tid in ("T1", "T2"):
        i = code.find(f"pthread_create(&{tid.lower()}")
        code.highlight(scene, i)
        strip = mv.strips[tid]
        _cap(mv, f"create: поток {tid} получает копию clock родителя: {tid} ← main",
             t2c={tid: thread_color(tid)})
        scene.play(Circumscribe(strip.slot("main"), color=thread_color(tid)), run_time=0.8)
        scene.play(*_edge_in(mv, _create_edge(mv, tid)), run_time=0.5)
        _cap(mv, f"hb: всё, что main сделал до create, раньше любых действий {tid}")
        scene.wait(0.5)

    i = code.find("counter++")
    start = code.text(i).index("counter++")
    code.highlight(scene, i, start, start + 9)
    _cap(mv, "итерация counter++ = событие потока → tick: своя ячейка +1\nи запись в shadow memory")
    for who in ("T1", "T1", "T2", "T1", "T2", "T1", "T1"):
        _tick_shadow(mv, who)
    _cap(mv, f"T1 накрутил {model.get('T1', 'T1')}, T2 — {model.get('T2', 'T2')}; "
             f"но T2.clock[T1] = {model.get('T2', 'T1')} — потоки друг друга не видят")
    scene.wait(0.6)

    for tid in ("T1", "T2"):
        i = code.find(f"pthread_join({tid.lower()}")
        code.highlight(scene, i)
        strip = mv.strips[tid]
        _cap(mv, f"join: main блокируется и ждёт завершения потока {tid}",
             t2c={tid: thread_color(tid)})
        scene.play(Circumscribe(main.label, color=MAIN_COLOR), run_time=0.8)
        scene.wait(0.4)
        fly = strip.digit_copy(tid)
        _fly(scene, fly, main.slot_center(tid), run_time=0.7)
        _merge(scene, main, model.merge_max("main", tid))
        _cap(mv, f"после join: main ← max(main, {tid}) = {_vector(model, 'main')} — часы перелистываются")
        scene.play(*_edge_in(mv, _join_edge(mv, tid)), run_time=0.5)
        _cap(mv, f"hb {tid} → main: все записи {tid} раньше дальнейших действий main")
        scene.wait(0.5)

    i = code.find("printf")
    start = code.text(i).rindex("counter")
    code.highlight(scene, i, start, start + 7)
    _cap(mv, "printf читает counter после обоих join: записи T1 и T2\nуже «в прошлом» main — гонки нет")
    scene.play(*mv.shadow.flash_bytes_anims(0, 4, GREY_B), run_time=0.5)
    code.hide_highlight(scene)
    scene.play(*mv.shadow.unflash_bytes_anims(), run_time=0.4)
    scene.wait(0.6)
    _check(mv, code=code.group(), title=mv.title.current, caption=_V(*mv.caption.parts()),
           zone=_right_zone(mv))


def s5_check(mv: Movie) -> None:
    scene, code = mv.scene, mv.code
    mv.title.show(scene, "Проверка")
    mv.caption.hide(scene)
    if mv.chip is not None:
        scene.play(FadeOut(mv.chip), run_time=0.4)
        mv.chip = None
    _reset_clocks(mv)
    main, t1, t2 = mv.strips["main"], mv.strips["T1"], mv.strips["T2"]
    model = mv.model

    scene.play(main.tick_group(TICK_RT))
    for tid in ("T1", "T2"):
        strip = mv.strips[tid]
        fly = main.digit_copy("main")
        _fly(scene, fly, strip.slot_center("main"))
        _merge(scene, strip, model.copy_clock(tid, "main"))
        scene.play(*_edge_in(mv, _create_edge(mv, tid)), run_time=0.5)
    _shadow_on(mv)
    for who in ("T1", "T2", "T1", "T1"):
        _tick_shadow(mv, who)
    i = code.find("__tsan_read4")
    code.highlight(scene, i)
    scene.play(Indicate(t2.label, color=thread_color("T2")), run_time=0.5)
    scene.play(*mv.shadow.flash_bytes_anims(0, 4, thread_color("T2")),
               Flash(mv.shadow.cell_box(0), color=thread_color("T2"), flash_radius=0.4),
               run_time=0.6)
    scene.play(*mv.shadow.unflash_bytes_anims(), run_time=0.25)

    seen = model.get("T2", "T1")
    epoch_a = model.get("T1", "T1")
    formula = VGroup(
        mono("T2.clock[T1]", 18, thread_color("T2")),
        mono("=", 18, WHITE),
        mono(str(seen), 18, thread_color("T2")),
        mono("<", 18, RACE_RED),
        mono(f"e{epoch_a}", 18, YELLOW),
    ).arrange(RIGHT, buff=0.12).move_to([STRIP_X, FORMULA_Y, 0.0], aligned_edge=LEFT)
    scene.play(AddTextLetterByLetter(formula, time_per_char=0.03, run_time=0.9))
    scene.play(t2.slot("T1").animate.set_stroke(RACE_RED, 2.5).set_fill(RACE_RED, 0.25),
               Indicate(formula[3], color=RACE_RED), run_time=0.8)
    verdict = mono("→ data race", 18, RACE_RED).move_to(
        [STRIP_X, FORMULA_Y - 0.45, 0.0], aligned_edge=LEFT,
    )
    scene.play(AddTextLetterByLetter(verdict, time_per_char=0.03, run_time=0.7))
    scene.wait(1.0)

    scene.play(FadeOut(formula), FadeOut(verdict), FadeOut(_right_zone(mv)),
               *[FadeOut(m) for e in mv.edges for m in e], run_time=0.6)
    mv.edges.clear()
    code.hide_highlight(scene)

    run = mv.run
    lines = ["$ clang -fsanitize=thread -g race_demo.c && ./a.out"]
    if run is not None:
        lines.append(counter_line(run))
        lines.extend(report_lines(run))
        lines.extend(created_by_lines(run))
        summary = next((ln for ln in run.stderr.splitlines() if ln.startswith("SUMMARY")), None)
        if summary:
            lines.append(summary)
    else:
        lines += ["counter=?", "WARNING: ThreadSanitizer: data race"]
    term = term_panel(lines, font_size=13, colors={0: GREY_B, 2: RACE_RED})
    term.to_edge(RIGHT, buff=0.35).set_y(0.4)
    scene.play(FadeIn(term[0]), FadeIn(term[1][0]), run_time=0.4)
    scene.play(AddTextLetterByLetter(term[1][1], time_per_char=0.03, run_time=0.8))
    scene.play(LaggedStart(
        *[AddTextLetterByLetter(r, time_per_char=0.03, run_time=0.7) for r in term[1][2:]],
        lag_ratio=0.5,
    ))

    for tid in ("T1", "T2"):
        code.highlight(scene, code.find(f"pthread_create(&{tid.lower()}"), color=RACE_RED)
        scene.wait(0.4)
    code.highlight(scene, code.find("counter++"), color=RACE_RED)
    scene.wait(2.0)
    _check(mv, code=code.group(), title=mv.title.current, terminal=term)


SEQUENCES: list[tuple[str, Callable[[Movie], None]]] = [
    ("S1", s1_instrumentation),
    ("S2", s2_shadow),
    ("S3", s3_vector_clock),
    ("S4", s4_join),
    ("S5", s5_check),
]
SEQUENCE_NAMES = [name for name, _ in SEQUENCES]


class Timer:
    def __init__(self) -> None:
        self.total = 0.0
        self.marks: dict[str, float] = {}

    def add(self, dt: float) -> None:
        self.total += float(dt)

    def mark(self, name: str) -> None:
        self.marks[name] = self.total


def _scale(anims, kwargs: dict) -> None:
    if "run_time" in kwargs:
        kwargs["run_time"] *= PACE
        return
    for a in anims:
        if isinstance(a, Animation):
            a.run_time *= PACE
        else:
            a.anim_args["run_time"] = a.anim_args.get("run_time", 1.0) * PACE


@contextmanager
def fast_forward(scene: Scene, timer: Timer | None = None):
    real_play, real_wait = scene.play, scene.wait

    def dry_play(*anims, **kwargs):
        _scale(anims, kwargs)
        scene.compile_animation_data(*anims, **kwargs)
        for anim in scene.animations:
            anim._setup_scene(scene)
            anim.begin()
            anim.finish()
            anim.clean_up_from_scene(scene)
        if timer is not None:
            timer.add(scene.duration)

    def dry_wait(duration=DEFAULT_WAIT_TIME, *args, **kwargs):
        if timer is not None:
            timer.add(duration * PACE)

    scene.play, scene.wait = dry_play, dry_wait
    try:
        yield
    finally:
        scene.play, scene.wait = real_play, real_wait


@contextmanager
def paced(scene: Scene):
    real_play = scene.play

    def slow_play(*anims, **kwargs):
        _scale(anims, kwargs)
        return real_play(*anims, **kwargs)

    scene.play = slow_play
    try:
        yield
    finally:
        scene.play = real_play


def _run(mv: Movie, only: list | None, timer: Timer | None = None) -> None:
    scene = mv.scene
    wanted = set(only) if only else set(SEQUENCE_NAMES)
    reached = False
    for name, fn in SEQUENCES:
        if reached and name not in wanted:
            break
        if name in wanted:
            fn(mv)
            reached = True
        else:
            with fast_forward(scene, timer):
                fn(mv)
        if timer is not None:
            timer.mark(name)
    scene.wait(END_PAUSE)


def measure_movie(run: ExampleRun | None = None, *, checks: bool = True) -> dict:
    scene = Scene()
    mv = make_movie(scene, run, checks)
    timer = Timer()
    with fast_forward(scene, timer):
        _run(mv, None, timer)
    timer.mark("total")
    return dict(timer.marks, total=timer.total)


def play_clock_movie(scene: Scene, run: ExampleRun | None, *, only: list | None = None,
                     checks: bool = True) -> None:
    mv = make_movie(scene, run, checks)
    with paced(scene):
        _run(mv, only)
