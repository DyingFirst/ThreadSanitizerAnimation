# tsan_animation/layout.py
"""Раскладочные хелперы: короткие подписи, подгонка ширины текста, проверка коллизий."""
from __future__ import annotations

from manim import Arrow, Text, config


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


def _bbox(m) -> tuple[float, float, float, float]:
    return (m.get_left()[0], m.get_right()[0], m.get_bottom()[1], m.get_top()[1])


def _seg(m: Arrow) -> tuple[tuple[float, float], tuple[float, float]]:
    s, e = m.get_start(), m.get_end()
    return (s[0], s[1]), (e[0], e[1])


def _point_in_rect(p, r) -> bool:
    return r[0] <= p[0] <= r[1] and r[2] <= p[1] <= r[3]


def _on_seg(p, q, r) -> bool:
    """r лежит на отрезке pq (при коллинеарности)."""
    return (min(p[0], q[0]) - 1e-9 <= r[0] <= max(p[0], q[0]) + 1e-9
            and min(p[1], q[1]) - 1e-9 <= r[1] <= max(p[1], q[1]) + 1e-9)


def _orient(a, b, c) -> float:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _seg_seg(p1, q1, p2, q2) -> bool:
    o1, o2 = _orient(p1, q1, p2), _orient(p1, q1, q2)
    o3, o4 = _orient(p2, q2, p1), _orient(p2, q2, q1)
    if o1 * o2 < 0 and o3 * o4 < 0:
        return True
    if abs(o1) < 1e-9 and _on_seg(p1, q1, p2):
        return True
    if abs(o2) < 1e-9 and _on_seg(p1, q1, q2):
        return True
    if abs(o3) < 1e-9 and _on_seg(p2, q2, p1):
        return True
    if abs(o4) < 1e-9 and _on_seg(p2, q2, q1):
        return True
    return False


def _seg_rect(p, q, r) -> bool:
    if _point_in_rect(p, r) or _point_in_rect(q, r):
        return True
    corners = [(r[0], r[2]), (r[1], r[2]), (r[1], r[3]), (r[0], r[3])]
    return any(
        _seg_seg(p, q, corners[i], corners[(i + 1) % 4]) for i in range(4)
    )


def _hit(a, b, margin: float) -> bool:
    a_arrow, b_arrow = isinstance(a, Arrow), isinstance(b, Arrow)
    if a_arrow and b_arrow:
        p1, q1 = _seg(a)
        p2, q2 = _seg(b)
        return _seg_seg(p1, q1, p2, q2)
    if a_arrow or b_arrow:
        arr, other = (a, b) if a_arrow else (b, a)
        p, q = _seg(arr)
        return _seg_rect(p, q, _bbox(other))
    ax0, ax1, ay0, ay1 = _bbox(a)
    bx0, bx1, by0, by1 = _bbox(b)
    ix = min(ax1, bx1) - max(ax0, bx0)
    iy = min(ay1, by1) - max(ay0, by0)
    return ix > margin and iy > margin


def assert_no_overlaps(named: dict, margin: float = 0.05) -> None:
    """Проваливается, если какая-то пара mobject-ов пересекается.

    Arrow проверяется как отрезок (его bbox огромен, а «чернила» — линия).
    """
    items = list(named.items())
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            (na, a), (nb, b) = items[i], items[j]
            assert not _hit(a, b, margin), f"{na} × {nb}: пересекаются"


def assert_in_frame(named: dict, tol: float = 0.05) -> None:
    """Проваливается, если mobject выходит за рамку кадра."""
    fw, fh = config.frame_width / 2, config.frame_height / 2
    for n, m in named.items():
        x0, x1, y0, y1 = _bbox(m)
        assert x0 >= -fw - tol, f"{n}: вышел за левый край ({x0:.2f} < {-fw:.2f})"
        assert x1 <= fw + tol, f"{n}: вышел за правый край ({x1:.2f} > {fw:.2f})"
        assert y0 >= -fh - tol, f"{n}: вышел за нижний край ({y0:.2f})"
        assert y1 <= fh + tol, f"{n}: вышел за верхний край ({y1:.2f})"
