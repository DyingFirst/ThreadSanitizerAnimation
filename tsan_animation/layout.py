# tsan_animation/layout.py
"""Раскладочные хелперы: короткие подписи, подгонка ширины текста, проверка коллизий."""
from __future__ import annotations

from manim import Text


def short_loc(path: str, max_chars: int = 24) -> str:
    """Короткая подпись места: basename, при переполнении — «…» + хвост (номер строки важнее начала)."""
    s = path.strip()
    if len(s) <= max_chars:
        return s
    base = s.rsplit("/", 1)[-1]
    if len(base) <= max_chars:
        return base
    return "…" + base[-(max_chars - 1):]


def wrap_lines(text: str, max_chars: int) -> list[str]:
    """Перенос строки по словам; слово длиннее max_chars рубится принудительно."""
    words = text.split()
    if not words:
        return [""]
    lines: list[str] = []
    cur = ""
    for w in words:
        if cur and len(cur) + 1 + len(w) > max_chars:
            lines.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    lines.append(cur)
    out: list[str] = []
    for ln in lines:
        while len(ln) > max_chars:
            out.append(ln[:max_chars])
            ln = ln[max_chars:]
        out.append(ln)
    return out


def fit_text(text: str, font_size: int, max_width: float,
             min_size: int = 12, **text_kwargs) -> Text:
    """Text, вписанный в max_width: сначала понижение кегля, затем обрезка с «…»."""
    t = Text(text, font_size=font_size, **text_kwargs)
    while t.width > max_width and font_size > min_size:
        font_size -= 1
        t = Text(text, font_size=font_size, **text_kwargs)
    while t.width > max_width and len(text) > 4:
        text = text[: len(text) - 2] + "…"
        t = Text(text, font_size=font_size, **text_kwargs)
    return t
