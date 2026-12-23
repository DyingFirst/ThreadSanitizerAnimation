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
CODE_PITCH = 0.22
CODE_TOP = 2.8
CODE_LEFT = -6.71
BAR_X = -6.81
BAR_W = 0.05
PANEL_FILL = "#101820"
INS_COLOR = ORANGE
ANCHOR = "|"
LABEL_COL_W = 1.4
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
    """Учебная модель векторных часов TSan: ThreadStart/ThreadCreate/ThreadFinish/ThreadJoin.

    Обычный доступ к памяти (MemoryAccess) использует текущую эпоху потока и вектор не меняет.
    При create родитель публикует снимок своего вектора (ReleaseStore), затем его эпоха
    увеличивается (IncrementEpoch); новый поток получает эпоху 1 (SlotAttachAndLock) и
    объединяет часы с сохранённым вектором родителя (Acquire). Join — только Acquire.
    """

    def __init__(self, components, owners) -> None:
        self.components = tuple(components)
        self.owners = tuple(owners)
        self.reset()

    def reset(self) -> None:
        self.clocks = {o: dict.fromkeys(self.components, 0) for o in self.owners}
        self.epochs = dict.fromkeys(self.owners, 0)
        self.published: dict = {}
        self.started: set = set()

    def is_started(self, who: str) -> bool:
        return who in self.started

    def get(self, owner: str, comp: str) -> int:
        return self.clocks[owner][comp]

    def vector(self, owner: str) -> tuple[int, ...]:
        return tuple(self.clocks[owner][k] for k in self.components)

    def epoch(self, who: str) -> int:
        return self.epochs[who]

    def start(self, who: str) -> int:
        self.started.add(who)
        self.epochs[who] = 1
        self.clocks[who] = dict.fromkeys(self.components, 0)
        self.clocks[who][who] = 1
        return 1

    def access(self, who: str) -> int:
        return self.epochs[who]

    def create(self, parent: str, child: str) -> tuple[dict, dict]:
        snapshot = dict(self.clocks[parent])
        old_parent = self.clocks[parent][parent]
        self.epochs[parent] += 1
        self.clocks[parent][parent] = self.epochs[parent]
        parent_changes = {parent: (old_parent, self.epochs[parent])}
        self.start(child)
        child_changes = {child: (0, self.epochs[child])}
        child_changes.update(self.merge_values(child, snapshot))
        return parent_changes, child_changes

    def finish(self, who: str) -> dict:
        snapshot = dict(self.clocks[who])
        self.published[who] = snapshot
        self.epochs[who] += 1
        return snapshot

    def join(self, who: str, target: str) -> dict:
        return self.merge_values(who, self.published[target])

    def _apply(self, into: str, values: dict) -> dict:
        changes = {}
        for k, v in values.items():
            old = self.clocks[into][k]
            if v != old:
                self.clocks[into][k] = v
                changes[k] = (old, v)
        return changes

    def merge_max(self, into: str, frm: str) -> dict:
        return self.merge_values(into, self.clocks[frm])

    def merge_values(self, into: str, values: dict) -> dict:
        return self._apply(into, {
            k: max(self.clocks[into][k], values.get(k, 0)) for k in self.components
        })

    def copy_clock(self, into: str, frm: str) -> dict:
        return self._apply(into, dict(self.clocks[frm]))


class ClockStrip:
    def __init__(self, owner: str, model: ClockModel, *, color=None, tag: str = "",
                 with_slots: bool = True, with_header: bool = False,
                 slot_w: float = 0.85, slot_h: float = 0.62, font_size: int = 22,
                 anchor=(0.6, 0.0), tag_fs: int = 13) -> None:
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
            self.tag = mono(tag, tag_fs, GREY_A)
            self.label_block.add(self.tag)
            self.label_block.arrange(DOWN, buff=0.05)
        self.slots = VGroup()
        self.header = VGroup()
        self.digits: dict = {}
        if with_slots:
            self._build_slots(with_header)
        self.place(anchor)

    def _digit(self, comp: str) -> Text:
        if not self.model.is_started(self.owner):
            return mono("—", self.font_size, GREY_A)
        return mono(
            str(self.model.get(self.owner, comp)), self.font_size,
            color=self.color if comp == self.owner else WHITE,
        )

    def _build_slots(self, with_header: bool) -> None:
        for comp in self.model.components:
            slot = RoundedRectangle(width=self.slot_w, height=self.slot_h, corner_radius=0.08)
            slot.set_stroke(GREY_B, 1.2).set_fill(PANEL_FILL, 1.0)
            self.slots.add(slot)
            self.digits[comp] = self._digit(comp)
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

    def start_anims(self, run_time: float = 0.45) -> list:
        return [
            self.flip_group(comp, self.model.get(self.owner, comp), run_time=run_time)
            for comp in self.model.components
        ]

    def set_tag(self, scene, text: str, run_time: float = 0.4, font_size: int = 11) -> None:
        if self.tag is None:
            return
        old = self.tag
        new = mono(text, font_size, GREY_A)
        new.next_to(self.label, DOWN, buff=0.05).align_to(self.label, LEFT)
        scene.play(FadeOut(old, shift=UP * 0.1), FadeIn(new, shift=UP * 0.1), run_time=run_time)
        self.tag = new
        self.label_block = VGroup(self.label, new)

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
    """Восьмибайтовый блок памяти и его четыре теневые записи S0–S3.

    kShadowCell = 8, kShadowCnt = 4, sizeof(RawShadow) = 4: один блок — четыре записи
    по 4 байта (16 байт тени на 8 байт памяти). Переменная (counter, 4 байта) лежит
    в начале блока, поэтому маска 4-байтового доступа — 0x0F.
    """

    BYTE_W, BYTE_H, BYTE_GAP = 0.44, 0.36, 0.05
    SLOT_W, SLOT_H, SLOT_GAP = 0.86, 0.78, 0.08
    BRACE_DY, BRACE_TICK = 0.16, 0.08

    def __init__(self, name: str = "counter", n_bytes: int = 8, n_data: int = 4,
                 anchor=(0.5, 3.0)) -> None:
        assert n_bytes % 8 == 0 and 0 < n_data <= n_bytes
        self.name = name
        self.n_bytes = n_bytes
        self.n_data = n_data
        self.n_slots = n_bytes // 2
        self.value = 0
        self.anchor = np.array([anchor[0], anchor[1], 0.0])
        self.byte_boxes = VGroup()
        self.byte_texts = VGroup()
        for k in range(n_bytes):
            box = Rectangle(width=self.BYTE_W, height=self.BYTE_H)
            box.set_stroke(GREY_B, 1.2).set_fill(PANEL_FILL, 1.0)
            self.byte_boxes.add(box)
            self.byte_texts.add(mono("00" if k < n_data else "—", 12,
                                     WHITE if k < n_data else GREY_A))
        self.title = mono(name, 13)
        self.neighbor_title = mono("соседние байты", 12, GREY_A)
        self.brace = VGroup(*[Line(ORIGIN, RIGHT, color=GREY_A, stroke_width=2.0) for _ in range(3)])
        self.arrow = Line(ORIGIN, DOWN, color=GREY_A, stroke_width=2.0)
        self.shadow_title = mono("Shadow Memory", 15)
        self.slots = VGroup()
        self.slot_boxes = VGroup()
        self.slot_names: list = []
        self.slot_values: list = []
        self.slot_masks: list = []
        self.slot_labels = [""] * self.n_slots
        self.slot_epochs = [0] * self.n_slots
        self._build_slots()
        self._place()

    def _build_slots(self) -> None:
        for i in range(self.n_slots):
            box = RoundedRectangle(width=self.SLOT_W, height=self.SLOT_H, corner_radius=0.08)
            box.set_stroke(GREY_B, 1.2).set_fill(PANEL_FILL, 1.0)
            slot = VGroup(box, mono("—", 13, GREY_A), mono("0x00", 11, GREY_B).set_opacity(0))
            self.slots.add(slot)
            self.slot_boxes.add(box)
            self.slot_names.append(mono(f"S{i}", 11, GREY_A))
            self.slot_values.append(slot[1])
            self.slot_masks.append(slot[2])

    def _place(self) -> None:
        self.byte_boxes.arrange(RIGHT, buff=self.BYTE_GAP)
        self.byte_boxes.move_to(self.anchor, aligned_edge=LEFT)
        for text, box in zip(self.byte_texts, self.byte_boxes):
            text.move_to(box)
        self.title.next_to(self.byte_boxes[0:self.n_data], UP, buff=0.08)
        self.neighbor_title.next_to(self.byte_boxes[self.n_data:], UP, buff=0.08)
        left, right = self.byte_boxes.get_left()[0], self.byte_boxes.get_right()[0]
        y = self.byte_boxes.get_bottom()[1] - self.BRACE_DY
        self.brace[0].put_start_and_end_on([left, y, 0.0], [right, y, 0.0])
        self.brace[1].put_start_and_end_on([left, y, 0.0], [left, y + self.BRACE_TICK, 0.0])
        self.brace[2].put_start_and_end_on([right, y, 0.0], [right, y + self.BRACE_TICK, 0.0])
        self.shadow_title.next_to(self.brace[0], DOWN, buff=0.24).set_x((left + right) / 2)
        cx = (left + right) / 2
        self.arrow.put_start_and_end_on(
            [cx, y - 0.02, 0.0],
            [cx, self.shadow_title.get_top()[1] + 0.04, 0.0],
        )
        self.arrow.add_tip(tip_length=0.16, tip_width=0.14)
        self.slots.arrange(RIGHT, buff=self.SLOT_GAP)
        self.slots.next_to(self.shadow_title, DOWN, buff=0.08).set_x((left + right) / 2)
        for name, slot in zip(self.slot_names, self.slots):
            name.move_to(slot[0].get_corner(UL) + [0.09, -0.09, 0.0])
            slot[1].set_y(slot[0].get_center()[1] + 0.03)
            slot[2].set_y(slot[0].get_center()[1] - 0.23)

    def memory_parts(self) -> list:
        return [self.title, self.neighbor_title, *self.byte_boxes, *self.byte_texts]

    def shadow_parts(self) -> list:
        return [*self.brace, self.arrow, self.shadow_title, *self.slot_boxes, *self.slot_names,
                *self.slot_values, *self.slot_masks]

    def byte_texts_for(self, value: int) -> list[str]:
        return [f"{(value >> (8 * k)) & 0xFF:02X}" for k in range(self.n_data)]

    def cell_anims(self, i: int, tid: str, epoch: int, is_write: bool = True,
                   mask: str = "0x0F", run_time: float = 0.45) -> list:
        self.slot_labels[i] = f"{tid} e{epoch} {'W' if is_write else 'R'}"
        self.slot_epochs[i] = epoch
        new = mono(self.slot_labels[i], 13, t2c={tid: thread_color(tid), f"e{epoch}": YELLOW})
        assert new.width <= self.SLOT_W - 0.08, (self.slot_labels[i], new.width)
        new.move_to(self.slot_values[i])
        new_mask = mono(mask, 11, GREY_B).move_to(self.slot_masks[i])
        anims = self._flip(self.slot_values, i, new)
        anims += self._flip(self.slot_masks, i, new_mask)
        return anims

    @staticmethod
    def _flip(store: list, i: int, new) -> list:
        old = store[i]
        store[i] = new
        shift = UP * 0.1
        return [FadeOut(old, shift=shift), FadeIn(new, shift=shift)]

    def cell_epoch(self, i: int, epoch: int) -> VGroup:
        word = f"e{epoch}"
        label = self.slot_labels[i]
        start = label.index(f" {word} ") + 1
        first = start - label.count(" ", 0, start)
        glyphs = self.slot_values[i][first:first + len(word)]
        assert len(glyphs) == len(word), label
        return glyphs

    def cell_value(self, i: int) -> Text:
        return self.slot_values[i]

    def cell_box(self, i: int):
        return self.slot_boxes[i]

    def reset_anims(self) -> list:
        """Повторный сценарий начинается с чистого состояния: байты 00, записи S0–S3 пусты (kEmpty)."""
        anims = []
        for i in range(self.n_slots):
            if self.slot_labels[i]:
                anims += self._flip(self.slot_values, i, mono("—", 13, GREY_A).move_to(self.slot_values[i]))
                anims += self._flip(self.slot_masks, i, mono("0x00", 11, GREY_B).move_to(self.slot_masks[i]).set_opacity(0))
            self.slot_labels[i] = ""
            self.slot_epochs[i] = 0
        return anims + self.set_bytes_anims(0)

    def set_bytes_anims(self, value: int, color=WHITE, flash=None) -> list:
        old_texts = self.byte_texts_for(self.value)
        anims = []
        for k, (old, text) in enumerate(zip(old_texts, self.byte_texts_for(value))):
            if text == old:
                continue
            new = mono(text, 12, flash if flash is not None else color).move_to(self.byte_texts[k])
            anims += self._flip(self.byte_texts, k, new)
        self.value = value
        return anims

    def flash_bytes_anims(self, k: int, n: int, color) -> list:
        return [
            self.byte_boxes[j].animate.set_fill(color, 0.45).set_stroke(color, 2.0)
            for j in range(k, k + n)
        ]

    def unflash_bytes_anims(self) -> list:
        return [
            b.animate.set_fill(PANEL_FILL, 1.0).set_stroke(GREY_B, 1.2)
            for b in self.byte_boxes
        ]


class EpochPanel:
    """Логические часы (Epoch) потоков: «—», пока поток не начал исполнение, затем номер эпохи.

    Обычный доступ к памяти (MemoryAccess) использует текущую эпоху и не увеличивает её.
    """

    def __init__(self, owners=("T1", "T2"), anchor=(4.6, 3.4), font_size: int = 16) -> None:
        self.font_size = font_size
        self.epochs: dict = dict.fromkeys(owners, None)
        self.title = mono("Логические часы (Epoch)", 12, GREY_A)
        self.labels = VGroup(*[mono(who, font_size, thread_color(who)) for who in owners])
        self.values = {who: mono("—", font_size, GREY_A) for who in owners}
        rows = VGroup(*[VGroup(label, self.values[who]) for who, label in zip(owners, self.labels)])
        rows.arrange(DOWN, aligned_edge=LEFT, buff=0.14)
        self.title.next_to(rows, UP, buff=0.12).align_to(rows, LEFT)
        VGroup(self.title, rows).move_to([anchor[0], anchor[1], 0.0], aligned_edge=UL)
        for value in self.values.values():
            value.set_x(anchor[0] + 0.6 + value.width / 2)

    def flip_group(self, who: str, epoch: int, run_time: float = 0.45) -> AnimationGroup:
        self.epochs[who] = epoch
        old = self.values[who]
        new = mono(f"e{epoch}" if epoch else "—", self.font_size,
                   YELLOW if epoch else GREY_A).move_to(old)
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
        self.hl_spec: tuple | None = None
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

    def insert_after(self, scene, i: int, lines, kind="ins", run_time: float = 0.55) -> list:
        if isinstance(kind, str):
            kind = [kind] * len(lines)
        assert len(kind) == len(lines)
        new = []
        for k, text in enumerate(lines):
            m = self._make(text, kind[k])
            bar = self._make_bar(kind[k])
            self.texts.insert(i + 1 + k, text)
            self.kinds.insert(i + 1 + k, kind[k])
            self.rows.insert(i + 1 + k, m)
            self.bars.insert(i + 1 + k, bar)
            new.append(m)
        for j in range(i + 1, len(self.rows)):
            self._place(j)
        if self.hl_spec is not None and self.hl_spec[0] > i:
            self.hl_spec = (self.hl_spec[0] + len(lines), *self.hl_spec[1:])
        pairs = [(m, self._wrapper(m)) for m in new if m.plain]
        new_bars = [b for b in self.bars[i + 1:i + 1 + len(lines)] if b is not None]
        anims = [FadeIn(w, shift=RIGHT * 0.25) for _, w in pairs]
        anims += [FadeIn(b, shift=RIGHT * 0.25) for b in new_bars]
        anims += self.reflow_anims()
        if self.hl is not None and self.hl_spec is not None:
            anims.append(self.hl.animate.move_to(self.hl_target(*self.hl_spec)))
        scene.play(*anims, run_time=run_time)
        self._swap(scene, pairs)
        return new

    def insert_before(self, scene, i: int, lines, kind="ins", run_time: float = 0.55) -> list:
        return self.insert_after(scene, i - 1, lines, kind, run_time)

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
        self.rows[i] = new
        self.texts[i] = text
        self.kinds[i] = kind
        self.bars[i] = new_bar
        if self.hl is not None and self.hl_spec is not None and self.hl_spec[0] == i:
            self.hl_spec = (i, min(self.hl_spec[1], len(text)), min(self.hl_spec[2] or len(text), len(text)))
            anims.append(self.hl.animate.move_to(self.hl_target(*self.hl_spec)))
        scene.play(*anims, run_time=run_time)
        if w is not None:
            self._swap(scene, [(new, w)])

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

    def hl_rows_target(self, first: int, last: int, color=YELLOW):
        texts = [self.rows[k] for k in range(first, last + 1)]
        left = min(t.get_left()[0] for t in texts) - 0.08
        right = max(t.get_right()[0] for t in texts) + 0.08
        top = self.y(first) + self.pitch / 2
        bottom = self.y(last) - self.pitch / 2
        rect = RoundedRectangle(
            width=right - left, height=top - bottom, corner_radius=0.05,
        )
        rect.set_stroke(color, 2).set_fill(color, 0.1).move_to(
            [(left + right) / 2, (top + bottom) / 2, 0.0],
        )
        return rect

    def highlight(self, scene, i: int, start: int = 0, end: int | None = None,
                  color=YELLOW, run_time: float = 0.35) -> None:
        self.hl_spec = (i, start, end)
        self._highlight(scene, self.hl_target(i, start, end, color), run_time)

    def highlight_rows(self, scene, first: int, last: int, color=YELLOW,
                       run_time: float = 0.35) -> None:
        self.hl_spec = (first, 0, len(self.texts[first]))
        self._highlight(scene, self.hl_rows_target(first, last, color), run_time)

    def _highlight(self, scene, target, run_time: float) -> None:
        if self.hl is None:
            self.hl = target
            scene.play(FadeIn(self.hl), run_time=run_time)
        else:
            scene.play(Transform(self.hl, target), run_time=run_time)

    def hide_highlight(self, scene, run_time: float = 0.25) -> None:
        self.hl_spec = None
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
        anims = self.hide_anims()
        if anims:
            scene.play(*anims, run_time=run_time)

    def hide_anims(self) -> list:
        if self.current is None:
            return []
        anims = [FadeOut(self.current, shift=UP * 0.1)]
        self.current = None
        return anims

    def parts(self) -> list:
        return [self.current] if self.current is not None else []


class ClockBand:
    """Последовательность состояний векторных часов: столбец = операция, строка = поток."""

    MINI_W = 0.30
    MINI_H = 0.28
    DIGIT_FS = 14
    MINI_BUFF = 0.03
    CELL_BUFF = 0.10
    ROW_BUFF = 0.10
    LABEL_FS = 15
    HEADER_FS = 12
    HEADER_H = 0.36
    HEADER_BUFF = 0.08
    TWO_LINE_HEAD_H = 0.29
    HEADER_LABEL = "Изменение векторных часов"

    def __init__(self, model: ClockModel, rows=("main", "T1", "T2"), anchor=(0.6, -1.6),
                 max_cols: int = 5, tags: dict | None = None,
                 header_label: str | None = None) -> None:
        self.model = model
        self.rows = tuple(rows)
        self.comps = model.components
        self.max_cols = max_cols
        self.cell_w = len(self.comps) * self.MINI_W + (len(self.comps) - 1) * self.MINI_BUFF
        self.x0 = anchor[0] + LABEL_COL_W
        self.header_y = anchor[1] - self.HEADER_BUFF
        rows_top = anchor[1] - self.HEADER_H - self.HEADER_BUFF
        self.row_y = [rows_top - self.MINI_H / 2 - r * (self.MINI_H + self.ROW_BUFF)
                      for r in range(len(self.rows))]
        tags = tags or {}
        self.labels = VGroup(*[
            self._label_block(who, tags.get(who)).move_to(
                [anchor[0], self.row_y[r], 0.0], aligned_edge=LEFT,
            ) for r, who in enumerate(self.rows)
        ])
        self.header_label = mono(header_label or self.HEADER_LABEL, self.HEADER_FS, GREY_A)
        self.header_label.move_to(
            [self.x0, self.header_y + self.TWO_LINE_HEAD_H + 0.03, 0.0], aligned_edge=LEFT,
        ).shift(UP * self.header_label.height / 2)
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

    def _digit(self, who: str, comp: str, changed: dict) -> Text:
        if not self.model.is_started(who):
            return mono("—", self.DIGIT_FS, GREY_A)
        color = thread_color(who) if comp == who else WHITE
        if comp in changed.get(who, ()):
            color = YELLOW
        return mono(str(self.model.get(who, comp)), self.DIGIT_FS, color)

    def column(self, changed: dict, label: str, label_color=GREY_A) -> VGroup:
        k = len(self.columns)
        assert k < self.max_cols, "полоса заполнена"
        cx = self.x0 + k * (self.cell_w + self.CELL_BUFF)
        head = mono(label, self.HEADER_FS, label_color).move_to(
            [cx + self.cell_w / 2, self.header_y, 0.0], aligned_edge=DOWN,
        )
        cells = []
        for r, who in enumerate(self.rows):
            y = self.row_y[r]
            rect = RoundedRectangle(width=self.cell_w, height=self.MINI_H, corner_radius=0.05)
            rect.set_stroke(GREY_B, 1.2).set_fill(PANEL_FILL, 1.0)
            rect.move_to([cx + self.cell_w / 2, y, 0.0])
            digits = VGroup()
            for c, comp in enumerate(self.comps):
                digits.add(self._digit(who, comp, changed).move_to(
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

    def set_tag_anims(self, who: str, text: str, font_size: int = 11) -> list:
        block = self.labels[self.rows.index(who)]
        assert isinstance(block, VGroup), who
        old = block[1]
        new = mono(text, font_size, GREY_A)
        new.next_to(block[0], DOWN, buff=0.05).align_to(block[0], LEFT)
        block.remove(old)
        block.add(new)
        return [FadeOut(old, shift=UP * 0.1), FadeIn(new, shift=UP * 0.1)]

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
    ROW_BUFF = 0.28
    LABEL_FS = 22
    HEADER_FS = 12
    HEADER_H = 0.46
    HEADER_BUFF = 0.08

    def __init__(self, model: ClockModel, anchor, max_cols: int = 5,
                 tags: dict | None = None) -> None:
        super().__init__(model, anchor=anchor, max_cols=max_cols,
                         tags={"T1": "worker", "T2": "worker"} if tags is None else tags)


def edge_label(edge) -> Text:
    return edge[-1]


def table_title(text: str, x: float, y: float, font_size: int = 12) -> Text:
    return mono(text, font_size, GREY_A).move_to([x, y, 0.0], aligned_edge=LEFT)


class IterationsTable:
    """Четыре итерации каждого рабочего потока: значение counter и эпохи T1/T2."""

    CELL_W, CELL_H, CELL_GAP, ROW_GAP = 0.86, 0.28, 0.12, 0.06
    FS = 12
    LABEL_W = 1.45

    def __init__(self, anchor=(0.6, 0.45), t1=(1, 3, 5, 7), t2=(2, 4, 6, 8),
                 epochs=("e1", "e1", "e1", "e1")) -> None:
        t1_color, t2_color = thread_color("T1"), thread_color("T2")
        self.rows = (
            ("Итерация", ["1", "2", "3", "4"], GREY_A, None),
            ("T1: counter", [str(v) for v in t1], t1_color, WHITE),
            ("T2: counter", [str(v) for v in t2], t2_color, WHITE),
            ("Epoch T1", list(epochs), t1_color, YELLOW),
            ("Epoch T2", list(epochs), t2_color, YELLOW),
        )
        self.labels = VGroup()
        self.cells = VGroup()
        self.columns = [VGroup() for _ in t1]
        x0 = anchor[0] + self.LABEL_W
        for r, (name, values, label_color, value_color) in enumerate(self.rows):
            y = anchor[1] - self.CELL_H / 2 - r * (self.CELL_H + self.ROW_GAP)
            self.labels.add(mono(name, self.FS, label_color).move_to([anchor[0], y, 0.0], aligned_edge=LEFT))
            for c, value in enumerate(values):
                cx = x0 + c * (self.CELL_W + self.CELL_GAP) + self.CELL_W / 2
                if value_color is None:
                    cell = mono(value, self.FS, GREY_A).move_to([cx, y, 0.0])
                else:
                    rect = RoundedRectangle(width=self.CELL_W, height=self.CELL_H, corner_radius=0.05)
                    rect.set_stroke(GREY_B, 1.2).set_fill(PANEL_FILL, 1.0).move_to([cx, y, 0.0])
                    cell = VGroup(rect, mono(value, self.FS, value_color).move_to(rect))
                self.cells.add(cell)
                self.columns[c].add(cell)

    def column_anims(self, c: int) -> list:
        return [FadeIn(m, shift=RIGHT * 0.15) for m in self.columns[c]]

    def parts(self) -> list:
        return [*self.labels, *self.cells]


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
