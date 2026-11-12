# Ролик 1 по официальной документации TSan — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** перестроить `race_demo.mp4` вокруг пошаговой логики ThreadSanitizer из официальной документации: ужатый пример → ШАГ 1 Инструментация (сниппет `__tsan_func_entry/read4/write4/func_exit`) → ШАГ 2 Shadow Word (поля из доки) → ШАГ 3 State Machine (псевдокод с `ReportRace`) → ШАГ 4 Event Trace (настоящий WARNING) → ИТОГ.

**Architecture:** `simple_race.py::play_race_movie(scene, run)` переписывается целиком на приватные экраны-функции; используются только готовые примитивы (`CodeWalkthrough`, `code_panel`, `report_panel`, `thread_lane`, `memory_cell`, `ExecSim`, `big_caption`, `result_screen`, `fade_all`); сигнатура сцены не меняется — смоук, аудит и `main.py` не трогаются. Контент-тест переписывается под новые иголки.

**Tech Stack:** Python 3.14, manim CE, pytest, clang `-fsanitize=thread`. Новых зависимостей нет.

## Global Constraints

- Интерпретатор `.venv/bin/python` (корень `/Users/dyingfirst/projects/polytech/reverse/ThreadSanitizer`). Тесты `.venv/bin/python -m pytest -v`.
- Факты — по wiki ThreadSanitizerAlgorithm (выдержки в спеке): имена колбэков `__tsan_func_entry(caller_pc)`/`__tsan_read4(&counter)`/`__tsan_write4(&counter)`/`__tsan_func_exit()`; поля shadow word `TID | часы | IsWrite | size | offset`; условие гонки `not HappensBefore(old, new)` → `ReportRace`.
- Подписи внизу меняются только как `scene.play(FadeOut(старая), Write(новая))` в ОДНОМ play; повторный FadeOut уже погашенной подписи запрещён (ре-добавляет mobject).
- Числа механики условные (эпоха 5 / часы 0); псевдокод в кадре подписан «упрощённо по документации» (заголовок шага 3).
- Ролик 2 (`simple_safe.py`) не трогать; `play_race_movie(scene, run)` и `counter_line`/`warning_line` сохранить.
- Коммит-месседжи в стиле репо + `Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>`.
- Спека: `docs/superpowers/specs/2026-11-12-doc-based-movie-design.md`.

---

### Task 1: Перестройка `simple_race.py` + контент-тест

**Files:**
- Modify: `tsan_animation/scenes/simple_race.py` (полная замена, код ниже)
- Test: `tests/test_scenes_simple.py` (заменить только `test_race_movie_how_caught`; стаб `_TextSnap`, `_race_run`, `_safe_run`, смоуки и safe-тесты не трогать)

**Interfaces:**
- Consumes: `ExampleRun`, `RACE_DEMO` (runner); `CodeWalkthrough`, `ExecSim`, `big_caption`, `result_screen`, `fade_all`, `source_lines` (walkthrough); `code_panel`, `report_panel`, `thread_lane`, `memory_cell` (entities); `short_loc` (layout); `RACE_RED`, `thread_color` (theme).
- Produces: `play_race_movie(scene, run)` (новая реализация, та же сигнатура); `counter_line(run)`, `warning_line(run)` (без изменений); `report_lines(run) -> list[str]` (новый — строки WARNING-панели).

- [ ] **Step 1: Rewrite the failing test**

В `tests/test_scenes_simple.py` заменить функцию `test_race_movie_how_caught` (целиком) на:

```python
def test_race_movie_how_caught():
    scene = _TextSnap()
    play_race_movie(scene, _race_run())
    joined = "".join(scene.texts)
    for needle in [
        "КакThreadSanitizerловит",
        "ThreadSanitizerAlgorithm",
        "примернастоящий",
        "counter++—прочитать→+1→записать",
        "ШАГ1",
        "ШАГ2",
        "ШАГ3",
        "ШАГ4",
        "__tsan_func_entry(caller_pc);",
        "__tsan_read4(&counter);",
        "__tsan_write4(&counter);",
        "__tsan_func_exit();",
        "(T1,5,W,4,0)",
        "ReportRace",
        "HappensBefore",
        "5>0",
        "happens-beforeнет",
        "WARNING:ThreadSanitizer:datarace",
        "counter=",
        "TSanПОЙМАЛ",
    ]:
        assert needle in joined, f"в ролике нет строки: {needle!r}"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_scenes_simple.py::test_race_movie_how_caught -v`
Expected: FAIL — «в ролике нет строки: 'КакThreadSanitizer ловит'» (старый сценарий).

- [ ] **Step 3: Rewrite `scenes/simple_race.py`**

Полное новое содержимое файла:

```python
"""Ролик 1: как ThreadSanitizer ловит гонки — по официальной документации."""
from __future__ import annotations

from manim import (
    Arrow,
    BLUE,
    DOWN,
    FadeIn,
    FadeOut,
    GREY_A,
    Indicate,
    ITALIC,
    LEFT,
    ORANGE,
    RIGHT,
    RoundedRectangle,
    Scene,
    Text,
    UP,
    VGroup,
    Write,
    YELLOW,
)

from ..entities import code_panel, memory_cell, report_panel, thread_lane
from ..layout import short_loc
from ..runner import ExampleRun, RACE_DEMO
from ..theme import RACE_RED
from .walkthrough import (
    CodeWalkthrough,
    ExecSim,
    big_caption,
    fade_all,
    result_screen,
    source_lines,
)


def counter_line(run: ExampleRun) -> str:
    """Первая строка stdout вида counter=… (или заглушка)."""
    return next(
        (ln for ln in run.stdout.splitlines() if ln.startswith("counter=")),
        "counter=?",
    )


def _place(access) -> str:
    if access.stack and access.stack[0].line is not None:
        return short_loc(f"{access.stack[0].file}:{access.stack[0].line}")
    return "?"


def warning_line(run: ExampleRun) -> str:
    r = run.races[0]
    return f"WARNING: ThreadSanitizer: data race  ({_place(r.current)})"


def report_lines(run: ExampleRun) -> list[str]:
    """Строки WARNING-панели из настоящего прогона (оба доступа)."""
    r = run.races[0]

    def head(a, mark: str) -> str:
        who = "main thread" if a.thread_label == "main" else f"thread {a.thread_label}"
        return f"{mark}{a.kind.capitalize()} of size {a.size} by {who}  ({_place(a)})"

    return [
        "WARNING: ThreadSanitizer: data race",
        head(r.current, ""),
        head(r.previous, "Previous "),
    ]


def _title(scene: Scene) -> None:
    head = Text(
        "Как ThreadSanitizer ловит гонки данных", font_size=36,
    ).to_edge(UP, buff=1.2)
    sub = Text(
        "по официальной документации:", font_size=20, color=GREY_A,
    ).next_to(head, DOWN, buff=0.35)
    link = Text(
        "github.com/google/sanitizers/wiki/ThreadSanitizerAlgorithm",
        font_size=17, color=GREY_A, slant=ITALIC,
    ).next_to(sub, DOWN, buff=0.15)
    note = Text(
        "пример настоящий: examples/race_demo.c", font_size=17, color=GREY_A,
    ).next_to(link, DOWN, buff=0.15)
    scene.play(Write(head), FadeIn(sub), FadeIn(link), FadeIn(note))
    scene.wait(2.0)
    fade_all(scene)


def _intro_example(scene: Scene) -> None:
    worker = CodeWalkthrough(source_lines(RACE_DEMO, "void *worker"))
    worker.panel.to_edge(LEFT, buff=0.6).shift(UP * 0.3)
    cap = big_caption("counter++ — прочитать → +1 → записать")
    scene.play(FadeIn(worker.panel), Write(cap))
    scene.play(worker.light(worker.find("counter++"), color=ORANGE))
    scene.wait(1.2)
    fade_all(scene)

    main_code = CodeWalkthrough(source_lines(RACE_DEMO, "int main"))
    main_code.panel.to_edge(LEFT, buff=0.6).shift(DOWN * 0.3)
    cap = big_caption("main запускает worker ДВА раза — одновременно")
    scene.play(FadeIn(main_code.panel), Write(cap))
    for i in main_code.find_all("pthread_create"):
        scene.play(main_code.light(i))
    scene.wait(1.2)
    fade_all(scene)

    sim = ExecSim()
    cap = big_caption("оба лезут к counter без очереди — если это гонка, TSan обязан её поймать. Как?")
    scene.play(FadeIn(sim.lanes), FadeIn(sim.cell), FadeIn(sim.value), Write(cap))
    scene.play(
        FadeIn(sim.arrow("T1")), FadeIn(sim.arrow("T2")),
        Indicate(sim.cell, color=YELLOW),
    )
    scene.wait(2.0)
    fade_all(scene)


def _step_instrumentation(scene: Scene) -> None:
    step = Text(
        "ШАГ 1: Инструментация — что clang вставил в код", font_size=30,
    ).to_edge(UP, buff=0.4)
    before = code_panel(
        ["counter++;"], font_size=24,
    ).to_edge(LEFT, buff=0.8).shift(DOWN * 0.4)
    after = code_panel(
        [
            "__tsan_func_entry(caller_pc);",
            "__tsan_read4(&counter);",
            "counter = counter + 1;",
            "__tsan_write4(&counter);",
            "__tsan_func_exit();",
        ],
        highlight="__tsan_", hl_color=ORANGE, font_size=18,
    ).to_edge(RIGHT, buff=0.6).shift(DOWN * 0.4)
    arrow = Arrow(
        before.get_right() + RIGHT * 0.4, after.get_left() + LEFT * 0.4,
        stroke_width=5, buff=0.05,
    )
    chip_bg = RoundedRectangle(width=3.2, height=0.6, corner_radius=0.12)
    chip_bg.set_stroke(BLUE, 1.5).set_fill(BLUE, 0.3)
    chip = VGroup(
        chip_bg, Text("clang -fsanitize=thread", font_size=16).move_to(chip_bg),
    ).next_to(arrow, UP, buff=0.15)
    cap = big_caption("дока: каждый доступ просто обрамляется вызовом вида __tsan_read4(addr)")
    scene.play(
        Write(step), FadeIn(before), FadeIn(after, shift=RIGHT * 0.3),
        FadeIn(arrow), FadeIn(chip), Write(cap),
    )
    scene.wait(1.8)
    cap2 = big_caption("func_entry/exit — чтобы знать стек; __tsan_init — до main")
    scene.play(FadeOut(cap), Write(cap2))
    scene.wait(2.0)
    fade_all(scene)


def _step_shadow_word(scene: Scene) -> None:
    step = Text(
        "ШАГ 2: Shadow Word — тень каждой ячейки", font_size=30,
    ).to_edge(UP, buff=0.4)
    fields = report_panel(
        [
            "Shadow Word (64 бита):  TID | часы | IsWrite | size | offset",
            "каждые 8 байт памяти → N shadow-слов, адрес тени — прямой маппинг",
        ],
        font_size=20,
    ).move_to([0, 1.5, 0])
    cell = memory_cell("counter", "int").move_to([-2.0, -0.8, 0])
    word = report_panel(
        ["(T1, 5, W, 4, 0)"], font_size=24,
    ).next_to(cell, RIGHT, buff=0.8)
    arrow = Arrow(
        cell.get_right() + RIGHT * 0.1, word.get_left() + LEFT * 0.1,
        stroke_width=5, buff=0.05,
    )
    cap = big_caption("после write4 от T1: запись запомнена в ТЕНИ — кто, когда, чем")
    scene.play(Write(step), FadeIn(fields))
    scene.play(
        FadeIn(cell), FadeIn(arrow), FadeIn(word, shift=RIGHT * 0.2), Write(cap),
    )
    scene.wait(2.2)
    fade_all(scene)


def _step_state_machine(scene: Scene) -> None:
    step = Text(
        "ШАГ 3: State Machine — проверка на каждый доступ (упрощённо по документации)",
        font_size=26,
    ).to_edge(UP, buff=0.4)
    code = CodeWalkthrough([
        "new = {tid, clock, is_write, size, offset}",
        "for old in shadow_state:",
        "    if not old:            # пусто",
        "        store(new); continue",
        "    if same_region(old, new) and not same_thread:",
        "        if not HappensBefore(old, new):",
        "            ReportRace(old, new)   # ГОНКА",
    ])
    code.panel.to_edge(LEFT, buff=0.6).shift(DOWN * 0.4)
    old_c = report_panel(["old = (T1, 5, W)"], font_size=24).move_to([3.6, 1.0, 0])
    new_c = report_panel(["new = (T2, 6, R)"], font_size=24).move_to([3.6, -0.2, 0])
    verdict = Text(
        "5 > 0  →  ReportRace!", font_size=26, color=RACE_RED,
    ).move_to([3.6, -1.6, 0])
    cap = big_caption("часы T2 не видели запись T1 — happens-before нет")
    scene.play(Write(step), FadeIn(code.panel), FadeIn(old_c), FadeIn(new_c), Write(cap))
    for i in (0, 1, 4, 5, 6):
        scene.play(code.light(i))
    scene.wait(1.0)
    scene.play(Write(verdict))
    scene.wait(2.0)
    fade_all(scene)


def _step_event_trace(scene: Scene, run: ExampleRun) -> None:
    step = Text(
        "ШАГ 4: Event Trace — откуда стеки в отчёте", font_size=30,
    ).to_edge(UP, buff=0.4)
    buf_note = Text(
        "LogEvent пишет каждый доступ в кольцевой буфер",
        font_size=22, color=GREY_A,
    ).next_to(step, DOWN, buff=0.25)
    panel = report_panel(report_lines(run), font_size=20).move_to([0, -0.6, 0])
    cap = big_caption("настоящий WARNING из нашего прогона: стеки ОБОИХ доступов")
    scene.play(Write(step), FadeIn(buf_note))
    scene.play(FadeIn(panel, shift=UP * 0.3), Write(cap))
    scene.wait(2.5)
    fade_all(scene)


def play_race_movie(scene: Scene, run: ExampleRun) -> None:
    _title(scene)
    _intro_example(scene)
    _step_instrumentation(scene)
    _step_shadow_word(scene)
    _step_state_machine(scene)
    _step_event_trace(scene, run)
    screen = result_screen(
        "TSan ПОЙМАЛ",
        [
            "инструментация → тень → часы = WARNING",
            f"{counter_line(run)}  вместо 200000",
            warning_line(run),
        ],
        RACE_RED,
    )
    scene.play(Write(screen[0]), *[FadeIn(t) for t in screen[1]])
    scene.wait(3.0)
    fade_all(scene)
```

- [ ] **Step 4: Run tests to verify pass**

Run: `.venv/bin/python -m pytest tests/test_scenes_simple.py tests/test_anim_audit.py -v`
Expected: PASS — контент-тест (20 иголок), оба смоука, аудит обеих сцен. Если аудит красный — реальное наложение: чинить только константами позиций (координаты панелей/карточек), задокументировать каждую подгонку.

- [ ] **Step 5: Full suite + Commit**

Run: `.venv/bin/python -m pytest -q` → все зелёные.

```bash
git add tsan_animation/scenes/simple_race.py tests/test_scenes_simple.py
git commit -m "feat!: ролик 1 — пошаговая логика TSan по официальной документации (4 шага, сниппеты)

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>"
```

---

### Task 2: README + приёмка

**Files:**
- Modify: `README.md` (описание ролика 1 в двух секциях)

**Interfaces:**
- Consumes: Task 1.

- [ ] **Step 1: Update README**

1a. В секции «## Запуск» заменить буллет про `race_demo.mp4` (от «- **`race_demo.mp4`**» до конца буллета) на:

```markdown
- **`race_demo.mp4`** — «Как ThreadSanitizer ловит гонки данных» по
  официальной документации (wiki ThreadSanitizerAlgorithm): настоящий код
  `examples/race_demo.c`, и четыре шага детектирования — ШАГ 1
  инструментация (что clang вставил: `__tsan_func_entry`,
  `__tsan_read4`/`__tsan_write4`, `__tsan_func_exit`), ШАГ 2 shadow word
  (`TID | часы | IsWrite | size | offset`), ШАГ 3 state machine
  (`not HappensBefore` → `ReportRace`), ШАГ 4 event trace → настоящий
  WARNING со стеками обоих доступов. Итог: **TSan ПОЙМАЛ**.
```

1b. Секцию «## Что видно в роликах» привести к виду:

```markdown
## Что видно в роликах

**Ролик 1** — «Как ThreadSanitizer ловит гонки данных» (по официальной
документации):

1. **Титул** с ссылкой на wiki ThreadSanitizerAlgorithm.
2. **Пример** — настоящий код `race_demo.c` (worker + два
   `pthread_create`) и дорожки T1/T2 → counter без очереди.
3. **ШАГ 1: Инструментация** — сниппет «до/после clang»: каждый доступ
   обрамляется `__tsan_read4`/`__tsan_write4`, вход/выход из функций —
   `__tsan_func_entry`/`__tsan_func_exit`.
4. **ШАГ 2: Shadow Word** — поля тени (TID, часы, IsWrite, size, offset)
   и карточка нашей записи `(T1, 5, W, 4, 0)`.
5. **ШАГ 3: State Machine** — упрощённый псевдокод из документации:
   разные потоки + нет happens-before → `ReportRace`; наш случай
   `5 > 0`.
6. **ШАГ 4: Event Trace** — кольцевой буфер событий даёт стеки ПРОШЛЫХ
   доступов → настоящий WARNING.
7. **ИТОГ** — «TSan ПОЙМАЛ»: инструментация → тень → часы = WARNING,
   настоящий `counter=…` вместо 200000.

**Ролик 2** — «то же самое, но с мьютексом (замком)»: замок пускает
потоки по очереди (`lock`/`unlock`), вывод ровно `counter=200000`, TSan
молчит. Итог: **ЧИСТО**.
```

- [ ] **Step 2: Full suite**

Run: `.venv/bin/python -m pytest -q`
Expected: все зелёные.

- [ ] **Step 3: End-to-end**

Run: `.venv/bin/python main.py` (таймаут ≥600000 мс)
Expected: оба «Готово»; `race_demo.mp4` — ~100–130 с, ≥1 МБ; `no_race_demo.mp4` — прежние ~54 с. Зафиксировать длительности/размеры.

- [ ] **Step 4: Commit**

```bash
git add README.md
git commit -m "docs: README — ролик 1 по документации (4 шага детектирования)

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>"
```

- [ ] **Step 5: Кадровая проверка (контроллер)**

Не задача исполнителя: контроллер извлекает кадры шагов 1–4 и ИТОГа и
проверяет визуально/численно.

---

## Self-Review (выполнен при написании)

- Покрытие спеки: все 7 экранов — Task 1 (титул/пример/шаги 1–4/итог); иголки теста покрывают все тексты спеки; README — Task 2; приёмка (тесты, e2e-коридор, факты по доке) — Tasks 1–2.
- Плейсхолдеров нет; правило подписей выдержано в коде (единственный своп — шаг 1: `FadeOut(cap), Write(cap2)`).
- Сигнатуры: `play_race_movie(scene, run)`, `counter_line`, `warning_line` сохранены; `report_lines(run)` новый; `thread_color` импортируется (использовался раньше через ExecSim — в новом файле нужен только если используется: ExecSim сам красит стрелки, прямого вызова нет → НЕ импортировать, убрать из импортов).
- Геометрия экранов прикинута: шаг 2 `fields` по центру не шире ~9; шаг 3 панели-карточки x=3.6 с зазором от кода ≥0.3; итог — result_screen по центру.
