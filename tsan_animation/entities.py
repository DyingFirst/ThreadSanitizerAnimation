"""Фабрики mobject-ов сущностей TSan (дорожки, ячейки, часы, панели)."""
from __future__ import annotations

import re

from manim import (
    BLACK,
    BLUE,
    DOWN,
    GREEN,
    GREY_A,
    GREY_B,
    LEFT,
    PURPLE,
    RIGHT,
    RoundedRectangle,
    Rectangle,
    Text,
    VGroup,
    YELLOW,
)

from .theme import thread_color

_MEM_FILL = "#22303f"
_PANEL_FILL = "#101820"


def _box(content: VGroup, fill: str, pad_w: float = 0.5, pad_h: float = 0.45) -> VGroup:
    bg = RoundedRectangle(
        width=content.width + pad_w, height=content.height + pad_h, corner_radius=0.1,
    ).set_stroke(GREY_B, 1.2).set_fill(fill, 0.85)
    content.move_to(bg)
    return VGroup(bg, content)


def thread_lane(label: str, subtitle: str = "", height: float = 0.7) -> VGroup:
    rect = RoundedRectangle(width=2.4, height=height, corner_radius=0.12)
    rect.set_stroke(thread_color(label), width=2)
    rect.set_fill(thread_color(label), opacity=0.25)
    core = VGroup(rect, Text(label, font_size=24).move_to(rect))
    if not subtitle:
        return core
    return VGroup(core, Text(subtitle, font_size=15, color=GREY_A)).arrange(
        DOWN, buff=0.08,
    )


def memory_cell(name: str, addr: str) -> VGroup:
    rect = Rectangle(width=3.2, height=1.2).set_stroke(GREY_B, 1.5).set_fill(_MEM_FILL, 0.9)
    inner = VGroup(
        Text(name, font_size=24), Text(addr, font_size=16, color=GREY_A),
    ).arrange(DOWN, buff=0.12)
    inner.move_to(rect)
    return VGroup(rect, inner)


def report_panel(lines: list[str], font_size: int = 16) -> VGroup:
    texts = VGroup(
        *[Text(line, font_size=font_size) for line in lines],
    ).arrange(DOWN, aligned_edge=LEFT, buff=0.1)
    return _box(texts, BLACK, pad_w=0.55, pad_h=0.5)


_C_KEYWORDS = (
    "int", "void", "char", "for", "if", "else", "return", "while",
    "sizeof", "static", "struct", "const", "unsigned", "long",
    "float", "double",
)

_C_RE = re.compile(
    r"//[^\n]*"
    r"|#[A-Za-z_]+"
    r'|"[^"]*"'
    r"|\b\d+\b"
    r"|\b(?:" + "|".join(_C_KEYWORDS) + r")\b"
)


def _c_t2c(line: str, highlight: str, hl_color, comment_color,
           c_syntax: bool) -> dict:
    """t2c-словарь подсветки строки кода."""
    t2c: dict = {}
    if highlight and highlight in line:
        t2c[highlight] = hl_color
    if not c_syntax:
        if comment_color is not None and "//" in line:
            t2c[line[line.index("//"):]] = comment_color
        return t2c
    matches = [m.group(0) for m in _C_RE.finditer(line)]
    for s in matches:
        if highlight and s == highlight:
            continue  # highlight имеет приоритет над C-раскраской
        # строковый ключ t2c красит все вхождения: «0» конфликтует с «100000», оставляем белый
        # (перекрывающиеся t2c-подстроки ломают manim — пропускаем вложенные).
        if any(s != other and s in other for other in matches):
            continue
        if s.startswith("//"):
            t2c[s] = comment_color if comment_color is not None else GREY_A
        elif s.startswith("#"):
            t2c[s] = PURPLE
        elif s.startswith('"'):
            t2c[s] = GREEN
        elif s.isdigit():
            t2c[s] = YELLOW
        else:
            t2c[s] = BLUE
    return t2c


def code_panel(lines: list[str], highlight: str = "", hl_color=YELLOW,
               comment_color=None, font_size: int = 19,
               c_syntax: bool = True) -> VGroup:
    """Панель кода: highlight-подстрока → hl_color; при c_syntax —
    C-раскраска (ключевые слова, числа, строки, #директивы, комментарии)."""
    texts = []
    for line in lines:
        t2c = _c_t2c(line, highlight, hl_color, comment_color, c_syntax)
        texts.append(Text(line, font_size=font_size, t2c=t2c or None))
    body = VGroup(*texts).arrange(DOWN, aligned_edge=LEFT, buff=0.14)
    return _box(body, _PANEL_FILL)
