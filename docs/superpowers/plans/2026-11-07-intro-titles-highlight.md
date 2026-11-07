# Титулы, «Сборка с инструментацией», подсветка кода + фикс become-бага — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** интро-сцена 1 в стиле референс-слайда (подсветка `__tsan_*`, красные стрелки соответствия, голубая плашка clang), термины «vector clocks» и «happens-before-based race detection» на титуле и в сцене 3, и фикс давнего бага телепорта shadow-ячейки (`become` в origin), найденного аудитом.

**Architecture:** подсветка обобщается в `entities.code_panel` (hl_color + comment_color); сцена 1 `intro._instrumentation` перекомпоновывается по скриншоту (левый исходник / правый инструментированный, стрелки, чип); подзаголовок добавляется в `title.play_title` и ASCII-паритет в `ascii_renderer`; багфикс в `race.py` (позиционирование `filled_cell` + `scene.remove` дубля); постоянный play-аудит в `tests/test_anim_audit.py` (раньше ловил только ручным прогоном).

**Tech Stack:** Python 3.14, manim CE, pytest. Новых зависимостей нет.

## Global Constraints

- Интерпретатор: `.venv/bin/python`. Тесты: `.venv/bin/python -m pytest -v`.
- Кадр manim: x ∈ [−7.11, 7.11], y ∈ [−4, 4]. Порог пересечения 0.05 (bbox) / отрезок для Arrow.
- Тексты заголовков — дословно: «1. Сборка с инструментацией», «3. Векторные часы (vector clocks) и happens-before», подзаголовок титула «vector clocks, happens-before-based race detection».
- Цветовая схема (по референс-скриншоту): токены `__tsan_` — ORANGE; комментарии `// …` — GREY_A; стрелки соответствия — RACE_RED; плашка clang — BLUE (заливка 0.3).
- Порядок анимаций сцен не меняется (кроме добавления `scene.remove` дубля в `play_race` — чистка, не новая анимация).
- Коммит-месседжи в стиле репо, в конце `Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>`.
- Референс: скриншот слайда «MemorySanitizer: Процесс компиляции» (левый/правый код-блоки, красные стрелки строк, голубая плашка компилятора, инструментированные строки красно-оранжевые).

---

### Task 1: `code_panel` — параметры `hl_color` и `comment_color`

**Files:**
- Modify: `tsan_animation/entities.py:80-88`
- Test: `tests/test_entities.py`

**Interfaces:**
- Produces: `code_panel(lines: list[str], highlight: str = "", hl_color=ManimColor(YELLOW), comment_color=None) -> VGroup` — подсветка подстроки `highlight` цветом `hl_color` во всех строках; если `comment_color` задан и строка содержит `//`, суффикс от `//` до конца строки красится в `comment_color`. Старые вызовы (только `highlight`) ведут себя как раньше.

- [ ] **Step 1: Write the failing test**

Добавить в `tests/test_entities.py` (импорты в шапку: `from manim import GREY_A, ORANGE, WHITE`):

```python
def test_code_panel_highlight_colors():
    line1 = "__tsan_write8(&x);  // вставлено"
    panel = code_panel(
        ["x = x + 1;", line1, "__tsan_func_exit();"],
        highlight="__tsan_", hl_color=ORANGE, comment_color=GREY_A,
    )
    texts = panel[1]  # VGroup текстов строк
    colors = {i: [ch.get_color() for ch in texts[i]] for i in range(3)}
    assert colors[0][0] == WHITE  # обычный код — белый
    assert colors[1][0] == ORANGE  # __tsan_ токен подсвечен
    assert GREY_A in colors[1][line1.index("//"):]  # комментарий серым
    assert colors[2][0] == ORANGE
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_entities.py -v`
Expected: FAIL — `TypeError: code_panel() got an unexpected keyword argument 'hl_color'`

- [ ] **Step 3: Write minimal implementation**

Заменить функцию `code_panel` в `tsan_animation/entities.py` (в импорты manim добавить `GREY_A`; `YELLOW` уже есть):

```python
def code_panel(lines: list[str], highlight: str = "", hl_color=YELLOW,
               comment_color=None) -> VGroup:
    """Панель кода: `highlight`-подстрока красится в hl_color,
    комментарии «// …» — в comment_color (если задан)."""
    texts = []
    for line in lines:
        t2c: dict = {}
        if highlight and highlight in line:
            t2c[highlight] = hl_color
        if comment_color is not None and "//" in line:
            t2c[line[line.index("//"):]] = comment_color
        texts.append(Text(line, font_size=19, t2c=t2c or None))
    body = VGroup(*texts).arrange(DOWN, aligned_edge=LEFT, buff=0.14)
    return _box(body, _PANEL_FILL)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_entities.py tests/test_smoke.py -v`
Expected: PASS (новый тест + прежние: дефолт `highlight="__tsan_write8"` даёт YELLOW, как раньше).

- [ ] **Step 5: Commit**

```bash
git add tsan_animation/entities.py tests/test_entities.py
git commit -m "feat: code_panel — hl_color и comment_color для подсветки __tsan_ и комментариев

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>"
```

---

### Task 2: сцена 1 «Сборка с инструментацией» по референсу + сцена 3 (vector clocks)

**Files:**
- Modify: `tsan_animation/scenes/intro.py:44-70` (`_instrumentation`), `:99` (title `_clocks`)
- Test: `tests/test_scenes_intro.py`

**Interfaces:**
- Consumes: `code_panel(..., highlight="__tsan_", hl_color=ORANGE, comment_color=GREY_A)` из Task 1.
- Produces: `_instrumentation` новой композиции; заголовок сцены 3 «3. Векторные часы (vector clocks) и happens-before».

- [ ] **Step 1: Write the failing test**

Добавить в `tests/test_scenes_intro.py`:

```python
from manim import Animation, FadeIn, GrowArrow, Write


class _Stub:
    def __init__(self):
        self.mobjects, self.titles = [], []

    def play(self, *anims, **kw):
        for a in anims:
            m = getattr(a, "mobject", None)
            if m is not None and m not in self.mobjects:
                self.mobjects.append(m)
            if isinstance(a, Write) and getattr(m, "text", "").startswith(("1.", "3.")):
                self.titles.append(m.text)

    def wait(self, *a, **kw):
        pass

    def clear(self):
        self.mobjects = []


def test_intro_titles():
    scene = _Stub()
    play_intro(scene)
    assert "1. Сборка с инструментацией" in scene.titles
    assert "3. Векторные часы (vector clocks) и happens-before" in scene.titles
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_scenes_intro.py -v`
Expected: FAIL — старые заголовки «1. Инструментация» / «3. Векторные часы и happens-before».

- [ ] **Step 3: Implement**

В `scenes/intro.py`: в импорт manim добавить `BLUE, GREY_A, ORANGE`; убрать ставшие неиспользуемыми импорты (проверить `YELLOW` и `Arrow`/`Create` — `Arrow` останется для красных стрелок, `Create` используется в `_clocks`); заменить `_instrumentation` целиком:

```python
def _instrumentation(scene: Scene) -> None:
    title = Text("1. Сборка с инструментацией", font_size=30).to_edge(UP, buff=0.4)
    src = code_panel([
        "int x = 0;",
        "",
        "T1: x = x + 1;    T2: x = x + 1;",
    ]).to_edge(LEFT, buff=0.7).shift(DOWN * 0.6)
    dst = code_panel([
        "x = x + 1;",
        "__tsan_write8(&x);    // вставлено",
        "__tsan_func_exit();",
    ], highlight="__tsan_", hl_color=ORANGE, comment_color=GREY_A,
    ).to_edge(RIGHT, buff=0.7).shift(DOWN * 0.6)
    a1 = Arrow(
        src.get_right() + RIGHT * 0.3 + UP * 0.35,
        dst.get_left() + LEFT * 0.3 + UP * 0.35,
        color=RACE_RED, stroke_width=4, buff=0.05,
    )
    a2 = Arrow(
        src.get_right() + RIGHT * 0.3 + DOWN * 0.15,
        dst.get_left() + LEFT * 0.3 + DOWN * 0.15,
        color=RACE_RED, stroke_width=4, buff=0.05,
    )
    chip_bg = RoundedRectangle(width=3.4, height=0.6, corner_radius=0.12)
    chip_bg.set_stroke(BLUE, 1.5).set_fill(BLUE, 0.3)
    chip = VGroup(
        chip_bg, Text("clang -fsanitize=thread", font_size=17).move_to(chip_bg),
    ).next_to(src, DOWN, buff=0.45).align_to(src, LEFT)
    cap = Text(
        "перед каждым доступом к памяти — вызов runtime TSan",
        font_size=18,
    ).to_edge(DOWN, buff=0.35)
    scene.play(Write(title), FadeIn(src))
    scene.wait(0.8)
    scene.play(GrowArrow(a1), GrowArrow(a2), FadeIn(dst, shift=RIGHT * 0.4))
    scene.wait(0.5)
    scene.play(FadeIn(chip))
    scene.wait(0.5)
    scene.play(Write(cap))
    scene.wait(1.6)
    _fade_all(scene)
```

В `_clocks` заменить заголовок:

```python
    title = Text("3. Векторные часы (vector clocks) и happens-before",
                 font_size=30).to_edge(UP, buff=0.4)
```

(если заголовок шире 13 — использовать `fit_text(title_str, 30, 13.0)`; ширина ~9.5 при 30pt — влезает, fit не нужен.)

- [ ] **Step 4: Run tests to verify pass**

Run: `.venv/bin/python -m pytest tests/test_scenes_intro.py -v && .venv/bin/python -m pytest tests/test_smoke.py -q`
Expected: PASS (рендер-смоук интро может подрасти по времени — это нормально).

- [ ] **Step 5: Commit**

```bash
git add tsan_animation/scenes/intro.py tests/test_scenes_intro.py
git commit -m "feat: сцена 1 «Сборка с инструментацией» в стиле референса + vector clocks в сцене 3

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>"
```

---

### Task 3: подзаголовок титула + ASCII-паритет

**Files:**
- Modify: `tsan_animation/scenes/title.py:28-41` (`play_title`)
- Modify: `tsan_animation/ascii_renderer.py:70-86` (интро-титулы), `:145-149` (титульный кадр)
- Test: `tests/test_scenes_title.py`, `tests/test_ascii.py`

**Interfaces:**
- Consumes: `fit_text` из `tsan_animation.layout`.
- Produces: подзаголовок «vector clocks, happens-before-based race detection» под «ThreadSanitizer» (mp4 и ASCII).

- [ ] **Step 1: Write the failing tests**

В `tests/test_scenes_title.py` добавить:

```python
def test_title_has_vector_clocks_subtitle():
    from tsan_animation.scenes.title import play_title
    texts = []

    class _Stub:
        def play(self, *anims, **kw):
            texts.extend(getattr(a.mobject, "text", "") for a in anims)

        def wait(self, *a, **kw):
            pass

        def clear(self):
            pass

    play_title(_Stub(), _meta())
    assert any("vector clocks, happens-before-based race detection" in t
               for t in texts if t)
```

В `tests/test_ascii.py` добавить (свериться с существующими импортами файла; нужен `render_ascii_frames` и фикстура-лог — использовать ту же, что в существующих тестах файла):

```python
def test_ascii_titles_updated():
    meta = _meta()  # существующий в файле хелпер меты; если его нет — построить по аналогии
    frames = render_ascii_frames(meta, with_intro=True)
    joined = "\n".join(frames)
    assert "1. Сборка с инструментацией" in joined
    assert "3. Векторные часы (vector clocks) и happens-before" in joined
    assert "vector clocks, happens-before-based race detection" in joined
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv/bin/python -m pytest tests/test_scenes_title.py tests/test_ascii.py -v`
Expected: новые FAIL (подзаголовка и новых титулов ещё нет).

- [ ] **Step 3: Implement**

В `scenes/title.py`: импорты — добавить `fit_text` к `from ..layout import short_loc` и `GREY_A` к manim-импортам. В `play_title` вставить подзаголовок второй строкой:

```python
def play_title(scene: Scene, meta: ReportMeta) -> None:
    rows = [
        Text("ThreadSanitizer", font_size=48),
        fit_text("vector clocks, happens-before-based race detection",
                 20, 11.0, color=GREY_A),
        Text("анимация отчёта", font_size=28),
        Text(f"источник: {meta.source}", font_size=22),
    ]
```

(остальное тело функции без изменений — источник/pid/гонки дописываются ниже.)

В `ascii_renderer.py`:
- `_intro_frames`: `"1. Инструментация"` → `"1. Сборка с инструментацией"`; `"3. Векторные часы и happens-before"` → `"3. Векторные часы (vector clocks) и happens-before"`.
- В `render_ascii_frames` титульный кадр:

```python
    title_body = [
        "vector clocks, happens-before-based race detection",
        f"источник: {meta.source}",
    ]
```

- [ ] **Step 4: Run tests to verify pass**

Run: `.venv/bin/python -m pytest tests/test_scenes_title.py tests/test_ascii.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add tsan_animation/scenes/title.py tsan_animation/ascii_renderer.py tests/test_scenes_title.py tests/test_ascii.py
git commit -m "feat: подзаголовок титула «vector clocks, happens-before-based race detection» + ASCII-паритет титулов

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>"
```

---

### Task 4: фикс become-бага race-сцены (телепорт shadow-ячейки в origin)

Диагноз аудита: `filled_cell = shadow_entry(...)` создаётся в (0,0); `ReplacementTransform` приносит его на сцену в origin, затем `shadow_cells[0].become(filled_cell)` телепортирует ячейку грида в origin — она наезжает на вердикт и ячейку памяти (4 «пересечения» аудита). Фикс: позиционировать `filled_cell` на месте `shadow_cells[0]` в раскладке и убирать дубль после `become`.

**Files:**
- Modify: `tsan_animation/scenes/race.py` (2 места: `race_layout` — позиционирование; `play_race` — `scene.remove`)
- Test: `tests/test_layout.py`

**Interfaces:**
- Produces: `filled_cell` в `RaceLayout` стоит ровно на `shadow_cells[0]` (статически проверяемо); в `play_race` после `become` добавлена чистка `scene.remove(lay.filled_cell)` — порядок анимаций не меняется.

- [ ] **Step 1: Write the failing test**

Добавить в `tests/test_layout.py`:

```python
def test_filled_cell_placed_on_grid_slot():
    report = parse_report((FIXTURES / "golden_apple_clang.log").read_text())[0]
    lay = race_layout(report, reconstruct_mechanism(report), title="t")
    cx, cy = lay.filled_cell.get_center()[:2]
    sx, sy = lay.shadow_cells[0].get_center()[:2]
    assert abs(cx - sx) < 0.01 and abs(cy - sy) < 0.01
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_layout.py::test_filled_cell_placed_on_grid_slot -v`
Expected: FAIL — filled_cell в origin (расхождение по x/y больше 0.01).

- [ ] **Step 3: Implement**

В `race_layout` (после строки `filled_cell = shadow_entry(sc.tid, sc.epoch, sc.rw)`) добавить:

```python
    filled_cell.move_to(shadow_cells[0])
```

В `play_race` ветка `shadow_write` становится:

```python
        elif st.kind == "shadow_write":
            scene.play(ReplacementTransform(lay.shadow_cells[0], lay.filled_cell))
            lay.shadow_cells[0].become(lay.filled_cell)
            scene.remove(lay.filled_cell)
```

- [ ] **Step 4: Run tests to verify pass**

Run: `.venv/bin/python -m pytest tests/test_layout.py tests/test_scenes_race.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add tsan_animation/scenes/race.py tests/test_layout.py
git commit -m "fix: filled_cell на месте shadow-ячейки + чистка дубля после become (телепорт в origin)

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>"
```

---

### Task 5: постоянный play-аудит + валидация наложений всего ролика

**Files:**
- Create: `tests/test_anim_audit.py`

**Interfaces:**
- Consumes: `layout._hit` (стрелки как отрезки); фикстуры `golden_apple_clang.log`, `race_heap.log`, `long_paths.log`; `play_intro`/`play_title`/`play_race`/`play_summary`; фикс Task 4 (без него race-аудит красный на 4 парах).

- [ ] **Step 1: Write the test**

```python
# tests/test_anim_audit.py
"""Постоянный аудит: полные play-последовательности сцен без пересечений mobject-ов."""
from pathlib import Path

import pytest
from manim import FadeOut, Flash, ReplacementTransform

from tsan_animation.layout import _hit
from tsan_animation.model import ReportMeta
from tsan_animation.parser import parse_report
from tsan_animation.scenes.intro import play_intro
from tsan_animation.scenes.race import play_race
from tsan_animation.scenes.title import play_summary, play_title

FIXTURES = Path(__file__).parent / "fixtures"


class StubScene:
    """Моделирует попадание mobject-ов на сцену; Flash — transient, не остаётся."""

    def __init__(self):
        self.mobjects = []

    def play(self, *anims, **kw):
        for a in anims:
            m = a.mobject
            if isinstance(a, FadeOut):
                if m in self.mobjects:
                    self.mobjects.remove(m)
            elif isinstance(a, Flash):
                pass
            else:
                if isinstance(a, ReplacementTransform):
                    old = a.starting_mobject
                    if old in self.mobjects:
                        self.mobjects.remove(old)
                if m not in self.mobjects:
                    self.mobjects.append(m)

    def remove(self, m):
        if m in self.mobjects:
            self.mobjects.remove(m)

    def wait(self, *a, **kw):
        pass

    def clear(self):
        self.mobjects = []


def _run(builder):
    scene = StubScene()
    builder(scene)
    return scene.mobjects


def _assert_clean(mobjects):
    for i in range(len(mobjects)):
        for j in range(i + 1, len(mobjects)):
            assert not _hit(mobjects[i], mobjects[j], 0.05), (
                f"{type(mobjects[i]).__name__} × {type(mobjects[j]).__name__}: пересекаются"
            )


def test_intro_no_overlaps():
    _assert_clean(_run(play_intro))


@pytest.mark.parametrize("fixture", [
    "golden_apple_clang.log", "race_heap.log", "long_paths.log",
])
def test_title_race_summary_no_overlaps(fixture):
    meta = ReportMeta(source=fixture, races=parse_report((FIXTURES / fixture).read_text()))
    for builder in (
        play_title,
        lambda s: play_race(s, meta.races[0], 1, len(meta.races)),
        play_summary,
    ):
        _assert_clean(_run(builder))
```

- [ ] **Step 2: Run the test**

Run: `.venv/bin/python -m pytest tests/test_anim_audit.py -v`
Expected: PASS (4 теста). Если пара падает — это реальное наложение в play-последовательности: чинить минимально (позиционные константы/чистка), не ослабляя аудит.

- [ ] **Step 3: Full suite**

Run: `.venv/bin/python -m pytest -q`
Expected: все зелёные.

- [ ] **Step 4: Commit**

```bash
git add tests/test_anim_audit.py
git commit -m "test: постоянный play-аудит пересечений для intro/title/race/summary

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>"
```

- [ ] **Step 5: Рендер-валидация (контроллер)**

Не задача исполнителя — выполняет контроллер в основной сессии:
1. `.venv/bin/python -m tsan_animation --demo -q qm -o /tmp/race_final.mp4` и `--demo --intro -q ql -o /tmp/race_intro_final.mp4`.
2. Кадры: t≈2 (сцена 1), t≈12 (сцена 3), титул, race-вердикт/панель — визуальная проверка (подсветка, стрелки, чип, отсутствие наложений).
3. Named-pair аудит демо (скрипт из диагностики): 0 пар.

---

## Self-Review (выполнен при написании)

- Покрытие требований: переименование сцены 1 + композиция по скриншоту (Task 2), подсветка (Task 1), подзаголовок титула + сцена 3 (Tasks 2–3, ASCII-паритет в 3), become-баг (Task 4), «после валидации наложений» (Task 5: постоянный аудит + рендер-валидация).
- Мест с TBD нет; код приведён полностью.
- Сигнатуры согласованы: `code_panel(lines, highlight="", hl_color=YELLOW, comment_color=None)`; тексты заголовков/подзаголовка — verbatim.
