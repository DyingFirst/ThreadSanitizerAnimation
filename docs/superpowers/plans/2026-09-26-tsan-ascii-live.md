# ASCII и live-версии + фикс наложений — план инкремента

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Починить наложения элементов в manim-сцене гонки (зонная раскладка с регрессионным тестом) и добавить два новых формата вывода: ASCII-кадры в файл и live-проигрывание в терминале.

**Architecture:** Раскладка сцены гонки выделяется в чистую функцию `race_layout(report, steps) -> RaceLayout` (тестируется геометрически, без рендера), `play_race` только анимирует готовые объекты. Новый модуль `ascii_renderer.py` строит детерминированные текстовые кадры из тех же `ReportMeta`/`reconstruct_mechanism` (без manim) и содержит live-плеер `play_frames`. CLI получает `--format {mp4,ascii,live}` и `--fps`.

**Tech Stack:** Python 3.14 (`.venv`), manim 0.21.0, stdlib (`time`, `sys`), pytest.

**Спека:** `docs/superpowers/specs/2026-09-26-tsan-ascii-live-addendum.md`

## Global Constraints

- Все команды через `.venv/bin/python`; новых зависимостей нет.
- ASCII-кадры: ширина любой строки ≤ 100 колонок; без цвета; box-drawing `┌─┐│└┘`, стрелки `-->`/`──`.
- `--format` по умолчанию `mp4` — прежние команды и тесты работают без изменений.
- `-q` при `--format ascii|live` игнорируется с предупреждением в stderr.
- Коммит после каждой задачи: `type: subject` + `Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>`; работа в `main`.
- Тесты: `.venv/bin/python -m pytest -v`; рендер-тесты только low_quality.

---

### Task 1: Зонная раскладка race.py + фикс intro.py

**Files:**
- Modify: `tsan_animation/scenes/race.py` (полная переработка раскладки)
- Modify: `tsan_animation/scenes/intro.py:100-160` (часть `_clocks`)
- Test: `tests/test_layout.py` (новый), `tests/test_scenes_race.py` (существующий, должен остаться зелёным)

**Interfaces:**
- Consumes: `RaceReport`, `reconstruct_mechanism`, entities (`thread_lane`, `memory_cell`, `shadow_entry`, `clock_bar`, `report_panel`), `thread_color`, `RACE_RED`
- Produces (для сопровождения): `race_layout(report: RaceReport, steps: list[MechStep], title: str = "Гонка") -> RaceLayout`; `RaceLayout` — dataclass с полями `header, lane_group, lanes, note, cell, shadow_title, shadow_cells, filled_cell, prev_arrow, prev_label, cur_arrow, cur_label, bar, cmp, verdict, panel`; `play_race(scene, report, index, total)` — сигнатура прежняя.

- [ ] **Step 1: Написать геометрический регрессионный тест**

`tests/test_layout.py`:
```python
from pathlib import Path

from manim import VGroup, config

from tsan_animation.parser import parse_report
from tsan_animation.reconstruct import reconstruct_mechanism
from tsan_animation.scenes.race import race_layout

FIXTURES = Path(__file__).parent / "fixtures"


def _zones(report):
    lay = race_layout(
        report, reconstruct_mechanism(report),
        title=f"Гонка 1/1: {report.location.describe()}",
    )
    return {
        "header": lay.header,
        "lanes": lay.lane_group,
        "note": lay.note,
        "cell": lay.cell,
        "shadow": VGroup(lay.shadow_title, lay.shadow_cells),
        "verdict": lay.verdict,
        "bar": lay.bar,
        "cmp": lay.cmp,
        "panel": lay.panel,
        "prev_label": lay.prev_label,
        "cur_label": lay.cur_label,
    }


def _assert_clean(zones, name):
    items = list(zones.items())
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            (na, a), (nb, b) = items[i], items[j]
            ix = min(a.get_right()[0], b.get_right()[0]) - max(a.get_left()[0], b.get_left()[0])
            iy = min(a.get_top()[1], b.get_top()[1]) - max(a.get_bottom()[1], b.get_bottom()[1])
            assert not (ix > 0.05 and iy > 0.05), \
                f"{name}: {na} × {nb} пересекаются ({ix:.2f}×{iy:.2f})"
    fw, fh = config.frame_width / 2, config.frame_height / 2
    for n, m in items:
        assert m.get_left()[0] >= -fw - 0.05, f"{name}: {n} вышел за левый край"
        assert m.get_right()[0] <= fw + 0.05, f"{name}: {n} вышел за правый край"
        assert m.get_bottom()[1] >= -fh - 0.05, f"{name}: {n} вышел за нижний край"
        assert m.get_top()[1] <= fh + 0.05, f"{name}: {n} вышел за верхний край"


def test_layout_golden_no_overlaps():
    report = parse_report((FIXTURES / "golden_apple_clang.log").read_text())[0]
    _assert_clean(_zones(report), "golden")


def test_layout_heap_no_overlaps():
    report = parse_report((FIXTURES / "race_heap.log").read_text())[0]
    _assert_clean(_zones(report), "heap")
```

- [ ] **Step 2: Запустить — падение импорта**

Run: `.venv/bin/python -m pytest tests/test_layout.py -v`
Expected: FAIL `ImportError: cannot import name 'race_layout'`

- [ ] **Step 3: Переработать race.py**

`tsan_animation/scenes/race.py` — заменить целиком на:

```python
"""Динамическая сцена одной гонки: зонная раскладка + анимация MechStep-ов."""
from __future__ import annotations

from dataclasses import dataclass

from manim import (
    DOWN,
    FadeIn,
    FadeOut,
    Flash,
    Indicate,
    ITALIC,
    LEFT,
    ReplacementTransform,
    RIGHT,
    Scene,
    Text,
    UP,
    VGroup,
    Arrow,
    Create,
    Write,
    YELLOW,
)

from ..entities import clock_bar, memory_cell, report_panel, shadow_entry, thread_lane
from ..model import Access, RaceReport
from ..reconstruct import MechStep, ShadowCell, reconstruct_mechanism
from ..theme import RACE_RED, thread_color


def _fade_all(scene: Scene) -> None:
    scene.play(*[FadeOut(m) for m in scene.mobjects])
    scene.clear()


def _short_loc(acc: Access) -> str:
    if acc.stack:
        f = acc.stack[0]
        if f.line is not None:
            return f"{f.file}:{f.line}"
        return f.file or acc.addr
    return acc.addr


def _report_lines(report: RaceReport) -> list[str]:
    def head(a: Access, mark: str) -> str:
        who = "main thread" if a.thread_label == "main" else f"thread {a.thread_label}"
        return f"{mark}{a.kind.capitalize()} of size {a.size} at {a.addr} by {who}:"

    lines = [
        "WARNING: ThreadSanitizer: data race",
        head(report.current, "") + f"   ← {_short_loc(report.current)}",
        head(report.previous, "Previous ") + f"   ← {_short_loc(report.previous)}",
        f"Location: {report.location.describe()}",
    ]
    if report.summary:
        lines.append(f"SUMMARY: {report.summary}")
    return lines


@dataclass
class RaceLayout:
    header: Text
    lane_group: VGroup
    lanes: dict
    note: Text
    cell: VGroup
    shadow_title: Text
    shadow_cells: VGroup
    filled_cell: VGroup
    prev_arrow: Arrow
    prev_label: Text
    cur_arrow: Arrow
    cur_label: Text
    bar: VGroup
    cmp: VGroup
    verdict: Text
    panel: VGroup


def race_layout(report: RaceReport, steps: list[MechStep],
                title: str = "Гонка") -> RaceLayout:
    """Раскладывает все элементы по 5 непересекающимся зонам:
    верхняя полоса — заголовок (текст `title`); левая колонка — дорожки;
    центр — cell + shadow 2×2 + вердикт; правая колонка — панель отчёта;
    нижняя полоса — clock + проверка. play_race передаёт полный заголовок
    «Гонка i/N: …», тесты — тоже (чтобы проверялась реальная ширина)."""
    clock_step = next(s for s in steps if s.kind == "clock_check")
    shadow_step = next(s for s in steps if s.kind == "shadow_write")
    sc: ShadowCell = shadow_step.shadow

    # левая колонка: дорожки
    labels: list[str] = []
    for lbl in (
        ["main"]
        + [report.previous.thread_label, report.current.thread_label]
        + [t.label for t in report.threads]
    ):
        if lbl not in labels:
            labels.append(lbl)
    lanes: dict = {}
    lane_group = VGroup()
    for lbl in labels:
        info = next((t for t in report.threads if t.label == lbl), None)
        sub = f"tid={info.tid}" if info and info.tid else ("создатель" if lbl == "main" else "")
        lane = thread_lane(lbl, sub)
        lanes[lbl] = lane
        lane_group.add(lane)
    lane_group.arrange(DOWN, buff=0.5).to_edge(LEFT, buff=0.6).shift(DOWN * 0.5)
    note = Text(
        "потоки и стеки — из реального отчёта TSan; механика ниже — иллюстрация",
        font_size=16, slant=ITALIC,
    ).next_to(lane_group, DOWN, buff=0.25)

    # центр: ячейка → shadow 2×2 → вердикт
    cell = memory_cell(
        report.location.name or report.location.addr, report.location.addr,
    ).move_to([-0.8, 1.3, 0])
    shadow_cells = VGroup(
        *[shadow_entry(None, None, None) for _ in range(4)],
    ).arrange_in_grid(rows=2, cols=2, buff=0.12)
    shadow_title = Text("shadow (4 ячейки на 8 байт)", font_size=18)
    shadow = VGroup(shadow_title, shadow_cells).arrange(DOWN, buff=0.15)
    shadow.next_to(cell, DOWN, buff=0.45)
    filled_cell = shadow_entry(sc.tid, sc.epoch, sc.rw)
    verdict = Text("DATA RACE", font_size=44, color=RACE_RED)
    verdict.next_to(shadow, DOWN, buff=0.3)

    # стрелки доступов (из дорожек в левый край ячейки) + подписи
    prev_acc, cur_acc = report.previous, report.current
    prev_arrow = Arrow(
        lanes[prev_acc.thread_label].get_right(), cell.get_left() + UP * 0.15,
        color=thread_color(prev_acc.thread_label), buff=0.08,
    )
    prev_label = Text(
        f"{prev_acc.kind}×{prev_acc.size} @ {_short_loc(prev_acc)}", font_size=18,
    ).next_to(prev_arrow, UP, buff=0.12)
    cur_arrow = Arrow(
        lanes[cur_acc.thread_label].get_right(), cell.get_left() + DOWN * 0.15,
        color=thread_color(cur_acc.thread_label), buff=0.08,
    )
    cur_label = Text(
        f"{cur_acc.kind}×{cur_acc.size} @ {_short_loc(cur_acc)}", font_size=18,
    ).next_to(cur_arrow, DOWN, buff=0.12)

    # нижняя полоса: часы + проверка (2 строки, чтобы не обрезалась справа)
    bar = clock_bar(
        f"clock {clock_step.access.thread_label}", clock_step.clock,
    ).to_corner(DOWN + LEFT, buff=0.4)
    cmp = VGroup(
        Text(f"E={sc.epoch} > clock[{sc.tid}]=0", font_size=18, color=YELLOW),
        Text("→ не упорядочен (нет happens-before)", font_size=18, color=YELLOW),
    ).arrange(DOWN, buff=0.08).next_to(bar, RIGHT, buff=0.5)

    # правая колонка: панель отчёта
    panel = report_panel(_report_lines(report), font_size=14)
    panel.to_edge(RIGHT, buff=0.45).shift(DOWN * 1.0)

    return RaceLayout(
        header=Text(title, font_size=30).to_edge(UP, buff=0.3),
        lane_group=lane_group, lanes=lanes, note=note, cell=cell,
        shadow_title=shadow_title, shadow_cells=shadow_cells,
        filled_cell=filled_cell, prev_arrow=prev_arrow, prev_label=prev_label,
        cur_arrow=cur_arrow, cur_label=cur_label, bar=bar, cmp=cmp,
        verdict=verdict, panel=panel,
    )


def play_race(scene: Scene, report: RaceReport, index: int, total: int) -> None:
    steps = reconstruct_mechanism(report)
    lay = race_layout(
        report, steps, title=f"Гонка {index}/{total}: {report.location.describe()}",
    )

    scene.play(Write(lay.header))
    scene.play(*[Create(l) for l in lay.lane_group], Write(lay.note))
    scene.play(FadeIn(lay.cell), FadeIn(lay.shadow_title), FadeIn(lay.shadow_cells))
    scene.wait(0.4)

    for st in steps:
        if st.kind == "access_prev":
            scene.play(Create(lay.prev_arrow), Write(lay.prev_label))
        elif st.kind == "shadow_write":
            scene.play(ReplacementTransform(lay.shadow_cells[0], lay.filled_cell))
            lay.shadow_cells[0].become(lay.filled_cell)
        elif st.kind == "access_cur":
            scene.play(Create(lay.cur_arrow), Write(lay.cur_label), Indicate(lay.cell, color=YELLOW))
        elif st.kind == "clock_check":
            scene.play(FadeIn(lay.bar), Write(lay.cmp))
        elif st.kind == "verdict":
            scene.play(Write(lay.verdict), Flash(lay.verdict.get_center(), color=RACE_RED))
        scene.wait(0.4)

    scene.play(FadeIn(lay.panel, shift=RIGHT * 0.3))
    scene.wait(2.0)
    _fade_all(scene)
```

- [ ] **Step 4: report_panel с параметром font_size**

`tsan_animation/entities.py` — сигнатура `report_panel(lines: list[str], font_size: int = 16)`, строки `Text(line, font_size=font_size)`. Больше ничего не менять.

- [ ] **Step 5: Прогнать layout-тесты**

Run: `.venv/bin/python -m pytest tests/test_layout.py -v`
Expected: `2 passed`. Если ассерт ловит пересечение — увеличить buff/сузить элемент в этой паре зон (не менять структуру зон) до зелёного.

- [ ] **Step 6: Существующие тесты сцен зелёные**

Run: `.venv/bin/python -m pytest tests/test_scenes_race.py tests/test_scenes_title.py tests/test_scenes_intro.py -v`
Expected: все PASS (сцены используют новую раскладку без изменения контрактов).

- [ ] **Step 7: Фикс intro.py (часть `_clocks`)**

В `tsan_animation/scenes/intro.py` заменить размещение подписей стрелок и нижних выводов:
- `l1 = Text("unlock(m): release", font_size=17).next_to(a1, UP, buff=0.05)` → `.next_to(a1, LEFT, buff=0.18).shift(DOWN * 0.1)`
- `l2 = Text("lock(m): acquire", font_size=17).next_to(a2, UP, buff=0.05)` → `.next_to(a2, RIGHT, buff=0.18).shift(DOWN * 0.1)`
- `ok = …to_edge(DOWN, buff=0.95)` → `.to_edge(DOWN, buff=1.15)`
- `race = …to_edge(DOWN, buff=0.4)` → `.to_edge(DOWN, buff=0.55)`

- [ ] **Step 8: Полный прогон + still-кадры для контроллера**

Run: `.venv/bin/python -m pytest -v` → все PASS.
Run (сгенерировать кадры для визуальной проверки контроллером):
```bash
.venv/bin/python -m tsan_animation --log tests/fixtures/golden_apple_clang.log -q ql -o /tmp/layout_check.mp4 --intro && \
mkdir -p media/frames && for t in 2 8 14 20 26 30 34 38; do ffmpeg -y -v error -ss $t -i /tmp/layout_check.mp4 -frames:v 1 media/frames/f$t.png; done
```
Expected: 10 PNG в `media/frames/` (контроллер проверит их визуально; в коммит не включать — media/ игнорируется).

- [ ] **Step 9: Коммит**

```bash
git add tsan_animation/scenes/race.py tsan_animation/scenes/intro.py tsan_animation/entities.py tests/test_layout.py && git commit -m "fix: зонная раскладка сцены гонки (5 зон) и фиксы наложений в прологе

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>"
```

---

### Task 2: ascii_renderer.py — кадры и live-плеер

**Files:**
- Create: `tsan_animation/ascii_renderer.py`
- Test: `tests/test_ascii.py`

**Interfaces:**
- Consumes: `ReportMeta`, `RaceReport`, `reconstruct_mechanism` (без manim!)
- Produces (использует Task 3):
  - `render_ascii_frames(meta: ReportMeta, with_intro: bool = False) -> list[str]` — детерминированный список кадров, каждая строка ≤ 100 колонок
  - `play_frames(frames: list[str], fps: float = 3.0, stream=None) -> None` — ANSI-перерисовка `"\033[H\033[2J"` + `time.sleep(1/fps)`, KeyboardInterrupt — тихий выход
  - константа `MAX_WIDTH = 100`

- [ ] **Step 1: Тесты**

`tests/test_ascii.py`:
```python
from pathlib import Path

from tsan_animation.ascii_renderer import MAX_WIDTH, render_ascii_frames
from tsan_animation.model import ReportMeta
from tsan_animation.parser import parse_report

FIXTURES = Path(__file__).parent / "fixtures"


def _meta(name="golden_apple_clang.log"):
    races = parse_report((FIXTURES / name).read_text())
    return ReportMeta(source=name, races=races)


def _all_lines(frames):
    return [ln for f in frames for ln in f.split("\n")]


def test_deterministic_and_width():
    a = render_ascii_frames(_meta())
    b = render_ascii_frames(_meta())
    assert a == b
    assert a, "кадры не пусты"
    for ln in _all_lines(a):
        assert len(ln) <= MAX_WIDTH


def test_race_content():
    frames = render_ascii_frames(_meta())
    joined = "\n".join(frames)
    assert "WARNING: ThreadSanitizer: data race" in joined
    assert "D A T A   R A C E" in joined
    assert "(T2,5,W)" in joined          # golden: previous — write от T2
    assert "E=5 > clock[T2]=0" in joined
    assert "обнаружено гонок: 1" in joined
    assert "race_demo.c" in joined       # стек из отчёта


def test_intro_frames_added():
    plain = render_ascii_frames(_meta())
    with_intro = render_ascii_frames(_meta(), with_intro=True)
    assert len(with_intro) > len(plain)
    assert "__tsan_write8" in "\n".join(with_intro)


def test_two_races_summary():
    frames = render_ascii_frames(_meta("two_races.log"))
    joined = "\n".join(frames)
    assert "обнаружено гонок: 2" in joined
    assert "'a'" in joined and "'b'" in joined
```

- [ ] **Step 2: Запустить — падение импорта**

Run: `.venv/bin/python -m pytest tests/test_ascii.py -v`
Expected: FAIL `ModuleNotFoundError: No module named 'tsan_animation.ascii_renderer'`

- [ ] **Step 3: Реализовать ascii_renderer.py**

```python
"""ASCII-рендер анимации гонок (без manim) и live-плеер в терминале."""
from __future__ import annotations

import sys
import time
from typing import IO

from .model import ReportMeta
from .reconstruct import reconstruct_mechanism

MAX_WIDTH = 100


def _wrap(text: str, width: int = MAX_WIDTH - 4) -> list[str]:
    """Перенос длинной строки по словам."""
    words, lines, cur = text.split(), [], ""
    for w in words:
        if cur and len(cur) + 1 + len(w) > width:
            lines.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    if cur:
        lines.append(cur)
    return lines or [""]


def _box(lines: list[str]) -> list[str]:
    w = max((len(l) for l in lines), default=0)
    return [
        "┌" + "─" * (w + 2) + "┐",
        *["│ " + l.ljust(w) + " │" for l in lines],
        "└" + "─" * (w + 2) + "┘",
    ]


def _frame(title: str, body: list[str]) -> str:
    body = [ln for l in body for ln in _wrap(l)]
    w = max([len(title)] + [len(l) for l in body])
    sep = "═" * min(w, MAX_WIDTH)
    return "\n".join([sep, title.center(min(w, MAX_WIDTH)), sep, *body])


def _short_loc(report) -> str:
    acc = report.current
    if acc.stack:
        f = acc.stack[0]
        return f"{f.file}:{f.line}" if f.line is not None else f.file
    return acc.addr


def _report_loc(acc) -> str:
    if acc.stack:
        f = acc.stack[0]
        return f"{f.file}:{f.line}" if f.line is not None else f.file
    return acc.addr


def _report_lines(report) -> list[str]:
    def head(a, mark):
        who = "main thread" if a.thread_label == "main" else f"thread {a.thread_label}"
        return (f"{mark}{a.kind.capitalize()} of size {a.size} at {a.addr} by {who}:"
                f"  ← {_report_loc(a)}")

    lines = [
        "WARNING: ThreadSanitizer: data race",
        head(report.current, ""),
        head(report.previous, "Previous "),
        f"Location: {report.location.describe()}",
    ]
    if report.summary:
        lines.append(f"SUMMARY: {report.summary}")
    return lines


def _intro_frames() -> list[str]:
    return [
        _frame("1. Инструментация", _box([
            "clang -fsanitize=thread вставляет перед каждым доступом к памяти",
            "вызовы runtime TSan: __tsan_read8 / __tsan_write8.",
        ])),
        _frame("2. Теневая память (shadow memory)", _box([
            "1 гранул app-памяти (8 байт) → 4 shadow-ячейки",
            "ячейка = (TID, E, R/W): кто, в какую эпоху, чем трогал последним",
        ])),
        _frame("3. Векторные часы и happens-before", _box([
            "доступ упорядочен (старый) ⇔ E ≤ clock[TID]",
            "unlock(m): release — m.clock ← clock потока",
            "lock(m): acquire — clock потока ← merge с m.clock",
            "без lock: E=5 > clock[T1]=0 → не упорядочен → DATA RACE",
        ])),
    ]


def _race_frames(report, index: int, total: int) -> list[str]:
    head = f"Гонка {index}/{total}: {report.location.describe()}"
    cell = report.location.name or report.location.addr
    lanes = [f"{t.label} (tid={t.tid}, {t.state}) — создан {t.creator}"
             for t in report.threads] + ["main — создатель потоков"]
    frames = [_frame(head, _box(lanes))]
    steps = reconstruct_mechanism(report)
    prev = report.previous
    cur = report.current
    for st in steps:
        if st.kind == "access_prev":
            frames.append(_frame(head, _box([
                f"{prev.thread_label} ── {prev.kind}×{prev.size} ──> [ {cell} @ {prev.addr} ]",
                f"место: {_report_loc(prev)}",
            ])))
        elif st.kind == "shadow_write":
            sc = st.shadow
            row = " ".join(["(—,—,—)"] * 3 + [f"({sc.tid},{sc.epoch},{sc.rw})"])
            frames.append(_frame(head, _box(["shadow (4 ячейки на 8 байт):", row])))
        elif st.kind == "access_cur":
            frames.append(_frame(head, _box([
                f"{prev.thread_label} ── {prev.kind}×{prev.size} ──> [ уже в shadow ]",
                f"{cur.thread_label} ── {cur.kind}×{cur.size} ──> [ {cell} ]",
                f"место: {_report_loc(cur)}",
            ])))
        elif st.kind == "clock_check":
            cc = st.clock
            sc = st.shadow
            frames.append(_frame(head, _box([
                f"clock {st.access.thread_label} = "
                + " ".join(f"{k}:{v}" for k, v in cc.items()),
                f"E={sc.epoch} > clock[{sc.tid}]=0 → не упорядочен (нет happens-before)",
            ])))
        elif st.kind == "verdict":
            frames.append(_frame(head, _box(["!!!" + "  D A T A   R A C E  " + "!!!"])))
    frames.append(_frame(head, _box(_report_lines(report))))
    return frames


def _summary_frame(meta: ReportMeta) -> str:
    rows = ["#  место  |  доступы  |  потоки  |  код"]
    for i, r in enumerate(meta.races, 1):
        rows.append(
            f"{i}  {r.location.describe()}  |  {r.previous.kind}×{r.current.kind}"
            f"  |  {r.previous.thread_label} / {r.current.thread_label}"
            f"  |  {_report_loc(r.current)}"
        )
    return _frame("Сводка гонок", _box(rows))


def render_ascii_frames(meta: ReportMeta, with_intro: bool = False) -> list[str]:
    """Детерминированный список ASCII-кадров полного ролика."""
    frames: list[str] = []
    if with_intro:
        frames += _intro_frames()
    title_body = [f"источник: {meta.source}"]
    if meta.pid is not None:
        title_body.append(f"pid: {meta.pid}")
    title_body.append(f"обнаружено гонок: {len(meta.races)}")
    frames.append(_frame("ThreadSanitizer — анимация отчёта", _box(title_body)))
    for i, r in enumerate(meta.races, 1):
        frames += _race_frames(r, i, len(meta.races))
    frames.append(_summary_frame(meta))
    return frames


def play_frames(frames: list[str], fps: float = 3.0, stream: IO | None = None) -> None:
    """Проигрывает кадры «кино» в терминале; выход по Ctrl+C."""
    out = stream or sys.stdout
    delay = 1.0 / fps if fps > 0 else 0.0
    try:
        for f in frames:
            out.write("\033[H\033[2J" + f + "\n")
            out.flush()
            time.sleep(delay)
    except KeyboardInterrupt:
        pass
```

Примечание: `_short_loc` в итоговом файле не используется — не включать его;
нужны только `_wrap`, `_box`, `_frame`, `_report_loc`, `_report_lines`,
`_intro_frames`, `_race_frames`, `_summary_frame`, `render_ascii_frames`,
`play_frames` и `MAX_WIDTH`.

- [ ] **Step 4: Прогнать тесты**

Run: `.venv/bin/python -m pytest tests/test_ascii.py -v`
Expected: `4 passed`

- [ ] **Step 5: Коммит**

```bash
git add tsan_animation/ascii_renderer.py tests/test_ascii.py && git commit -m "feat: ASCII-рендер кадров и live-плеер (без manim)

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>"
```

---

### Task 3: CLI — --format mp4|ascii|live и --fps

**Files:**
- Modify: `tsan_animation/cli.py`
- Test: `tests/test_cli.py` (дополнить)

**Interfaces:**
- Consumes: `render_ascii_frames`, `play_frames` (Task 2); `render_movie` (существующий)
- Produces: `--format {mp4,ascii,live}` (default `mp4`), `--fps FLOAT` (default `3.0`, только live); ascii пишет кадры в `-o` (default `race_report.txt`) с разделителями `══ … кадр i/N … ══`; live играет в stdout, `-o` игнорируется с предупреждением; `-q` при ascii/live — предупреждение в stderr, код 0

- [ ] **Step 1: Тесты CLI**

Добавить в `tests/test_cli.py`:
```python
def test_ascii_format_writes_frames_file(tmp_path):
    out = tmp_path / "r.txt"
    rc = main(["--log", str(FIXTURES / "two_races.log"),
               "--format", "ascii", "-o", str(out), "--max-races", "1"])
    assert rc == 0
    assert out.exists()
    text = out.read_text()
    assert "кадр 1/" in text
    assert "WARNING: ThreadSanitizer: data race" in text


def test_ascii_q_flag_warns(tmp_path, capsys):
    rc = main(["--log", str(FIXTURES / "two_races.log"),
               "--format", "ascii", "-q", "ql", "-o", str(tmp_path / "r.txt")])
    assert rc == 0
    assert "игнорируется" in capsys.readouterr().err


def test_live_smoke_subprocess(tmp_path):
    import subprocess
    import sys
    proc = subprocess.run(
        [sys.executable, "-m", "tsan_animation",
         "--log", str(FIXTURES / "two_races.log"),
         "--format", "live", "--fps", "50", "--max-races", "1"],
        capture_output=True, text=True, timeout=60,
    )
    assert proc.returncode == 0
    assert "D A T A" in proc.stdout
```

- [ ] **Step 2: Запустить — новые падают**

Run: `.venv/bin/python -m pytest tests/test_cli.py -v`
Expected: FAIL `SystemExit: 2` (argparse: unrecognized arguments: --format) в первых двух; третий — тоже ошибка аргументов

- [ ] **Step 3: Реализовать в cli.py**

В `build_parser()` добавить после группы источников:
```python
    p.add_argument("--format", choices=["mp4", "ascii", "live"], default="mp4",
                   help="формат вывода: mp4-видео | ascii-кадры в файл | live в терминале")
    p.add_argument("--fps", type=float, default=3.0, metavar="N",
                   help="кадров в секунду для --format live (по умолчанию 3)")
```
Изменить `-q`: `default=None` вместо `"qm"`.

В `main()` после получения `races`/`meta` (и проверки «Гонок не найдено») заменить хвост на:
```python
    if args.format == "mp4":
        quality = args.quality or "qm"
        out = render_movie(
            meta, with_intro=args.intro, max_races=args.max_races,
            quality=quality, out=args.output,
        )
        print(f"Готово: {out}")
        return 0

    if args.quality is not None:
        print(f"предупреждение: -q {args.quality} игнорируется для --format {args.format}",
              file=sys.stderr)

    if args.format == "ascii":
        from .ascii_renderer import render_ascii_frames
        races = meta.races if args.max_races is None else meta.races[: args.max_races]
        frames = render_ascii_frames(
            ReportMeta(source=meta.source, races=races), with_intro=args.intro,
        )
        out_path = Path(args.output)
        if out_path.name == "tsan_report.mp4":
            out_path = out_path.with_name("race_report.txt")
        with out_path.open("w", encoding="utf-8") as fh:
            for i, frame in enumerate(frames, 1):
                fh.write(f"\n{'━' * 30} кадр {i}/{len(frames)} {'━' * 30}\n")
                fh.write(frame + "\n")
        print(f"Готово: {len(frames)} кадров → {out_path}")
        return 0

    # live
    from .ascii_renderer import play_frames, render_ascii_frames
    races = meta.races if args.max_races is None else meta.races[: args.max_races]
    frames = render_ascii_frames(
        ReportMeta(source=meta.source, races=races), with_intro=args.intro,
    )
    if args.output != "tsan_report.mp4":
        print(f"предупреждение: -o игнорируется для --format live", file=sys.stderr)
    play_frames(frames, fps=args.fps)
    return 0
```
(функция `render_movie` и импорт `ReportMeta` уже есть в cli.py; `sys`, `Path` — тоже.)

- [ ] **Step 4: Прогнать все CLI-тесты и полный набор**

Run: `.venv/bin/python -m pytest tests/test_cli.py -v` → все PASS (прежние 6 + новые 3).
Run: `.venv/bin/python -m pytest -v` → все PASS (включая mp4-пути — обратная совместимость).

- [ ] **Step 5: Ручная проверка**

```bash
.venv/bin/python -m tsan_animation --demo --format ascii -o /tmp/ascii_check.txt && head -40 /tmp/ascii_check.txt
```
Expected: «Готово: N кадров → /tmp/ascii_check.txt»; в файле — кадры с рамками, `D A T A   R A C E`, WARNING со стеками.

- [ ] **Step 6: Коммит**

```bash
git add tsan_animation/cli.py tests/test_cli.py && git commit -m "feat: CLI --format mp4|ascii|live и --fps

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>"
```

---

### Task 4: Документация и финальные прогоны

**Files:**
- Modify: `README.md`, `docs/usage-guide.md`

**Interfaces:**
- Consumes: готовый CLI (Task 3)
- Produces: обновлённая документация; свежие `race_report.mp4` и `race_report.txt`; чистый полный прогон

- [ ] **Step 1: README — раздел «ASCII и live»**

После раздела «Флаги» в README.md вставить:

```markdown
## ASCII и live-версии

Та же анимация в текстовых форматах (без manim-видео):

```bash
# кадры в текстовый файл (рамки-разделители с номерами кадров)
.venv/bin/python -m tsan_animation --demo --format ascii -o race_report.txt

# «кино» прямо в терминале: кадры перерисовываются на месте (Ctrl+C — выход)
.venv/bin/python -m tsan_animation --demo --format live --fps 3
```

Для live нужен терминал от ~100 колонок. Флаг `-q` в текстовых форматах
игнорируется (с предупреждением).
```

- [ ] **Step 2: Гайд — раздел ASCII/live**

В `docs/usage-guide.md` после раздела 3 добавить раздел «3.4. Текстовые форматы: ASCII-файл и live в терминале» с теми же двумя командами, примером вида кадра:

```
══════════════════════ Гонка 1/1: global 'counter' @ 0x000104a88000 ═════════
┌────────────────────────────────────────────────────────┐
│ T2 ── write×4 ──> [ counter @ 0x000104a88000 ]          │
│ место: race_demo.c:7                                    │
└────────────────────────────────────────────────────────┘
```

и примечанием про моноширинный шрифт.

- [ ] **Step 3: Финальные прогоны**

```bash
.venv/bin/python -m tsan_animation --demo --intro -q qm -o race_report.mp4 && \
.venv/bin/python -m tsan_animation --demo --intro --format ascii -o race_report.txt && \
.venv/bin/python -m pytest -v
```
Expected: оба «Готово», mp4 > 1 МБ, txt содержит `кадр 1/` и `D A T A   R A C E`; все тесты PASS, 0 skip. Контроллер дополнительно проверяет кадры нового mp4 визуально.

- [ ] **Step 4: Коммит**

```bash
git add README.md docs/usage-guide.md && git commit -m "docs: разделы про ASCII и live-форматы

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>"
```

---

## Self-Review (выполнен при написании)

1. **Покрытие аддендума:** §1 зонная раскладка + регресс-тест — Task 1; §2 ascii_renderer — Task 2; §3 live-плеер — Task 2 (`play_frames`), подключение — Task 3; §4 CLI — Task 3; §5 тесты — Tasks 1–3; §7 документация — Task 4. Пропусков нет.
2. **Плейсхолдеры:** в Task 1 Step 3 приведён «скелет-ориентир» с явным запретом включать его в файл и полным финальным кодом ниже — это учебная структура шага, не заглушка.
3. **Типы:** `race_layout(report, steps) -> RaceLayout` совпадает в тесте и реализации; `render_ascii_frames(meta, with_intro=False)`, `play_frames(frames, fps=3.0, stream=None)`, `report_panel(lines, font_size=16)` — едины.
