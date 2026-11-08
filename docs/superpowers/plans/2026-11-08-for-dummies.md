# «Для даунов»: два ролика по двум примерам — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** два простейших ролика (race_demo.mp4 / no_race_demo.mp4) с построчной анимацией реального кода примеров, простыми подписями, настоящим выводом программы и крупным ИТОГом; `python main.py` рендерит оба.

**Architecture:** движок `scenes/walkthrough.py` (код-панель с подсветкой, симуляция исполнения с замком, подпись-полоса, экран итога) + две тонкие сцены `simple_race.py`/`simple_safe.py`, получающие реальные данные (`counter=…`, WARNING) через `ExampleRun`; старые сцены (intro/race/title), `reconstruct.py` и их тесты вырезаются.

**Tech Stack:** Python 3.14, manim CE, pytest, clang `-fsanitize=thread`. Новых зависимостей нет.

## Global Constraints

- Интерпретатор `.venv/bin/python` (корень `/Users/dyingfirst/projects/polytech/reverse/ThreadSanitizer`). Тесты `.venv/bin/python -m pytest -v`.
- Тексты в кадре — простые, без жаргона (никаких shadow/vector clocks в новых сценах).
- Реальные данные только через параметр `ExampleRun` (stdout/stderr/races); сцены не запускают clang.
- Наложений нет: проверяется постоянным аудитом (`layout._hit`); Flash в новых сценах НЕ использовать (Indicate — можно).
- manim-качества — только полные имена (`medium_quality`).
- Коммит-месседжи в стиле репо + `Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>`.
- Пользовательские файлы (`.idea/`, `docs/defense-theses.md`, `texts/`, `videos/`) и артефакты не трогать.
- Спека: `docs/superpowers/specs/2026-11-08-for-dummies-design.md`.

---

### Task 1: `runner.py` — `ExampleRun`, stdout, `run_example`

**Files:**
- Modify: `tsan_animation/runner.py` (полная замена, код ниже)
- Test: `tests/test_runner.py` (полная замена)

**Interfaces:**
- Produces: `ExampleRun` — frozen dataclass `ExampleRun(stdout: str, stderr: str, races: list[RaceReport])`; `RACE_DEMO: Path`, `NO_RACE_DEMO: Path` (пути к `examples/*.c`); `run_tsan_binary(bin_path, timeout=60.0) -> tuple[int, str, str]` (rc, stdout, stderr); `run_example(source: Path) -> ExampleRun`; `compile_demo(source=None, out_dir=None) -> str` — без изменений.

- [ ] **Step 1: Rewrite the failing tests**

Полное новое содержимое `tests/test_runner.py`:

```python
import shutil

import pytest

from tsan_animation.runner import (
    NO_RACE_DEMO,
    RACE_DEMO,
    compile_demo,
    run_example,
    run_tsan_binary,
)

pytestmark = pytest.mark.skipif(shutil.which("clang") is None, reason="clang недоступен")


def test_run_example_race():
    run = run_example(RACE_DEMO)
    assert len(run.races) == 1
    assert run.races[0].location.name == "counter"
    assert any(
        ln.startswith("counter=") and ln != "counter=200000"
        for ln in run.stdout.splitlines()
    )


def test_run_example_no_race():
    run = run_example(NO_RACE_DEMO)
    assert run.races == []
    assert "counter=200000" in run.stdout


def test_run_captures_stdout_and_stderr(tmp_path):
    src = tmp_path / "noop.c"
    src.write_text('#include <stdio.h>\nint main(void){printf("ok\\n");return 0;}\n')
    binary = compile_demo(source=str(src), out_dir=str(tmp_path / "out"))
    rc, out, err = run_tsan_binary(binary)
    assert rc == 0
    assert out == "ok\n"
    assert err == ""
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_runner.py -v`
Expected: FAIL — `ImportError: cannot import name 'NO_RACE_DEMO'` (и `run_example`).

- [ ] **Step 3: Rewrite `runner.py`**

```python
"""Компиляция примеров и запуск под ThreadSanitizer."""
from __future__ import annotations

import os
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from .model import RaceReport
from .parser import parse_report

TSAN_OPTIONS = "exitcode=66:symbolize=1"

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
RACE_DEMO = EXAMPLES / "race_demo.c"
NO_RACE_DEMO = EXAMPLES / "no_race_demo.c"


@dataclass(frozen=True)
class ExampleRun:
    """Результат запуска примера: stdout (counter=…), stderr TSan и гонки."""

    stdout: str
    stderr: str
    races: list[RaceReport] = field(default_factory=list)


def run_tsan_binary(bin_path: str, timeout: float = 60.0) -> tuple[int, str, str]:
    """Запускает TSan-бинарник, возвращает (код возврата, stdout, stderr)."""
    env = dict(os.environ, TSAN_OPTIONS=TSAN_OPTIONS)
    try:
        proc = subprocess.run(
            [bin_path], env=env, capture_output=True,
            text=True, timeout=timeout,
        )
        return proc.returncode, proc.stdout, proc.stderr
    except subprocess.TimeoutExpired as exc:
        stderr = exc.stderr or ""
        if isinstance(stderr, bytes):
            stderr = stderr.decode(errors="replace")
        return 124, "", stderr


def compile_demo(source: str | None = None, out_dir: str | None = None) -> str:
    """Компилирует пример с -fsanitize=thread. Возвращает путь к бинарнику."""
    src = Path(source) if source else RACE_DEMO
    out_path = Path(out_dir) if out_dir else Path(tempfile.mkdtemp(prefix="tsananim-"))
    out_path.mkdir(parents=True, exist_ok=True)
    binary = out_path / "demo"
    subprocess.run(
        ["clang", "-fsanitize=thread", "-g", "-o", str(binary), str(src)],
        check=True, capture_output=True, text=True,
    )
    return str(binary)


def run_example(source: Path) -> ExampleRun:
    """Компилирует пример с TSan, прогоняет, парсит гонки из stderr."""
    _, out, err = run_tsan_binary(compile_demo(source=str(source)))
    return ExampleRun(stdout=out, stderr=err, races=parse_report(err))
```

Примечание: бинарник переименован `race_demo` → `demo` (теперь примеров два, имя нейтральное); проверь, что `test_runner` не завязан на старое имя (в новых тестах — нет).

- [ ] **Step 4: Run tests to verify pass**

Run: `.venv/bin/python -m pytest tests/test_runner.py -v && .venv/bin/python -m pytest -q`
Expected: PASS (3 новых; весь набор зелёный — старые вызовы `run_tsan_binary` 2-tuple жили только в этом файле).

- [ ] **Step 5: Commit**

```bash
git add tsan_animation/runner.py tests/test_runner.py
git commit -m "feat: runner — ExampleRun со stdout, run_example для двух примеров

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>"
```

---

### Task 2: движок `scenes/walkthrough.py`

**Files:**
- Modify: `tsan_animation/entities.py:80` — `code_panel(..., font_size: int = 19)`
- Create: `tsan_animation/scenes/walkthrough.py`
- Test: `tests/test_walkthrough.py`

**Interfaces:**
- Consumes: `code_panel`, `memory_cell`, `thread_lane` (`entities`); `fit_text` (`layout`); `thread_color` (`theme`); `RACE_DEMO`, `NO_RACE_DEMO` (Task 1).
- Produces: `source_lines(path: Path, start: str) -> list[str]`; `CodeWalkthrough(lines, font_size=20)` с полями `.panel`, `.lines` и методами `.line_center(i)`, `.find(needle) -> int`, `.find_all(needle) -> list[int]`, `.light(i, color=YELLOW)` и `.unlight(i)` (animate-объекты для `scene.play`; подсветка — сменой ЦВЕТА строки, не плашкой: отдельный прямоугольник вокруг строки всегда пересекал бы панель кода и валил аудит коллизий); `ExecSim(with_lock=False)` с полями `.lanes`, `.t1`, `.t2`, `.cell`, `.value`, `.lock` и методами `.value_text(v) -> Text`, `.lock_label(text) -> VGroup`, `.arrow(who) -> Arrow`; `big_caption(text, color=WHITE) -> Text`; `result_screen(title, lines, color) -> VGroup`; `fade_all(scene) -> None`.

- [ ] **Step 1: Write the failing tests**

`tests/test_walkthrough.py` (новый файл):

```python
"""Тесты движка наглядной анимации (walkthrough)."""
from manim import RED

from tsan_animation.layout import assert_in_frame, assert_no_overlaps
from tsan_animation.runner import NO_RACE_DEMO, RACE_DEMO
from tsan_animation.scenes.walkthrough import (
    CodeWalkthrough,
    ExecSim,
    big_caption,
    result_screen,
    source_lines,
)


def test_source_lines_cuts_functions():
    race = source_lines(RACE_DEMO, "void *worker")
    assert race[0].startswith("void *worker")
    assert any("counter++" in ln for ln in race)
    assert race[-1].startswith("}")
    safe = source_lines(NO_RACE_DEMO, "void *worker")
    assert any("mutex_lock" in ln for ln in safe)
    assert any("mutex_unlock" in ln for ln in safe)
    assert safe[-1].startswith("}")
    assert len(safe) > len(race)


def test_code_walkthrough_find_and_light():
    lines = source_lines(RACE_DEMO, "void *worker")
    cw = CodeWalkthrough(lines)
    assert cw.find("counter++") == 1
    assert cw.find_all("counter") != []
    assert cw.find("нет такой строки") == -1
    assert cw.line_center(0) == cw.panel[1][0].get_center()
    assert cw.light(1) is not None  # animate-объект для scene.play
    assert cw.unlight(1) is not None


def test_exec_sim_layout_clean():
    sim = ExecSim(with_lock=True)
    assert_no_overlaps({
        "lanes": sim.lanes, "cell": sim.cell,
        "value": sim.value, "lock": sim.lock,
    })
    assert_in_frame({
        "lanes": sim.lanes, "cell": sim.cell,
        "value": sim.value, "lock": sim.lock,
        "caption": big_caption("подпись — проверка кадра"),
    })
    a1, a2 = sim.arrow("T1"), sim.arrow("T2")
    assert a1.get_start()[1] != a2.get_start()[1]


def test_result_screen_fits_frame():
    screen = result_screen("ИТОГ: ТЕСТ", ["строка один", "строка два"], RED)
    assert_in_frame({"screen": screen})
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_walkthrough.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'tsan_animation.scenes.walkthrough'`.

- [ ] **Step 3: Add `font_size` to `code_panel`**

В `tsan_animation/entities.py` заменить сигнатуру и вызов Text:

```python
def code_panel(lines: list[str], highlight: str = "", hl_color=YELLOW,
               comment_color=None, font_size: int = 19) -> VGroup:
```

и внутри цикла: `texts.append(Text(line, font_size=font_size, t2c=t2c or None))` (вместо hardcoded 19).

- [ ] **Step 4: Implement `scenes/walkthrough.py`**

```python
"""Движок наглядной анимации: код построчно, исполнение, итог."""
from __future__ import annotations

from pathlib import Path

from manim import (
    Arrow,
    DOWN,
    FadeOut,
    GREY_B,
    LEFT,
    ORIGIN,
    RoundedRectangle,
    Scene,
    Text,
    UP,
    VGroup,
    WHITE,
    YELLOW,
)

from ..entities import code_panel, memory_cell, thread_lane
from ..layout import fit_text
from ..theme import thread_color


def source_lines(path: Path, start: str) -> list[str]:
    """Строки файла от первой, содержащей start, до «}» в начале строки
    (включительно) — вырезка функции целиком."""
    out: list[str] = []
    for ln in path.read_text().splitlines():
        if not out:
            if start in ln:
                out.append(ln)
            continue
        out.append(ln)
        if ln.startswith("}"):
            break
    return out


class CodeWalkthrough:
    """Панель кода с построчной подсветкой (смена цвета строки).
    panel — VGroup(фон, строки)."""

    def __init__(self, lines: list[str], font_size: int = 20) -> None:
        self.lines = lines
        self.panel = code_panel(lines, font_size=font_size)

    def line_center(self, i: int):
        return self.panel[1][i].get_center()

    def find(self, needle: str) -> int:
        return next((i for i, ln in enumerate(self.lines) if needle in ln), -1)

    def find_all(self, needle: str) -> list[int]:
        return [i for i, ln in enumerate(self.lines) if needle in ln]

    def light(self, i: int, color=YELLOW):
        """Анимация подсветки строки i цветом: scene.play(cw.light(i))."""
        return self.panel[1][i].animate.set_color(color)

    def unlight(self, i: int):
        """Анимация возврата строки i к белому: scene.play(cw.unlight(i))."""
        return self.panel[1][i].animate.set_color(WHITE)


class ExecSim:
    """Симуляция: дорожки T1/T2, ячейка counter со значением, замок."""

    def __init__(self, with_lock: bool = False) -> None:
        self.t1 = thread_lane("T1")
        self.t2 = thread_lane("T2")
        self.lanes = VGroup(self.t1, self.t2).arrange(DOWN, buff=1.7)
        self.lanes.to_edge(LEFT, buff=0.7).shift(DOWN * 0.6)
        self.cell = memory_cell("counter", "int").move_to([1.8, 0.6, 0])
        self.value = self.value_text("5").next_to(self.cell, DOWN, buff=0.4)
        self.lock = None
        if with_lock:
            self.lock = self.lock_label("ЗАКРЫТ")
            self.lock.next_to(self.cell, UP, buff=0.55)

    def value_text(self, v: str) -> Text:
        return Text(f"= {v}", font_size=32, color=YELLOW)

    def lock_label(self, text: str) -> VGroup:
        bg = RoundedRectangle(width=2.6, height=0.7, corner_radius=0.1)
        bg.set_stroke(GREY_B, 1.5).set_fill("#2a2a3a", 0.9)
        return VGroup(bg, Text(text, font_size=22).move_to(bg))

    def arrow(self, who: str) -> Arrow:
        lane = self.t1 if who == "T1" else self.t2
        dy = 0.25 if who == "T1" else -0.25
        return Arrow(
            lane.get_right(), self.cell.get_left() + UP * dy,
            color=thread_color(who), buff=0.08, stroke_width=5,
        )


def big_caption(text: str, color=WHITE) -> Text:
    """Крупная простая подпись-полоса внизу кадра."""
    return fit_text(text, 26, 12.8, color=color).to_edge(DOWN, buff=0.35)


def result_screen(title: str, lines: list[str], color) -> VGroup:
    """ИТОГ на весь кадр: крупный заголовок + строки под ним."""
    head = Text(title, font_size=52, color=color)
    body = VGroup(*[fit_text(ln, 24, 12.5) for ln in lines])
    body.arrange(DOWN, buff=0.35)
    return VGroup(head, body).arrange(DOWN, buff=0.8).move_to(ORIGIN)


def fade_all(scene: Scene) -> None:
    if scene.mobjects:
        scene.play(*[FadeOut(m) for m in scene.mobjects])
    scene.clear()
```

- [ ] **Step 5: Run tests to verify pass**

Run: `.venv/bin/python -m pytest tests/test_walkthrough.py tests/test_entities.py -v && .venv/bin/python -m pytest -q`
Expected: PASS (4 новых + entities с дефолтным font_size).

- [ ] **Step 6: Commit**

```bash
git add tsan_animation/entities.py tsan_animation/scenes/walkthrough.py tests/test_walkthrough.py
git commit -m "feat: движок walkthrough — код построчно, симуляция с замком, ИТОГ-экран

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>"
```

---

### Task 3: сцена ролика 1 — `scenes/simple_race.py`

**Files:**
- Create: `tsan_animation/scenes/simple_race.py`
- Test: `tests/test_scenes_simple.py` (новый)

**Interfaces:**
- Consumes: `ExampleRun`, `RACE_DEMO` (Task 1); `CodeWalkthrough`, `ExecSim`, `big_caption`, `result_screen`, `fade_all`, `source_lines` (Task 2); `report_panel` (`entities`); `short_loc` (`layout`); `RACE_RED` (`theme`).
- Produces: `play_race_movie(scene: Scene, run: ExampleRun) -> None`; `counter_line(run) -> str`; `warning_line(run) -> str`.

- [ ] **Step 1: Write the failing tests**

`tests/test_scenes_simple.py` (новый файл):

```python
"""Смоуки «даунских» сцен на детерминированных данных (clang не нужен)."""
from pathlib import Path

from tsan_animation.parser import parse_report
from tsan_animation.runner import ExampleRun
from tsan_animation.scenes.simple_race import (
    counter_line,
    play_race_movie,
    warning_line,
)
from tsan_animation.scenes.simple_safe import counter_line as safe_counter_line
from tsan_animation.scenes.simple_safe import play_safe_movie

FIXTURES = Path(__file__).parent / "fixtures"


def _race_run():
    return ExampleRun(
        stdout="counter=173521\n", stderr="",
        races=parse_report((FIXTURES / "golden_apple_clang.log").read_text()),
    )


def _safe_run():
    return ExampleRun(stdout="counter=200000\n", stderr="", races=[])


def test_counter_and_warning_lines():
    assert counter_line(_race_run()) == "counter=173521"
    assert counter_line(ExampleRun(stdout="", stderr="", races=[])) == "counter=?"
    assert warning_line(_race_run()).startswith("WARNING: ThreadSanitizer: data race")
    assert safe_counter_line(ExampleRun(stdout="", stderr="", races=[])) == "counter=200000"


def test_race_scene_renders(render_scene):
    def build(scene):
        play_race_movie(scene, _race_run())

    assert render_scene(build, name="simple_race").exists()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_scenes_simple.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'tsan_animation.scenes.simple_race'` (simple_safe появится в Task 4; чтобы import не падал раньше времени — см. Step 3 примечание).

- [ ] **Step 3: Implement `scenes/simple_race.py`**

```python
"""Ролик 1: два потока ломают один счётчик (examples/race_demo.c)."""
from __future__ import annotations

from manim import (
    DOWN,
    FadeIn,
    FadeOut,
    GREY_A,
    Indicate,
    ITALIC,
    ORANGE,
    ReplacementTransform,
    RIGHT,
    Scene,
    Text,
    UP,
    VGroup,
    Write,
    YELLOW,
)

from ..entities import report_panel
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


def warning_line(run: ExampleRun) -> str:
    r = run.races[0]
    f = r.current.stack[0] if r.current.stack else None
    place = f"{f.file}:{f.line}" if f is not None and f.line is not None else "?"
    return f"WARNING: ThreadSanitizer: data race  ({short_loc(place)})"


def play_race_movie(scene: Scene, run: ExampleRun) -> None:
    # 1. Титул
    title = Text(
        "Пример 1: два потока, одна переменная — БЕЗ защиты", font_size=34,
    ).to_edge(UP, buff=0.7)
    sub = Text(
        "код и гонка — настоящие, из examples/race_demo.c",
        font_size=20, color=GREY_A, slant=ITALIC,
    ).next_to(title, DOWN, buff=0.35)
    scene.play(Write(title), FadeIn(sub))
    scene.wait(1.5)
    fade_all(scene)

    # 2. worker — построчно; counter++ — это ТРИ действия
    worker = CodeWalkthrough(source_lines(RACE_DEMO, "void *worker"))
    worker.panel.to_edge(LEFT, buff=0.7).shift(DOWN * 0.3)
    cap = big_caption("это функция worker — её запустят как поток")
    scene.play(FadeIn(worker.panel), Write(cap))
    i_fn = worker.find("void *worker")
    scene.play(worker.light(i_fn))
    scene.wait(1.0)
    i_inc = worker.find("counter++")
    scene.play(worker.light(i_inc, color=ORANGE), worker.unlight(i_fn))
    scene.play(FadeOut(cap))
    three = VGroup(
        Text("counter++ — это ТРИ действия:", font_size=24),
        Text("1) прочитать counter", font_size=24, color=YELLOW),
        Text("2) прибавить 1", font_size=24, color=YELLOW),
        Text("3) записать обратно", font_size=24, color=YELLOW),
    ).arrange(DOWN, buff=0.25, aligned_edge=LEFT).next_to(worker.panel, RIGHT, buff=0.8)
    cap = big_caption("не одно действие, а три!")
    scene.play(Write(three), Write(cap))
    scene.wait(2.0)
    fade_all(scene)

    # 3. main — запускает ДВЕ копии ОДНОВРЕМЕННО
    main_code = CodeWalkthrough(source_lines(RACE_DEMO, "int main"))
    main_code.panel.to_edge(LEFT, buff=0.7).shift(DOWN * 0.3)
    cap = big_caption("main запускает worker ДВА раза")
    scene.play(FadeIn(main_code.panel), Write(cap))
    for i in main_code.find_all("pthread_create"):
        scene.play(main_code.light(i))
    scene.play(FadeOut(cap))
    cap = big_caption("…и они работают ОДНОВРЕМЕННО")
    scene.play(Write(cap))
    scene.wait(1.5)
    fade_all(scene)

    # 4. Исполнение: оба читают одно и то же
    sim = ExecSim()
    cap = big_caption("оба потока лезут к counter без очереди")
    scene.play(FadeIn(sim.lanes), FadeIn(sim.cell), FadeIn(sim.value), Write(cap))
    a1 = sim.arrow("T1")
    scene.play(FadeIn(a1))
    cap2 = big_caption("T1 прочитал 5")
    scene.play(Write(cap2))
    scene.wait(0.8)
    scene.play(FadeOut(cap2))
    cap3 = big_caption("T2 прочитал ТО ЖЕ 5 — T1 ещё не записал!")
    scene.play(FadeIn(sim.arrow("T2")), Indicate(sim.cell, color=YELLOW), Write(cap3))
    scene.wait(1.6)
    scene.play(FadeOut(cap), FadeOut(cap3))
    new_value = sim.value_text("6").next_to(sim.cell, DOWN, buff=0.4)
    scene.play(ReplacementTransform(sim.value, new_value))
    sim.value = new_value
    cap4 = big_caption("обе записали 6 — одно увеличение ПРОПАЛО")
    scene.play(Write(cap4))
    scene.wait(1.6)
    scene.play(FadeOut(cap4))
    cap5 = big_caption("…и так каждый заход, 100 000 раз")
    scene.play(Write(cap5))
    scene.wait(1.5)
    fade_all(scene)

    # 5. Вывод программы
    out = counter_line(run)
    term = report_panel(
        ["$ ./race_demo", out, "должно быть 200000  (2 × 100000)"], font_size=26,
    ).move_to([0, 0.4, 0])
    cap = big_caption("программа напечатала НЕ 200000")
    scene.play(FadeIn(term, shift=UP * 0.3), Write(cap))
    scene.wait(2.0)
    fade_all(scene)

    # 6. ИТОГ
    screen = result_screen(
        "ИТОГ: ГОНКА (data race)",
        [f"{out}  вместо 200000", warning_line(run), "ThreadSanitizer нас ПОЙМАЛ"],
        RACE_RED,
    )
    scene.play(Write(screen[0]), *[FadeIn(t) for t in screen[1]])
    scene.wait(3.0)
    fade_all(scene)
```

Примечание к Step 1/2: тест импортирует и `simple_safe` — его ещё нет. Запускай только race-тесты: `.venv/bin/python -m pytest tests/test_scenes_simple.py::test_counter_and_warning_lines tests/test_scenes_simple.py::test_race_scene_renders -v` — оба FAIL с ModuleNotFoundError (нет модуля simple_race). После Step 3 — PASS. Полный файл тестов станет зелёным после Task 4.

- [ ] **Step 4: Run tests to verify pass**

Run: `.venv/bin/python -m pytest "tests/test_scenes_simple.py::test_counter_and_warning_lines" "tests/test_scenes_simple.py::test_race_scene_renders" -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add tsan_animation/scenes/simple_race.py tests/test_scenes_simple.py
git commit -m "feat: ролик 1 «два потока ломают счётчик» — построчный код, симуляция, ИТОГ-гонка

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>"
```

---

### Task 4: сцена ролика 2 — `scenes/simple_safe.py`

**Files:**
- Create: `tsan_animation/scenes/simple_safe.py`
- Test: `tests/test_scenes_simple.py` (добавить смоук)

**Interfaces:**
- Consumes: то же, что Task 3, плюс `GREEN_E` из manim; `NO_RACE_DEMO`.
- Produces: `play_safe_movie(scene: Scene, run: ExampleRun) -> None`; `counter_line(run) -> str` (fallback `counter=200000`).

- [ ] **Step 1: Add the failing test**

Дописать в `tests/test_scenes_simple.py`:

```python
def test_safe_scene_renders(render_scene):
    def build(scene):
        play_safe_movie(scene, _safe_run())

    assert render_scene(build, name="simple_safe").exists()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_scenes_simple.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'tsan_animation.scenes.simple_safe'`.

- [ ] **Step 3: Implement `scenes/simple_safe.py`**

```python
"""Ролик 2: тот же счётчик, но с мьютексом (examples/no_race_demo.c)."""
from __future__ import annotations

from manim import (
    DOWN,
    FadeIn,
    FadeOut,
    GREY_A,
    GREEN_E,
    Indicate,
    ITALIC,
    ORANGE,
    ReplacementTransform,
    Scene,
    Text,
    UP,
    Write,
    YELLOW,
)

from ..entities import report_panel
from ..runner import ExampleRun, NO_RACE_DEMO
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
    return next(
        (ln for ln in run.stdout.splitlines() if ln.startswith("counter=")),
        "counter=200000",
    )


def play_safe_movie(scene: Scene, run: ExampleRun) -> None:
    # 1. Титул
    title = Text(
        "Пример 2: то же самое, но с мьютексом (замком)", font_size=34,
    ).to_edge(UP, buff=0.7)
    sub = Text(
        "код — настоящий, из examples/no_race_demo.c",
        font_size=20, color=GREY_A, slant=ITALIC,
    ).next_to(title, DOWN, buff=0.35)
    scene.play(Write(title), FadeIn(sub))
    scene.wait(1.5)
    fade_all(scene)

    # 2. Код worker с замком — построчно
    worker = CodeWalkthrough(source_lines(NO_RACE_DEMO, "void *worker"))
    worker.panel.to_edge(LEFT, buff=0.6).shift(DOWN * 0.3)
    cap = big_caption("тот же worker, но теперь с замком")
    scene.play(FadeIn(worker.panel), Write(cap))
    scene.play(worker.light(worker.find("mutex_lock")))
    cap2 = big_caption("lock: ЗАНЯЛ замок — теперь работаю только я")
    scene.play(Write(cap2))
    scene.wait(1.5)
    scene.play(FadeOut(cap2))
    scene.play(worker.light(worker.find("counter++"), color=ORANGE))
    cap3 = big_caption("counter++ — под защитой замка")
    scene.play(Write(cap3))
    scene.wait(1.2)
    scene.play(FadeOut(cap3))
    scene.play(worker.light(worker.find("mutex_unlock")))
    cap4 = big_caption("unlock: ОСВОБОДИЛ — следующий, заходи")
    scene.play(Write(cap4))
    scene.wait(1.5)
    fade_all(scene)

    # 3. Исполнение: замок решает, кто работает
    sim = ExecSim(with_lock=True)
    cap = big_caption("замок решает, кто работает с counter")
    scene.play(
        FadeIn(sim.lanes), FadeIn(sim.cell), FadeIn(sim.value),
        FadeIn(sim.lock), Write(cap),
    )
    a1 = sim.arrow("T1")
    scene.play(FadeIn(a1))
    cap2 = big_caption("T1 занял замок и прибавляет")
    scene.play(Write(cap2))
    scene.wait(1.2)
    scene.play(FadeOut(cap2))
    cap3 = big_caption("T2: ЗАНЯТО — ждём…")
    scene.play(FadeIn(sim.arrow("T2")), Indicate(sim.lock, color=RACE_RED), Write(cap3))
    scene.wait(1.4)
    opened = sim.lock_label("ОТКРЫТ").move_to(sim.lock)
    scene.play(ReplacementTransform(sim.lock, opened), FadeOut(cap), FadeOut(cap3))
    sim.lock = opened
    cap4 = big_caption("T1 отпустил замок → T2 зашёл и прибавил")
    new_value = sim.value_text("6").next_to(sim.cell, DOWN, buff=0.4)
    scene.play(Write(cap4), ReplacementTransform(sim.value, new_value))
    sim.value = new_value
    scene.wait(1.6)
    scene.play(FadeOut(cap4))
    cap5 = big_caption("по очереди = никто не теряется")
    scene.play(Write(cap5))
    scene.wait(1.5)
    fade_all(scene)

    # 4. Вывод программы
    out = counter_line(run)
    term = report_panel(
        ["$ ./no_race_demo", out, "ровно столько, сколько должно"], font_size=26,
    ).move_to([0, 0.4, 0])
    cap = big_caption("всё сошлось: 2 × 100000")
    scene.play(FadeIn(term, shift=UP * 0.3), Write(cap))
    scene.wait(2.0)
    fade_all(scene)

    # 5. ИТОГ
    screen = result_screen(
        "ИТОГ: ЧИСТО. TSan молчит",
        [out, "stderr пуст — ни одной строки предупреждения"],
        GREEN_E,
    )
    scene.play(Write(screen[0]), *[FadeIn(t) for t in screen[1]])
    scene.wait(3.0)
    fade_all(scene)
```

- [ ] **Step 4: Run tests to verify pass**

Run: `.venv/bin/python -m pytest tests/test_scenes_simple.py -v && .venv/bin/python -m pytest -q`
Expected: PASS (все 4 теста файла + весь набор).

- [ ] **Step 5: Commit**

```bash
git add tsan_animation/scenes/simple_safe.py tests/test_scenes_simple.py
git commit -m "feat: ролик 2 «счётчик с замком» — мьютекс пускает по очереди, ИТОГ-чисто

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>"
```

---

### Task 5: `movie.py` → `render(build, out)` + вырезание старых сцен и тестов

**Files:**
- Modify: `tsan_animation/scenes/movie.py` (полная замена)
- Modify: `tsan_animation/entities.py` (удалить `clock_bar`), `tests/test_entities.py` (убрать clock_bar)
- Delete: `tsan_animation/scenes/intro.py`, `tsan_animation/scenes/race.py`, `tsan_animation/scenes/title.py`, `tsan_animation/reconstruct.py`, `tests/test_scenes_intro.py`, `tests/test_scenes_race.py`, `tests/test_scenes_title.py`, `tests/test_reconstruct.py`, `tests/test_layout.py`, `tests/test_main.py` (пересоздадим в Task 7)
- Test: `tests/test_movie.py` (полная замена)

**Interfaces:**
- Produces: `render(build: Callable[[Scene], None], out: str) -> Path`; `BuiltScene(build)`; `QUALITY = "medium_quality"`.
- Примечание: `main.py` после этой задачи временно сломан (импортирует старое) — починим в Task 7; тестов на него в этот момент нет.

- [ ] **Step 1: Rewrite the test**

Полное новое содержимое `tests/test_movie.py`:

```python
"""Контракт рендера одной сцены."""
import inspect

from tsan_animation.scenes.movie import QUALITY, render


def test_render_signature():
    assert list(inspect.signature(render).parameters) == ["build", "out"]


def test_quality_constant_is_valid_manim_quality():
    from manim._config.utils import ManimConfig

    cfg = ManimConfig()  # KeyError, если значение невалидно
    cfg.quality = QUALITY
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_movie.py -v`
Expected: FAIL — `ImportError: cannot import name 'render'` (в movie.py старый API).

- [ ] **Step 3: Rewrite `scenes/movie.py`**

```python
"""Программный рендер одной сцены в MP4."""
from __future__ import annotations

import shutil
from pathlib import Path
from typing import Callable

from manim import Scene, tempconfig

QUALITY = "medium_quality"  # 720p30


class BuiltScene(Scene):
    """Сцена, исполняющая переданный сценарий build(scene)."""

    def __init__(self, build: Callable[["BuiltScene"], None], **kwargs):
        super().__init__(**kwargs)
        self._build = build

    def construct(self) -> None:
        self._build(self)


def render(build: Callable[[Scene], None], out: str) -> Path:
    """Рендерит сцену в MP4 и копирует в out. Возвращает путь к out."""
    with tempconfig(
        {
            "quality": QUALITY,
            "preview": False,
            "media_dir": ".",
            "disable_caching": True,
            "output_file": "tsan_movie",
        }
    ):
        scene = BuiltScene(build)
        scene.render()
        mp4 = Path(scene.renderer.file_writer.movie_file_path)
    shutil.copyfile(mp4, out)
    return Path(out)
```

- [ ] **Step 4: Вырезать старое**

```bash
git rm tsan_animation/scenes/intro.py tsan_animation/scenes/race.py \
       tsan_animation/scenes/title.py tsan_animation/reconstruct.py \
       tests/test_scenes_intro.py tests/test_scenes_race.py tests/test_scenes_title.py \
       tests/test_reconstruct.py tests/test_layout.py tests/test_main.py
```

В `tsan_animation/entities.py`: удалить функцию `clock_bar` целиком; импорт `Text` остаётся (нужна другим фабрикам). В `tests/test_entities.py`: убрать `clock_bar` из импорта и из кортежа в `test_factories_build_visible_groups`, убрать строку с `bar = clock_bar(...)`.

- [ ] **Step 5: Run full suite**

Run: `.venv/bin/python -m pytest -q`
Expected: PASS — набор без удалённых файлов и старого test_movie; `main.py` тестами не импортируется.

- [ ] **Step 6: Commit**

```bash
git add tsan_animation/scenes/movie.py tsan_animation/entities.py tests/test_entities.py tests/test_movie.py
git commit -m "feat!: render(build, out) одной сценой; вырезаны intro/race/title-сцены, reconstruct и их тесты

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>"
```

---

### Task 6: аудит пересечений для новых сцен

**Files:**
- Modify: `tests/test_anim_audit.py` (заменить импорты сцен и тесты; стаб-класс не трогать)

**Interfaces:**
- Consumes: `StubScene` из текущего файла (оставить как есть); `_hit` (`layout`); `ExampleRun`; `play_race_movie`/`play_safe_movie`.

- [ ] **Step 1: Rewrite the tests**

В `tests/test_anim_audit.py` заменить импорты и тесты; стаб-класс `StubScene` (в нём — ветка `isinstance(a, Flash)`, поэтому импорт `Flash` остаётся) и хелперы `_run`/`_assert_clean`/`FIXTURES` — БЕЗ изменений. Новая шапка импортов (вместо старых сцен — новые; `pytest` и `ReportMeta` больше не нужны):

```python
from pathlib import Path

from manim import FadeOut, Flash

from tsan_animation.layout import _hit
from tsan_animation.parser import parse_report
from tsan_animation.runner import ExampleRun
from tsan_animation.scenes.simple_race import play_race_movie
from tsan_animation.scenes.simple_safe import play_safe_movie

FIXTURES = Path(__file__).parent / "fixtures"
```

и оба теста (заменяют `test_intro_no_overlaps` и параметризованный `test_title_race_summary_no_overlaps`):

```python
def test_race_movie_no_overlaps():
    run = ExampleRun(
        stdout="counter=173521\n", stderr="",
        races=parse_report((FIXTURES / "golden_apple_clang.log").read_text()),
    )
    _assert_clean(_run(lambda scene: play_race_movie(scene, run)))


def test_safe_movie_no_overlaps():
    safe = ExampleRun(stdout="counter=200000\n", stderr="", races=[])
    _assert_clean(_run(lambda scene: play_safe_movie(scene, safe)))
```

(`_assert_clean` из текущего файла уже требует непустые снапшоты и проверяет все пары всех снапшотов через `_hit`.)

- [ ] **Step 2: Run test**

Run: `.venv/bin/python -m pytest tests/test_anim_audit.py -v`
Expected: PASS (2 теста). Если пара пересекается — это реальное наложение в сцене: чинить минимально (координаты/buff в walkthrough.py или сцене), не ослабляя аудит; задокументировать каждую подгонку.

- [ ] **Step 3: Full suite + Commit**

Run: `.venv/bin/python -m pytest -q` → PASS.

```bash
git add tests/test_anim_audit.py
git commit -m "test: аудит пересечений для роликов 1 и 2

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>"
```

---

### Task 7: `main.py` — два ролика

**Files:**
- Modify: `main.py` (полная замена)
- Test: `tests/test_main.py` (новый файл)

**Interfaces:**
- Consumes: `run_example`, `RACE_DEMO`, `NO_RACE_DEMO` (Task 1); `render` (Task 5); `play_race_movie`/`play_safe_movie` (Tasks 3–4).
- Produces: `OUT_RACE = "race_demo.mp4"`, `OUT_NO_RACE = "no_race_demo.mp4"`; `main() -> int` — 0 (оба ролика), 1 (в race-примере нет гонок).

- [ ] **Step 1: Write the failing tests**

`tests/test_main.py` (новый файл):

```python
"""Оркестрация main.py: два ролика (компоненты замоканы)."""
from pathlib import Path

import main
from tsan_animation.parser import parse_report
from tsan_animation.runner import ExampleRun

FIXTURES = Path(__file__).parent / "fixtures"


def _race_run():
    return ExampleRun(
        stdout="counter=173521\n", stderr="",
        races=parse_report((FIXTURES / "golden_apple_clang.log").read_text()),
    )


def test_main_renders_both_movies(monkeypatch, capsys):
    safe = ExampleRun(stdout="counter=200000\n", stderr="", races=[])
    rendered = []

    def fake_run_example(source):
        return _race_run() if "race_demo" in str(source) else safe

    monkeypatch.setattr(main, "run_example", fake_run_example)
    monkeypatch.setattr(main, "render", lambda build, out: rendered.append(out))
    assert main.main() == 0
    assert rendered == ["race_demo.mp4", "no_race_demo.mp4"]
    out = capsys.readouterr().out
    assert "Готово: race_demo.mp4" in out
    assert "Готово: no_race_demo.mp4" in out


def test_main_no_races(monkeypatch, capsys):
    monkeypatch.setattr(
        main, "run_example", lambda s: ExampleRun(stdout="", stderr="", races=[]),
    )
    assert main.main() == 1
    assert "Гонок не найдено" in capsys.readouterr().err
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_main.py -v`
Expected: FAIL — `main.py` всё ещё старый: `AttributeError: module 'main' has no attribute 'run_example'` (или ImportError от старых импортов — сначала Step 3).

- [ ] **Step 3: Rewrite `main.py`**

```python
"""Рендерит два ролика про ThreadSanitizer: python main.py."""
import sys

from tsan_animation.runner import NO_RACE_DEMO, RACE_DEMO, run_example
from tsan_animation.scenes.movie import render
from tsan_animation.scenes.simple_race import play_race_movie
from tsan_animation.scenes.simple_safe import play_safe_movie

OUT_RACE = "race_demo.mp4"
OUT_NO_RACE = "no_race_demo.mp4"


def main() -> int:
    race = run_example(RACE_DEMO)
    if not race.races:
        print("Гонок не найдено — нечего анимировать.", file=sys.stderr)
        return 1
    print("Ролик 1/2: гонка (race_demo.c)…")
    render(lambda scene: play_race_movie(scene, race), OUT_RACE)
    print(f"Готово: {OUT_RACE}")
    print("Ролик 2/2: с мьютексом (no_race_demo.c)…")
    safe = run_example(NO_RACE_DEMO)
    render(lambda scene: play_safe_movie(scene, safe), OUT_NO_RACE)
    print(f"Готово: {OUT_NO_RACE}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] **Step 4: Run tests to verify pass**

Run: `.venv/bin/python -m pytest tests/test_main.py -v && .venv/bin/python -m pytest -q`
Expected: PASS (весь набор).

- [ ] **Step 5: Commit**

```bash
git add main.py tests/test_main.py
git commit -m "feat: main.py рендерит оба ролика — race_demo.mp4 и no_race_demo.mp4

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>"
```

---

### Task 8: README + приёмка

**Files:**
- Modify: `README.md` (разделы «Запуск» и «Что видно в ролике»)

**Interfaces:**
- Consumes: всё из Tasks 1–7.

- [ ] **Step 1: Update README**

Заменить раздел «## Запуск» (целиком, вместе с последующим абзацем про `OUT`) на:

```markdown
## Запуск

```bash
.venv/bin/python main.py
```

Скрипт сам соберёт оба примера с `-fsanitize=thread` и отрендерит ДВА
ролика (720p, по ~минуте каждый):

- **`race_demo.mp4`** — «Пример 1: два потока, одна переменная — БЕЗ
  защиты». Построчный разбор настоящего кода `examples/race_demo.c`,
  симуляция «оба прочитали одно и то же число → одно увеличение
  пропало», настоящий вывод программы (`counter=…` вместо 200000) и
  настоящий `WARNING` ThreadSanitizer. Итог: **ГОНКА**.
- **`no_race_demo.mp4`** — «Пример 2: то же самое, но с мьютексом
  (замком)». Мьютекс пускает потоки по очереди, вывод ровно
  `counter=200000`, TSan молчит. Итог: **ЧИСТО**.

Имена файлов — константы `OUT_RACE` / `OUT_NO_RACE` в `main.py`.
```

Заменить раздел «## Что видно в ролике» (целиком) на:

```markdown
## Что видно в роликах

Оба ролика построены одинаково — «для тех, кто видит это впервые»:

1. **Титул** — что за пример и откуда код (`examples/*.c`).
2. **Код построчно** — настоящие строки файла; подсветка показывает
   ключевое: `counter++` — это три действия; `lock`/`unlock` — занял и
   освободил замок; два `pthread_create` — потоки работают одновременно.
3. **Симуляция исполнения** — дорожки T1/T2 и ячейка `counter`: в
   примере 1 оба читают одно и то же число и затирают друг друга; в
   примере 2 замок «ЗАКРЫТ» заставляет ждать очередь.
4. **Вывод программы** — настоящий stdout прогона (`counter=…`).
5. **ИТОГ на весь экран** — «ГОНКА (data race)» с настоящим WARNING из
   TSan либо «ЧИСТО. TSan молчит».
```

В разделе «Разработка» заменить строку структуры на:

```markdown
Структура: `parser.py`/`runner.py` — логика без manim; `layout.py` —
подписи/подгонка ширины/проверка коллизий; `entities.py`/`scenes/` —
визуализация (движок `walkthrough.py` + два сюжета); `main.py` — вход.
Раскладка кадров проверяется автоматическим тестом на пересечения.
```

- [ ] **Step 2: Full suite**

Run: `.venv/bin/python -m pytest -q`
Expected: все зелёные.

- [ ] **Step 3: End-to-end**

Run: `.venv/bin/python main.py` (таймаут ≥600000 мс — два рендера)
Expected: «Готово: race_demo.mp4», затем «Готово: no_race_demo.mp4».
Проверить: `ls -la race_demo.mp4 no_race_demo.mp4` — оба ≥1 МБ;
`ffprobe -v error -show_entries format=duration -of csv=p=0 race_demo.mp4 no_race_demo.mp4` — каждый 40–100 с.

- [ ] **Step 4: Чистота от вырезанного**

Run: `grep -rn "clock_bar\|reconstruct\|play_intro\|play_title\|play_race(\|MovieScene\|shadow (4" tsan_animation/ tests/ main.py README.md`
Expected: пусто.

- [ ] **Step 5: Commit**

```bash
git add README.md
git commit -m "docs: README под два ролика «для новичков»

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>"
```

- [ ] **Step 6: Кадровая проверка (контроллер)**

Не задача исполнителя: контроллер в основной сессии извлекает кадры
обоих роликов (фаза кода с подсветкой, фаза симуляции, ИТОГ) и
проверяет визуально: подсветка видна, подписи читаемы, настоящий
`counter=`/WARNING в кадре, наложений нет.

---

## Self-Review (выполнен при написании)

- Покрытие спеки: ExampleRun/stdout (Task 1), движок (Task 2), оба сюжета (Tasks 3–4), render+вырезание (Task 5), аудит (Task 6), main с двумя файлами (Task 7), README+приёмка со всеми критериями спеки (Task 8).
- Плейсхолдеров нет; каждый шаг содержит код/команды и ожидание.
- Сигнатуры согласованы между задачами: `ExampleRun(stdout, stderr, races)`, `run_example(source)`, `CodeWalkthrough(lines, font_size=20)`, `ExecSim(with_lock=False)`, `big_caption(text, color)`, `result_screen(title, lines, color)`, `fade_all(scene)`, `render(build, out)`, `play_race_movie(scene, run)`/`play_safe_movie(scene, run)`, `OUT_RACE`/`OUT_NO_RACE`.
- Порядок задач держит набор зелёным: старые сцены и их тесты удаляются (Task 5) ДО появления новых тестов на main (Task 7); между Task 5 и 7 `main.py` сломан, но тестами не импортируется.
