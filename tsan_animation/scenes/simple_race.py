"""Ролик 1: как TSan ловит гонку данных — пример, 4 шага логики, настоящий WARNING."""
from __future__ import annotations

from manim import (
    Arrow,
    BLUE,
    DOWN,
    FadeIn,
    FadeOut,
    GREY_A,
    Indicate,
    ITALIC,
    LEFT,
    ORANGE,
    RIGHT,
    RoundedRectangle,
    Scene,
    Text,
    UP,
    VGroup,
    Write,
    YELLOW,
)

from ..entities import code_panel, memory_cell, report_panel
from ..layout import short_loc
from ..runner import ExampleRun, RACE_DEMO
from ..theme import RACE_RED
from .walkthrough import (
    CodeWalkthrough,
    ExecSim,
    big_caption,
    fade_all,
    result_screen,
    source_lines,
)


def counter_line(run: ExampleRun) -> str:
    """Первая строка stdout вида counter=… (или заглушка)."""
    return next(
        (ln for ln in run.stdout.splitlines() if ln.startswith("counter=")),
        "counter=?",
    )


def _place(access) -> str:
    if access.stack and access.stack[0].line is not None:
        return short_loc(f"{access.stack[0].file}:{access.stack[0].line}")
    return "?"


def warning_line(run: ExampleRun) -> str:
    r = run.races[0]
    return f"WARNING: ThreadSanitizer: data race  ({_place(r.current)})"


def report_lines(run: ExampleRun) -> list[str]:
    """Строки WARNING-панели из настоящего прогона (оба доступа)."""
    r = run.races[0]

    def head(a, mark: str) -> str:
        who = "main thread" if a.thread_label == "main" else f"thread {a.thread_label}"
        return f"{mark}{a.kind.capitalize()} of size {a.size} by {who}  ({_place(a)})"

    return [
        "WARNING: ThreadSanitizer: data race",
        head(r.current, ""),
        head(r.previous, "Previous "),
    ]


def _title(scene: Scene) -> None:
    head = Text(
        "Как ThreadSanitizer ловит гонки данных", font_size=36,
    ).to_edge(UP, buff=1.2)
    sub = Text(
        "ThreadSanitizer (TSan) — встроенная в компилятор проверка",
        font_size=20, color=GREY_A,
    ).next_to(head, DOWN, buff=0.35)
    link = Text(
        "github.com/google/sanitizers/wiki/ThreadSanitizerAlgorithm",
        font_size=17, color=GREY_A, slant=ITALIC,
    ).next_to(sub, DOWN, buff=0.15)
    note = Text(
        "пример настоящий: examples/race_demo.c", font_size=17, color=GREY_A,
    ).next_to(link, DOWN, buff=0.15)
    scene.play(Write(head), FadeIn(sub), FadeIn(link), FadeIn(note))
    scene.wait(2.0)
    fade_all(scene)


def _intro_example(scene: Scene) -> None:
    worker = CodeWalkthrough(source_lines(RACE_DEMO, "void *worker"))
    worker.panel.to_edge(LEFT, buff=0.6).shift(UP * 0.3)
    cap = big_caption("counter++ — прочитать → +1 → записать")
    scene.play(FadeIn(worker.panel), Write(cap))
    scene.play(worker.light(worker.find("counter++"), color=ORANGE))
    scene.wait(1.2)
    fade_all(scene)

    main_code = CodeWalkthrough(source_lines(RACE_DEMO, "int main"))
    main_code.panel.to_edge(LEFT, buff=0.6).shift(DOWN * 0.3)
    cap = big_caption(
        "pthread_create — «запусти новую копию worker». "
        "Копии — T1 и T2 — работают ОДНОВРЕМЕННО",
    )
    scene.play(FadeIn(main_code.panel), Write(cap))
    for i in main_code.find_all("pthread_create"):
        scene.play(main_code.light(i))
    scene.wait(1.2)
    fade_all(scene)

    sim = ExecSim()
    cap = big_caption(
        "двое одновременно меняют одно и то же место — это и есть гонка данных",
    )
    scene.play(FadeIn(sim.lanes), FadeIn(sim.cell), FadeIn(sim.value), Write(cap))
    scene.wait(1.6)
    cap2 = big_caption(
        "T1 и T2 — две одновременно работающие копии одной функции",
    )
    scene.play(FadeOut(cap), Write(cap2))
    scene.wait(1.6)
    cap3 = big_caption(
        "оба лезут к counter без очереди — если это гонка, "
        "TSan обязан её поймать. Как?",
    )
    scene.play(FadeOut(cap2), Write(cap3))
    scene.play(
        FadeIn(sim.arrow("T1")), FadeIn(sim.arrow("T2")),
        Indicate(sim.cell, color=YELLOW),
    )
    scene.wait(2.0)
    fade_all(scene)


def _step_instrumentation(scene: Scene) -> None:
    step = Text(
        "ШАГ 1: Что clang вставил в код", font_size=30,
    ).to_edge(UP, buff=0.4)
    before = code_panel(
        ["counter++;"], font_size=24,
    ).to_edge(LEFT, buff=0.8).shift(DOWN * 0.4)
    after = code_panel(
        [
            "__tsan_func_entry(caller_pc);",
            "__tsan_read4(&counter);",
            "counter = counter + 1;",
            "__tsan_write4(&counter);",
            "__tsan_func_exit();",
        ],
        highlight="__tsan_", hl_color=ORANGE, font_size=18,
    ).to_edge(RIGHT, buff=0.6).shift(DOWN * 0.4)
    arrow = Arrow(
        before.get_right() + RIGHT * 0.4, after.get_left() + LEFT * 0.4,
        stroke_width=5, buff=0.05,
    )
    chip_bg = RoundedRectangle(width=3.2, height=0.6, corner_radius=0.12)
    chip_bg.set_stroke(BLUE, 1.5).set_fill(BLUE, 0.3)
    chip = VGroup(
        chip_bg, Text("clang -fsanitize=thread", font_size=16).move_to(chip_bg),
    ).next_to(arrow, UP, buff=0.15)
    cap = big_caption("перед каждым чтением и записью clang вставил вызов-проверку")
    scene.play(
        Write(step), FadeIn(before), FadeIn(after, shift=RIGHT * 0.3),
        FadeIn(arrow), FadeIn(chip), Write(cap),
    )
    scene.wait(1.8)
    cap2 = big_caption(
        "clang — компилятор (переводит код в программу); "
        "метки входа/выхода показывают, из какой строки кода",
    )
    scene.play(FadeOut(cap), Write(cap2))
    scene.wait(2.0)
    fade_all(scene)


def _step_shadow_word(scene: Scene) -> None:
    step = Text(
        "ШАГ 2: Тень каждой ячейки — дневник «кто трогал последним»", font_size=30,
    ).to_edge(UP, buff=0.4)
    fields = report_panel(
        [
            "Тень (64 бита):  номер потока | метка времени | читал или писал | размер | где именно",
            "у каждых 8 байт памяти — своя тень; адрес тени вычисляется мгновенно",
        ],
        font_size=20,
    ).move_to([0, 1.5, 0])
    cell = memory_cell("counter", "int").move_to([-2.0, -0.8, 0])
    word = report_panel(
        ["T1, метка 5, писал, 4 байта"], font_size=24,
    ).next_to(cell, RIGHT, buff=0.8)
    arrow = Arrow(
        cell.get_right() + RIGHT * 0.1, word.get_left() + LEFT * 0.1,
        stroke_width=5, buff=0.05,
    )
    cap = big_caption("T1 записал counter — тень запомнила: кто, когда, чем")
    scene.play(Write(step), FadeIn(fields))
    scene.play(
        FadeIn(cell), FadeIn(arrow), FadeIn(word, shift=RIGHT * 0.2), Write(cap),
    )
    scene.wait(2.2)
    fade_all(scene)


def _step_state_machine(scene: Scene) -> None:
    step = Text(
        "ШАГ 3: Проверка при каждом касании памяти (упрощённо)",
        font_size=26,
    ).to_edge(UP, buff=0.4)
    code = CodeWalkthrough([
        "новое касание: сейчас — T2, метка 6, читал",
        "для каждой старой записи в тени:",
        "    если место пустое → записать и запомнить",
        "    если те же байты и другой поток:",
        "        если новый НЕ ВИДЕЛ старый:",
        "            ГОНКА — нашёл!",
    ], c_syntax=False)
    code.panel.to_edge(LEFT, buff=0.6).shift(DOWN * 0.4)
    old_c = report_panel(["старое: T1, метка 5, писал"], font_size=24).move_to([3.6, 1.0, 0])
    new_c = report_panel(["сейчас: T2, метка 6, читал"], font_size=24).move_to([3.6, -0.2, 0])
    verdict = Text(
        "метка 5 > увидено 0 → ГОНКА!", font_size=26, color=RACE_RED,
    ).move_to([3.6, -1.6, 0])
    cap = big_caption("T2 не видел запись T1 — касания одновременны")
    scene.play(Write(step), FadeIn(code.panel), FadeIn(old_c), FadeIn(new_c), Write(cap))
    for i in (0, 1, 3, 4, 5):
        scene.play(code.light(i))
    scene.wait(1.0)
    scene.play(Write(verdict))
    scene.wait(2.0)
    fade_all(scene)


def _step_event_trace(scene: Scene, run: ExampleRun) -> None:
    step = Text(
        "ШАГ 4: Дневник событий — откуда в отчёте строки кода", font_size=30,
    ).to_edge(UP, buff=0.4)
    buf_note = Text(
        "TSan записывает КАЖДОЕ касание памяти в дневник",
        font_size=22, color=GREY_A,
    ).next_to(step, DOWN, buff=0.25)
    panel = report_panel(report_lines(run), font_size=20).move_to([0, -0.6, 0])
    cap = big_caption(
        "настоящий WARNING (предупреждение) из нашего прогона: "
        "строки кода ОБОИХ касаний",
    )
    scene.play(Write(step), FadeIn(buf_note))
    scene.play(FadeIn(panel, shift=UP * 0.3), Write(cap))
    scene.wait(2.5)
    fade_all(scene)


def play_race_movie(scene: Scene, run: ExampleRun) -> None:
    _title(scene)
    _intro_example(scene)
    _step_instrumentation(scene)
    _step_shadow_word(scene)
    _step_state_machine(scene)
    _step_event_trace(scene, run)
    screen = result_screen(
        "TSan ПОЙМАЛ",
        [
            "вставленные проверки → тень → «кто кого видел» = WARNING",
            f"{counter_line(run)}  вместо 200000",
            warning_line(run),
        ],
        RACE_RED,
    )
    scene.play(Write(screen[0]), *[FadeIn(t) for t in screen[1]])
    scene.wait(3.0)
    fade_all(scene)
