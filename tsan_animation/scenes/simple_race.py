"""Ролик 1: два потока ломают один счётчик (examples/race_demo.c)."""
from __future__ import annotations

from manim import (
    Arrow,
    BLUE,
    DOWN,
    FadeIn,
    FadeOut,
    GrowArrow,
    GREY_A,
    Indicate,
    LEFT,
    ITALIC,
    ORANGE,
    ReplacementTransform,
    RIGHT,
    RoundedRectangle,
    Scene,
    Text,
    UP,
    VGroup,
    Write,
    YELLOW,
)

from ..entities import (
    code_panel,
    memory_cell,
    report_panel,
    shadow_entry,
    thread_lane,
)
from ..layout import short_loc
from ..runner import ExampleRun, RACE_DEMO
from ..theme import RACE_RED, thread_color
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


def warning_line(run: ExampleRun) -> str:
    r = run.races[0]
    f = r.current.stack[0] if r.current.stack else None
    place = f"{f.file}:{f.line}" if f is not None and f.line is not None else "?"
    return f"WARNING: ThreadSanitizer: data race  ({short_loc(place)})"


def _how_caught(scene: Scene) -> None:
    """Фаза «Как TSan ПОЙМАЛ»: три приёма на нашем counter."""
    # титул фазы
    head = Text(
        "Как ThreadSanitizer ПОЙМАЛ эту гонку?", font_size=38,
    ).to_edge(UP, buff=1.0)
    sub = Text("три приёма", font_size=26, color=GREY_A).next_to(head, DOWN, buff=0.3)
    scene.play(Write(head), FadeIn(sub))
    scene.wait(1.5)
    fade_all(scene)

    # ПРИЁМ 1: инструментация — код до/после
    before = code_panel(
        ["counter++;"], font_size=24,
    ).to_edge(LEFT, buff=0.8).shift(UP * 0.3)
    after = code_panel(
        [
            "__tsan_read4(&counter);",
            "counter = counter + 1;",
            "__tsan_write4(&counter);",
        ],
        highlight="__tsan_", hl_color=ORANGE, font_size=20,
    ).to_edge(RIGHT, buff=0.8).shift(UP * 0.3)
    arrow = Arrow(
        before.get_right() + RIGHT * 0.4, after.get_left() + LEFT * 0.4,
        stroke_width=5, buff=0.05,
    )
    chip_bg = RoundedRectangle(width=3.2, height=0.6, corner_radius=0.12)
    chip_bg.set_stroke(BLUE, 1.5).set_fill(BLUE, 0.3)
    chip = VGroup(
        chip_bg, Text("clang -fsanitize=thread", font_size=16).move_to(chip_bg),
    ).next_to(arrow, UP, buff=0.15)
    cap = big_caption("каждое чтение и запись теперь проходит через TSan")
    scene.play(
        FadeIn(before), FadeIn(after, shift=RIGHT * 0.3),
        GrowArrow(arrow), FadeIn(chip), Write(cap),
    )
    scene.wait(1.5)
    # подгонка-правило: гасим старую подпись в том же play, что пишет новую
    cap2 = big_caption("ПРИЁМ 1: clang сам вставил вызовы TSan в каждый доступ к памяти")
    scene.play(FadeOut(cap), Write(cap2))
    scene.wait(1.8)
    fade_all(scene)

    # ПРИЁМ 2: тень (shadow memory)
    lane = thread_lane("T1").to_edge(LEFT, buff=0.9).shift(UP * 0.6)
    cell = memory_cell("counter", "int").move_to([0.6, 0.6, 0])
    shadow = shadow_entry("T1", 5, "W").next_to(cell, RIGHT, buff=0.7)
    shadow_label = Text(
        "ТЕНЬ counter", font_size=16, color=GREY_A,
    ).next_to(shadow, UP, buff=0.15)
    a1 = Arrow(
        lane.get_right(), cell.get_left(),
        buff=0.08, stroke_width=5, color=thread_color("T1"),
    )
    cap = big_caption("запись T1 попала в ТЕНЬ: кто трогал последним")
    scene.play(FadeIn(lane), FadeIn(cell), FadeIn(a1), Write(cap))
    scene.play(FadeIn(shadow, shift=RIGHT * 0.2), FadeIn(shadow_label))
    scene.wait(1.5)
    cap2 = big_caption("ТЕНЬ: поток T1, эпоха 5, запись — (T1, 5, W)")
    scene.play(FadeOut(cap), Write(cap2))
    scene.wait(1.5)
    cap3 = big_caption("T2 лезет к counter → сначала СМОТРИТ в тень")
    scene.play(FadeOut(cap2), Write(cap3))
    scene.wait(1.5)
    cap4 = big_caption("ПРИЁМ 2: у каждой ячейки есть ТЕНЬ — карточка «кто трогал последним»")
    scene.play(FadeOut(cap3), Write(cap4))
    scene.wait(1.8)
    fade_all(scene)

    # ПРИЁМ 3: векторные часы — видел/не видел
    left = report_panel(
        ["запись T1:", "эпоха 5"], font_size=24,
    ).move_to([-3.6, 0.5, 0])
    right = report_panel(
        ["часы T2:", "T1 = 0 — ничего не видел"], font_size=24,
    ).move_to([3.6, 0.5, 0])
    verdict = Text(
        "5 > 0  →  T2 НЕ ВИДЕЛ запись T1", font_size=30, color=RACE_RED,
    ).next_to(VGroup(left, right), DOWN, buff=0.6)
    cap = big_caption("доступы не упорядочены (нет happens-before) → ГОНКА")
    scene.play(FadeIn(left), FadeIn(right), Write(cap))
    scene.play(Write(verdict))
    scene.wait(2.0)
    cap2 = big_caption("ПРИЁМ 3: часы каждого потока помнят, чьи записи он ВИДЕЛ")
    scene.play(FadeOut(cap), Write(cap2))
    note = Text(
        "числа условные — механика настоящая",
        font_size=16, color=GREY_A, slant=ITALIC,
    ).to_edge(UP, buff=0.3)
    scene.play(FadeIn(note))
    scene.wait(1.5)
    fade_all(scene)


def play_race_movie(scene: Scene, run: ExampleRun) -> None:
    # 1. Титул
    title = Text(
        "Пример 1: два потока, одна переменная — БЕЗ защиты", font_size=34,
    ).to_edge(UP, buff=0.7)
    sub = Text(
        "код и гонка — настоящие, из examples/race_demo.c",
        font_size=20, color=GREY_A, slant=ITALIC,
    ).next_to(title, DOWN, buff=0.35)
    scene.play(Write(title), FadeIn(sub))
    scene.wait(1.5)
    fade_all(scene)

    # 2. worker — построчно; counter++ — это ТРИ действия
    worker = CodeWalkthrough(source_lines(RACE_DEMO, "void *worker"))
    worker.panel.to_edge(LEFT, buff=0.7).shift(DOWN * 0.3)
    cap = big_caption("это функция worker — её запустят как поток")
    scene.play(FadeIn(worker.panel), Write(cap))
    i_fn = worker.find("void *worker")
    scene.play(worker.light(i_fn))
    scene.wait(1.0)
    i_inc = worker.find("counter++")
    scene.play(worker.light(i_inc, color=ORANGE), worker.unlight(i_fn))
    scene.play(FadeOut(cap))
    three = VGroup(
        Text("counter++ — это ТРИ действия:", font_size=24),
        Text("1) прочитать counter", font_size=24, color=YELLOW),
        Text("2) прибавить 1", font_size=24, color=YELLOW),
        Text("3) записать обратно", font_size=24, color=YELLOW),
    ).arrange(DOWN, buff=0.25, aligned_edge=LEFT).next_to(worker.panel, RIGHT, buff=0.8)
    cap = big_caption("не одно действие, а три!")
    scene.play(Write(three), Write(cap))
    scene.wait(2.0)
    fade_all(scene)

    # 3. main — запускает ДВЕ копии ОДНОВРЕМЕННО
    main_code = CodeWalkthrough(source_lines(RACE_DEMO, "int main"))
    main_code.panel.to_edge(LEFT, buff=0.7).shift(DOWN * 0.3)
    cap = big_caption("main запускает worker ДВА раза")
    scene.play(FadeIn(main_code.panel), Write(cap))
    for i in main_code.find_all("pthread_create"):
        scene.play(main_code.light(i))
    scene.play(FadeOut(cap))
    cap = big_caption("…и они работают ОДНОВРЕМЕННО")
    scene.play(Write(cap))
    scene.wait(1.5)
    fade_all(scene)

    # 4. Исполнение: оба читают одно и то же
    sim = ExecSim()
    cap = big_caption("оба потока лезут к counter без очереди")
    scene.play(FadeIn(sim.lanes), FadeIn(sim.cell), FadeIn(sim.value), Write(cap))
    a1 = sim.arrow("T1")
    scene.play(FadeIn(a1))
    cap2 = big_caption("T1 прочитал 5")
    # подгонка (аудит Task 6): cap ещё на экране — убираем в той же анимации
    scene.play(FadeOut(cap), Write(cap2))
    scene.wait(0.8)
    scene.play(FadeOut(cap2))
    cap3 = big_caption("T2 прочитал ТО ЖЕ 5 — T1 ещё не записал!")
    scene.play(FadeIn(sim.arrow("T2")), Indicate(sim.cell, color=YELLOW), Write(cap3))
    scene.wait(1.6)
    # cap уже погашен выше (подгонка Task 6) — повторный FadeOut ре-добавил бы
    # mobject на сцену с opacity 1, и старая подпись наложилась бы на новую
    scene.play(FadeOut(cap3))
    new_value = sim.value_text("6").next_to(sim.cell, DOWN, buff=0.4)
    scene.play(ReplacementTransform(sim.value, new_value))
    sim.value = new_value
    cap4 = big_caption("обе записали 6 — одно увеличение ПРОПАЛО")
    scene.play(Write(cap4))
    scene.wait(1.6)
    scene.play(FadeOut(cap4))
    cap5 = big_caption("…и так каждый заход, 100 000 раз")
    scene.play(Write(cap5))
    scene.wait(1.5)
    fade_all(scene)

    # 4b. Как TSan это поймал: три приёма
    _how_caught(scene)

    # 5. Вывод программы
    out = counter_line(run)
    term = report_panel(
        ["$ ./race_demo", out, "должно быть 200000  (2 × 100000)"], font_size=26,
    ).move_to([0, 0.4, 0])
    cap = big_caption("программа напечатала НЕ 200000")
    scene.play(FadeIn(term, shift=UP * 0.3), Write(cap))
    scene.wait(2.0)
    fade_all(scene)

    # 6. ИТОГ
    screen = result_screen(
        "ИТОГ: ГОНКА (data race)",
        [f"{out}  вместо 200000", warning_line(run), "ThreadSanitizer нас ПОЙМАЛ"],
        RACE_RED,
    )
    scene.play(Write(screen[0]), *[FadeIn(t) for t in screen[1]])
    scene.wait(3.0)
    fade_all(scene)
