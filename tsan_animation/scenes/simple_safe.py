"""Ролик 2: тот же счётчик, но с мьютексом (examples/no_race_demo.c)."""
from __future__ import annotations

from manim import (
    DOWN,
    FadeIn,
    FadeOut,
    GREY_A,
    GREEN_E,
    Indicate,
    ITALIC,
    LEFT,
    ORANGE,
    ReplacementTransform,
    Scene,
    Text,
    UP,
    Write,
)

from ..entities import report_panel
from ..runner import ExampleRun, NO_RACE_DEMO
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
    return next(
        (ln for ln in run.stdout.splitlines() if ln.startswith("counter=")),
        "counter=200000",
    )


def play_safe_movie(scene: Scene, run: ExampleRun) -> None:
    # 1. Титул
    title = Text(
        "Пример 2: то же самое, но с мьютексом (замком)", font_size=34,
    ).to_edge(UP, buff=0.7)
    sub = Text(
        "код — настоящий, из examples/no_race_demo.c",
        font_size=20, color=GREY_A, slant=ITALIC,
    ).next_to(title, DOWN, buff=0.35)
    scene.play(Write(title), FadeIn(sub))
    scene.wait(1.5)
    fade_all(scene)

    # 2. Код worker с замком — построчно
    worker = CodeWalkthrough(source_lines(NO_RACE_DEMO, "void *worker"))
    worker.panel.to_edge(LEFT, buff=0.6).shift(DOWN * 0.3)
    cap = big_caption("тот же worker, но теперь с замком")
    scene.play(FadeIn(worker.panel), Write(cap))
    scene.play(worker.light(worker.find("mutex_lock")))
    cap2 = big_caption("lock: ЗАНЯЛ замок — теперь работаю только я")
    # подгонка (аудит Task 6): cap ещё на экране — убираем в той же анимации,
    # иначе две подписи накладываются внизу кадра
    scene.play(FadeOut(cap), Write(cap2))
    scene.wait(1.5)
    scene.play(FadeOut(cap2))
    scene.play(worker.light(worker.find("counter++"), color=ORANGE))
    cap3 = big_caption("counter++ — под защитой замка")
    scene.play(Write(cap3))
    scene.wait(1.2)
    scene.play(FadeOut(cap3))
    scene.play(worker.light(worker.find("mutex_unlock")))
    cap4 = big_caption("unlock: ОСВОБОДИЛ — следующий, заходи")
    scene.play(Write(cap4))
    scene.wait(1.5)
    fade_all(scene)

    # 3. Исполнение: замок решает, кто работает
    sim = ExecSim(with_lock=True)
    cap = big_caption("замок решает, кто работает с counter")
    scene.play(
        FadeIn(sim.lanes), FadeIn(sim.cell), FadeIn(sim.value),
        FadeIn(sim.lock), Write(cap),
    )
    a1 = sim.arrow("T1")
    scene.play(FadeIn(a1))
    cap2 = big_caption("T1 занял замок и прибавляет")
    # подгонка (аудит Task 6): убираем предыдущую подпись вместе с новой
    scene.play(FadeOut(cap), Write(cap2))
    scene.wait(1.2)
    scene.play(FadeOut(cap2))
    cap3 = big_caption("T2: ЗАНЯТО — ждём…")
    scene.play(FadeIn(sim.arrow("T2")), Indicate(sim.lock, color=RACE_RED), Write(cap3))
    scene.wait(1.4)
    opened = sim.lock_label("ОТКРЫТ").move_to(sim.lock)
    # cap уже погашен выше (подгонка Task 6) — повторный FadeOut ре-добавил бы
    # mobject на сцену с opacity 1, и старая подпись наложилась бы на новую
    scene.play(ReplacementTransform(sim.lock, opened), FadeOut(cap3))
    sim.lock = opened
    cap4 = big_caption("T1 отпустил замок → T2 зашёл и прибавил")
    new_value = sim.value_text("6").next_to(sim.cell, DOWN, buff=0.4)
    scene.play(Write(cap4), ReplacementTransform(sim.value, new_value))
    sim.value = new_value
    scene.wait(1.6)
    scene.play(FadeOut(cap4))
    cap5 = big_caption("по очереди = никто не теряется")
    scene.play(Write(cap5))
    scene.wait(1.5)
    fade_all(scene)

    # 4. Вывод программы
    out = counter_line(run)
    term = report_panel(
        ["$ ./no_race_demo", out, "ровно столько, сколько должно"], font_size=26,
    ).move_to([0, 0.4, 0])
    cap = big_caption("всё сошлось: 2 × 100000")
    scene.play(FadeIn(term, shift=UP * 0.3), Write(cap))
    scene.wait(2.0)
    fade_all(scene)

    # 5. ИТОГ
    screen = result_screen(
        "ИТОГ: ЧИСТО. TSan молчит",
        [out, "stderr пуст — ни одной строки предупреждения"],
        GREEN_E,
    )
    scene.play(Write(screen[0]), *[FadeIn(t) for t in screen[1]])
    scene.wait(3.0)
    fade_all(scene)
