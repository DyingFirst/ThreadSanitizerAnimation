"""Ролик 1: два потока ломают один счётчик (examples/race_demo.c)."""
from __future__ import annotations

from manim import (
    DOWN,
    FadeIn,
    FadeOut,
    GREY_A,
    Indicate,
    LEFT,
    ITALIC,
    ORANGE,
    ReplacementTransform,
    RIGHT,
    Scene,
    Text,
    UP,
    VGroup,
    Write,
    YELLOW,
)

from ..entities import report_panel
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


def warning_line(run: ExampleRun) -> str:
    r = run.races[0]
    f = r.current.stack[0] if r.current.stack else None
    place = f"{f.file}:{f.line}" if f is not None and f.line is not None else "?"
    return f"WARNING: ThreadSanitizer: data race  ({short_loc(place)})"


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
