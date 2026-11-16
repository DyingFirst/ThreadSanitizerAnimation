"""Движок наглядной анимации: код построчно, исполнение, итог."""
from __future__ import annotations

from pathlib import Path

from manim import (
    Arrow,
    DOWN,
    FadeOut,
    GREY_B,
    LEFT,
    ORIGIN,
    RoundedRectangle,
    Scene,
    Text,
    UP,
    VGroup,
    WHITE,
    YELLOW,
)

from ..entities import code_panel, memory_cell, thread_lane
from ..layout import fit_text
from ..theme import thread_color


def source_lines(path: Path, start: str) -> list[str]:
    """Строки файла от первой, содержащей start, до «}» в начале строки
    (включительно) — вырезка функции целиком."""
    out: list[str] = []
    for ln in path.read_text().splitlines():
        if not out:
            if start in ln:
                out.append(ln)
            continue
        out.append(ln)
        if ln.startswith("}"):
            break
    return out


class CodeWalkthrough:
    """Панель кода с построчной подсветкой (смена цвета строки).
    panel — VGroup(фон, строки)."""

    def __init__(self, lines: list[str], font_size: int = 20,
                 c_syntax: bool = True) -> None:
        self.lines = lines
        self.panel = code_panel(lines, font_size=font_size, c_syntax=c_syntax)

    def line_center(self, i: int):
        return self.panel[1][i].get_center()

    def find(self, needle: str) -> int:
        return next((i for i, ln in enumerate(self.lines) if needle in ln), -1)

    def find_all(self, needle: str) -> list[int]:
        return [i for i, ln in enumerate(self.lines) if needle in ln]

    def light(self, i: int, color=YELLOW):
        """Анимация подсветки строки i цветом: scene.play(cw.light(i))."""
        return self.panel[1][i].animate.set_color(color)

    def unlight(self, i: int):
        """Анимация возврата строки i к белому: scene.play(cw.unlight(i))."""
        return self.panel[1][i].animate.set_color(WHITE)


class ExecSim:
    """Симуляция: дорожки T1/T2, ячейка counter со значением, замок."""

    def __init__(self, with_lock: bool = False) -> None:
        self.t1 = thread_lane("T1", "копия worker №1")
        self.t2 = thread_lane("T2", "копия worker №2")
        self.lanes = VGroup(self.t1, self.t2).arrange(DOWN, buff=1.7)
        self.lanes.to_edge(LEFT, buff=0.7).shift(DOWN * 0.6)
        self.cell = memory_cell("counter", "int").move_to([1.8, 0.6, 0])
        self.value = self.value_text("5").next_to(self.cell, DOWN, buff=0.4)
        self.lock = None
        if with_lock:
            self.lock = self.lock_label("ЗАКРЫТ")
            self.lock.next_to(self.cell, UP, buff=0.55)

    def value_text(self, v: str) -> Text:
        return Text(f"= {v}", font_size=32, color=YELLOW)

    def lock_label(self, text: str) -> VGroup:
        bg = RoundedRectangle(width=2.6, height=0.7, corner_radius=0.1)
        bg.set_stroke(GREY_B, 1.5).set_fill("#2a2a3a", 0.9)
        return VGroup(bg, Text(text, font_size=22).move_to(bg))

    def arrow(self, who: str) -> Arrow:
        lane = self.t1 if who == "T1" else self.t2
        dy = 0.25 if who == "T1" else -0.25
        return Arrow(
            lane.get_right(), self.cell.get_left() + UP * dy,
            color=thread_color(who), buff=0.08, stroke_width=5,
        )


def big_caption(text: str, color=WHITE) -> Text:
    """Крупная простая подпись-полоса внизу кадра."""
    return fit_text(text, 26, 12.8, color=color).to_edge(DOWN, buff=0.35)


def result_screen(title: str, lines: list[str], color) -> VGroup:
    """ИТОГ на весь кадр: крупный заголовок + строки под ним."""
    head = Text(title, font_size=52, color=color)
    body = VGroup(*[fit_text(ln, 24, 12.5) for ln in lines])
    body.arrange(DOWN, buff=0.35)
    return VGroup(head, body).arrange(DOWN, buff=0.8).move_to(ORIGIN)


def fade_all(scene: Scene) -> None:
    if scene.mobjects:
        scene.play(*[FadeOut(m) for m in scene.mobjects])
    scene.clear()
