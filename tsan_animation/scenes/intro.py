"""Обучающий пролог: инструментация → shadow memory → векторные часы."""
from __future__ import annotations

from manim import (
    BLACK,
    DOWN,
    FadeIn,
    FadeOut,
    GrowArrow,
    GREEN_E,
    ITALIC,
    LEFT,
    RIGHT,
    ReplacementTransform,
    RoundedRectangle,
    Scene,
    Text,
    UP,
    VGroup,
    WHITE,
    Write,
    Arrow,
    Create,
    YELLOW,
)

from ..entities import clock_bar, code_panel, shadow_entry
from ..theme import RACE_RED

_MEM_FILL = "#22303f"


def _fade_all(scene: Scene) -> None:
    scene.play(*[FadeOut(m) for m in scene.mobjects])
    scene.clear()


def play_intro(scene: Scene) -> None:
    _instrumentation(scene)
    _shadow(scene)
    _clocks(scene)


def _instrumentation(scene: Scene) -> None:
    title = Text("1. Инструментация", font_size=30).to_edge(UP, buff=0.4)
    src = code_panel([
        "int x = 0;",
        "",
        "T1: x = x + 1;    T2: x = x + 1;",
    ]).to_edge(LEFT, buff=0.7).shift(DOWN * 0.6)
    arrow = Arrow(
        src.get_right() + RIGHT * 0.35, src.get_right() + RIGHT * 2.5, stroke_width=5,
    )
    clang = Text("clang\n-fsanitize=thread", font_size=17).next_to(arrow, UP, buff=0.1)
    dst = code_panel([
        "x = x + 1;",
        "__tsan_write8(&x);   // вставлено",
        "__tsan_func_exit();",
    ], highlight="__tsan_write8").to_edge(RIGHT, buff=0.7).shift(DOWN * 0.6)
    cap = Text(
        "перед каждым доступом к памяти — вызов runtime TSan",
        font_size=20,
    ).to_edge(DOWN, buff=0.5)
    scene.play(Write(title), FadeIn(src))
    scene.wait(0.8)
    scene.play(GrowArrow(arrow), Write(clang))
    scene.wait(0.5)
    scene.play(FadeIn(dst, shift=RIGHT * 0.4), Write(cap))
    scene.wait(1.6)
    _fade_all(scene)


def _shadow(scene: Scene) -> None:
    title = Text("2. Теневая память (shadow memory)", font_size=30).to_edge(UP, buff=0.4)
    rect = RoundedRectangle(width=3.6, height=1.1, corner_radius=0.1)
    rect.set_stroke(WHITE, 2).set_fill(_MEM_FILL, 0.9)
    app = VGroup(rect, Text("app: 8 байт (x)", font_size=20).move_to(rect)).shift(UP * 1.2)
    cells = VGroup(
        *[shadow_entry(None, None, None) for _ in range(4)],
    ).arrange(RIGHT, buff=0.2)
    arrow = Arrow(app.get_bottom() + DOWN * 0.15, cells.get_top() + UP * 0.15, stroke_width=4)
    caps = VGroup(
        Text("1 гранул (8 байт) → 4 shadow-ячейки", font_size=20),
        Text("ячейка = (TID, E, R/W): кто, в какую эпоху, чем", font_size=19),
    ).arrange(DOWN, buff=0.2).to_edge(DOWN, buff=0.5)
    cells.next_to(arrow, DOWN, buff=0.3)
    example = shadow_entry("T1", 5, "W").next_to(cells, RIGHT, buff=0.7)
    expl = Text("«T1 писал в эпоху 5»", font_size=18, slant=ITALIC).next_to(example, DOWN, buff=0.2)
    scene.play(Write(title), FadeIn(app))
    scene.play(GrowArrow(arrow))
    scene.play(FadeIn(cells), Write(caps))
    scene.wait(0.8)
    scene.play(FadeIn(example), Write(expl))
    scene.wait(1.6)
    _fade_all(scene)


def _clocks(scene: Scene) -> None:
    title = Text("3. Векторные часы и happens-before", font_size=30).to_edge(UP, buff=0.4)
    rule = Text(
        "доступ упорядочен (старый) ⇔ E ≤ clock[TID]", font_size=22,
    ).next_to(title, DOWN, buff=0.3)
    c1 = clock_bar("clock T1", {"T1": 5, "T2": 0}).shift(LEFT * 3.8 + DOWN * 0.9)
    m0 = clock_bar("mutex m", {"T1": 0, "T2": 0}).shift(UP * 0.3)
    c2 = clock_bar("clock T2", {"T1": 0, "T2": 3}).shift(RIGHT * 3.8 + DOWN * 0.9)
    a1 = Arrow(c1.get_top() + UP * 0.2, m0.get_left() + LEFT * 0.1, stroke_width=4)
    a2 = Arrow(m0.get_right() + RIGHT * 0.1, c2.get_top() + UP * 0.2, stroke_width=4)
    l1 = Text("unlock(m): release", font_size=17).next_to(a1, LEFT, buff=0.18).shift(DOWN * 0.1)
    l2 = Text("lock(m): acquire", font_size=17).next_to(a2, RIGHT, buff=0.18).shift(DOWN * 0.1)
    ok = Text(
        "после acquire: clock T2[T1] = 5 → запись T1 «видна» → гонки нет",
        font_size=19, color=GREEN_E,
    ).to_edge(DOWN, buff=1.15)
    race = Text(
        "без lock: clock T2[T1] = 0, а E = 5 > 0 → DATA RACE",
        font_size=20, color=RACE_RED,
    ).to_edge(DOWN, buff=0.55)
    scene.play(Write(title), Write(rule))
    scene.play(Create(c1), Create(m0), Create(c2))
    scene.wait(0.6)
    scene.play(GrowArrow(a1), Write(l1))
    m1 = clock_bar("mutex m", {"T1": 5, "T2": 0}).move_to(m0)
    scene.play(ReplacementTransform(m0, m1))
    scene.play(GrowArrow(a2), Write(l2))
    c2b = clock_bar("clock T2", {"T1": 5, "T2": 4}).move_to(c2)
    scene.play(ReplacementTransform(c2, c2b))
    scene.play(Write(ok))
    scene.wait(1.0)
    scene.play(Write(race))
    scene.wait(1.8)
    _fade_all(scene)
