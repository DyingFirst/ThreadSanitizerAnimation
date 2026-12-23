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
    Text,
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
    LABEL_COL_W,
    BigClockBand,
    ClockBand,
    ClockModel,
    ClockStrip,
    Caption,
    EpochPanel,
    InstrumentedCode,
    IterationsTable,
    ShadowRow,
    chip,
    edge_label,
    elbow_edge,
    mono,
    table_title,
    term_panel,
)
from .simple_race import counter_line, created_by_lines, proof_lines, report_lines

STRIP_X = 0.6
STRIP_Y = {"main": 0.05, "T1": -0.85, "T2": -1.75}
SLOT_W = 0.85
BIG_BAND_ANCHOR = (STRIP_X, 0.9)
FORMULA_Y = -2.75
CAPTION_ANCHOR = (0.5, -3.3)
SHADOW_ANCHOR = (0.5, 3.0)
EPOCH_ANCHOR = (4.6, 3.42)
TABLE_ANCHOR = (0.6, 0.45)
TABLE_LABEL_Y = 0.85
TABLE_LABEL = "Векторные часы потоков"
TITLE_FS = 30
ACCESS_RT = 0.5
MERGE_RT = 0.45
CAP_RT = 0.3
PROOF_FS = 10
PACE = 2.0
END_PAUSE = 0.6
TIME_LIMIT = 255.0
OWNERS = ("main", "T1", "T2")
CREATE_X = {"T1": 5.05, "T2": 5.55}
CREATE_DY = {"T1": -0.27, "T2": 0.13}
JOIN_X = {"T1": 0.26, "T2": -0.20}
JOIN_DY = {"T1": -0.10, "T2": 0.0}
JOIN_END_DY = {"T1": -0.11, "T2": 0.11}
JOIN_SIDE = {"T1": "right", "T2": "left"}
PUBLISHED_TAG = "released\nclock"
LOOP_FIRST = "int next = counter + 1;"
LOOP_LAST = "counter = next;"
S1_PLAN = [
    ("void *worker(void *arg) {", "insert", ["    __tsan_func_entry(caller_pc);"], "ins",
     "__tsan_func_entry — вход потока в функцию"),
    ("counter++;", "replace", ["        int next = counter + 1;"], "src",
     "counter++ разделён на чтение и запись:\nint next = counter + 1; — вычисляется новое значение"),
    ("int next = counter + 1;", "insert", ["        __tsan_write4(&counter);"], "ins",
     "__tsan_write4 — обращение к shadow memory перед записью 4 байт counter"),
    ("__tsan_write4(&counter);", "insert", ["        counter = next;"], "src",
     "Сама запись counter = next выполняется после __tsan_write4"),
    ("    }", "insert", ["    __tsan_func_exit();"], "ins",
     "__tsan_func_exit — выход из функции перед return"),
    ("int main(void) {", "insert", ["    __tsan_func_entry(caller_pc);"], "ins",
     "main инструментируется так же: вход в функцию"),
    ("pthread_create(&t2, NULL, worker, NULL);", "insert", ["    __tsan_read8(&t1);"], "ins",
     "__tsan_read8 — pthread_join читает указатель t1 (8 байт)"),
    ("pthread_join(t1, NULL);", "insert", ["    __tsan_read8(&t2);"], "ins", None),
    ("pthread_join(t2, NULL);", "insert", ["    __tsan_read4(&counter);"], "ins",
     "__tsan_read4 — чтение counter перед printf"),
    ('printf("counter=%d\\n", counter);', "insert", ["    __tsan_func_exit();"], "ins", None),
]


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
    epochs: EpochPanel | None = None
    table_label: Text | None = None


class Title:
    def __init__(self) -> None:
        self.current = None

    def show(self, scene: Scene, text: str) -> None:
        if self.current is not None:
            scene.play(FadeOut(self.current, shift=UP * 0.2), run_time=0.3)
        t = mono(text, TITLE_FS).to_corner(UP + LEFT, buff=0.4)
        scene.play(AddTextLetterByLetter(t, time_per_char=0.03, run_time=0.03 * len(text) + 0.15))
        self.current = t


def make_movie(scene: Scene, run: ExampleRun | None, checks: bool) -> Movie:
    code = InstrumentedCode(RACE_DEMO.read_text().splitlines())
    model = ClockModel(OWNERS, OWNERS)
    model.start("main")
    strips = {
        "main": ClockStrip("main", model, with_slots=False, slot_w=SLOT_W,
                           anchor=(STRIP_X, STRIP_Y["main"])),
        "T1": ClockStrip("T1", model, tag="worker", with_slots=False, slot_w=SLOT_W,
                         anchor=(STRIP_X, STRIP_Y["T1"])),
        "T2": ClockStrip("T2", model, tag="worker", with_slots=False, slot_w=SLOT_W,
                         anchor=(STRIP_X, STRIP_Y["T2"])),
    }
    shadow = ShadowRow("counter", anchor=SHADOW_ANCHOR)
    return Movie(scene, run, checks, code, model, strips, shadow, Title(), [],
                 Caption(CAPTION_ANCHOR), epochs=EpochPanel(anchor=EPOCH_ANCHOR))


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
    scene.play(*strip.merge_groups(changes, run_time), run_time=run_time)
    scene.play(*strip.set_digit_color_anims(WHITE), run_time=0.3)


def _strip_parts(mv: Movie) -> list:
    parts = [m for s in mv.strips.values() for m in s.parts()]
    if mv.table_label is not None:
        parts.append(mv.table_label)
    return parts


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
    if mv.epochs is not None:
        parts += mv.epochs.parts()
    if mv.band is not None:
        parts += mv.band.parts()
    return _V(*parts)


def _cap(mv: Movie, text: str, color=WHITE, t2c: dict | None = None) -> VGroup:
    return mv.caption.show(mv.scene, text, color, t2c, run_time=CAP_RT)


def _vector(model: ClockModel, who: str) -> str:
    return "[" + " ".join(str(v) for v in model.vector(who)) + "]"


def _vector_c(model: ClockModel, who: str) -> str:
    return "[" + ", ".join(str(v) for v in model.vector(who)) + "]"


def _reset_clocks(mv: Movie) -> None:
    scene = mv.scene
    mv.caption.hide(scene)
    scene.play(FadeOut(_right_zone(mv)),
               *[FadeOut(m) for e in mv.edges for m in e], run_time=0.6)
    mv.edges.clear()
    mv.model = ClockModel(OWNERS, OWNERS)
    mv.model.start("main")
    mv.strips = {
        name: ClockStrip(name, mv.model, with_slots=True, with_header=(name == "main"),
                         slot_w=SLOT_W, tag="" if name == "main" else "worker",
                         anchor=(STRIP_X, STRIP_Y[name]))
        for name in OWNERS
    }
    mv.shadow = ShadowRow("counter", anchor=SHADOW_ANCHOR)
    mv.table_label = table_title(TABLE_LABEL, STRIP_X + LABEL_COL_W, TABLE_LABEL_Y)
    zone = [m for s in mv.strips.values() for m in s.parts()] + mv.shadow.memory_parts()
    zone.append(mv.table_label)
    scene.play(*[FadeIn(m, shift=RIGHT * 0.2) for m in zone], run_time=0.6)


def _shadow_on(mv: Movie, run_time: float = 0.8) -> None:
    shadow = mv.shadow
    inside = {id(m) for slot in shadow.slots for m in slot.get_family()}
    mv.scene.play(*[GrowFromCenter(slot) for slot in shadow.slots],
                  *[FadeIn(m) for m in shadow.shadow_parts() if id(m) not in inside], run_time=run_time)


def _start_anims(strip: ClockStrip, changes: dict, run_time: float = MERGE_RT) -> list:
    anims = []
    for comp in strip.model.components:
        color = YELLOW if comp in changes else (strip.color if comp == strip.owner else WHITE)
        anims.append(strip.flip_group(comp, strip.model.get(strip.owner, comp), color, run_time))
    return anims


def _create_thread(mv: Movie, tid: str) -> None:
    """ThreadCreate + ThreadStart на живой модели: снимок clock main сохраняется для нового потока,
    эпоха main увеличивается, новый поток начинает с эпохи e1 и объединяет часы со снимком."""
    scene, main, strip = mv.scene, mv.strips["main"], mv.strips[tid]
    fly = main.digit_copy("main")
    _fly(scene, fly, strip.slot_center("main"))
    parent_changes, child_changes = mv.model.create("main", tid)
    scene.play(*_start_anims(strip, child_changes), *main.merge_groups(parent_changes),
               run_time=MERGE_RT)
    scene.play(*main.set_digit_color_anims(WHITE), *strip.set_digit_color_anims(WHITE),
               run_time=0.3)


def _access(mv: Movie, who: str, value: int, *, write_shadow: bool = False,
            run_time: float = ACCESS_RT) -> int:
    """Обычная запись counter++ (MemoryAccess): текущая эпоха потока, векторные часы не меняются."""
    scene = mv.scene
    epoch = mv.model.access(who)
    anims = mv.shadow.flash_bytes_anims(0, 4, thread_color(who))
    if write_shadow:
        anims += mv.shadow.cell_anims(0, who, epoch, True, "0x0F")
    scene.play(*anims, run_time=run_time)
    scene.play(*mv.shadow.set_bytes_anims(value, color=thread_color(who)),
               *mv.shadow.unflash_bytes_anims(), run_time=0.4)
    return epoch


def _code_box(mv: Movie, needle: str):
    return mv.code.hl_target(mv.code.find(needle))


def _loop_box(mv: Movie):
    return mv.code.hl_rows_target(mv.code.find(LOOP_FIRST), mv.code.find(LOOP_LAST))


def _band_fresh(mv: Movie, model: ClockModel | None = None) -> ClockModel:
    mv.band.model = model if model is not None else ClockModel(OWNERS, OWNERS)
    mv.band.model.start("main")
    return mv.band.model


def _band_create(mv: Movie, tid: str, *extra: Animation, run_time: float = 0.5) -> None:
    band = mv.band
    parent_changes, child_changes = band.model.create("main", tid)
    changed = {"main": set(parent_changes), tid: set(child_changes)}
    mv.scene.play(*band.record_anims(changed, f"create {tid}", ORANGE), *extra, run_time=run_time)


def _band_access(mv: Movie, who: str, *extra: Animation, run_time: float = 0.5) -> None:
    band = mv.band
    band.model.access(who)
    mv.scene.play(*band.record_anims({}, f"{who}:\ncounter++", thread_color(who)), *extra,
                  run_time=run_time)


def _band_join(mv: Movie, tid: str, *extra: Animation, run_time: float = 0.5) -> tuple[str, str]:
    """ThreadFinish делает release (ReleaseStore) вектора потока до увеличения его эпохи,
    ThreadJoin — Acquire (max)."""
    band = mv.band
    snapshot = band.model.finish(tid)
    before = _vector_c(band.model, "main")
    changes = band.model.join("main", tid)
    mv.scene.play(*band.record_anims({"main": set(changes)}, f"join {tid}", ORANGE), *extra,
                  run_time=run_time)
    mv.scene.play(*band.set_tag_anims(tid, PUBLISHED_TAG), run_time=0.4)
    return before, "[" + ", ".join(str(v) for v in snapshot.values()) + "]"


def _band_summary(mv: Movie) -> None:
    scene = mv.scene
    hidden = _strip_parts(mv) + [m for e in mv.edges for m in e]
    mv.band = band = BigClockBand(ClockModel(OWNERS, OWNERS), anchor=BIG_BAND_ANCHOR)
    _band_fresh(mv)
    mv.title.show(scene, "Случай 1 — до первого join")
    scene.play(*[FadeOut(m) for m in hidden], *band.create_anims(), *mv.shadow.reset_anims(),
               run_time=0.6)
    _cap(mv, "Синхронизации между обращениями T1 и T2 к counter нет:\n"
             "pthread_create даёт Happens-Before только от main к потоку")
    create = [_code_box(mv, f"pthread_create(&{t.lower()}") for t in ("T1", "T2")]
    _band_create(mv, "T1", FadeIn(create[0]))
    _band_create(mv, "T2", FadeOut(create[0]), FadeIn(create[1]))
    loop = _loop_box(mv)
    _band_access(mv, "T1", FadeOut(create[1]), FadeIn(loop))
    _band_access(mv, "T2")
    scene.play(FadeOut(loop), run_time=0.3)
    _cap(mv, "T2.clock[T1] = 0 и T1.clock[T2] = 0: потоки не знают эпохи друг друга")
    k = band.last()
    scene.play(Indicate(band.cell_digit(k, "T2", "T1"), color=RACE_RED),
               Indicate(band.cell_digit(k, "T1", "T2"), color=RACE_RED), run_time=0.7)
    scene.wait(0.4)
    _check(mv, code=mv.code.group(), title=mv.title.current,
           caption=_V(*mv.caption.parts()), band=_V(*band.parts()), edges=False)

    scene.play(*band.reset_anims(), run_time=0.5)
    mv.title.show(scene, "Случай 2 — один join")
    _cap(mv, "Один join: main ждёт только T1, T2 продолжает работать")
    _band_fresh(mv)
    create = [_code_box(mv, f"pthread_create(&{t.lower()}") for t in ("T1", "T2")]
    _band_create(mv, "T1", *[FadeIn(b) for b in create])
    _band_create(mv, "T2")
    loop = _loop_box(mv)
    _band_access(mv, "T1", *[FadeOut(b) for b in create], FadeIn(loop),
                 *mv.shadow.cell_anims(0, "T1", band.model.get("T1", "T1"), True, "0x0F"),
                 *mv.shadow.set_bytes_anims(1, color=thread_color("T1")))
    join = _code_box(mv, "pthread_join(t1")
    before, snapshot = _band_join(mv, "T1", FadeOut(loop), FadeIn(join), run_time=0.6)
    _cap(mv, f"join: max({before}, {snapshot}) = {_vector_c(band.model, 'main')}.\n"
             "При завершении T1 делает release вектора до увеличения своей эпохи")
    scene.play(Indicate(band.cell_digit(band.last(), "main", "T1"), color=YELLOW),
               run_time=0.6)
    _band_access(mv, "T2", *mv.shadow.set_bytes_anims(2, color=thread_color("T2")))
    _cap(mv, "T2 не получает эпоху T1: T2.clock[T1] = 0 — обращения T1 и T2 к counter\n"
             "остаются без синхронизации")
    scene.play(Indicate(band.cell_digit(band.last(), "T2", "T1"), color=RACE_RED),
               run_time=0.6)
    _check(mv, code=mv.code.group(), title=mv.title.current,
           caption=_V(*mv.caption.parts()), band=_V(*band.parts()), edges=False)

    scene.play(*band.reset_anims(), *mv.shadow.reset_anims(), FadeOut(join), run_time=0.5)
    mv.title.show(scene, "Случай 3 — два join")
    _cap(mv, "Два join: main ждёт и T1, и T2 — состояние памяти и часов сброшено")
    _band_fresh(mv)
    create = [_code_box(mv, f"pthread_create(&{t.lower()}") for t in ("T1", "T2")]
    join = _code_box(mv, "pthread_join(t1")
    _band_create(mv, "T1", *[FadeIn(b) for b in create])
    _band_create(mv, "T2")
    before, snapshot = _band_join(mv, "T1", *[FadeOut(b) for b in create], FadeIn(join))
    _cap(mv, f"join T1: max({before}, {snapshot}) = {_vector_c(band.model, 'main')}")
    before, snapshot = _band_join(mv, "T2", Transform(join, _code_box(mv, "pthread_join(t2")))
    _cap(mv, f"join T2: max({before}, {snapshot}) = {_vector_c(band.model, 'main')}.\n"
             "Два join не устраняют уже возникшую гонку между T1 и T2")
    k = band.last()
    scene.play(Indicate(band.cell_digit(k, "main", "T1"), color=GREEN),
               Indicate(band.cell_digit(k, "main", "T2"), color=GREEN), run_time=0.6)
    scene.wait(0.3)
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
    _cap(mv, "Компилятор clang -fsanitize=thread вставляет вызовы TSan в программу")
    scene.play(FadeIn(tool, shift=RIGHT * 0.2), run_time=0.5)

    for needle, action, lines, kind, text in S1_PLAN:
        i = code.find(needle)
        code.highlight(scene, i, run_time=0.25)
        if text is None:
            mv.caption.hide(scene)
        else:
            _cap(mv, text)
        if action == "replace":
            code.replace(scene, i, lines[0], kind, run_time=0.45)
        else:
            code.insert_after(scene, i, lines, kind, run_time=0.45)
        scene.wait(0.2)

    bars = code.bars_of({"ins"})
    _cap(mv, "На экране — учебное представление LLVM IR: вызовы __tsan_*\n"
             "расставляет компилятор, а не программист")
    scene.play(LaggedStart(*[Indicate(b, color=ORANGE, scale_factor=2.4) for b in bars],
                           lag_ratio=0.12), Circumscribe(tool, color=ORANGE, run_time=1.4))
    code.hide_highlight(scene)
    scene.wait(0.6)
    _check(mv, code=code.group(), title=mv.title.current, caption=_V(*mv.caption.parts()))
    scene.play(FadeOut(tool), *mv.caption.hide_anims(), run_time=0.4)
    mv.chip = None


def s2_shadow(mv: Movie) -> None:
    scene, code, shadow = mv.scene, mv.code, mv.shadow
    mv.title.show(scene, "shadow memory")
    i = code.find("int counter = 0;")
    start = code.text(i).index("counter")
    code.highlight(scene, i, start, start + 7)
    _cap(mv, "counter занимает 4 байта, а не 8. Прочерки — содержимое соседних байтов\n"
             "не рассматривается")
    scene.play(*[FadeIn(m, shift=RIGHT * 0.3) for m in shadow.memory_parts()], run_time=0.6)
    scene.play(*shadow.flash_bytes_anims(0, 4, GREY_B), run_time=0.5)
    i = code.find("_Alignas(8)")
    code.highlight(scene, i, 0, 11)
    _cap(mv, "counter расположен в начале восьмибайтового блока:\n"
             "_Alignas(8) задаёт выравнивание его адреса по границе 8 байт")
    scene.wait(0.3)
    _cap(mv, "8 байт памяти → 16 байт Shadow Memory.\nS0–S3 — записи о доступах к блоку.")
    scene.play(*[FadeIn(m) for m in shadow.shadow_parts()], *shadow.unflash_bytes_anims(),
               run_time=0.6)
    _cap(mv, "S0–S3 — пустые записи до первого отслеживаемого обращения.\n"
             "Каждая запись — 4 байта; все четыре относятся к одному блоку")
    scene.play(Indicate(shadow.slot_boxes[0], color=YELLOW),
               Indicate(shadow.slot_boxes[3], color=YELLOW), run_time=0.6)
    _check(mv, code=code.group(), title=mv.title.current, caption=_V(*mv.caption.parts()),
           memory=_V(*shadow.memory_parts()), cells=_V(*shadow.shadow_parts()))

    epochs = mv.epochs
    _cap(mv, "Логические часы (Epoch): оба потока запущены и находятся в эпохе e1.\n"
             "Обычное обращение к памяти не увеличивает эпоху")
    scene.play(*[FadeIn(m, shift=RIGHT * 0.2) for m in epochs.parts()],
               epochs.flip_group("T1", 1), epochs.flip_group("T2", 1), run_time=0.6)

    i = code.find(LOOP_FIRST)
    code.highlight(scene, i)
    _cap(mv, "int next = counter + 1; — T1 вычисляет новое значение,\n"
             "в памяти counter всё ещё 0", t2c={"T1": thread_color("T1")})
    scene.play(*shadow.flash_bytes_anims(0, 4, thread_color("T1")), run_time=0.5)
    scene.play(*shadow.unflash_bytes_anims(), run_time=0.3)

    i = code.find("__tsan_write4(&counter);")
    code.highlight(scene, i)
    _cap(mv, "__tsan_write4: в свободную запись S0 попадает «T1 e1 W»,\n"
             "0x0F — битовая маска первых четырёх байтов блока", t2c={"T1": thread_color("T1")})
    scene.play(*shadow.cell_anims(0, "T1", 1, True, "0x0F"), run_time=0.5)
    scene.wait(0.3)

    i = code.find(LOOP_LAST)
    code.highlight(scene, i)
    _cap(mv, "counter = next; — только теперь память обновляется:\n"
             "01 00 00 00 (little-endian: младший байт первым)")
    scene.play(*shadow.set_bytes_anims(1), run_time=0.5)
    _cap(mv, "T1: counter = 1, epoch = e1. При следующем обычном обращении\n"
             "значение эпохи не увеличивается автоматически", t2c={"T1": thread_color("T1")})
    scene.wait(0.4)

    i = code.find("__tsan_write4(&counter);")
    code.highlight(scene, i, color=thread_color("T2"))
    _cap(mv, "T2 пишет в тот же counter без синхронизации с T1: его запись\n"
             "конфликтует с записью T1 в S0 — сравнение эпох в сцене «Итог»",
         t2c={"T2": thread_color("T2")})
    scene.play(Indicate(shadow.slot_boxes[0], color=RACE_RED), run_time=0.6)
    scene.play(*shadow.set_bytes_anims(2, color=thread_color("T2")), run_time=0.5)
    _cap(mv, "Дальше каждый поток повторяет запись ещё три раза: S0 хранит последнюю\n"
             "запись об обращении, эпохи T1 и T2 остаются e1")
    scene.play(Indicate(epochs.values["T1"], color=YELLOW),
               Indicate(epochs.values["T2"], color=YELLOW), run_time=0.6)
    code.hide_highlight(scene)
    scene.play(FadeOut(_V(*epochs.parts())), run_time=0.4)
    mv.epochs = None
    scene.wait(0.4)
    _check(mv, code=code.group(), title=mv.title.current, caption=_V(*mv.caption.parts()),
           memory=_V(*shadow.memory_parts()), cells=_V(*shadow.shadow_parts()))


def s3_vector_clock(mv: Movie) -> None:
    scene, code, model = mv.scene, mv.code, mv.model
    mv.title.show(scene, "vector clock")
    main = mv.strips["main"]
    mv.table_label = table_title(TABLE_LABEL, STRIP_X + LABEL_COL_W, TABLE_LABEL_Y)

    i = code.find("int main(void)")
    code.highlight(scene, i)
    _cap(mv, "Каждый поток имеет свой Vector Clock — вектор эпох,\n"
             "по одной ячейке на каждый поток")
    scene.play(*[FadeIn(m, shift=RIGHT * 0.3) for m in main.parts()], *main.expand_anims(),
               run_time=0.6)
    scene.play(*main.add_header(), FadeIn(mv.table_label), run_time=0.4)
    for tid in ("T1", "T2"):
        strip = mv.strips[tid]
        scene.play(*[FadeIn(m, shift=RIGHT * 0.3) for m in strip.parts()], *strip.expand_anims(),
                   run_time=0.5)
    _cap(mv, "main стартует с эпохи e1: [1 0 0]. T1 и T2 ещё не запущены — прочерки.\n"
             "Строка — чей вектор часов. Столбец — чья эпоха известна потоку")
    scene.wait(0.5)

    for tid in ("T1", "T2"):
        i = code.find(f"pthread_create(&{tid.lower()}")
        code.highlight(scene, i)
        before = _vector(model, "main")
        _cap(mv, f"create {tid}: TSan сохраняет clock main {before} для нового потока,\n"
                 "затем увеличивает эпоху main", t2c={tid: thread_color(tid)})
        _create_thread(mv, tid)
        _cap(mv, f"{tid} начинает с сохранённого вектора main и собственной эпохи e1: "
                 f"{_vector(model, tid)}", t2c={tid: thread_color(tid)})
        scene.wait(0.3)
    _check(mv, code=code.group(), title=mv.title.current, caption=_V(*mv.caption.parts()),
           zone=_right_zone(mv))

    hidden = _strip_parts(mv)
    table = IterationsTable(anchor=TABLE_ANCHOR)
    _cap(mv, "Четыре итерации каждого потока: counter растёт,\nэпохи T1 и T2 при counter++ не меняются")
    scene.play(*[FadeOut(m) for m in hidden], run_time=0.5)
    scene.play(*[FadeIn(l, shift=RIGHT * 0.2) for l in table.labels], run_time=0.4)
    for c in range(4):
        scene.play(*table.column_anims(c), run_time=0.4)
        scene.wait(0.1)
    _cap(mv, "Пример чередования T1 → T2 без потери обновлений. Гонка сохраняется;\n"
             "эпохи при counter++ не меняются.")
    scene.wait(0.6)
    _check(mv, code=code.group(), title=mv.title.current, caption=_V(*mv.caption.parts()),
           table=_V(*table.parts()))
    scene.play(*[FadeOut(m) for m in table.parts()], run_time=0.5)

    _sync_strips(mv)
    scene.play(*[FadeIn(m, shift=RIGHT * 0.2) for m in _strip_parts(mv)], run_time=0.6)
    _cap(mv, "Отсутствие синхронизации приводит к расхождению clock")
    code.hide_highlight(scene)
    scene.wait(0.4)
    _check(mv, code=code.group(), title=mv.title.current, caption=_V(*mv.caption.parts()),
           zone=_right_zone(mv))


def s4_join(mv: Movie) -> None:
    scene, code, model = mv.scene, mv.code, mv.model
    mv.title.show(scene, "create → join")
    main = mv.strips["main"]
    scene.play(*mv.shadow.reset_anims(), run_time=0.5)

    for tid in ("T1", "T2"):
        i = code.find(f"pthread_create(&{tid.lower()}")
        code.highlight(scene, i)
        strip = mv.strips[tid]
        _cap(mv, "Happens-Before при create: T1 начинает с сохранённого вектора clock main"
             if tid == "T1" else "Аналогично для T2",
             t2c={tid: thread_color(tid)})
        scene.play(Circumscribe(strip.slot("main"), color=thread_color(tid)), run_time=0.6)
        scene.play(*_edge_in(mv, _create_edge(mv, tid)), run_time=0.5)
        scene.wait(0.3)

    code.highlight_rows(scene, code.find(LOOP_FIRST), code.find(LOOP_LAST))
    _cap(mv, "Итерация counter++ — обычные чтение и запись: counter растёт,\n"
             "векторные часы потоков не меняются")
    for who, value in (("T1", 1), ("T2", 2), ("T1", 3), ("T2", 4),
                       ("T1", 5), ("T2", 6), ("T1", 7), ("T2", 8)):
        _access(mv, who, value, write_shadow=(who == "T1" and value == 1))
    _cap(mv, "Четыре итерации каждого потока: часы разошлись,\n"
             "потоки не синхронизированы между собой")
    scene.wait(0.4)

    for tid in ("T1", "T2"):
        i = code.find(f"pthread_join({tid.lower()}")
        code.highlight(scene, i)
        strip = mv.strips[tid]
        _cap(mv, f"join: main ждёт завершения {tid}. При завершении поток делает release вектора\n"
                 f"{_vector_c(model, tid)} до увеличения своей эпохи",
             t2c={tid: thread_color(tid)})
        scene.play(Circumscribe(main.label, color=MAIN_COLOR), run_time=0.6)
        model.finish(tid)
        strip.set_tag(scene, PUBLISHED_TAG)
        before = _vector_c(model, "main")
        snapshot = _vector_c(model, tid)
        fly = strip.digit_copy(tid)
        _fly(scene, fly, main.slot_center(tid), run_time=0.6)
        _merge(scene, main, model.join("main", tid))
        other = "T2" if tid == "T1" else "T1"
        _cap(mv, f"join: max({before}, {snapshot}) = {_vector_c(model, 'main')}.\n"
                 f"Happens-Before: все записи {tid} раньше дальнейших действий main",
             t2c={tid: thread_color(tid), other: thread_color(other)})
        scene.play(*_edge_in(mv, _join_edge(mv, tid)), run_time=0.5)
        if tid == "T1":
            _cap(mv, f"{other} не получает эпоху {tid}: T2.clock[T1] = 0",
                 t2c={tid: thread_color(tid), other: thread_color(other)})
            scene.play(Indicate(mv.strips["T2"].slot("T1"), color=RACE_RED), run_time=0.6)
        scene.wait(0.3)

    i = code.find("printf")
    start = code.text(i).rindex("counter")
    code.highlight(scene, i, start, start + 7)
    _cap(mv, "Чтение counter в printf синхронизировано с обоими потоками,\n"
             "но join не устраняет уже возникшую гонку между T1 и T2")
    scene.play(*mv.shadow.flash_bytes_anims(0, 4, GREY_B), run_time=0.5)
    code.hide_highlight(scene)
    scene.play(*mv.shadow.unflash_bytes_anims(), run_time=0.4)
    scene.wait(0.4)
    _check(mv, code=code.group(), title=mv.title.current, caption=_V(*mv.caption.parts()),
           zone=_right_zone(mv))

    _band_summary(mv)
    _check(mv, code=code.group(), title=mv.title.current, caption=_V(*mv.caption.parts()),
           zone=_right_zone(mv))


def s5_check(mv: Movie) -> None:
    scene, code = mv.scene, mv.code
    mv.title.show(scene, "Итог")
    mv.caption.hide(scene)
    _reset_clocks(mv)
    main, t1, t2 = mv.strips["main"], mv.strips["T1"], mv.strips["T2"]
    model = mv.model

    for tid in ("T1", "T2"):
        _create_thread(mv, tid)
        scene.play(*_edge_in(mv, _create_edge(mv, tid)), run_time=0.5)
    _shadow_on(mv)
    code.highlight_rows(scene, code.find(LOOP_FIRST), code.find(LOOP_LAST))
    _access(mv, "T1", 1, write_shadow=True)
    i = code.find("__tsan_write4(&counter);")
    code.highlight(scene, i, color=thread_color("T2"))
    scene.play(Indicate(t2.label, color=thread_color("T2")), run_time=0.5)
    scene.play(*mv.shadow.flash_bytes_anims(0, 4, thread_color("T2")),
               Flash(mv.shadow.cell_box(0), color=thread_color("T2"), flash_radius=0.4),
               run_time=0.6)
    scene.play(*mv.shadow.unflash_bytes_anims(), run_time=0.25)

    seen = model.get("T2", "T1")
    shadow_epoch = mv.shadow.slot_epochs[0]
    assert shadow_epoch == 1, mv.shadow.slot_labels
    formula = VGroup(
        mono("T2.clock[T1]", 18, thread_color("T2")),
        mono(f"= {seen}", 18, thread_color("T2")),
        mono("<", 18, RACE_RED),
        mono(f"Shadow.epoch = {shadow_epoch}", 18, WHITE),
    ).arrange(RIGHT, buff=0.12).move_to([STRIP_X, FORMULA_Y, 0.0], aligned_edge=LEFT)
    _cap(mv, f"T2 пишет в counter: TSan сравнивает сохранённую эпоху записи S0 ({shadow_epoch})\n"
             f"с T2.clock[T1] = {seen} — {seen} < {shadow_epoch} → отсутствует Happens-Before",
         t2c={"T2": thread_color("T2")})
    scene.play(AddTextLetterByLetter(formula, time_per_char=0.03, run_time=0.9))
    scene.play(t2.slot("T1").animate.set_stroke(RACE_RED, 2.5).set_fill(RACE_RED, 0.25),
               Indicate(formula[2], color=RACE_RED), run_time=0.6)
    scene.play(Indicate(mv.shadow.cell_epoch(0, shadow_epoch), color=YELLOW),
               Indicate(formula[3], color=YELLOW), run_time=0.6)
    verdict = mono(f"{seen} < {shadow_epoch} → data race", 18, RACE_RED).move_to(
        [STRIP_X, FORMULA_Y - 0.45, 0.0], aligned_edge=LEFT,
    )
    scene.play(AddTextLetterByLetter(verdict, time_per_char=0.03, run_time=0.7))
    scene.wait(0.6)
    _check(mv, code=code.group(), title=mv.title.current, caption=_V(*mv.caption.parts()),
           zone=_right_zone(mv), formula=_V(formula, verdict))

    scene.play(FadeOut(formula), FadeOut(verdict), FadeOut(_right_zone(mv)),
               *[FadeOut(m) for e in mv.edges for m in e], *mv.caption.hide_anims(), run_time=0.6)
    mv.edges.clear()
    mv.epochs = None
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
    ], lag_ratio=0.3), run_time=2.2)
    scene.wait(0.6)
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
    scene.play(AddTextLetterByLetter(term[1][1], time_per_char=0.03, run_time=0.7))
    scene.play(LaggedStart(
        *[AddTextLetterByLetter(r, time_per_char=0.03, run_time=0.5) for r in term[1][2:]],
        lag_ratio=0.4,
    ))

    for tid in ("T1", "T2"):
        code.highlight(scene, code.find(f"pthread_create(&{tid.lower()}"), color=RACE_RED)
        scene.wait(0.3)
    code.highlight_rows(scene, code.find(LOOP_FIRST), code.find(LOOP_LAST), color=RACE_RED)
    scene.wait(1.5)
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
