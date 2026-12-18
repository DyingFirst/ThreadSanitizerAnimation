"""Ролик 1: как TSan ловит гонку данных — пример, 4 шага логики, настоящий WARNING."""
from __future__ import annotations

import re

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
from ..runner import ExampleRun, IR_COMMAND, RACE_DEMO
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


_CREATED_BY_RE = re.compile(
    r"Thread (T\d+) \([^)]*\) created by main thread at:\n"
    r"\s*#0 pthread_create[^\n]*\n"
    r"\s*#1 main (\S+)"
)


def created_by_lines(run: ExampleRun) -> list[str]:
    """Настоящий фрагмент отчёта «Thread T… created by main thread at:»
    (порядок создания: T1, T2); пусто, если stderr без блока."""
    found = _CREATED_BY_RE.findall(run.stderr)
    return [
        f"Thread {tid} created by main thread at: {loc}"
        for tid, loc in sorted(found)
    ]


IR_COMMAND_LINE = "$ " + " ".join(IR_COMMAND) + " race_demo.c"
IR_ELLIPSIS = "  ..."
_IR_LABEL_RE = re.compile(r"\w+:")
_IR_LOOP_TAIL_RE = re.compile(r", !llvm\.loop !\d+")


def _ir_function(ir: str, name: str, *, loop: bool) -> list[str]:
    """Тело функции из LLVM IR: команды clang, строки с вызовами __tsan_*, прочее — «...».
    loop=True сохраняет блоки цикла (условие и тело с записью в @counter)."""
    lines = ir.splitlines()
    start = next(i for i, ln in enumerate(lines) if ln.startswith("define ") and f"@{name}(" in ln)
    end = next(i for i in range(start, len(lines)) if lines[i].strip() == "}")
    body = [
        cleaned for cleaned in (
            _IR_LOOP_TAIL_RE.sub("", ln.split("; preds", 1)[0]).rstrip()
            for ln in lines[start:end + 1]
        ) if cleaned
    ]
    if not loop:
        calls = [ln for ln in body if "__tsan_" in ln]
        return [body[0], IR_ELLIPSIS, *calls, IR_ELLIPSIS, body[-1]]
    blocks = [[body[0]]]
    for ln in body[1:-1]:
        if _IR_LABEL_RE.fullmatch(ln):
            blocks.append([ln])
        else:
            blocks[-1].append(ln)
    out: list[str] = []
    for k, block in enumerate(blocks):
        if k == 0:
            wanted = [block[0]] + [
                ln for ln in block[1:] if "__tsan_" in ln or "llvm.returnaddress" in ln
            ]
        elif k == 1 or any("__tsan_" in ln for ln in block):
            wanted = [ln for ln in block if not ln.startswith("  br label")]
        else:
            wanted = []
        out += wanted
        if k < len(blocks) - 1 and len(wanted) < len(block):
            out.append(IR_ELLIPSIS)
    out.append(body[-1])
    return [ln for n, ln in enumerate(out)
            if not (ln == IR_ELLIPSIS and n and out[n - 1] == IR_ELLIPSIS)]


def proof_lines(ir: str) -> list[str]:
    """Панель-доказательство: команда clang и строки LLVM IR с вызовами __tsan_* (настоящий вывод)."""
    return [IR_COMMAND_LINE, *_ir_function(ir, "worker", loop=True),
            *_ir_function(ir, "main", loop=False)]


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


def _what_is_threads(scene: Scene) -> None:
    screen = result_screen(
        "T1 и T2 — что это?",
        [
            "T — от слова Thread, «поток»",
            "поток — часть программы, которая работает отдельно "
            "и одновременно с остальными",
            "pthread_create — создать новый поток (документация: "
            "create a new thread)",
            "main создаёт два: первый — T1, второй — T2",
        ],
        BLUE,
    )
    scene.play(Write(screen[0]), *[FadeIn(t) for t in screen[1]])
    scene.wait(3.2)
    fade_all(scene)


def _intro_example(scene: Scene) -> None:
    worker = CodeWalkthrough(source_lines(RACE_DEMO, "void *worker"))
    worker.panel.to_edge(LEFT, buff=0.6).shift(UP * 0.3)
    cap = big_caption(
        "worker — функция: 100000 раз прибавить 1 к counter "
        "(прочитать → +1 → записать)",
    )
    scene.play(FadeIn(worker.panel), Write(cap))
    scene.play(worker.light(worker.find("counter++"), color=ORANGE))
    scene.wait(1.2)
    fade_all(scene)

    _what_is_threads(scene)

    main_code = CodeWalkthrough(source_lines(RACE_DEMO, "int main"))
    main_code.panel.to_edge(LEFT, buff=0.6).shift(DOWN * 0.3)
    cap = big_caption(
        "main заводит ДВА потока (t1 и t2) — считать одновременно: так быстрее",
    )
    scene.play(FadeIn(main_code.panel), Write(cap))
    scene.play(main_code.light(main_code.find("pthread_t")))
    scene.wait(1.4)
    cap2 = big_caption(
        "pthread_create — «создать новый поток» и запустить в нём worker",
    )
    scene.play(FadeOut(cap), Write(cap2))
    for i in main_code.find_all("pthread_create"):
        scene.play(main_code.light(i))
    scene.wait(1.6)
    fade_all(scene)

    sim = ExecSim()
    cap = big_caption(
        "два потока одновременно выполняют worker — независимо и не договариваясь",
    )
    scene.play(FadeIn(sim.lanes), FadeIn(sim.cell), FadeIn(sim.value), Write(cap))
    scene.wait(1.6)
    cap2 = big_caption(
        "задумано: 100000 + 100000 = 200000 — но потоки мешают друг другу: "
        "это гонка данных",
    )
    scene.play(FadeOut(cap), Write(cap2))
    scene.wait(1.8)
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


def _step_note(scene: Scene) -> None:
    step = Text(
        "ШАГ 2: У каждой ячейки — записка «кто трогал последним»", font_size=30,
    ).to_edge(UP, buff=0.4)
    fields = report_panel(
        [
            "у КАЖДОЙ ячейки памяти — своя записка; TSan ведёт их сам",
            "в записке главное: какой поток трогал и что делал — читал или писал",
        ],
        font_size=20,
    ).move_to([0, 1.5, 0])
    cell = memory_cell("counter", "int").move_to([-2.0, -0.8, 0])
    word = report_panel(
        ["последним трогал: T1 — писал"], font_size=24,
    ).next_to(cell, RIGHT, buff=0.8)
    arrow = Arrow(
        cell.get_right() + RIGHT * 0.1, word.get_left() + LEFT * 0.1,
        stroke_width=5, buff=0.05,
    )
    cap = big_caption("поток T1 тронул counter — записка тут же обновилась")
    scene.play(Write(step), FadeIn(fields))
    scene.play(
        FadeIn(cell), FadeIn(arrow), FadeIn(word, shift=RIGHT * 0.2), Write(cap),
    )
    scene.wait(2.2)
    fade_all(scene)


def _step_check(scene: Scene) -> None:
    step = Text(
        "ШАГ 3: Проверка при каждом касании памяти (упрощённо)",
        font_size=26,
    ).to_edge(UP, buff=0.4)
    code = CodeWalkthrough([
        "новое касание: сейчас T2 читает counter",
        "глянуть в записку counter:",
        "    пусто? → написать «T2 трогал»",
        "    написано «трогал T1» — это ДРУГОЙ поток:",
        "        T2 НЕ ВИДЕЛ работу T1 → ГОНКА!",
    ], c_syntax=False)
    code.panel.to_edge(LEFT, buff=0.6).shift(DOWN * 0.4)
    old_c = report_panel(
        ["в записке: трогал T1 — писал"], font_size=24,
    ).move_to([3.6, 1.0, 0])
    new_c = report_panel(
        ["сейчас: T2 — читает"], font_size=24,
    ).move_to([3.6, -0.2, 0])
    verdict = Text(
        "T2 НЕ ВИДЕЛ работу T1 → ГОНКА!", font_size=26, color=RACE_RED,
    ).move_to([3.6, -1.6, 0])
    cap = big_caption("T2 не видел работу T1 — трогали одновременно")
    scene.play(Write(step), FadeIn(code.panel), FadeIn(old_c), FadeIn(new_c), Write(cap))
    for i in range(5):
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
        "настоящий WARNING (предупреждение) из нашего прогона",
    )
    scene.play(Write(step), FadeIn(buf_note))
    scene.play(FadeIn(panel, shift=UP * 0.3), Write(cap))
    scene.wait(1.8)
    cap2 = big_caption(
        "thread T1 и thread T2 — те самые потоки; "
        "цифры в скобках — строки их кода",
    )
    scene.play(FadeOut(cap), Write(cap2))
    scene.wait(2.2)
    created = created_by_lines(run)
    if created:
        panel2 = report_panel(created, font_size=20).move_to([0, -0.6, 0])
        cap3 = big_caption(
            "TSan сам пишет, откуда T1 и T2: main создал оба потока "
            "(строки 13 и 14)",
        )
        scene.play(FadeOut(cap2), Write(cap3))
        scene.play(FadeOut(panel), FadeIn(panel2, shift=UP * 0.3))
        scene.wait(2.4)
    fade_all(scene)


def play_race_movie(scene: Scene, run: ExampleRun) -> None:
    _title(scene)
    _intro_example(scene)
    _step_instrumentation(scene)
    _step_note(scene)
    _step_check(scene)
    _step_event_trace(scene, run)
    screen = result_screen(
        "TSan ПОЙМАЛ",
        [
            "вставленные проверки → записка «кто трогал» → «кто кого не видел» = WARNING",
            f"{counter_line(run)}  вместо 200000",
            warning_line(run),
        ],
        RACE_RED,
    )
    scene.play(Write(screen[0]), *[FadeIn(t) for t in screen[1]])
    scene.wait(3.0)
    fade_all(scene)
