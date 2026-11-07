# Раскладка без наложений (анимация TSan) — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** устранить пересечения mobject-ов в сцене гонки и сделать раскладку устойчивой к длинным текстам реальных логов (управление шириной + автотест коллизий).

**Architecture:** новый модуль `tsan_animation/layout.py` (короткие подписи, подгонка ширины, проверка коллизий с учётом того, что стрелка — это отрезок, а не bbox); переразбивка `scenes/race.py` (shadow справа от ячейки, подписи в полосе над ячейкой, панель внизу-справа с переносом строк); `scenes/title.py` — вынос тестируемой `summary_table` с ограничением ширины.

**Tech Stack:** Python 3.14, manim CE (уже в `.venv`), pytest. Новых зависимостей нет.

## Global Constraints

- Интерпретатор: `.venv/bin/python` (venv в корне репо). Тесты: `.venv/bin/python -m pytest -v`.
- Кадр manim: x ∈ [−7.11, 7.11], y ∈ [−4, 4] (`config.frame_width/2`, `config.frame_height/2`).
- Порог пересечения bbox: 0.05 в обоих измерениях (как в текущем `tests/test_layout.py`).
- API `RaceLayout` (имена полей) не меняем — на них завязаны тесты.
- Порядок анимаций в `play_race` не меняем.
- Тексты интерфейса — на русском, стиль как в существующем коде.
- ASCII/live-рендер (`ascii_renderer.py`) и интро (`scenes/intro.py`) не трогаем.
- Каждый коммит: сообщение в стиле репо (`feat:`/`fix:`/`test:`/`docs:`), в конце
  `Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>`.
- Спека: `docs/superpowers/specs/2026-11-07-no-overlap-layout-design.md`.

---

### Task 1: `layout.py` — текстовые хелперы `short_loc`, `wrap_lines`, `fit_text`

**Files:**
- Create: `tsan_animation/layout.py`
- Test: `tests/test_textfit.py`

**Interfaces:**
- Produces: `short_loc(path: str, max_chars: int = 24) -> str`;
  `wrap_lines(text: str, max_chars: int) -> list[str]`;
  `fit_text(text: str, font_size: int, max_width: float, min_size: int = 12, **text_kwargs) -> manim.Text`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_textfit.py
"""Юнит-тесты текстовых хелперов layout.py."""
from tsan_animation.layout import fit_text, short_loc, wrap_lines


def test_short_loc_short_untouched():
    assert short_loc("race_demo.c:7") == "race_demo.c:7"


def test_short_loc_basenames_long_path():
    assert short_loc("/tmp/build/workspace/src/race_demo.c:7") == "race_demo.c:7"


def test_short_loc_truncates_overlong_tail_kept():
    s = "x" * 80 + ".c:123:9"
    out = short_loc(s)
    assert out.startswith("…")
    assert out.endswith(".c:123:9")
    assert len(out) == 24


def test_short_loc_respects_max_chars():
    assert len(short_loc("abcdefgh", 4)) == 4


def test_wrap_lines_fits():
    assert wrap_lines("aaa bbb", 10) == ["aaa bbb"]


def test_wrap_lines_wraps_by_words():
    assert wrap_lines("aa bb cc", 5) == ["aa bb", "cc"]


def test_wrap_lines_hard_splits_long_word():
    assert wrap_lines("abcdef", 3) == ["abc", "def"]


def test_wrap_lines_empty():
    assert wrap_lines("", 10) == [""]


def test_fit_text_keeps_font_when_fits():
    t = fit_text("ok", 30, 5.0)
    assert t.font_size == 30
    assert t.width <= 5.0


def test_fit_text_shrinks_then_truncates():
    t = fit_text("очень длинная строка без смысла и конца", 30, 1.5)
    assert t.width <= 1.5
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_textfit.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'tsan_animation.layout'`

- [ ] **Step 3: Write minimal implementation**

```python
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
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_textfit.py -v`
Expected: PASS (10 тестов)

- [ ] **Step 5: Commit**

```bash
git add tsan_animation/layout.py tests/test_textfit.py
git commit -m "feat: layout.short_loc/wrap_lines/fit_text — управление шириной текста

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>"
```

---

### Task 2: `layout.py` — `assert_no_overlaps` / `assert_in_frame` (стрелки как отрезки)

Важно: bbox двух диагональных стрелок в одном коридоре пересекается, даже когда сами стрелки не пересекаются. Поэтому для пар с участием `Arrow` проверяется сам отрезок (`get_start()`/`get_end()`): отрезок×отрезок или отрезок×прямоугольник; для остальных пар — bbox с порогом 0.05.

**Files:**
- Modify: `tsan_animation/layout.py`
- Test: `tests/test_layout.py` (добавить геометрические тесты; зонные — в Task 4)

**Interfaces:**
- Produces: `assert_no_overlaps(named: dict[str, Mobject], margin: float = 0.05) -> None`;
  `assert_in_frame(named: dict[str, Mobject], tol: float = 0.05) -> None`
- Consumes: ничего из Task 1 не использует (только manim).

- [ ] **Step 1: Write the failing test**

Добавить в `tests/test_layout.py` (в конец файла, импорты в его шапку):

```python
import pytest
from manim import Arrow, Rectangle

from tsan_animation.layout import assert_in_frame, assert_no_overlaps


def test_overlapping_rects_fail():
    a = Rectangle(width=1, height=1).move_to([0, 0, 0])
    b = Rectangle(width=1, height=1).move_to([0.9, 0, 0])  # врезается на 0.1
    with pytest.raises(AssertionError):
        assert_no_overlaps({"a": a, "b": b})


def test_separated_rects_pass():
    a = Rectangle(width=1, height=1).move_to([0, 0, 0])
    b = Rectangle(width=1, height=1).move_to([3, 0, 0])
    assert_no_overlaps({"a": a, "b": b})


def test_arrow_through_rect_fails():
    r = Rectangle(width=1, height=1).move_to([0, 0, 0])
    a = Arrow([-3, -3, 0], [3, 3, 0], buff=0)  # проходит через центр
    with pytest.raises(AssertionError):
        assert_no_overlaps({"r": r, "a": a})


def test_parallel_arrows_overlapping_bboxes_pass():
    a1 = Arrow([-2, -1, 0], [2, 1, 0], buff=0)
    a2 = Arrow([-2, -1.5, 0], [2, 0.5, 0], buff=0)  # bbox пересекаются, линии — нет
    assert_no_overlaps({"a1": a1, "a2": a2})


def test_off_frame_fails_and_in_frame_passes():
    far = Rectangle(width=1, height=1).move_to([7.5, 0, 0])
    with pytest.raises(AssertionError):
        assert_in_frame({"far": far})
    near = Rectangle(width=1, height=1).move_to([0, 0, 0])
    assert_in_frame({"near": near})
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_layout.py -v`
Expected: новые тесты FAIL с `ImportError: cannot import name 'assert_no_overlaps'`; старые зонные — PASS.

- [ ] **Step 3: Write minimal implementation**

Дописать в `tsan_animation/layout.py` (в начало импортов добавить `Arrow`, `config`; `Text` уже есть):

```python
from manim import Arrow, Text, config
```

И в конец файла:

```python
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
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_layout.py -v`
Expected: PASS (5 новых + 2 старых зонных)

- [ ] **Step 5: Commit**

```bash
git add tsan_animation/layout.py tests/test_layout.py
git commit -m "feat: assert_no_overlaps/assert_in_frame — стрелки как отрезки, bbox для остальных

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>"
```

---

### Task 3: синтетическая фикстура `long_paths.log` (красный вход для раскладки)

**Files:**
- Create: `tests/fixtures/long_paths.log`
- Test: `tests/test_layout.py` (проверка парсинга фикстуры)

**Interfaces:**
- Produces: фикстура с 6 потоками (T1–T6), путями >60 символов, длинным SUMMARY и именем глобала; парсится в 1 `RaceReport`.

- [ ] **Step 1: Write the failing test**

Добавить в `tests/test_layout.py`:

```python
def test_long_paths_fixture_parses():
    report = parse_report((FIXTURES / "long_paths.log").read_text())[0]
    assert len(report.threads) == 6
    assert len(report.current.stack[0].file) > 60
    assert report.current.thread_label == "T6"
    assert report.previous.thread_label == "T4"
    assert len(report.summary) > 60
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_layout.py::test_long_paths_fixture_parses -v`
Expected: FAIL — `FileNotFoundError` (фикстуры ещё нет).

- [ ] **Step 3: Create the fixture**

`tests/fixtures/long_paths.log` — точно такой контент:

```
==================
WARNING: ThreadSanitizer: data race (pid=314159)
  Write of size 8 at 0x7f00a0000000 by thread T6:
    #0 worker_number_six /tmp/tsan-very-long-build-dir/workspace/src/very_long_module_name.c:123:9 (demo+0x100004a10)
    #1 thread_start <null> (libsystem_pthread.dylib+0x7d48)
  Previous read of size 8 at 0x7f00a0000000 by thread T4:
    #0 worker_number_four /tmp/tsan-very-long-build-dir/workspace/src/very_long_module_name.c:456:13 (demo+0x100004b20)
    #1 thread_start <null> (libsystem_pthread.dylib+0x7d48)
  Location is global 'shared_counter_with_a_pretty_long_name' at 0x7f00a0000000
  Thread T1 (tid=111, running) created by main thread at:
    #0 pthread_create <null> (libclang_rt.tsan_osx_dynamic.dylib+0x33bac)
    #1 main /tmp/tsan-very-long-build-dir/workspace/src/very_long_module_name.c:10:5 (demo+0x100003e8b)
  Thread T2 (tid=112, running) created by main thread at:
    #0 pthread_create <null> (libclang_rt.tsan_osx_dynamic.dylib+0x33bac)
    #1 main /tmp/tsan-very-long-build-dir/workspace/src/very_long_module_name.c:11:5 (demo+0x100003e8b)
  Thread T3 (tid=113, finished) created by main thread at:
    #0 pthread_create <null> (libclang_rt.tsan_osx_dynamic.dylib+0x33bac)
    #1 main /tmp/tsan-very-long-build-dir/workspace/src/very_long_module_name.c:12:5 (demo+0x100003e8b)
  Thread T4 (tid=114, running) created by thread T2 at:
    #0 pthread_create <null> (libclang_rt.tsan_osx_dynamic.dylib+0x33bac)
    #1 worker_number_two /tmp/tsan-very-long-build-dir/workspace/src/very_long_module_name.c:20:5 (demo+0x100003f0c)
  Thread T5 (tid=115, running) created by main thread at:
    #0 pthread_create <null> (libclang_rt.tsan_osx_dynamic.dylib+0x33bac)
    #1 main /tmp/tsan-very-long-build-dir/workspace/src/very_long_module_name.c:21:5 (demo+0x100003f0c)
  Thread T6 (tid=116, running) created by thread T4 at:
    #0 pthread_create <null> (libclang_rt.tsan_osx_dynamic.dylib+0x33bac)
    #1 worker_number_four /tmp/tsan-very-long-build-dir/workspace/src/very_long_module_name.c:31:5 (demo+0x100003f0c)

SUMMARY: ThreadSanitizer: data race /tmp/tsan-very-long-build-dir/workspace/src/very_long_module_name.c:123:9 in worker_number_six
==================
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_layout.py::test_long_paths_fixture_parses -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add tests/fixtures/long_paths.log tests/test_layout.py
git commit -m "test: фикстура long_paths.log — 6 потоков, длинные пути, длинный SUMMARY

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>"
```

---

### Task 4: красный зонный тест — стрелки и подписи в проверке коллизий

**Files:**
- Modify: `tests/test_layout.py` (заменить `_zones`/`_assert_clean` и два зонных теста)

**Interfaces:**
- Consumes: `race_layout(report, steps, title)` из `scenes/race.py` (API не менялся); `assert_no_overlaps`, `assert_in_frame` из Task 2; фикстура из Task 3.
- Produces: `_zones(report) -> dict[str, Mobject]` с полным набором (в т.ч. `prev_arrow`, `cur_arrow`); параметризованный `test_layout_no_overlaps` — станет зелёным в Task 5.

- [ ] **Step 1: Rewrite the failing test**

В `tests/test_layout.py` заменить функции `_zones`, `_assert_clean`, `test_layout_golden_no_overlaps`, `test_layout_heap_no_overlaps` на:

```python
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
        "prev_arrow": lay.prev_arrow,
        "cur_arrow": lay.cur_arrow,
    }


def _assert_clean(zones, name):
    assert_no_overlaps(zones)
    assert_in_frame(zones)


@pytest.mark.parametrize("fixture", ["golden_apple_clang.log", "race_heap.log",
                                     "long_paths.log"])
def test_layout_no_overlaps(fixture):
    report = parse_report((FIXTURES / fixture).read_text())[0]
    _assert_clean(_zones(report), fixture)
```

Шапка файла после правки (импорты): `pytest`, `VGroup` из manim, `parse_report`, `reconstruct_mechanism`, `race_layout`, `assert_in_frame, assert_no_overlaps` из `tsan_animation.layout`, `Arrow, Rectangle` (из Task 2), `FIXTURES = Path(__file__).parent / "fixtures"`. Удалить старый `_assert_clean`.

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_layout.py -v`
Expected: `test_layout_no_overlaps[golden_apple_clang.log]` и остальные — FAIL с сообщениями вида `shadow × prev_arrow: пересекаются` / `panel × shadow: пересекаются`. Это красный тест, фикс — Task 5. Геометрические тесты Task 2 и парсинг Task 3 — PASS.

- [ ] **Step 3: Commit (красный, фикс следующим)**

```bash
git add tests/test_layout.py
git commit -m "test: зонный тест раскладки — стрелки, подписи, сноска и long_paths (красный)

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>"
```

---

### Task 5: новая геометрия race-сцены (зелёный)

**Files:**
- Modify: `tsan_animation/entities.py:32-41` (`thread_lane` — параметр `height`)
- Modify: `tsan_animation/scenes/race.py` (тело `race_layout`, импорты)

**Interfaces:**
- Consumes: `short_loc`, `wrap_lines`, `fit_text` из Task 1.
- Produces: `thread_lane(label: str, subtitle: str = "", height: float = 0.7) -> VGroup`; `race_layout` с прежними полями `RaceLayout` и новой геометрией:
  дорожки якорятся сверху-слева (компакт-режим при >4 дорожках: без подписей, height=0.5, buff=0.12);
  cell в центре `[-1.6, 1.5]`; shadow `next_to(cell, RIGHT, buff=0.7)`;
  подписи доступов — `fit_text(..., 18, 3.2, color=...)` столбиком над ячейкой;
  стрелки в cell `± UP/DOWN * 0.3`; вердикт под `VGroup(cell, shadow)`;
  панель — `wrap_lines(line, 34)`, максимум 7 строк + «…», `font_size=12`, низ-право.

- [ ] **Step 1: Run red test to confirm starting point**

Run: `.venv/bin/python -m pytest "tests/test_layout.py::test_layout_no_overlaps" -v`
Expected: 3 FAIL (из Task 4).

- [ ] **Step 2: `thread_lane` — параметр height**

В `tsan_animation/entities.py` заменить функцию `thread_lane`:

```python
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
```

(дефолт 0.7 — прежнее поведение, `tests/test_entities.py` остаётся зелёным)

- [ ] **Step 3: Rewrite `race_layout` в `scenes/race.py`**

Импорты в `scenes/race.py`: добавить `from ..layout import fit_text, short_loc, wrap_lines`.
Заменить тело `race_layout` (докстрок обновить под новую раскладку):

```python
_PANEL_MAX_ROWS = 7


def race_layout(report: RaceReport, steps: list[MechStep],
                title: str = "Гонка") -> RaceLayout:
    """Раскладка без наложений: дорожки — колонка сверху-слева; центр —
    ячейка со shadow-гридом справа от неё (коридор дорожки→ячейка свободен
    для стрелок); подписи доступов — столбиком над ячейкой (цвет = поток);
    вердикт под центром; часы — низ-лево; панель отчёта — низ-право,
    с переносом строк. play_race передаёт полный заголовок «Гонка i/N: …»,
    тесты — тоже (чтобы проверялась реальная ширина)."""
    clock_step = next(s for s in steps if s.kind == "clock_check")
    shadow_step = next(s for s in steps if s.kind == "shadow_write")
    sc: ShadowCell = shadow_step.shadow

    # левая колонка: дорожки, якорь — верхний-левый угол (растут вниз)
    labels: list[str] = []
    for lbl in (
        ["main"]
        + [report.previous.thread_label, report.current.thread_label]
        + [t.label for t in report.threads]
    ):
        if lbl not in labels:
            labels.append(lbl)
    compact = len(labels) > 4  # плотно и без подписей — чтобы уместиться в кадр
    lanes: dict = {}
    lane_group = VGroup()
    for lbl in labels:
        info = next((t for t in report.threads if t.label == lbl), None)
        sub = ""
        if not compact:
            sub = f"tid={info.tid}" if info and info.tid else ("создатель" if lbl == "main" else "")
        lane = thread_lane(lbl, sub, height=0.5 if compact else 0.7)
        lanes[lbl] = lane
        lane_group.add(lane)
    lane_group.arrange(DOWN, buff=0.12 if compact else 0.5)
    lane_group.to_edge(UP, buff=0.9).to_edge(LEFT, buff=0.5)
    note = Text(
        "потоки и стеки — из отчёта TSan; механика — иллюстрация",
        font_size=13, slant=ITALIC,
    ).next_to(lane_group, DOWN, buff=0.15).align_to(lane_group, LEFT)

    # центр: ячейка + shadow-грид справа от неё
    cell = memory_cell(
        report.location.name or report.location.addr, report.location.addr,
    ).move_to([-1.6, 1.5, 0])
    shadow_cells = VGroup(
        *[shadow_entry(None, None, None) for _ in range(4)],
    ).arrange_in_grid(rows=2, cols=2, buff=0.12)
    shadow_title = Text("shadow (4 ячейки на 8 байт)", font_size=18)
    shadow = VGroup(shadow_title, shadow_cells).arrange(DOWN, buff=0.15)
    shadow.next_to(cell, RIGHT, buff=0.7)
    filled_cell = shadow_entry(sc.tid, sc.epoch, sc.rw)

    # подписи доступов — столбиком над ячейкой, цвет = цвет потока
    prev_acc, cur_acc = report.previous, report.current
    prev_label = fit_text(
        f"{prev_acc.kind}×{prev_acc.size} @ {short_loc(_short_loc(prev_acc))}",
        18, 3.2, color=thread_color(prev_acc.thread_label),
    )
    cur_label = fit_text(
        f"{cur_acc.kind}×{cur_acc.size} @ {short_loc(_short_loc(cur_acc))}",
        18, 3.2, color=thread_color(cur_acc.thread_label),
    )
    VGroup(prev_label, cur_label).arrange(
        DOWN, buff=0.12, aligned_edge=LEFT,
    ).next_to(cell, UP, buff=0.25)

    # стрелки: коридор дорожки → ячейка, входы разведены по вертикали
    prev_arrow = Arrow(
        lanes[prev_acc.thread_label].get_right(), cell.get_left() + UP * 0.3,
        color=thread_color(prev_acc.thread_label), buff=0.08,
    )
    cur_arrow = Arrow(
        lanes[cur_acc.thread_label].get_right(), cell.get_left() + DOWN * 0.3,
        color=thread_color(cur_acc.thread_label), buff=0.08,
    )

    # вердикт — под центром (ячейка + shadow)
    verdict = Text("DATA RACE", font_size=44, color=RACE_RED)
    verdict.next_to(VGroup(cell, shadow), DOWN, buff=0.4)

    # нижняя полоса: часы + проверка
    bar = clock_bar(
        f"clock {clock_step.access.thread_label}", clock_step.clock,
    ).to_corner(DOWN + LEFT, buff=0.4)
    cmp = VGroup(
        Text(f"E={sc.epoch} > clock[{sc.tid}]=0", font_size=18, color=YELLOW),
        Text("→ не упорядочен (нет happens-before)", font_size=18, color=YELLOW),
    ).arrange(DOWN, buff=0.08).next_to(bar, RIGHT, buff=0.5)

    # панель отчёта: низ-право, строки с переносом, ограничение по строкам
    wrapped = [ln for line in _report_lines(report) for ln in wrap_lines(line, 34)]
    rows = wrapped[:_PANEL_MAX_ROWS] + (["…"] if len(wrapped) > _PANEL_MAX_ROWS else [])
    panel = report_panel(rows, font_size=12)
    panel.to_edge(RIGHT, buff=0.35).to_edge(DOWN, buff=0.3)

    return RaceLayout(
        header=fit_text(title, 30, 13.0).to_edge(UP, buff=0.3),
        lane_group=lane_group, lanes=lanes, note=note, cell=cell,
        shadow_title=shadow_title, shadow_cells=shadow_cells,
        filled_cell=filled_cell, prev_arrow=prev_arrow, prev_label=prev_label,
        cur_arrow=cur_arrow, cur_label=cur_label, bar=bar, cmp=cmp,
        verdict=verdict, panel=panel,
    )
```

`play_race`, `_short_loc`, `_report_lines`, `RaceLayout` — без изменений.

- [ ] **Step 4: Run layout tests to verify green**

Run: `.venv/bin/python -m pytest tests/test_layout.py -v`
Expected: PASS. Если отдельная пара падает с зазором < 0.05 — подправить только константы позиции (buff/центр ячейки), не структуру; перезапустить.

- [ ] **Step 5: Run full test suite**

Run: `.venv/bin/python -m pytest -v`
Expected: PASS все (38 старых + новые). Смоук-рендеры `test_scenes_race` должны пройти с новой геометрией.

- [ ] **Step 6: Commit**

```bash
git add tsan_animation/entities.py tsan_animation/scenes/race.py
git commit -m "fix: раскладка race-сцены без наложений — shadow справа от ячейки, подписи над ячейкой, панель с переносом строк

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>"
```

---

### Task 6: сводка — `summary_table(meta)` с ограничением ширины

**Files:**
- Modify: `tsan_animation/scenes/title.py:44-77`
- Test: `tests/test_scenes_title.py`

**Interfaces:**
- Consumes: `short_loc` из Task 1.
- Produces: `summary_table(meta: ReportMeta) -> manim.VGroup` — таблица, вписанная в 12.6 по ширине и 6.0 по высоте; `play_summary` использует её.

- [ ] **Step 1: Write the failing test**

Добавить в `tests/test_scenes_title.py` (импорты: `from tsan_animation.scenes.title import play_summary, play_title, summary_table` и `from tsan_animation.layout import assert_in_frame`):

```python
def test_summary_table_long_paths_fits_frame():
    races = parse_report((FIXTURES / "long_paths.log").read_text())
    meta = ReportMeta(source="long_paths.log", races=races * 3)
    table = summary_table(meta)
    assert_in_frame({"table": table})
```

(`races * 3` — список из 3 гонок; `RaceReport` — frozen dataclass, список можно умножать.)

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_scenes_title.py::test_summary_table_long_paths_fits_frame -v`
Expected: FAIL — `ImportError: cannot import name 'summary_table'`.

- [ ] **Step 3: Implement**

В `scenes/title.py`: импорт `from ..layout import short_loc`; заменить `_race_where` + `play_summary` на:

```python
def _race_where(meta: ReportMeta, i: int) -> str:
    r = meta.races[i]
    if r.current.stack and r.current.stack[0].line is not None:
        f = r.current.stack[0]
        return short_loc(f"{f.file}:{f.line}")
    return r.summary or "-"


def summary_table(meta: ReportMeta) -> VGroup:
    header = VGroup(
        Text("#", font_size=20),
        Text("место", font_size=20),
        Text("доступы", font_size=20),
        Text("потоки", font_size=20),
        Text("код", font_size=20),
    ).arrange(RIGHT, buff=0.6)
    rows = [header]
    for i, r in enumerate(meta.races, 1):
        row = VGroup(
            Text(str(i), font_size=20),
            Text(r.location.describe(), font_size=20),
            Text(f"{r.previous.kind}×{r.current.kind}", font_size=20),
            Text(f"{r.previous.thread_label} / {r.current.thread_label}", font_size=20),
            Text(_race_where(meta, i - 1), font_size=20),
        ).arrange(RIGHT, buff=0.6)
        rows.append(row)
    table = VGroup(*rows).arrange(DOWN, buff=0.25, aligned_edge=LEFT)
    if table.width > 12.6:
        table.scale_to_width(12.6)
    if table.height > 6.0:
        table.scale(6.0 / table.height)
    return table


def play_summary(scene: Scene, meta: ReportMeta) -> None:
    title = Text("Сводка гонок", font_size=34).to_edge(UP, buff=0.5)
    table = summary_table(meta)
    table.next_to(title, DOWN, buff=0.6)
    table.to_edge(RIGHT, buff=0.8)
    scene.play(Write(title))
    scene.play(LaggedStart(*[FadeIn(r, shift=RIGHT * 0.3) for r in table], lag_ratio=0.25))
    scene.wait(2.0)
    _fade_all(scene)
```

Примечание: строки для LaggedStart теперь берутся из `table` (VGroup строк), а не из локального списка `rows`.

- [ ] **Step 4: Run tests to verify pass**

Run: `.venv/bin/python -m pytest tests/test_scenes_title.py tests/test_layout.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add tsan_animation/scenes/title.py tests/test_scenes_title.py
git commit -m "fix: сводка — summary_table с ограничением ширины/высоты и короткими путями

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>"
```

---

### Task 7: приёмка — полный прогон + свежий рендер + численный аудит

**Files:**
- Ничего не создаётся. Проверочные команды.

**Interfaces:**
- Consumes: всё из Task 1–6.

- [ ] **Step 1: Full test suite**

Run: `.venv/bin/python -m pytest -v`
Expected: все PASS, ноль fail.

- [ ] **Step 2: Render fresh demo**

Run: `.venv/bin/python -m tsan_animation --demo -q qm -o /tmp/race_fixed.mp4`
Expected: `Готово: /tmp/race_fixed.mp4`.

- [ ] **Step 3: Numeric stub-audit of the whole movie**

```bash
.venv/bin/python - <<'EOF'
from tsan_animation.scenes.intro import play_intro
from tsan_animation.scenes.title import play_title, play_summary
from tsan_animation.scenes.race import play_race
from tsan_animation.runner import compile_demo, run_tsan_binary
from tsan_animation.parser import parse_report
from tsan_animation.model import ReportMeta
from tsan_animation.layout import _hit
from manim import FadeOut, ReplacementTransform

class StubScene:
    def __init__(self):
        self.mobjects, self.snapshots = [], []
    def play(self, *anims, **kw):
        for a in anims:
            m = a.mobject
            if isinstance(a, FadeOut):
                if m in self.mobjects: self.mobjects.remove(m)
            else:
                if isinstance(a, ReplacementTransform):
                    old = a.starting_mobject
                    if old in self.mobjects: self.mobjects.remove(old)
                if m not in self.mobjects:
                    self.mobjects.append(m)
        self.snapshots.append([(m, (m.get_left()[0], m.get_right()[0],
                                     m.get_bottom()[1], m.get_top()[1]))
                               for m in self.mobjects])
    def wait(self, *a, **kw): pass
    def clear(self): self.mobjects = []

def audit(name, scene):
    bad = 0
    for snap in scene.snapshots:
        for i in range(len(snap)):
            for j in range(i + 1, len(snap)):
                ma, _ = snap[i]
                mb, _ = snap[j]
                if _hit(ma, mb, 0.05):  # стрелки — как отрезки, остальное — bbox
                    bad += 1
    print(f"{name}: {'OK' if bad == 0 else f'{bad} ПЕРЕСЕЧЕНИЙ'}")

binary = compile_demo()
_, text = run_tsan_binary(binary)
meta = ReportMeta(source="race_demo.c", races=parse_report(text))
for name, fn in [("intro", lambda s: play_intro(s)),
                 ("title", lambda s: play_title(s, meta)),
                 ("race", lambda s: play_race(s, meta.races[0], 1, 1)),
                 ("summary", lambda s: play_summary(s, meta))]:
    s = StubScene(); fn(s); audit(name, s)
EOF
```

Expected: `intro: OK`, `title: OK`, `race: OK`, `summary: OK`.
(Аудит использует `layout._hit` — та же логика, что в зелёном `test_layout_no_overlaps`: стрелки проверяются как отрезки, прочее — bbox.)

- [ ] **Step 4: Visual spot-check**

```bash
mkdir -p /tmp/race_fixed_frames
for t in 12 18 24 28; do ffmpeg -v error -ss $t -i /tmp/race_fixed.mp4 -frames:v 1 -y /tmp/race_fixed_frames/t${t}.png; done
```

Открыть кадры `/tmp/race_fixed_frames/*.png` (Read): убедиться, что стрелки идут чистым коридором слева от ячейки, «DATA RACE» не наезжает на shadow-грид, панель WARNING — в правом нижнем углу, не перекрывая сетку.

- [ ] **Step 5: Итоговый статус**

Если всё зелёное — работа завершена; изменения уже закоммичены в Task 1–6. Отчёт пользователю: что изменилось в кадре + результаты аудита.

---

## Self-Review (выполнен при написании)

- Покрытие спеки: геометрия race (Task 5), fit_text/short_loc/wrap_lines (Task 1), assert_* (Task 2), стрелки+подписи в тесте и синтетика (Task 3–4), сводка (Task 6), приёмка (Task 7 = раздел «Проверка приёмки» спеки). Интро/ASCII — не-цели, не трогаем.
- Мест с «TBD»/«добавьте обработку» нет; все шаги содержат код и команды.
- Сигнатуры согласованы: `short_loc(path, max_chars=24)`, `fit_text(text, font_size, max_width, min_size=12, **kwargs)`, `assert_no_overlaps(named, margin=0.05)`, `assert_in_frame(named, tol=0.05)`, `summary_table(meta)`, `thread_lane(label, subtitle="", height=0.7)`.
