from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from typing import Callable

from manim import (
    DEFAULT_WAIT_TIME,
    AddTextLetterByLetter,
    Animation,
    AnimationGroup,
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
    Transform,
    UP,
    VGroup,
    WHITE,
    YELLOW,
)

from ..layout import assert_in_frame, assert_no_overlaps
from ..runner import ExampleRun, RACE_DEMO, fallback_ir
from ..theme import GREY_B, MAIN_COLOR, RACE_RED, thread_color
from .clock_widgets import (
    INS_COLOR,
    BigClockBand,
    ClockBand,
    ClockModel,
    ClockStrip,
    Caption,
    EventCounter,
    InstrumentedCode,
    ShadowRow,
    chip,
    edge_label,
    elbow_edge,
    mono,
    term_panel,
)
from .simple_race import counter_line, created_by_lines, proof_lines, report_lines

STRIP_X = 0.6
STRIP_Y = {"main": 0.45, "T1": -0.35, "T2": -1.15}
BAND_ANCHOR = (STRIP_X, -1.62)
BIG_BAND_ANCHOR = (STRIP_X, 1.12)
FORMULA_Y = -2.75
CAPTION_ANCHOR = (0.5, -3.3)
SHADOW_ANCHOR = (0.5, 2.5)
COUNTER_ANCHOR = (2.95, 2.45)
TITLE_FS = 30
TICK_RT = 0.4
MERGE_RT = 0.45
PROOF_FS = 10
PACE = 2.0
END_PAUSE = 0.8
TIME_LIMIT = 255.0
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
    counter: EventCounter | None = None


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


def _check(mv: Movie, *, edges: bool = True, **named) -> None:
    if not mv.checks:
        return
    named = {k: v for k, v in named.items() if v is not None}
    if mv.chip is not None:
        named["chip"] = mv.chip
    if edges and mv.edges:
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


def _sync_strips(mv: Movie) -> None:
    for strip in mv.strips.values():
        for comp, digit in strip.digits.items():
            value = str(mv.model.get(strip.owner, comp))
            if digit.text != value:
                strip.digits[comp] = mono(
                    value, strip.font_size,
                    color=strip.color if comp == strip.owner else WHITE,
                ).move_to(strip.slot(comp))


def _right_zone(mv: Movie) -> VGroup:
    parts = mv.shadow.memory_parts() + mv.shadow.shadow_parts()
    parts += _strip_parts(mv)
    if mv.counter is not None:
        parts += mv.counter.parts()
    if mv.band is not None:
        parts += mv.band.parts()
    return _V(*parts)


def _cap(mv: Movie, text: str, color=WHITE, t2c: dict | None = None) -> VGroup:
    return mv.caption.show(mv.scene, text, color, t2c)


def _write_shadow(mv: Movie, who: str, is_write: bool = True, epoch: int | None = None) -> None:
    scene, shadow, counter = mv.scene, mv.shadow, mv.counter
    flips = []
    if epoch is None:
        epoch = counter.bump(who)
        flips.append(counter.flip_group(who, epoch))
    scene.play(*shadow.cell_anims(0, who, epoch, is_write),
               *shadow.cell_anims(1, who, epoch, is_write),
               *shadow.flash_bytes_anims(0, 4, thread_color(who)),
               *flips, run_time=0.45)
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


def _band_create(mv: Movie, *extra: Animation) -> ClockModel:
    band = mv.band
    band.model = ClockModel(OWNERS, OWNERS)
    band.model.tick("main")
    band.model.copy_clock("T1", "main")
    band.model.copy_clock("T2", "main")
    mv.scene.play(*band.record_anims({"T1": {"main"}, "T2": {"main"}}, "create", ORANGE),
                  *extra, run_time=0.5)
    return band.model


def _band_tick(mv: Movie, who: str) -> None:
    band = mv.band
    band.model.tick(who)
    mv.scene.play(*band.record_anims({who: {who}}, f"{who} +1", thread_color(who)), run_time=0.5)


def _band_join(mv: Movie, tid: str, *extra: Animation, run_time: float = 0.5) -> None:
    band = mv.band
    changes = band.model.merge_max("main", tid)
    mv.scene.play(*band.record_anims({"main": set(changes)}, "join", ORANGE), *extra,
                  run_time=run_time)


def _code_box(mv: Movie, needle: str):
    return mv.code.hl_target(mv.code.find(needle))


def _band_summary(mv: Movie) -> None:
    scene = mv.scene
    hidden = _strip_parts(mv) + [m for e in mv.edges for m in e]
    mv.band = band = BigClockBand(ClockModel(OWNERS, OWNERS), anchor=BIG_BAND_ANCHOR)
    scene.play(*[FadeOut(m) for m in hidden], *band.create_anims(), run_time=0.6)
    _cap(mv, "Рассмотрим ситуацию №2 с одной синхронизацией")
    create = [_code_box(mv, f"pthread_create(&{t.lower()}") for t in ("T1", "T2")]
    m2 = _band_create(mv, *[FadeIn(b) for b in create])
    _band_tick(mv, "T1")
    _band_tick(mv, "T2")
    join = _code_box(mv, "pthread_join(t1")
    _band_join(mv, "T1", *[FadeOut(b) for b in create], FadeIn(join), run_time=0.6)
    _cap(mv, f"join выглядит так, что main вбирает clock T1 и принимает значение {_vector(m2, 'main')}")
    scene.play(Indicate(band.cell_digit(band.last(), "main", "T1"), color=YELLOW),
               run_time=0.8)
    _band_tick(mv, "T2")
    _cap(mv, "T2 в свою очередь продолжает без синхронизации, тик T1 ему не виден")
    scene.play(Indicate(band.cell_digit(band.last(), "T2", "T1"), color=RACE_RED),
               run_time=0.8)

    scene.play(*band.reset_anims(), FadeOut(join), run_time=0.5)
    _cap(mv, "Рассмотрим ситуацию №3 - несколько синхронизаций")
    create = [_code_box(mv, f"pthread_create(&{t.lower()}") for t in ("T1", "T2")]
    join = _code_box(mv, "pthread_join(t1")
    _band_create(mv, *[FadeIn(b) for b in create])
    _band_tick(mv, "T1")
    _band_join(mv, "T1", *[FadeOut(b) for b in create], FadeIn(join))
    _band_tick(mv, "T2")
    _band_join(mv, "T2", Transform(join, _code_box(mv, "pthread_join(t2")))
    _cap(mv, "main принимает значение clock обоих потоков")
    k = band.last()
    scene.play(Indicate(band.cell_digit(k, "main", "T1"), color=GREEN),
               Indicate(band.cell_digit(k, "main", "T2"), color=GREEN), run_time=0.8)
    scene.wait(0.4)
    _check(mv, code=mv.code.group(), title=mv.title.current,
           caption=_V(*mv.caption.parts()), band=_V(*band.parts()), edges=False)
    scene.play(*band.hide_anims(), FadeOut(join), *[FadeIn(m) for m in hidden], run_time=0.6)
    mv.band = None


def s1_instrumentation(mv: Movie) -> None:
    scene, code = mv.scene, mv.code
    mv.title.show(scene, "Инструментация")
    code.type_in(scene)
    tool = chip("clang -fsanitize=thread").next_to(mv.title.current, RIGHT, buff=0.5)
    mv.chip = tool
    _cap(mv, "Вставка вызовов TSan компилятором в программу")
    scene.play(FadeIn(tool, shift=RIGHT * 0.2), run_time=0.5)

    plan = [
        ("void *worker(void *arg) {", ["    __tsan_func_entry(caller_pc);"],
         "__tsan_func_entry: Вход потока в функцию"),
        ("for (int i = 0;", ["        __tsan_write4(&counter);"],
         "__tsan_write4 - событие записи counter"),
        ("return NULL;", ["    __tsan_func_exit();"], "__tsan_func_exit - выход из функции"),
        ("int main(void) {", ["    __tsan_func_entry(caller_pc);"], None),
        ("pthread_create(&t2, NULL, worker, NULL);", ["    __tsan_read8(&t1);"], None),
        ("pthread_join(t1, NULL);", ["    __tsan_read8(&t2);"], None),
        ("pthread_join(t2, NULL);", ["    __tsan_read4(&counter);"],
         "__tsan_read4 - событие чтения counter перед printf"),
        ("return 0;", ["    __tsan_func_exit();"], None),
    ]
    for needle, lines, text in plan:
        i = code.find(needle)
        code.highlight(scene, i)
        if text is None:
            mv.caption.hide(scene)
        else:
            _cap(mv, text)
        code.insert_after(scene, i, lines)
        scene.wait(0.3)

    bars = code.bars_of({"ins"})
    scene.play(LaggedStart(*[Indicate(b, color=ORANGE, scale_factor=2.4) for b in bars],
                           lag_ratio=0.12), Circumscribe(tool, color=ORANGE, run_time=1.6))
    code.hide_highlight(scene)
    scene.wait(0.8)
    _check(mv, code=code.group(), title=mv.title.current, caption=_V(*mv.caption.parts()))


def s2_shadow(mv: Movie) -> None:
    scene, code, shadow = mv.scene, mv.code, mv.shadow
    mv.title.show(scene, "shadow memory")
    i = code.find("int counter = 0;")
    code.highlight(scene, i, 4, 11)
    _cap(mv, "counter занимает 4 байта")
    scene.play(*[FadeIn(m, shift=RIGHT * 0.3) for m in shadow.memory_parts()], run_time=0.6)
    scene.play(*shadow.flash_bytes_anims(0, 4, GREY_B), run_time=0.5)
    _cap(mv, "Shadow memory используется как служебная память TSan")
    cells = list(shadow.cells)
    others = list(shadow.links)
    scene.play(*[GrowFromCenter(c) for c in cells], *[FadeIn(m) for m in others],
               *shadow.unflash_bytes_anims(), run_time=0.9)
    _cap(mv, "Каждые 2 байта памяти приходится 1 ячейка Shadow memory")
    scene.wait(0.6)
    _cap(mv, "Counter занимает первые 4 байта (байты 0–3),\n"
             "Shadow memory занимает ячейки 0 и 1")
    scene.play(Indicate(shadow.cells[0], color=YELLOW), Indicate(shadow.cells[1], color=YELLOW),
               run_time=0.8)

    counter = EventCounter(anchor=COUNTER_ANCHOR)
    mv.counter = counter
    i = code.find("counter++")
    start = code.text(i).index("counter++")
    code.highlight(scene, i, start, start + 9)
    _cap(mv, "e (epoch) - номер события потока. Каждый поток имеет свой счетчик,\n"
             "считающий каждую итерацию инкремента counter")
    scene.play(*[FadeIn(m, shift=RIGHT * 0.2) for m in counter.parts()], run_time=0.6)
    _check(mv, code=code.group(), title=mv.title.current, caption=_V(*mv.caption.parts()),
           memory=_V(*shadow.memory_parts()), cells=_V(*shadow.shadow_parts()),
           counter=_V(*counter.parts()))
    scene.wait(0.4)

    code.highlight(scene, code.find("__tsan_write4"))
    _cap(mv, "__tsan_write4 от потока T1 пишет в Shadow memory «T1 e1 W»",
         t2c={"T1": thread_color("T1")})
    _write_shadow(mv, "T1")
    scene.wait(0.8)
    _write_shadow(mv, "T1")
    scene.wait(0.3)
    _write_shadow(mv, "T1")
    _cap(mv, "У T2 свой счетчик,\n"
             "ячейка Shadow memory помнит только последнее обращение",
         t2c={"T2": thread_color("T2")})
    _write_shadow(mv, "T2")
    i = code.find("__tsan_read4")
    code.highlight(scene, i)
    _write_shadow(mv, "main", is_write=False, epoch=1)
    code.hide_highlight(scene)
    scene.play(FadeOut(_V(*counter.parts())), run_time=0.4)
    mv.counter = None
    scene.wait(0.6)
    _check(mv, code=code.group(), title=mv.title.current, caption=_V(*mv.caption.parts()),
           memory=_V(*shadow.memory_parts()), cells=_V(*shadow.shadow_parts()))


def s3_vector_clock(mv: Movie) -> None:
    scene, code, model = mv.scene, mv.code, mv.model
    mv.title.show(scene, "vector clock")
    main = mv.strips["main"]

    i = code.find("int main(void)")
    code.highlight(scene, i)
    _cap(mv, "Каждый поток имеет свой Vector Clock,\n"
             "по одной ячейке счетчика событий «e» на каждый")
    scene.play(*[FadeIn(m, shift=RIGHT * 0.3) for m in main.parts()], *main.expand_anims(),
               run_time=0.8)
    scene.play(*main.add_header(), run_time=0.4)
    _cap(mv, "main T1 T2 - подсчет событий (тиков) каждого потока")
    scene.wait(0.6)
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
    _cap(mv, "Посредством create наследуется clock родителя потоками")
    scene.wait(0.6)

    band = BigClockBand(model, anchor=BIG_BAND_ANCHOR)
    mv.band = band
    scene.play(*[FadeOut(m) for m in _strip_parts(mv)], *band.create_anims(), run_time=0.6)
    _cap(mv, "Представим кванты времени в виде столбцов")
    scene.play(*band.record_anims({"T1": {"main"}, "T2": {"main"}}, "create", ORANGE), run_time=0.5)

    _cap(mv, "Рассмотрим ситуацию №1: Синхронизация между потоками отсутствует")
    i = code.find("counter++")
    start = code.text(i).index("counter++")
    code.highlight(scene, i, start, start + 9)
    for who in ("T1", "T2", "T1", "T2"):
        model.tick(who)
        scene.play(*band.record_anims({who: {who}}, f"{who} +1", thread_color(who)),
                   run_time=TICK_RT)
    k = band.last()
    scene.play(Indicate(band.cell_digit(k, "T2", "T1"), color=RACE_RED),
               Indicate(band.cell_digit(k, "T1", "T2"), color=RACE_RED), run_time=0.9)
    scene.wait(0.5)
    _check(mv, code=code.group(), title=mv.title.current,
           caption=_V(*mv.caption.parts()), band=_V(*band.parts()))

    _sync_strips(mv)
    scene.play(*band.hide_anims(), *[FadeIn(m, shift=RIGHT * 0.2) for m in _strip_parts(mv)],
               run_time=0.6)
    mv.band = None
    _cap(mv, "Отсутствие синхронизации приводит к расхождению clock")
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
        _cap(mv, "Happens-before при create - T1 начинает с копии clock main"
             if tid == "T1" else "Аналогично для T2",
             t2c={tid: thread_color(tid)})
        scene.play(Circumscribe(strip.slot("main"), color=thread_color(tid)), run_time=0.8)
        scene.play(*_edge_in(mv, _create_edge(mv, tid)), run_time=0.5)
        scene.wait(0.5)

    i = code.find("counter++")
    start = code.text(i).index("counter++")
    code.highlight(scene, i, start, start + 9)
    _cap(mv, "Событие потока представляется итерацией counter++, сопровождаемой\n"
             "записью в Shadow memory и тик в свою ячейку счетчика событий")
    for who in ("T1", "T1", "T2", "T1", "T2", "T1", "T1"):
        _tick_shadow(mv, who)
    _cap(mv, "Видим расхождение, поскольку потоки не синхронизированы")
    scene.wait(0.6)

    for tid in ("T1", "T2"):
        i = code.find(f"pthread_join({tid.lower()}")
        code.highlight(scene, i)
        strip = mv.strips[tid]
        _cap(mv, "join выглядит как блокировка main и ожидание завершения потока T1"
             if tid == "T1" else "Аналогично для T2",
             t2c={tid: thread_color(tid)})
        scene.play(Circumscribe(main.label, color=MAIN_COLOR), run_time=0.8)
        scene.wait(0.4)
        fly = strip.digit_copy(tid)
        _fly(scene, fly, main.slot_center(tid), run_time=0.7)
        _merge(scene, main, model.merge_max("main", tid))
        _cap(mv, f"после join clock перелистываются на {_vector(model, 'main')}")
        scene.play(*_edge_in(mv, _join_edge(mv, tid)), run_time=0.5)
        _cap(mv, "Happens-before показывает, что все записи T1\n"
                 "раньше дальнейших действий main"
                 if tid == "T1" else
                 "Happens-before показывает, что все записи T2\n"
                 "теперь так же раньше дальнейших действий main")
        scene.wait(0.5)

    i = code.find("printf")
    start = code.text(i).rindex("counter")
    code.highlight(scene, i, start, start + 7)
    _cap(mv, "Происходит чтение printf'ом переменной counter,\n"
             "race condition = false после двух join")
    scene.play(*mv.shadow.flash_bytes_anims(0, 4, GREY_B), run_time=0.5)
    code.hide_highlight(scene)
    scene.play(*mv.shadow.unflash_bytes_anims(), run_time=0.4)
    scene.wait(0.6)
    _check(mv, code=code.group(), title=mv.title.current, caption=_V(*mv.caption.parts()),
           zone=_right_zone(mv))

    _band_summary(mv)
    _check(mv, code=code.group(), title=mv.title.current, caption=_V(*mv.caption.parts()),
           zone=_right_zone(mv))


def s5_check(mv: Movie) -> None:
    scene, code = mv.scene, mv.code
    mv.title.show(scene, "Итог")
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
    i = code.find("__tsan_write4")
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
    scene.play(Indicate(mv.shadow.cell_epoch(0, epoch_a), color=YELLOW),
               Indicate(mv.shadow.cell_epoch(1, epoch_a), color=YELLOW),
               Indicate(formula[4], color=YELLOW), run_time=0.6)
    verdict = mono("→ data race", 18, RACE_RED).move_to(
        [STRIP_X, FORMULA_Y - 0.45, 0.0], aligned_edge=LEFT,
    )
    scene.play(AddTextLetterByLetter(verdict, time_per_char=0.03, run_time=0.7))
    scene.wait(1.0)

    scene.play(FadeOut(formula), FadeOut(verdict), FadeOut(_right_zone(mv)),
               *[FadeOut(m) for e in mv.edges for m in e], run_time=0.6)
    mv.edges.clear()
    code.hide_highlight(scene)

    ir = mv.run.ir if mv.run is not None else fallback_ir()
    ir_lines = proof_lines(ir)
    colors = {}
    for k, ln in enumerate(ir_lines):
        if "__tsan_" in ln:
            colors[k] = INS_COLOR
        elif k == 0 or ln.strip() == "...":
            colors[k] = GREY_B
    proof = term_panel(ir_lines, font_size=PROOF_FS, colors=colors, buff=0.04)
    proof.to_edge(RIGHT, buff=0.35).set_y(0.0)
    scene.play(FadeIn(proof), run_time=0.5)
    ins = [k for k, kind in enumerate(code.kinds) if kind == "ins"]
    calls = [row for row in proof[1][1:] if "__tsan_" in row.text]
    scene.play(LaggedStart(*[
        AnimationGroup(Circumscribe(row, color=INS_COLOR),
                       Indicate(code.bars[k], color=INS_COLOR, scale_factor=2.4))
        for row, k in zip(calls, ins)
    ], lag_ratio=0.3), run_time=3.0)
    scene.wait(1.0)
    _check(mv, code=code.group(), title=mv.title.current, proof=proof)
    scene.play(FadeOut(proof), run_time=0.5)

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
