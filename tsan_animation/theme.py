"""Палитра и стили анимации."""
from manim import (
    BLUE,
    GREY_B,
    GREEN,
    MAROON,
    ORANGE,
    PURPLE,
    RED,
    TEAL,
    ManimColor,
)

PALETTE = [BLUE, TEAL, GREEN, PURPLE, MAROON, ORANGE]
RACE_RED = RED
MAIN_COLOR = GREY_B


def thread_color(label: str) -> ManimColor:
    """Цвет потока по метке: T1..Tn — из палитры циклически, main — серый."""
    if label.startswith("T") and label[1:].isdigit():
        return PALETTE[(int(label[1:]) - 1) % len(PALETTE)]
    return MAIN_COLOR
