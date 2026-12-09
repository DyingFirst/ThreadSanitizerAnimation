from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Callable

from manim import (
    DEFAULT_WAIT_TIME,
    AddTextLetterByLetter,
    Animation,
    Circumscribe,
    DOWN,
    FadeIn,
    FadeOut,
    Flash,
    GREEN,
    GREY_A,
    GrowFromCenter,
    Indicate,
    LaggedStart,
    LEFT,
    ORANGE,
    RIGHT,
    Rectangle,
    RoundedRectangle,
    Scene,
    Text,
    UL,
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
    hb_edge,
    mono,
    term_panel,
)
from .simple_race import counter_line, created_by_lines, report_lines

STRIP_X = 0.6
STRIP_Y = {"main": 0.45, "T1": -0.35, "T2": -1.15, "sync": -2.1}
BAND_ANCHOR = (STRIP_X, -1.62)
FORMULA_Y = -2.75
CAPTION_ANCHOR = (0.5, -3.3)
SHADOW_ANCHOR = (0.5, 2.5)
TITLE_FS = 30
TICK_RT = 0.4
MERGE_RT = 0.45
PACE = 2.0
OWNERS = ("main", "T1", "T2")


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
    sync: ClockStrip | None = None
    chip: VGroup | None = None
    extras: list = field(default_factory=list)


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
    model = ClockModel(OWNERS, OWNERS + ("atomic",))
    strips = {
        "main": ClockStrip("main", model, with_slots=False, with_header=True,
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
    assert_in_frame(named)
    assert_no_overlaps(named)


def _V(*parts) -> VGroup:
    return VGroup(*[p for p in parts if p is not None])


def _fly(scene: Scene, fly, target, run_time: float = 0.6) -> None:
    scene.add(fly)
    scene.play(fly.animate.move_to(target), run_time=run_time)
    scene.remove(fly)


def _create_edge(main, strip, k: int) -> VGroup:
    return hb_edge(main.right_point(), strip.right_point(), label="hb",
                   label_at="start" if k == 0 else "end", label_above=(k == 0))


def _join_edge(strip, main, k: int) -> VGroup:
    if k == 0:
        return hb_edge(strip.right_point(), main.right_point(), label="hb", arc_dx=0.35,
                       label_at="end", label_above=True, label_dx=0.2)
    return hb_edge(strip.right_point(), main.right_point(), label="hb", arc_dx=0.35, label_dx=0.25)


def _fade_out_edges(mv: Movie) -> None:
    if mv.edges:
        mv.scene.play(*[FadeOut(m) for e in mv.edges for m in e], run_time=0.4)
        mv.edges.clear()


def _sync_label(scene: Scene, badge: ClockStrip, text: str) -> None:
    label = mono(text, 13, ORANGE).next_to(badge.label_block, UP, buff=0.18)
    label.align_to(badge.label_block, LEFT)
    scene.play(FadeIn(label, shift=UP * 0.1), run_time=0.3)
    scene.play(FadeOut(label, shift=UP * 0.1), run_time=0.3)


def _merge(scene: Scene, strip: ClockStrip, changes: dict, run_time: float = MERGE_RT) -> None:
    if not changes:
        return
    scene.play(*strip.merge_groups(changes), run_time=run_time)
    scene.play(*strip.set_digit_color_anims(WHITE), run_time=0.3)


def _release(scene: Scene, frm: ClockStrip, badge: ClockStrip, changes: dict, label: str) -> None:
    flies = [frm.digit_copy(c) for c in changes]
    for fly in flies:
        scene.add(fly)
    if flies:
        scene.play(*[f.animate.move_to(badge.slot_center(c)) for f, c in zip(flies, changes)],
                   run_time=0.6)
    for fly in flies:
        scene.remove(fly)
    _merge(scene, badge, changes)
    _sync_label(scene, badge, label)


def _acquire(scene: Scene, badge: ClockStrip, to: ClockStrip, changes: dict, label: str) -> None:
    comps = list(to.model.components)
    flies = [badge.digit_copy(c) for c in comps]
    for fly in flies:
        scene.add(fly)
    scene.play(*[f.animate.move_to(to.slot_center(c)) for f, c in zip(flies, comps)],
               run_time=0.6)
    for fly in flies:
        scene.remove(fly)
    _merge(scene, to, changes)
    _sync_label(scene, badge, label)


def _strip_parts(mv: Movie) -> list:
    return [m for s in mv.strips.values() for m in s.parts()]


def _right_zone(mv: Movie, with_shadow: bool = True, with_caption: bool = True) -> VGroup:
    parts = []
    if with_shadow:
        parts += mv.shadow.memory_parts() + mv.shadow.shadow_parts()
    parts += _strip_parts(mv)
    if mv.sync is not None:
        parts += mv.sync.parts()
    if mv.band is not None:
        parts += mv.band.parts()
    parts += mv.extras
    if with_caption:
        parts += mv.caption.parts()
    return _V(*parts)


def _cap(mv: Movie, text: str, color=WHITE, t2c: dict | None = None) -> VGroup:
    return mv.caption.show(mv.scene, text, color, t2c)


def _say(mv: Movie, i: int, text: str, start: int = 0, end: int | None = None,
         color=YELLOW, t2c: dict | None = None) -> None:
    mv.code.highlight(mv.scene, i, start, end, color)
    _cap(mv, text, t2c=t2c)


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


def _formula(mv: Movie, parts: list, y: float = FORMULA_Y, font_size: int = 16,
             keep: bool = True) -> VGroup:
    f = VGroup(*[mono(t, font_size, color=c) for t, c in parts])
    f.arrange(RIGHT, buff=0.1).move_to([STRIP_X, y, 0.0], aligned_edge=LEFT)
    mv.scene.play(AddTextLetterByLetter(f, time_per_char=0.02, run_time=0.8))
    if keep:
        mv.extras.append(f)
    return f


def _drop(mv: Movie, m, run_time: float = 0.4) -> None:
    mv.scene.play(FadeOut(m), run_time=run_time)
    if m in mv.extras:
        mv.extras.remove(m)


def _drop_extras(mv: Movie, run_time: float = 0.5) -> None:
    if mv.extras:
        mv.scene.play(*[FadeOut(m) for m in mv.extras], run_time=run_time)
        mv.extras.clear()


def _vector(model: ClockModel, who: str) -> str:
    return "[" + " ".join(str(v) for v in model.vector(who)) + "]"


def _reset_clocks(mv: Movie) -> None:
    scene = mv.scene
    _drop_extras(mv)
    mv.caption.hide(scene)
    scene.play(FadeOut(_right_zone(mv, with_caption=False)),
               *[FadeOut(m) for e in mv.edges for m in e], run_time=0.6)
    mv.sync = None
    mv.edges.clear()
    mv.model = ClockModel(OWNERS, OWNERS + ("atomic",))
    mv.strips = {
        name: ClockStrip(name, mv.model, with_slots=True, with_header=(name == "main"),
                         tag="" if name == "main" else "worker", anchor=(STRIP_X, STRIP_Y[name]))
        for name in OWNERS
    }
    mv.shadow = ShadowRow("counter", anchor=SHADOW_ANCHOR)
    zone = [m for s in mv.strips.values() for m in s.parts()] + mv.shadow.memory_parts()
    scene.play(*[FadeIn(m, shift=RIGHT * 0.2) for m in zone], run_time=0.6)


def _replay_unsynced(mv: Movie, order: tuple) -> None:
    scene = mv.scene
    scene.play(FadeOut(_right_zone(mv, with_caption=False)), run_time=0.6)
    mv.sync, mv.band = None, None
    mv.extras.clear()
    model = ClockModel(OWNERS, OWNERS + ("atomic",))
    model.tick("main")
    for tid in ("T1", "T2"):
        model.copy_clock(tid, "main")
    for who in order:
        model.tick(who)
    mv.model = model
    mv.strips = {
        name: ClockStrip(name, model, with_slots=True, with_header=(name == "main"),
                         tag="" if name == "main" else "worker", anchor=(STRIP_X, STRIP_Y[name]))
        for name in OWNERS
    }
    mv.shadow = ShadowRow("counter", anchor=SHADOW_ANCHOR)
    for cell in (0, 1):
        anim = mv.shadow.cell_anims(cell, who, model.get(who, who))[0]
        anim.begin()
        anim.finish()
    zone = [m for s in mv.strips.values() for m in s.parts()]
    zone += mv.shadow.memory_parts() + mv.shadow.shadow_parts()
    scene.play(*[FadeIn(m, shift=RIGHT * 0.2) for m in zone], run_time=0.6)


def _shadow_on(mv: Movie, run_time: float = 0.8) -> None:
    mv.scene.play(*[GrowFromCenter(c) for c in mv.shadow.cells],
                  *[FadeIn(m) for m in mv.shadow.links], run_time=run_time)


def s1_code(mv: Movie) -> None:
    scene, code = mv.scene, mv.code
    mv.title.show(scene, "Код")
    code.type_in(scene)
    _cap(mv, "программа на C: два потока одновременно увеличивают общий counter")

    i = code.find("int counter = 0;")
    code.highlight(scene, i, 4, 11)
    _cap(mv, "counter — общая переменная: её читают и пишут оба потока")
    fly = code.copy_span(i, 4, 11, YELLOW)
    scene.add(fly)
    mem = [m for m in mv.shadow.memory_parts() if m is not mv.shadow.title]
    scene.play(fly.animate.scale(17 / code.font_size).move_to(mv.shadow.title),
               *[FadeIn(m, shift=RIGHT * 0.3) for m in mem], run_time=0.8)
    scene.remove(fly)
    scene.add(mv.shadow.title)
    scene.play(*mv.shadow.flash_bytes_anims(0, 4, GREY_B), run_time=0.5)
    _cap(mv, "int — 4 байта памяти; значение 0 — в байтах 00 00 00 00")
    scene.play(*mv.shadow.unflash_bytes_anims(), run_time=0.4)

    _say(mv, code.find("void *worker"), "worker — функция, которую будет выполнять каждый поток")
    i = code.find("for (int i")
    code.highlight(scene, i)
    _cap(mv, "цикл: 100000 раз выполнить counter++")
    i = code.find("counter++")
    start = code.text(i).index("counter++")
    code.highlight(scene, i, start, start + 9)
    _cap(mv, "counter++ = прочитать counter → прибавить 1 → записать обратно")

    i = code.find("int main(void)")
    code.highlight(scene, i)
    main = mv.strips["main"]
    _cap(mv, "main — главный поток программы; с него всё начинается")
    scene.play(*[FadeIn(m, shift=RIGHT * 0.3) for m in main.parts()], run_time=0.6)
    _say(mv, code.find("pthread_t t1, t2;"), "t1, t2 — идентификаторы (номера) будущих потоков")

    for tid in ("T1", "T2"):
        i = code.find(f"pthread_create(&{tid.lower()}")
        code.highlight(scene, i)
        strip = mv.strips[tid]
        _cap(mv, f"pthread_create: стартует поток {tid} и выполняет в нём worker",
             t2c={tid: thread_color(tid)})
        scene.play(*[FadeIn(m, shift=RIGHT * 0.3) for m in strip.parts() if m is not strip.tag],
                   run_time=0.5)
        s = code.text(i).index("worker")
        fly = code.copy_span(i, s, s + 6)
        scene.add(fly)
        strip.set_tag(scene, fly, run_time=0.8)

    for tid in ("T1", "T2"):
        i = code.find(f"pthread_join({tid.lower()}")
        code.highlight(scene, i)
        _cap(mv, f"pthread_join: main ждёт, пока поток {tid} закончит работу",
             t2c={tid: thread_color(tid)})
        edge = hb_edge(mv.strips[tid].right_point(), main.right_point(), label="join")
        scene.play(*[FadeIn(m) for m in edge], run_time=0.5)
        mv.edges.append(edge)

    i = code.find("printf")
    start = code.text(i).rindex("counter")
    code.highlight(scene, i, start, start + 7)
    _cap(mv, "printf: main читает counter — результат работы двух потоков")
    scene.play(*mv.shadow.flash_bytes_anims(0, 4, GREY_B), run_time=0.5)
    _say(mv, code.find("return 0;"), "return 0: конец main")
    code.hide_highlight(scene)
    scene.play(*mv.shadow.unflash_bytes_anims(), run_time=0.4)
    scene.wait(0.5)
    _check(mv, code=code.group(), title=mv.title.current, caption=_V(*mv.caption.parts()),
           memory=_V(*mv.shadow.memory_parts()), main=_V(*main.parts()),
           T1=_V(*mv.strips["T1"].parts()), T2=_V(*mv.strips["T2"].parts()))


def s2_instrumentation(mv: Movie) -> None:
    scene, code = mv.scene, mv.code
    mv.title.show(scene, "Инструментация")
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
    _check(mv, code=code.group(), title=mv.title.current, caption=_V(*mv.caption.parts()),
           memory=_V(*mv.shadow.memory_parts()), main=_V(*mv.strips["main"].parts()),
           T1=_V(*mv.strips["T1"].parts()), T2=_V(*mv.strips["T2"].parts()))


def s3_shadow(mv: Movie) -> None:
    scene, code, shadow = mv.scene, mv.code, mv.shadow
    mv.title.show(scene, "shadow memory")
    _fade_out_edges(mv)
    _cap(mv, "shadow memory: служебная память TSan — «тень» памяти программы")
    i = code.find("__tsan_write4")
    code.highlight(scene, i)
    cells = list(shadow.cells)
    others = list(shadow.links)
    scene.play(*[GrowFromCenter(c) for c in cells], *[FadeIn(m) for m in others], run_time=0.9)
    _cap(mv, "на каждые 8 байт памяти — 4 shadow-ячейки: кто и когда их трогал")
    scene.wait(0.6)
    _cap(mv, "counter занимает байты 0–3 → его тень: ячейки 0 и 1")
    scene.play(Indicate(shadow.cells[0], color=YELLOW), Indicate(shadow.cells[1], color=YELLOW),
               run_time=0.8)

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
           zone=_V(*_strip_parts(mv)), memory=_V(*shadow.memory_parts()),
           cells=_V(*shadow.shadow_parts()))


def s4_vector_clock(mv: Movie) -> None:
    scene, code, model = mv.scene, mv.code, mv.model
    mv.title.show(scene, "vector clock")
    main, t1, t2 = mv.strips["main"], mv.strips["T1"], mv.strips["T2"]

    i = code.find("int main(void)")
    code.highlight(scene, i)
    _cap(mv, "у каждого потока — свой vector clock: по одной ячейке на каждый поток")
    scene.play(*main.expand_anims(), run_time=0.8)
    scene.play(*main.add_header(), run_time=0.4)
    _cap(mv, "main T1 T2 — сколько событий (тиков) каждого потока видел этот поток")
    scene.wait(0.6)
    _cap(mv, "tick: событие потока — своя ячейка +1, чужие не трогает")
    scene.play(main.tick_group(TICK_RT))
    for tid in ("T1", "T2"):
        i = code.find(f"pthread_create(&{tid.lower()}")
        code.highlight(scene, i)
        strip = mv.strips[tid]
        scene.play(*strip.expand_anims(), run_time=0.6)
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
    m2 = ClockModel(OWNERS, OWNERS + ("atomic",))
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
    m3 = ClockModel(OWNERS, OWNERS + ("atomic",))
    band.model = m3
    _cap(mv, "случай 3: несколько синхронизаций — create, join, atomic")
    m3.tick("main")
    m3.copy_clock("T1", "main")
    m3.copy_clock("T2", "main")
    scene.play(*band.record_anims({"T1": {"main"}, "T2": {"main"}}, "create", ORANGE), run_time=0.5)
    m3.tick("T1")
    scene.play(*band.record_anims({"T1": {"T1"}}, "T1 +1", thread_color("T1")), run_time=0.5)
    ch = m3.merge_max("main", "T1")
    scene.play(*band.record_anims({"main": set(ch)}, "join", ORANGE), run_time=0.5)
    m3.copy_clock("atomic", "T1")
    ch = m3.merge_max("T2", "atomic")
    scene.play(*band.record_anims({"T2": set(ch)}, "atomic", ORANGE), run_time=0.5)
    _cap(mv, "atomic: T1 оставляет clock в атомике (release), T2 забирает его (acquire)")
    m3.tick("T2")
    scene.play(*band.record_anims({"T2": {"T2"}}, "T2 +1", thread_color("T2")), run_time=0.5)
    _cap(mv, "после нескольких синхронизаций часы сходятся: T2.clock[T1] догнал T1")
    scene.play(Indicate(band.cell_digit(band.last(), "T2", "T1"), color=GREEN), run_time=0.8)
    scene.wait(0.5)
    scene.play(*band.hide_anims(), *[s.animate.set_opacity(1.0) for s in _strip_parts(mv)],
               run_time=0.6)
    mv.band = None
    _cap(mv, "итог: без синхронизации часы расходятся; join и atomic их сводят")
    code.hide_highlight(scene)
    scene.wait(0.6)
    _check(mv, code=code.group(), title=mv.title.current, caption=_V(*mv.caption.parts()),
           zone=_right_zone(mv, with_caption=False))


def s5_join(mv: Movie) -> None:
    scene, code, model = mv.scene, mv.code, mv.model
    mv.title.show(scene, "create → join")
    main, t1, t2 = mv.strips["main"], mv.strips["T1"], mv.strips["T2"]

    for k, tid in enumerate(("T1", "T2")):
        i = code.find(f"pthread_create(&{tid.lower()}")
        code.highlight(scene, i)
        strip = mv.strips[tid]
        _cap(mv, f"create: поток {tid} получает копию clock родителя: {tid} ← main",
             t2c={tid: thread_color(tid)})
        scene.play(Circumscribe(strip.slot("main"), color=thread_color(tid)), run_time=0.8)
        edge = _create_edge(main, strip, k)
        scene.play(*[FadeIn(m) for m in edge], run_time=0.5)
        mv.edges.append(edge)
        _cap(mv, f"happens-before: всё, что main сделал до create, раньше любых действий {tid}")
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

    for k, tid in enumerate(("T1", "T2")):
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
        edge = _join_edge(strip, main, k)
        scene.play(*[FadeIn(m) for m in edge], run_time=0.5)
        mv.edges.append(edge)
        _cap(mv, f"happens-before {tid} → main: все записи {tid} раньше дальнейших действий main")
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
           zone=_right_zone(mv, with_caption=False))


def s6_happens_before(mv: Movie) -> None:
    scene, code, model = mv.scene, mv.code, mv.model
    mv.title.show(scene, "happens-before")
    main, t1, t2 = mv.strips["main"], mv.strips["T1"], mv.strips["T2"]
    _cap(mv, "happens-before (hb): A hb B — A выполняется раньше B\nв любом запуске программы, при любом чередовании потоков")
    scene.wait(1.0)

    epoch_a = model.get("T1", "T1")
    _cap(mv, "A — запись counter в потоке T1 (итерация counter++)", t2c={"T1": thread_color("T1")})
    i = code.find("counter++")
    start = code.text(i).index("counter++")
    code.highlight(scene, i, start, start + 9, color=thread_color("T1"))
    scene.play(Indicate(t1.label, color=thread_color("T1")),
               Indicate(mv.shadow.cell_box(0), color=thread_color("T1")), run_time=0.9)
    i = code.find("printf")
    start = code.text(i).rindex("counter")
    code.highlight(scene, i, start, start + 7, color=MAIN_COLOR)
    _cap(mv, "B — чтение counter в main (printf)")
    scene.play(Indicate(main.label, color=WHITE), run_time=0.9)
    path = [e for e in mv.edges
            if abs(e[0].get_start()[1] - t1.right_point()[1]) < 1e-6
            and e[0].get_end()[1] > e[0].get_start()[1]]
    _cap(mv, "между A и B есть путь по стрелкам: A → join → main → B, значит A hb B")
    scene.play(*[Indicate(m, color=GREEN) for e in path for m in e], run_time=1.0)

    _cap(mv, "C — запись counter в потоке T2 (та же строка counter++)",
         t2c={"T2": thread_color("T2")})
    scene.play(Indicate(t2.label, color=thread_color("T2")), run_time=0.9)
    _cap(mv, "а между T1 и T2 нет ни create, ни join, ни atomic — нет стрелок и нет hb")
    scene.wait(0.8)
    _cap(mv, "hb дают только синхронизации: create, join, atomic (release → acquire)")
    scene.wait(0.6)

    _cap(mv, "TSan проверяет hb по clock, без графов:\nA hb B ⇔ A.epoch ≤ B.clock[A.thread]")
    f = _formula(mv, [("A: e" + str(epoch_a), YELLOW), ("≤", WHITE),
                      (f"main.clock[T1] = {model.get('main', 'T1')}", MAIN_COLOR),
                      ("→ hb ✓", GREEN)])
    scene.play(Indicate(main.slot("T1"), color=GREEN), run_time=0.8)
    scene.wait(0.4)
    _drop(mv, f)
    f = _formula(mv, [(f"C: T2.clock[T1] = {model.get('T2', 'T1')}", thread_color("T2")),
                      ("<", WHITE), (f"e{epoch_a}", YELLOW), ("→ hb нет", RACE_RED)])
    scene.play(Indicate(t2.slot("T1"), color=RACE_RED), run_time=0.8)
    _cap(mv, "два обращения к одной памяти без hb — это data race; все условия — далее",
         color=RACE_RED)
    scene.wait(0.8)
    code.hide_highlight(scene)
    _check(mv, code=code.group(), title=mv.title.current, caption=_V(*mv.caption.parts()),
           zone=_right_zone(mv, with_caption=False))


def s7_atomic(mv: Movie) -> None:
    scene, code, model = mv.scene, mv.code, mv.model
    mv.title.show(scene, "atomic")
    _fade_out_edges(mv)
    _drop_extras(mv)
    t1, t2 = mv.strips["T1"], mv.strips["T2"]

    i = code.find("int counter = 0;")
    code.highlight(scene, i)
    _cap(mv, "_Atomic: все операции с counter становятся атомарными — неделимыми")
    code.replace(scene, i, "_Atomic int counter = 0;", kind="atomic")
    i = code.find("#include <stdio.h>")
    code.highlight(scene, i)
    _cap(mv, "#include <stdatomic.h>: атомарные типы и функции")
    code.insert_after(scene, i, ["#include <stdatomic.h>"], kind="atomic")
    i = code.find("for (int i = 0;")
    code.highlight(scene, i)
    _cap(mv, "counter++ заменяем на atomic_fetch_add: read-modify-write одним действием")
    code.replace(scene, i, "    for (int i = 0; i < 100000; i++) {", kind="atomic")
    code.insert_after(scene, i, ["        atomic_fetch_add(&counter, 1, memory_order_acq_rel);"],
                      kind="atomic")
    code.insert_after(scene, code.find("__tsan_write4"), ["    }"], kind="atomic")
    i = code.find("memory_order_acq_rel")
    start = code.text(i).index("memory_order_acq_rel")
    code.highlight(scene, i, start, start + len("memory_order_acq_rel"))
    _cap(mv, "memory_order_acq_rel = release (отдаём свой clock)\n+ acquire (забираем чужой)")
    scene.wait(0.8)

    badge = ClockStrip("atomic", model, color=ORANGE, font_size=20, anchor=(STRIP_X, STRIP_Y["sync"]))
    mv.sync = badge
    _cap(mv, "у atomic-объекта — свой vector clock (оранжевая строка)")
    scene.play(*[FadeIn(m, shift=UP * 0.3) for m in badge.parts()], run_time=0.6)

    i = code.find("atomic_fetch_add")
    code.highlight(scene, i, 8, 24)
    _cap(mv, "release: T1 копирует свой clock в atomic")
    scene.play(Indicate(t1.label, color=thread_color("T1")), run_time=0.5)
    _release(scene, t1, badge, model.copy_clock("atomic", "T1"), "release")
    _cap(mv, "acquire: T2 вбирает max(свой clock, atomic) — часы перелистываются")
    _acquire(scene, badge, t2, model.merge_max("T2", "atomic"), "acquire")
    edge = hb_edge(t1.right_point(), t2.right_point(), label="hb")
    scene.play(*[FadeIn(m) for m in edge], run_time=0.5)
    mv.edges.append(edge)
    seen = model.get("T2", "T1")
    _formula(mv, [(f"T2.clock[T1] = {seen}", thread_color("T2")), ("≥", WHITE),
                  (f"e{seen}", YELLOW), ("→ hb: T1 → T2", GREEN)])
    scene.play(Indicate(t2.slot("T1"), color=GREEN), run_time=0.8)
    _cap(mv, "T2 видел запись T1: обращения упорядочены → гонки нет")
    _cap(mv, "итерация T2: tick и запись в shadow — теперь после T1 (hb)")
    _tick_shadow(mv, "T2")
    code.hide_highlight(scene)
    scene.wait(0.6)
    _check(mv, code=code.group(), title=mv.title.current, caption=_V(*mv.caption.parts()),
           zone=_right_zone(mv, with_caption=False))


INTERLEAVING = [("T1", 0), ("T2", 0), ("T1", 1), ("T2", 1), ("T1", 2), ("T2", 2)]


def _lanes():
    boxes: dict = {}
    lanes = VGroup()
    steps = ["read 5", "+1", "write 6"]
    numbers = {pair: n for n, pair in enumerate(INTERLEAVING, start=1)}
    for r, who in enumerate(("T1", "T2")):
        y = BAND_ANCHOR[1] - 0.22 - r * 0.5
        label = mono(who, 15, color=thread_color(who)).move_to([STRIP_X, y, 0.0], aligned_edge=LEFT)
        row = VGroup()
        for k, t in enumerate(steps):
            rect = RoundedRectangle(width=1.25, height=0.34, corner_radius=0.06)
            rect.set_stroke(GREY_B, 1.2).set_fill("#101820", 1.0)
            inner = VGroup(mono(str(numbers[(who, k)]), 11, GREY_A), mono(t, 12))
            row.add(VGroup(rect, inner.arrange(RIGHT, buff=0.1).move_to(rect)))
        row.arrange(RIGHT, buff=0.12).next_to(label, RIGHT, buff=0.3)
        boxes[who] = row
        lanes.add(VGroup(label, row))
    frame = Rectangle(width=0.95, height=0.84).set_stroke(GREY_B, 1.2).set_fill("#101820", 1.0)
    value = mono("5", 16, YELLOW)
    counter = VGroup(frame, mono("counter", 11, GREY_B).next_to(frame, UP, buff=0.08), value)
    counter.next_to(boxes["T1"], RIGHT, buff=0.35)
    counter.shift(DOWN * 0.25)
    counter[2].move_to(frame)
    return lanes, boxes, counter


def s8_race(mv: Movie) -> None:
    scene, code, model = mv.scene, mv.code, mv.model
    mv.title.show(scene, "race condition")
    _fade_out_edges(mv)
    _cap(mv, "убираем atomic: обычный int и counter++ — как в начале")
    code.replace(scene, code.find("_Atomic int counter = 0;"), "int counter = 0;")
    code.remove_where(scene, {"atomic"})
    code.insert_after(scene, code.find("__tsan_read4") - 1,
                      ["    for (int i = 0; i < 100000; i++) counter++;"], kind="src")
    scene.wait(0.4)
    _replay_unsynced(mv, ("T2", "T2", "T1", "T1", "T2", "T1", "T1", "T2", "T1", "T1", "T1"))
    model = mv.model
    _cap(mv, f"снова момент до join: T1 успел сделать {model.get('T1', 'T1')} итераций, "
             f"T2 — {model.get('T2', 'T2')},\nа T2.clock[T1] = {model.get('T2', 'T1')} — T2 не видел T1")
    scene.wait(0.8)

    items = [
        "1. два обращения к одной ячейке памяти",
        "2. хотя бы одно из них — запись",
        "3. между ними нет happens-before",
    ]
    checks = VGroup(*[Text(t, font_size=16) for t in items]).arrange(DOWN, aligned_edge=LEFT,
                                                                      buff=0.14)
    checks.move_to([STRIP_X, -1.58, 0.0], aligned_edge=UL)
    mv.extras.append(checks)
    marks = VGroup(*[mono("✓", 18, GREEN).next_to(row, RIGHT, buff=0.2) for row in checks])
    scene.play(FadeIn(checks[0], shift=RIGHT * 0.2), run_time=0.4)

    t1, t2 = mv.strips["T1"], mv.strips["T2"]
    i = code.find("counter++")
    start = code.text(i).index("counter++")
    _say(mv, i, "условие 1: T1 и T2 обращаются к одной памяти — counter", start, start + 9)
    scene.play(Indicate(t1.tag, color=thread_color("T1")), Indicate(t2.tag, color=thread_color("T2")),
               FadeIn(marks[0]), run_time=0.8)
    scene.play(FadeIn(checks[1], shift=RIGHT * 0.2), run_time=0.4)
    _say(mv, code.find("__tsan_write4"), "условие 2: хотя бы одно обращение — запись (здесь обе записи)")
    scene.play(Indicate(mv.shadow.cell_box(0), color=YELLOW), FadeIn(marks[1]), run_time=0.8)
    scene.play(FadeIn(checks[2], shift=RIGHT * 0.2), run_time=0.4)
    _cap(mv, "условие 3: между T1 и T2 нет ни create, ни join, ни atomic — нет hb")
    epoch_a = model.get("T1", "T1")
    f = _formula(mv, [(f"T2.clock[T1] = {model.get('T2', 'T1')}", thread_color("T2")),
                      ("<", WHITE), (f"e{epoch_a}", YELLOW), ("→ hb нет", RACE_RED)], y=-2.72)
    scene.play(Indicate(t2.slot("T1"), color=RACE_RED), FadeIn(marks[2]), run_time=0.8)
    _cap(mv, "все три условия выполнены → data race", color=RACE_RED)
    scene.wait(1.0)

    scene.play(FadeOut(checks), FadeOut(marks))
    mv.extras.remove(checks)
    _drop(mv, f)
    _cap(mv, "почему это плохо: counter++ = read → +1 → write, а потоки перемешиваются")
    lanes, boxes, counter = _lanes()
    mv.extras.append(lanes)
    mv.extras.append(counter)
    scene.play(FadeIn(lanes[0][0]), FadeIn(lanes[1][0]), FadeIn(counter), run_time=0.5)
    for n, (who, k) in enumerate(INTERLEAVING, start=1):
        box = boxes[who][k]
        scene.play(FadeIn(box, shift=UP * 0.1), run_time=0.4)
        if k == 2:
            new = mono("6", 16, YELLOW).move_to(counter[2])
            scene.play(FadeOut(counter[2]), FadeIn(new), run_time=0.3)
            counter.submobjects[2] = new
        scene.wait(0.15)
    _cap(mv, "T2 пишет 6 поверх результата T1: одно увеличение потеряно")
    scene.play(Indicate(counter, color=RACE_RED), run_time=0.8)
    got = counter_line(mv.run) if mv.run is not None else "counter=?"
    _cap(mv, f"ожидалось 200000, в реальном прогоне {got} — так и получается")
    scene.wait(0.8)
    _check(mv, code=code.group(), title=mv.title.current, caption=_V(*mv.caption.parts()),
           zone=_right_zone(mv, with_caption=False))


def s9_mechanism(mv: Movie) -> None:
    scene, code = mv.scene, mv.code
    mv.title.show(scene, "Механизм")
    _drop_extras(mv)
    _cap(mv, "механизм целиком: код → вставки TSan → shadow memory\n→ vector clock → вердикт")
    _reset_clocks(mv)
    main, t1, t2 = mv.strips["main"], mv.strips["T1"], mv.strips["T2"]
    model = mv.model

    _cap(mv, "1. main начинает работу: tick → main = [1 0 0]")
    scene.play(main.tick_group(TICK_RT))
    for k, tid in enumerate(("T1", "T2")):
        strip = mv.strips[tid]
        _cap(mv, f"2. create {tid}: копия clock main → {tid} = [1 0 0]; hb main → {tid}",
             t2c={tid: thread_color(tid)})
        fly = main.digit_copy("main")
        _fly(scene, fly, strip.slot_center("main"))
        _merge(scene, strip, model.copy_clock(tid, "main"))
        edge = _create_edge(main, strip, k)
        scene.play(*[FadeIn(m) for m in edge], run_time=0.5)
        mv.edges.append(edge)

    _cap(mv, "3. shadow memory: ячейки — «тень» байтов counter, пока пустые")
    _shadow_on(mv)
    _cap(mv, "4. итерация T1: __tsan_write4 → shadow «T1 e1 W», tick T1 → [1 1 0]")
    _tick_shadow(mv, "T1")
    _cap(mv, "5. итерация T2: shadow «T2 e1 W», tick T2 → T2.clock[T1] = 0")
    _tick_shadow(mv, "T2")
    _cap(mv, "6. ещё две итерации T1: shadow «T1 e3 W», tick ×2")
    _tick_shadow(mv, "T1")
    _tick_shadow(mv, "T1")
    i = code.find("__tsan_read4")
    code.highlight(scene, i)
    _cap(mv, "7. T2 читает counter: в shadow — «T1 e3 W», другой поток, запись")
    scene.play(Indicate(mv.shadow.cell_box(0), color=thread_color("T2")), run_time=0.8)
    epoch_a = model.get("T1", "T1")
    _cap(mv, "8. проверка по clock: T2 не видел T1 → все условия data race выполнены",
         color=RACE_RED)
    _formula(mv, [(f"T2.clock[T1] = {model.get('T2', 'T1')}", thread_color("T2")), ("<", WHITE),
                  (f"e{epoch_a}", YELLOW), ("→ data race", RACE_RED)])
    scene.play(Indicate(t2.slot("T1"), color=RACE_RED), run_time=0.8)
    scene.wait(0.5)

    for k, tid in enumerate(("T1", "T2")):
        strip = mv.strips[tid]
        fly = strip.digit_copy(tid)
        _fly(scene, fly, main.slot_center(tid), run_time=0.7)
        _merge(scene, main, model.merge_max("main", tid))
        edge = _join_edge(strip, main, k)
        scene.play(*[FadeIn(m) for m in edge], run_time=0.5)
        mv.edges.append(edge)
    _cap(mv, f"9. join ×2: main ← max(main, T1), max(main, T2) = {_vector(model, 'main')}; hb → main")
    i = code.find("printf")
    start = code.text(i).rindex("counter")
    code.highlight(scene, i, start, start + 7)
    _cap(mv, f"10. printf читает counter: main.clock[T1] = {model.get('main', 'T1')} ≥ e{epoch_a} → hb → гонки нет")
    scene.wait(0.6)

    _cap(mv, "11. лекарство — добавим atomic: release копирует clock T1 в atomic,\nacquire вбирает его в T2")
    _drop_extras(mv)
    badge = ClockStrip("atomic", model, color=ORANGE, font_size=20, anchor=(STRIP_X, STRIP_Y["sync"]))
    mv.sync = badge
    scene.play(*[FadeIn(m, shift=UP * 0.3) for m in badge.parts()], run_time=0.6)
    _release(scene, t1, badge, model.copy_clock("atomic", "T1"), "release")
    _acquire(scene, badge, t2, model.merge_max("T2", "atomic"), "acquire")
    _formula(mv, [(f"T2.clock[T1] = {model.get('T2', 'T1')}", thread_color("T2")), ("≥", WHITE),
                  (f"e{epoch_a}", YELLOW), ("→ hb ✓", GREEN)])
    _cap(mv, "12. теперь T2.clock[T1] догнал T1: hb есть — data race исчезает", color=GREEN)
    scene.play(Indicate(t2.slot("T1"), color=GREEN), run_time=0.8)
    code.hide_highlight(scene)
    scene.wait(0.6)
    _check(mv, code=code.group(), title=mv.title.current, caption=_V(*mv.caption.parts()),
           zone=_right_zone(mv, with_caption=False))


def s10_check(mv: Movie) -> None:
    scene, code = mv.scene, mv.code
    mv.title.show(scene, "Проверка")
    _drop_extras(mv)
    mv.caption.hide(scene)
    if mv.chip is not None:
        scene.play(FadeOut(mv.chip), run_time=0.4)
        mv.chip = None
    _reset_clocks(mv)
    main, t1, t2 = mv.strips["main"], mv.strips["T1"], mv.strips["T2"]
    model = mv.model

    scene.play(main.tick_group(TICK_RT))
    for k, tid in enumerate(("T1", "T2")):
        strip = mv.strips[tid]
        fly = main.digit_copy("main")
        _fly(scene, fly, strip.slot_center("main"))
        _merge(scene, strip, model.copy_clock(tid, "main"))
        edge = _create_edge(main, strip, k)
        scene.play(*[FadeIn(m) for m in edge], run_time=0.5)
        mv.edges.append(edge)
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
    verdict = mono("happens-before: —   data race", 18, RACE_RED).move_to(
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
    ("S1", s1_code),
    ("S2", s2_instrumentation),
    ("S3", s3_shadow),
    ("S4", s4_vector_clock),
    ("S5", s5_join),
    ("S6", s6_happens_before),
    ("S7", s7_atomic),
    ("S8", s8_race),
    ("S9", s9_mechanism),
    ("S10", s10_check),
]
SEQUENCE_NAMES = [name for name, _ in SEQUENCES]


@contextmanager
def fast_forward(scene: Scene):
    real_play, real_wait = scene.play, scene.wait

    def dry_play(*args, **kwargs):
        scene.compile_animation_data(*args, **kwargs)
        for anim in scene.animations:
            anim._setup_scene(scene)
            anim.begin()
            anim.finish()
            anim.clean_up_from_scene(scene)

    scene.play = dry_play
    scene.wait = lambda *args, **kwargs: None
    try:
        yield
    finally:
        scene.play = real_play
        scene.wait = real_wait


@contextmanager
def paced(scene: Scene):
    real_play, real_wait = scene.play, scene.wait

    def slow_play(*anims, **kwargs):
        if "run_time" in kwargs:
            kwargs["run_time"] *= PACE
        else:
            for a in anims:
                if isinstance(a, Animation):
                    a.run_time *= PACE
                else:
                    a.anim_args["run_time"] = a.anim_args.get("run_time", 1.0) * PACE
        return real_play(*anims, **kwargs)

    def slow_wait(duration=DEFAULT_WAIT_TIME, *args, **kwargs):
        return real_wait(duration * PACE, *args, **kwargs)

    scene.play, scene.wait = slow_play, slow_wait
    try:
        yield
    finally:
        scene.play, scene.wait = real_play, real_wait


def play_clock_movie(scene: Scene, run: ExampleRun | None, *, only: list | None = None,
                     checks: bool = True) -> None:
    mv = make_movie(scene, run, checks)
    wanted = set(only) if only else set(SEQUENCE_NAMES)
    reached = False
    with paced(scene):
        for name, fn in SEQUENCES:
            if name in wanted:
                fn(mv)
                reached = True
                continue
            if reached:
                break
            with fast_forward(scene):
                fn(mv)
        scene.wait(0.8)
