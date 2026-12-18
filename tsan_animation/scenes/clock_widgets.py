from __future__ import annotations

from functools import lru_cache

import numpy as np
from manim import (
    BLACK,
    AddTextLetterByLetter,
    AnimationGroup,
    ArrowTriangleFilledTip,
    DOWN,
    FadeIn,
    FadeOut,
    GREY_A,
    GREY_B,
    GREY_D,
    LaggedStart,
    LEFT,
    ORANGE,
    ORIGIN,
    RIGHT,
    RoundedRectangle,
    Rectangle,
    Line,
    Text,
    Transform,
    UL,
    UP,
    VGroup,
    WHITE,
    YELLOW,
    PI,
    angle_of_vector,
)

from ..theme import thread_color
from .syntax import paint

MONO = "Menlo"
CODE_FS = 13
CODE_PITCH = 0.232
CODE_TOP = 2.82
CODE_LEFT = -6.71
BAR_X = -6.81
BAR_W = 0.05
PANEL_FILL = "#101820"
INS_COLOR = ORANGE
ANCHOR = "|"
LABEL_COL_W = 1.05
EDGE_BUFF = 0.06
EDGE_W = 2.5
EDGE_TIP = 0.2
EDGE_LABEL_FS = 13
EDGE_LABEL_BUFF = 0.08


def mono(text: str, font_size: int, color=WHITE, t2c: dict | None = None) -> Text:
    return Text(text, font=MONO, font_size=font_size, color=color, t2c=t2c)


@lru_cache(maxsize=None)
def char_advance(font_size: int) -> float:
    one = Text("M", font=MONO, font_size=font_size).width
    two = Text("MM", font=MONO, font_size=font_size).width
    return float(two - one)


def code_line(text: str, font_size: int = CODE_FS, color=WHITE, syntax: bool = True) -> Text:
    line = Text(ANCHOR + text, font=MONO, font_size=font_size, color=color)
    line.chars[0].set_opacity(0)
    line.plain = text
    if syntax:
        paint(line)
    return line


def line_glyphs(line: Text, start: int, end: int) -> VGroup:
    def idx(pos: int) -> int:
        return pos + 1 - line.plain.count(" ", 0, pos)

    return VGroup(*line.chars[idx(start):idx(end)])


def text_width(n_chars: int, font_size: int = CODE_FS) -> float:
    return n_chars * char_advance(font_size)


class ClockModel:
    def __init__(self, components, owners) -> None:
        self.components = tuple(components)
        self.clocks = {o: dict.fromkeys(self.components, 0) for o in owners}

    def get(self, owner: str, comp: str) -> int:
        return self.clocks[owner][comp]

    def vector(self, owner: str) -> tuple[int, ...]:
        return tuple(self.clocks[owner][k] for k in self.components)

    def tick(self, who: str) -> int:
        self.clocks[who][who] += 1
        return self.clocks[who][who]

    def _apply(self, into: str, values: dict) -> dict:
        changes = {}
        for k, v in values.items():
            old = self.clocks[into][k]
            if v != old:
                self.clocks[into][k] = v
                changes[k] = (old, v)
        return changes

    def merge_max(self, into: str, frm: str) -> dict:
        return self._apply(into, {
            k: max(self.clocks[into][k], self.clocks[frm][k]) for k in self.components
        })

    def copy_clock(self, into: str, frm: str) -> dict:
        return self._apply(into, dict(self.clocks[frm]))


class ClockStrip:
    def __init__(self, owner: str, model: ClockModel, *, color=None, tag: str = "",
                 with_slots: bool = True, with_header: bool = False,
                 slot_w: float = 0.95, slot_h: float = 0.62, font_size: int = 22,
                 anchor=(0.6, 0.0)) -> None:
        self.owner = owner
        self.model = model
        self.color = color if color is not None else thread_color(owner)
        self.slot_w = slot_w
        self.slot_h = slot_h
        self.font_size = font_size
        self.with_slots = with_slots
        self.label = mono(owner, font_size, color=self.color)
        self.label_block = VGroup(self.label)
        self.tag = None
        if tag:
            self.tag = mono(tag, 13, GREY_A)
            self.label_block.add(self.tag)
            self.label_block.arrange(DOWN, buff=0.05)
        self.slots = VGroup()
        self.header = VGroup()
        self.digits: dict = {}
        if with_slots:
            self._build_slots(with_header)
        self.place(anchor)

    def _build_slots(self, with_header: bool) -> None:
        for comp in self.model.components:
            slot = RoundedRectangle(width=self.slot_w, height=self.slot_h, corner_radius=0.08)
            slot.set_stroke(GREY_B, 1.2).set_fill(PANEL_FILL, 1.0)
            self.slots.add(slot)
            self.digits[comp] = mono(
                str(self.model.get(self.owner, comp)), self.font_size,
                color=self.color if comp == self.owner else WHITE,
            )
            if with_header:
                self.header.add(mono(comp, 13, GREY_A))
        self.slots.arrange(RIGHT, buff=0.12)
        self.with_slots = True

    def _layout_slots(self) -> None:
        self.slots.move_to(
            [self.anchor[0] + LABEL_COL_W, self.anchor[1], 0.0], aligned_edge=LEFT,
        )
        for i, comp in enumerate(self.model.components):
            self.digits[comp].move_to(self.slots[i])
            if len(self.header):
                self.header[i].move_to(self.slots[i]).shift(
                    UP * (self.slot_h / 2 + 0.05 + self.header[i].height / 2)
                )

    def place(self, anchor) -> None:
        self.anchor = np.array([anchor[0], anchor[1], 0.0])
        self.label_block.move_to(self.anchor, aligned_edge=LEFT)
        if not self.with_slots:
            return
        self._layout_slots()

    def parts(self) -> list:
        out = [self.label]
        if self.tag is not None:
            out.append(self.tag)
        out.extend(self.slots)
        out.extend(self.header)
        out.extend(self.digits.values())
        return out

    def slot_index(self, comp: str) -> int:
        return self.model.components.index(comp)

    def slot(self, comp: str):
        return self.slots[self.slot_index(comp)]

    def slot_center(self, comp: str):
        return self.slots[self.slot_index(comp)].get_center()

    def expand_anims(self) -> list:
        if self.with_slots:
            return []
        self._build_slots(with_header=False)
        self._layout_slots()
        return [
            *[FadeIn(s, shift=RIGHT * 0.3) for s in self.slots],
            *[FadeIn(d) for d in self.digits.values()],
        ]

    def add_header(self) -> list:
        if len(self.header):
            return []
        for comp in self.model.components:
            self.header.add(mono(comp, 13, GREY_A))
        for i in range(len(self.header)):
            self.header[i].move_to(self.slots[i]).shift(
                UP * (self.slot_h / 2 + 0.05 + self.header[i].height / 2)
            )
        return [FadeIn(h) for h in self.header]

    def flip_group(self, comp: str, value: int, color=WHITE, run_time: float = 0.45):
        old = self.digits[comp]
        new = mono(str(value), self.font_size, color=color).move_to(self.slot(comp))
        self.digits[comp] = new
        shift = UP * self.slot_h * 0.7
        return AnimationGroup(FadeOut(old, shift=shift), FadeIn(new, shift=shift), run_time=run_time)

    def tick_group(self, run_time: float = 0.45):
        value = self.model.tick(self.owner)
        return self.flip_group(self.owner, value, self.color, run_time)

    def merge_groups(self, changes: dict, run_time: float = 0.45, color=YELLOW) -> list:
        return [self.flip_group(c, new, color, run_time) for c, (_, new) in changes.items()]

    def digit_copy(self, comp: str, color=YELLOW) -> Text:
        return self.digits[comp].copy().set_color(color)

    def set_digit_color_anims(self, color=WHITE) -> list:
        return [d.animate.set_color(color) for c, d in self.digits.items() if c != self.owner]

    def right_point(self, dy: float = 0.0) -> np.ndarray:
        base = self.slots if len(self.slots) else self.label
        return np.array([base.get_right()[0] + EDGE_BUFF, base.get_center()[1] + dy, 0.0])

    def left_point(self, dy: float = 0.0) -> np.ndarray:
        return np.array(
            [self.label.get_left()[0] - EDGE_BUFF, self.label.get_center()[1] + dy, 0.0]
        )


class ShadowRow:
    def __init__(self, name: str = "counter", n_bytes: int = 4, anchor=(0.5, 2.72)) -> None:
        self.n_bytes = n_bytes
        self.n_cells = n_bytes // 2
        byte_w, byte_h, self.gap = 0.47, 0.42, 0.06
        self.cell_h = 0.5
        self.title = mono(name, 17)
        self.bytes = VGroup()
        self.cell_texts: list = []
        self.cell_labels = ["—"] * self.n_cells
        for _ in range(n_bytes):
            box = Rectangle(width=byte_w, height=byte_h)
            box.set_stroke(GREY_B, 1.2).set_fill(PANEL_FILL, 1.0)
            self.bytes.add(VGroup(box, mono("00", 12, GREY_A)))
        self.bytes.arrange(RIGHT, buff=self.gap)
        self.anchor = np.array([anchor[0], anchor[1], 0.0])
        self.cells = VGroup()
        self.links = VGroup()
        self._build_cells()
        self._place()

    def _build_cells(self) -> None:
        cell_w = 2 * self.bytes[0].width + self.gap
        for i in range(self.n_cells):
            cell = RoundedRectangle(width=cell_w, height=self.cell_h, corner_radius=0.08)
            cell.set_stroke(GREY_B, 1.2).set_fill(PANEL_FILL, 1.0)
            text = mono("—", 15, GREY_A)
            self.cells.add(VGroup(cell, text))
            self.cell_texts.append(text)
        self.cells.arrange(RIGHT, buff=self.gap)
        for _ in range(2 * self.n_cells):
            self.links.add(Line(ORIGIN, DOWN, color=GREY_D, stroke_width=1.5))

    def _place(self) -> None:
        self.bytes.move_to(self.anchor, aligned_edge=LEFT)
        self.cells.move_to(self.bytes, aligned_edge=LEFT).shift(
            DOWN * (self.bytes.height / 2 + 0.22 + self.cell_h / 2)
        )
        self.title.next_to(self.bytes, UP, buff=0.1).align_to(self.bytes, LEFT)
        left_x = self.bytes.get_left()[0]
        pair_w = 2 * self.bytes[0].width + self.gap
        for k, line in enumerate(self.links):
            i, side = divmod(k, 2)
            x = left_x + i * pair_w + side * pair_w
            line.put_start_and_end_on(
                [x, self.bytes.get_bottom()[1], 0.0],
                [x, self.cells.get_top()[1], 0.0],
            )

    def memory_parts(self) -> list:
        return [self.title, *self.bytes]

    def shadow_parts(self) -> list:
        return [*self.links, *self.cells]

    def cell_anims(self, i: int, tid: str, epoch: int, is_write: bool = True) -> list:
        self.cell_labels[i] = f"{tid} e{epoch} {'W' if is_write else 'R'}"
        new = mono(
            self.cell_labels[i], 15,
            t2c={tid: thread_color(tid), f"e{epoch}": YELLOW},
        )
        max_w = self.cells[i][0].width - 0.14
        if new.width > max_w:
            new.scale(max_w / new.width)
        new.move_to(self.cell_texts[i])
        return [Transform(self.cell_texts[i], new)]

    def cell_epoch(self, i: int, epoch: int) -> VGroup:
        word = f"e{epoch}"
        label = self.cell_labels[i]
        start = label.index(f" {word} ") + 1
        first = start - label.count(" ", 0, start)
        glyphs = self.cell_texts[i][first:first + len(word)]
        assert len(glyphs) == len(word), label
        return glyphs

    def cell_box(self, i: int):
        return self.cells[i][0]

    def flash_bytes_anims(self, k: int, n: int, color) -> list:
        return [
            self.bytes[j][0].animate.set_fill(color, 0.45).set_stroke(color, 2.0)
            for j in range(k, k + n)
        ]

    def unflash_bytes_anims(self) -> list:
        return [
            b[0].animate.set_fill(PANEL_FILL, 1.0).set_stroke(GREY_B, 1.2)
            for b in self.bytes
        ]


class EventCounter:
    def __init__(self, owners=("T1", "T2"), anchor=(5.05, 2.45), font_size: int = 15) -> None:
        self.font_size = font_size
        self.counts = dict.fromkeys(owners, 0)
        self.title = mono("счётчик событий", 13, GREY_A)
        self.labels = VGroup(*[mono(who, font_size, thread_color(who)) for who in owners])
        self.values = {who: mono("e0", font_size, YELLOW) for who in owners}
        rows = VGroup(*[VGroup(label, self.values[who]) for who, label in zip(owners, self.labels)])
        rows.arrange(DOWN, aligned_edge=LEFT, buff=0.14)
        self.title.next_to(rows, UP, buff=0.14).align_to(rows, LEFT)
        VGroup(self.title, rows).move_to([anchor[0], anchor[1], 0.0], aligned_edge=UL)
        for value in self.values.values():
            value.set_x(anchor[0] + LABEL_COL_W - value.width / 2)

    def bump(self, who: str) -> int:
        self.counts[who] += 1
        return self.counts[who]

    def flip_group(self, who: str, value: int, run_time: float = 0.45) -> AnimationGroup:
        old = self.values[who]
        new = mono(f"e{value}", self.font_size, YELLOW).move_to(old)
        self.values[who] = new
        shift = UP * 0.25
        return AnimationGroup(FadeOut(old, shift=shift), FadeIn(new, shift=shift), run_time=run_time)

    def parts(self) -> list:
        return [self.title, *self.labels, *self.values.values()]


class InstrumentedCode:
    def __init__(self, lines, *, font_size: int = CODE_FS, pitch: float = CODE_PITCH,
                 top: float = CODE_TOP, left: float = CODE_LEFT) -> None:
        self.font_size = font_size
        self.pitch = pitch
        self.top = top
        self.left = left
        self.texts: list[str] = []
        self.kinds: list[str] = []
        self.rows: list = []
        self.bars: list = []
        self.hl = None
        for ln in lines:
            self._append(ln, "src")
        self._place_all()

    def _make(self, text: str, kind: str) -> Text:
        if not text:
            blank = code_line("x", self.font_size, syntax=False).set_opacity(0)
            blank.plain = ""
            return blank
        return code_line(text, self.font_size)

    def _make_bar(self, kind: str):
        if kind == "src":
            return None
        bar = Rectangle(width=BAR_W, height=self.pitch * 0.72, fill_color=INS_COLOR,
                        fill_opacity=1.0, stroke_width=0)
        return bar

    def _append(self, text: str, kind: str) -> None:
        self.texts.append(text)
        self.kinds.append(kind)
        self.rows.append(self._make(text, kind))
        self.bars.append(self._make_bar(kind))

    def y(self, i: int) -> float:
        return self.top - i * self.pitch

    def _place(self, i: int) -> None:
        self.rows[i].move_to([self.left, 0.0, 0.0], aligned_edge=LEFT).set_y(self.y(i))
        if self.bars[i] is not None:
            self.bars[i].move_to([BAR_X, self.y(i), 0.0])

    def _place_all(self) -> None:
        for i in range(len(self.rows)):
            self._place(i)

    def __len__(self) -> int:
        return len(self.rows)

    def _off(self, i: int, m) -> bool:
        return abs(m.get_center()[1] - self.y(i)) > 1e-6

    def reflow_anims(self) -> list:
        anims = [m.animate.set_y(self.y(i)) for i, m in enumerate(self.rows) if self._off(i, m)]
        anims += [b.animate.set_y(self.y(i)) for i, b in enumerate(self.bars)
                  if b is not None and self._off(i, b)]
        return anims

    def find(self, needle: str) -> int:
        return next(i for i, t in enumerate(self.texts) if needle in t)

    def text(self, i: int) -> str:
        return self.texts[i]

    def bars_of(self, kinds) -> list:
        return [b for b, k in zip(self.bars, self.kinds) if b is not None and k in kinds]

    def _wrapper(self, m: Text) -> VGroup | None:
        if not m.plain:
            return None
        return VGroup(*m.chars[1:])

    def _swap(self, scene, pairs) -> None:
        for m, w in pairs:
            scene.remove(w)
            scene.add(m)

    def type_in(self, scene, time_per_char: float = 0.03, lag_ratio: float = 0.25) -> None:
        pairs = [(m, self._wrapper(m)) for m in self.rows if m.plain]
        anims = [
            AddTextLetterByLetter(w, time_per_char=time_per_char,
                                  run_time=time_per_char * len(w.submobjects) + 0.08)
            for _, w in pairs
        ]
        scene.play(LaggedStart(*anims, lag_ratio=lag_ratio))
        self._swap(scene, pairs)

    def insert_after(self, scene, i: int, lines, kind: str = "ins", run_time: float = 0.55) -> list:
        new = []
        for k, text in enumerate(lines):
            m = self._make(text, kind)
            bar = self._make_bar(kind)
            self.texts.insert(i + 1 + k, text)
            self.kinds.insert(i + 1 + k, kind)
            self.rows.insert(i + 1 + k, m)
            self.bars.insert(i + 1 + k, bar)
            new.append(m)
        for j in range(i + 1, len(self.rows)):
            self._place(j)
        pairs = [(m, self._wrapper(m)) for m in new if m.plain]
        new_bars = [b for b in self.bars[i + 1:i + 1 + len(lines)] if b is not None]
        scene.play(*[FadeIn(w, shift=RIGHT * 0.25) for _, w in pairs],
                   *[FadeIn(b, shift=RIGHT * 0.25) for b in new_bars], *self.reflow_anims(),
                   run_time=run_time)
        self._swap(scene, pairs)
        return new

    def replace(self, scene, i: int, text: str, kind: str = "src", run_time: float = 0.5) -> None:
        new = self._make(text, kind)
        new.move_to([self.left, 0.0, 0.0], aligned_edge=LEFT).set_y(self.y(i))
        old = self.rows[i]
        old_bar = self.bars[i]
        new_bar = self._make_bar(kind)
        if new_bar is not None:
            new_bar.move_to([BAR_X, self.y(i), 0.0])
        w = self._wrapper(new)
        anims = [FadeOut(old, shift=UP * 0.15)]
        if w is not None:
            anims.append(FadeIn(w, shift=UP * 0.15))
        if old_bar is not None:
            anims.append(FadeOut(old_bar))
        if new_bar is not None:
            anims.append(FadeIn(new_bar))
        scene.play(*anims, run_time=run_time)
        if w is not None:
            self._swap(scene, [(new, w)])
        self.rows[i] = new
        self.texts[i] = text
        self.kinds[i] = kind
        self.bars[i] = new_bar

    def remove_where(self, scene, kinds, run_time: float = 0.6) -> None:
        keep = [j for j, k in enumerate(self.kinds) if k not in kinds]
        doomed = [m for j, m in enumerate(self.rows) if j not in keep]
        doomed_bars = [b for j, b in enumerate(self.bars) if j not in keep and b is not None]
        self.rows = [self.rows[j] for j in keep]
        self.texts = [self.texts[j] for j in keep]
        self.kinds = [self.kinds[j] for j in keep]
        self.bars = [self.bars[j] for j in keep]
        scene.play(*[FadeOut(m, shift=LEFT * 0.25) for m in doomed],
                   *[FadeOut(b, shift=LEFT * 0.25) for b in doomed_bars], *self.reflow_anims(),
                   run_time=run_time)

    def glyph_span(self, i: int, start: int, end: int) -> VGroup:
        return line_glyphs(self.rows[i], start, end)

    def copy_span(self, i: int, start: int, end: int, color=YELLOW) -> VGroup:
        return self.glyph_span(i, start, end).copy().set_color(color)

    def hl_target(self, i: int, start: int = 0, end: int | None = None, color=YELLOW):
        if end is None:
            end = len(self.texts[i])
        span = self.glyph_span(i, start, end)
        rect = RoundedRectangle(
            width=max(span.width + 0.16, 0.2), height=self.pitch * 0.9, corner_radius=0.05,
        )
        rect.set_stroke(color, 2).set_fill(color, 0.1).move_to(span)
        return rect

    def highlight(self, scene, i: int, start: int = 0, end: int | None = None,
                  color=YELLOW, run_time: float = 0.35) -> None:
        target = self.hl_target(i, start, end, color)
        if self.hl is None:
            self.hl = target
            scene.play(FadeIn(self.hl), run_time=run_time)
        else:
            scene.play(Transform(self.hl, target), run_time=run_time)

    def hide_highlight(self, scene, run_time: float = 0.25) -> None:
        if self.hl is not None:
            scene.play(FadeOut(self.hl), run_time=run_time)
            self.hl = None

    def _live_bars(self) -> list:
        return [b for b in self.bars if b is not None]

    def dim_anims(self, opacity: float = 0.45) -> list:
        return [m.animate.set_opacity(opacity if t else 0) for m, t in zip(self.rows, self.texts)] + [
            b.animate.set_opacity(opacity) for b in self._live_bars()
        ]

    def undim_anims(self) -> list:
        return [m.animate.set_opacity(1.0 if t else 0) for m, t in zip(self.rows, self.texts)] + [
            b.animate.set_opacity(1.0) for b in self._live_bars()
        ]

    def group(self) -> VGroup:
        return VGroup(*[m for m, t in zip(self.rows, self.texts) if t], *self._live_bars())


class Caption:
    def __init__(self, anchor=(0.5, -3.3), font_size: int = 14, max_width: float = 6.4,
                 max_lines: int = 2) -> None:
        self.anchor = anchor
        self.font_size = font_size
        self.max_width = max_width
        self.max_lines = max_lines
        self.current: VGroup | None = None

    def build(self, text: str, color=WHITE, t2c: dict | None = None) -> VGroup:
        lines = text.split("\n")
        assert len(lines) <= self.max_lines, text
        rows = VGroup(*[
            Text(ln, font_size=self.font_size, color=color, t2c=t2c) for ln in lines
        ]).arrange(DOWN, aligned_edge=LEFT, buff=0.08)
        rows.move_to([self.anchor[0], self.anchor[1], 0.0], aligned_edge=UL)
        assert rows.width <= self.max_width + 1e-6, (round(rows.width, 3), text)
        return rows

    def show(self, scene, text: str, color=WHITE, t2c: dict | None = None,
             run_time: float = 0.4) -> VGroup:
        new = self.build(text, color, t2c)
        if self.current is None:
            scene.play(FadeIn(new, shift=UP * 0.1), run_time=run_time)
        else:
            scene.play(FadeOut(self.current, shift=UP * 0.1),
                       FadeIn(new, shift=UP * 0.1), run_time=run_time)
        self.current = new
        return new

    def hide(self, scene, run_time: float = 0.3) -> None:
        if self.current is not None:
            scene.play(FadeOut(self.current, shift=UP * 0.1), run_time=run_time)
            self.current = None

    def parts(self) -> list:
        return [self.current] if self.current is not None else []


class ClockBand:
    MINI_W = 0.30
    MINI_H = 0.28
    DIGIT_FS = 14
    MINI_BUFF = 0.03
    CELL_BUFF = 0.10
    ROW_BUFF = 0.10
    LABEL_FS = 15
    HEADER_FS = 12
    HEADER_H = 0.18
    HEADER_BUFF = 0.08

    def __init__(self, model: ClockModel, rows=("main", "T1", "T2"), anchor=(0.6, -1.6),
                 max_cols: int = 5, tags: dict | None = None) -> None:
        self.model = model
        self.rows = tuple(rows)
        self.comps = model.components
        self.max_cols = max_cols
        self.cell_w = len(self.comps) * self.MINI_W + (len(self.comps) - 1) * self.MINI_BUFF
        self.x0 = anchor[0] + LABEL_COL_W
        self.header_y = anchor[1] - self.HEADER_H / 2
        rows_top = anchor[1] - self.HEADER_H - self.HEADER_BUFF
        self.row_y = [rows_top - self.MINI_H / 2 - r * (self.MINI_H + self.ROW_BUFF)
                      for r in range(len(self.rows))]
        tags = tags or {}
        self.labels = VGroup(*[
            self._label_block(who, tags.get(who)).move_to(
                [anchor[0], self.row_y[r], 0.0], aligned_edge=LEFT,
            ) for r, who in enumerate(self.rows)
        ])
        self.header_label = mono("квант →", self.HEADER_FS, GREY_A).move_to(
            [anchor[0], self.header_y, 0.0], aligned_edge=LEFT,
        )
        self.columns = VGroup()

    def _label_block(self, who: str, tag: str | None):
        label = mono(who, self.LABEL_FS, color=thread_color(who))
        if not tag:
            return label
        return VGroup(label, mono(tag, 13, GREY_A)).arrange(DOWN, buff=0.05)

    def create_anims(self) -> list:
        return [
            *[FadeIn(l, shift=RIGHT * 0.2) for l in self.labels],
            FadeIn(self.header_label, shift=RIGHT * 0.2),
        ]

    def hide_anims(self) -> list:
        anims = [
            *[FadeOut(l, shift=RIGHT * 0.2) for l in self.labels],
            FadeOut(self.header_label, shift=RIGHT * 0.2),
            *[FadeOut(c, shift=LEFT * 0.2) for c in self.columns],
        ]
        self.columns = VGroup()
        return anims

    def reset_anims(self) -> list:
        anims = [FadeOut(c, shift=LEFT * 0.2) for c in self.columns]
        self.columns = VGroup()
        return anims

    def column(self, changed: dict, label: str, label_color=GREY_A) -> VGroup:
        k = len(self.columns)
        assert k < self.max_cols, "полоса заполнена"
        cx = self.x0 + k * (self.cell_w + self.CELL_BUFF)
        head = mono(label, self.HEADER_FS, label_color).move_to([cx + self.cell_w / 2, self.header_y, 0.0])
        cells = []
        for r, who in enumerate(self.rows):
            y = self.row_y[r]
            rect = RoundedRectangle(width=self.cell_w, height=self.MINI_H, corner_radius=0.05)
            rect.set_stroke(GREY_B, 1.2).set_fill(PANEL_FILL, 1.0)
            rect.move_to([cx + self.cell_w / 2, y, 0.0])
            digits = VGroup()
            for c, comp in enumerate(self.comps):
                color = thread_color(who) if comp == who else WHITE
                if comp in changed.get(who, ()):
                    color = YELLOW
                digits.add(mono(str(self.model.get(who, comp)), self.DIGIT_FS, color).move_to(
                    [cx + self.MINI_W / 2 + c * (self.MINI_W + self.MINI_BUFF), y, 0.0],
                ))
            cells.append(VGroup(rect, digits))
        col = VGroup(head, *cells)
        self.columns.add(col)
        return col

    def record_anims(self, changed: dict, label: str, label_color=GREY_A) -> list:
        col = self.column(changed, label, label_color)
        return [FadeIn(col, shift=RIGHT * 0.25)]

    def cell_digit(self, k: int, who: str, comp: str) -> Text:
        col = self.columns[k]
        cell = col[1 + self.rows.index(who)]
        return cell[1][self.comps.index(comp)]

    def last(self) -> int:
        return len(self.columns) - 1

    def parts(self) -> list:
        return [*self.labels, self.header_label, *self.columns]


class BigClockBand(ClockBand):
    MINI_W = 0.29
    MINI_H = 0.62
    DIGIT_FS = 20
    MINI_BUFF = 0.03
    CELL_BUFF = 0.10
    ROW_BUFF = 0.18
    LABEL_FS = 22
    HEADER_FS = 15
    HEADER_H = 0.28
    HEADER_BUFF = 0.08

    def __init__(self, model: ClockModel, anchor, max_cols: int = 5,
                 tags: dict | None = None) -> None:
        super().__init__(model, anchor=anchor, max_cols=max_cols,
                         tags={"T1": "worker", "T2": "worker"} if tags is None else tags)


def edge_label(edge) -> Text:
    return edge[-1]


def side_text(text: Text, x: float, y: float, side: str, buff: float = EDGE_LABEL_BUFF) -> Text:
    dx = text.width / 2 + buff
    return text.move_to([x + (dx if side == "right" else -dx), y, 0.0])


def elbow_edge(start, channel_x: float, end, label: str = "hb", side: str = "right",
               color=GREY_A) -> VGroup:
    start = np.array(start, dtype=float)
    end = np.array(end, dtype=float)
    corner_a = np.array([channel_x, start[1], 0.0])
    corner_b = np.array([channel_x, end[1], 0.0])
    u = (end - corner_b) / float(np.linalg.norm(end - corner_b))
    body = VGroup(
        Line(start, corner_a, stroke_width=EDGE_W, color=color),
        Line(corner_a, corner_b, stroke_width=EDGE_W, color=color),
        Line(corner_b, end - u * EDGE_TIP * 0.8, stroke_width=EDGE_W, color=color),
    )
    tip = ArrowTriangleFilledTip(
        length=EDGE_TIP, width=0.18, color=color, fill_opacity=1.0, stroke_width=0,
    )
    tip.rotate(angle_of_vector(u) - PI, about_point=ORIGIN)
    tip.shift(end - tip.tip_point)
    text = side_text(mono(label, EDGE_LABEL_FS, color), channel_x, (start[1] + end[1]) / 2, side)
    return VGroup(*body, tip, text)


def elbow_channel(edge) -> tuple[float, float]:
    mid = edge[1]
    return float(mid.get_start()[0]), float((mid.get_start()[1] + mid.get_end()[1]) / 2)


def term_panel(lines, font_size: int = 13, colors: dict | None = None, buff: float = 0.12) -> VGroup:
    colors = colors or {}
    rows = VGroup(*[
        mono(ln, font_size, color=colors.get(k, WHITE)) for k, ln in enumerate(lines)
    ]).arrange(DOWN, aligned_edge=LEFT, buff=buff)
    bg = RoundedRectangle(
        width=rows.width + 0.6, height=rows.height + 0.45, corner_radius=0.1,
    ).set_stroke(GREY_B, 1.2).set_fill(BLACK, 1.0)
    rows.move_to(bg)
    return VGroup(bg, rows)


def chip(text: str, font_size: int = 16, color=WHITE, stroke=GREY_B) -> VGroup:
    label = mono(text, font_size, color)
    bg = RoundedRectangle(
        width=label.width + 0.5, height=label.height + 0.3, corner_radius=0.1,
    ).set_stroke(stroke, 1.5).set_fill(PANEL_FILL, 1.0)
    return VGroup(bg, label.move_to(bg))
