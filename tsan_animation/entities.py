"""Фабрики mobject-ов сущностей TSan (дорожки, ячейки, часы, панели)."""
from __future__ import annotations

from manim import (
    BLACK,
    DOWN,
    GREY_A,
    GREY_B,
    LEFT,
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


def shadow_entry(tid: str | None, epoch: int | None, rw: str | None) -> VGroup:
    rect = RoundedRectangle(width=1.5, height=0.7, corner_radius=0.08)
    rect.set_stroke(GREY_B, 1.5).set_fill(BLACK, 0.4)
    txt = Text(
        f"({tid or '—'}, {epoch if epoch is not None else '—'}, {rw or '—'})",
        font_size=15,
    )
    txt.move_to(rect)
    return VGroup(rect, txt)


def clock_bar(title: str, entries: dict[str, int]) -> VGroup:
    head = Text(title, font_size=20)
    chips = VGroup(
        *[Text(f"{k}:{v}", font_size=19) for k, v in entries.items()],
    ).arrange(RIGHT, buff=0.35)
    inner = VGroup(head, chips).arrange(DOWN, buff=0.1)
    return _box(inner, _PANEL_FILL)


def report_panel(lines: list[str], font_size: int = 16) -> VGroup:
    texts = VGroup(
        *[Text(line, font_size=font_size) for line in lines],
    ).arrange(DOWN, aligned_edge=LEFT, buff=0.1)
    return _box(texts, BLACK, pad_w=0.55, pad_h=0.5)


def code_panel(lines: list[str], highlight: str = "", hl_color=YELLOW,
               comment_color=None, font_size: int = 19) -> VGroup:
    """Панель кода: `highlight`-подстрока красится в hl_color,
    комментарии «// …» — в comment_color (если задан)."""
    texts = []
    for line in lines:
        t2c: dict = {}
        if highlight and highlight in line:
            t2c[highlight] = hl_color
        if comment_color is not None and "//" in line:
            t2c[line[line.index("//"):]] = comment_color
        texts.append(Text(line, font_size=font_size, t2c=t2c or None))
    body = VGroup(*texts).arrange(DOWN, aligned_edge=LEFT, buff=0.14)
    return _box(body, _PANEL_FILL)
