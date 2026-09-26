# Анимация отчётов ThreadSanitizer — план имплементации

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Инструмент `python -m tsan_animation`, который по реальному отчёту ThreadSanitizer (`--log`), запуску TSan-бинарника (`--run`) или встроенному демо (`--demo`) рендерит MP4-анимацию найденных гонок данных через manim.

**Architecture:** Парсер текстового лога TSan (`parser.py`) → модели данных (`model.py`) → реконструкция механики детектирования (`reconstruct.py`) → визуальные части-сцены (`scenes/`) → один класс-фильм `MovieScene` + программный рендер (`scenes/movie.py`) → CLI (`cli.py`). Логика (parser/runner/model/reconstruct) не зависит от manim и покрыта pytest-ом.

**Tech Stack:** Python 3.14.6 (venv `.venv`), manim==0.21.0, pytest, stdlib `re`/`subprocess`/`dataclasses`. ffmpeg установлен глобально; Apple clang 21 поддерживает `-fsanitize=thread` (проверено).

**Спека:** `docs/superpowers/specs/2026-09-26-tsan-animation-design.md`

## Global Constraints

- Все команды python/pytest — через `.venv/bin/python` (venv на `python3.14`), без активации.
- Зависимости: ровно `manim==0.21.0` и `pytest>=8` в `requirements.txt`. Парсер — только stdlib.
- Кириллица в `Text` работает (проверено); язык сцен — русский, термины (shadow memory, happens-before, epoch) — английский.
- Рендер-тесты — только в качестве `low_quality` (быстро), через общий фиксурный хелпер.
- `.gitignore`: `.venv/`, `media/`, `__pycache__/`, `*.mp4`, `.DS_Store`.
- Ветки: работаем в `main`. Коммит после каждой задачи; формат `feat:/test:/docs:/chore:` + пустая строка + тело; в конце сообщения: `Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>`.
- Тесты: `.venv/bin/python -m pytest -v`; каждый рендер-тест < 30 с.

---

### Task 1: Скаффолдинг: окружение, пакет, smoke-рендер manim

**Files:**
- Create: `.gitignore`, `requirements.txt`, `pytest.ini`, `conftest.py`
- Create: `tsan_animation/__init__.py` (пустой), `tsan_animation/scenes/__init__.py` (пустой)
- Create: `tests/test_smoke.py`

**Interfaces:**
- Consumes: ничего
- Produces: venv `.venv` с manim 0.21.0; корневой `conftest.py` с фикстурой `render_scene(build, name=...) -> Path` (кладёт корень на `sys.path` — импорт `tsan_animation` в тестах работает)

- [ ] **Step 1: Создать .gitignore и requirements.txt**

`.gitignore`:
```
.venv/
media/
__pycache__/
*.mp4
.DS_Store
```

`requirements.txt`:
```
manim==0.21.0
pytest>=8
```

- [ ] **Step 2: Создать venv и установить зависимости**

Run:
```bash
python3.14 -m venv .venv && .venv/bin/pip install --quiet -r requirements.txt && .venv/bin/python -c "import manim, pytest; print('manim', manim.__version__)"
```
Expected: `manim 0.21.0` (ошибок нет)

- [ ] **Step 3: Каркас пакета и pytest-конфиг**

`pytest.ini`:
```ini
[pytest]
testpaths = tests
addopts = -ra
```

Корневой `conftest.py` (фикстура рендера для всех сцен-тестов):
```python
"""Общие фикстуры тестов. Заодно кладёт корень репозитория на sys.path."""
from pathlib import Path

import pytest
from manim import Scene, tempconfig


@pytest.fixture()
def render_scene(tmp_path):
    """Рендерит функцию build(scene) в MP4 low_quality в tmp_path. Возвращает путь к MP4."""

    def _render(build, name="part"):
        with tempconfig(
            {
                "quality": "low_quality",
                "preview": False,
                "media_dir": str(tmp_path),
                "disable_caching": True,
                "output_file": name,
            }
        ):

            class Part(Scene):
                def construct(self):
                    build(self)

            scene = Part()
            scene.render()
            return Path(scene.renderer.file_writer.movie_file_path)

    return _render
```

Пакет:
```bash
mkdir -p tsan_animation/scenes tests && touch tsan_animation/__init__.py tsan_animation/scenes/__init__.py
```

- [ ] **Step 4: Smoke-тест manim**

`tests/test_smoke.py`:
```python
from manim import Text, Write


def test_manim_renders_mp4(render_scene):
    def build(scene):
        scene.play(Write(Text("Теневая память", font_size=40)))
        scene.wait(0.2)

    mp4 = render_scene(build, name="smoke")
    assert mp4.exists()
    assert mp4.suffix == ".mp4"
    assert mp4.stat().st_size > 10_000
```

- [ ] **Step 5: Прогнать тест**

Run: `.venv/bin/python -m pytest tests/test_smoke.py -v`
Expected: `1 passed` (если падает с ошибкой ffmpeg — остановиться и разобраться, дальше идти нельзя)

- [ ] **Step 6: Коммит**

```bash
git add -A && git commit -m "chore: venv на python3.14, manim 0.21.0, каркас пакета и smoke-тест

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>"
```

---

### Task 2: model.py — модели данных отчёта

**Files:**
- Create: `tsan_animation/model.py`
- Test: `tests/test_model.py`

**Interfaces:**
- Consumes: ничего (чистые dataclass-ы)
- Produces (используют Tasks 3–11):
  - `Frame(idx: int, func: str, file: str, line: int | None, module_off: str)` — кадр стека
  - `Access(kind: str, size: int, addr: str, thread_label: str, stack: list[Frame])`, `kind ∈ {"read","write"}`
  - `Location(kind: str, name: str, addr: str, size: int | None, alloc_stack: list[Frame])`, `kind ∈ {"global","heap","stack","unknown"}`; метод `describe() -> str`
  - `ThreadInfo(label: str, tid: int | None, state: str, creator: str, stack: list[Frame])`
  - `RaceReport(pid: int | None, current: Access, previous: Access, location: Location, threads: list[ThreadInfo], summary: str)`
  - `ReportMeta(source: str, races: list[RaceReport])`, свойство `pid -> int | None` (pid первой гонки)

- [ ] **Step 1: Тест модели**

`tests/test_model.py`:
```python
from tsan_animation.model import (
    Access,
    Frame,
    Location,
    RaceReport,
    ReportMeta,
    ThreadInfo,
)


def _frame(**kw):
    base = dict(idx=0, func="worker", file="race_demo.c", line=5,
                module_off="race_demo:arm64+0x1000006b4")
    base.update(kw)
    return Frame(**base)


def test_frame_defaults():
    f = _frame(line=None, file="<null>")
    assert f.line is None and f.file == "<null>"


def test_location_describe():
    g = Location(kind="global", name="counter", addr="0x000104a88000",
                 size=None, alloc_stack=[])
    assert g.describe() == "global 'counter' @ 0x000104a88000"
    h = Location(kind="heap", name="", addr="0x7d48000c8060", size=8,
                 alloc_stack=[_frame()])
    assert h.describe() == "heap[8B] @ 0x7d48000c8060"


def test_report_meta_pid():
    acc = Access(kind="write", size=4, addr="0x1", thread_label="T1", stack=[])
    rep = RaceReport(pid=4242, current=acc, previous=acc,
                     location=Location("unknown", "", "", None, []),
                     threads=[], summary="")
    meta = ReportMeta(source="x.log", races=[rep])
    assert meta.pid == 4242
    assert ReportMeta(source="x.log", races=[]).pid is None


def test_thread_info_fields():
    t = ThreadInfo(label="T1", tid=222299427, state="running",
                   creator="main", stack=[])
    assert (t.label, t.creator, t.state) == ("T1", "main", "running")
```

- [ ] **Step 2: Запустить — ожидаю ошибку импорта**

Run: `.venv/bin/python -m pytest tests/test_model.py -v`
Expected: FAIL `ModuleNotFoundError: No module named 'tsan_animation.model'`

- [ ] **Step 3: Реализовать model.py**

`tsan_animation/model.py`:
```python
"""Модели данных отчёта ThreadSanitizer (чистые dataclass-ы, без manim)."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Frame:
    """Кадр стека: '#0 worker race_demo.c:5 (mod+0x…)'."""

    idx: int
    func: str
    file: str
    line: int | None
    module_off: str


@dataclass(frozen=True)
class Access:
    kind: str  # "read" | "write"
    size: int
    addr: str
    thread_label: str  # "T1", "T2", … или "main"
    stack: list[Frame] = field(default_factory=list)


@dataclass(frozen=True)
class Location:
    kind: str  # "global" | "heap" | "stack" | "unknown"
    name: str
    addr: str
    size: int | None
    alloc_stack: list[Frame] = field(default_factory=list)

    def describe(self) -> str:
        if self.kind == "global":
            return f"global '{self.name}' @ {self.addr}"
        if self.kind == "heap":
            return f"heap[{self.size}B] @ {self.addr}"
        if self.addr:
            return f"{self.kind} @ {self.addr}"
        return self.kind


@dataclass(frozen=True)
class ThreadInfo:
    label: str  # "T1", "T2", …
    tid: int | None
    state: str  # "running" | "finished" | ""
    creator: str  # "main" | "T1" | …
    stack: list[Frame] = field(default_factory=list)


@dataclass(frozen=True)
class RaceReport:
    pid: int | None
    current: Access
    previous: Access
    location: Location
    threads: list[ThreadInfo] = field(default_factory=list)
    summary: str = ""


@dataclass(frozen=True)
class ReportMeta:
    source: str  # имя лога или бинарника
    races: list[RaceReport] = field(default_factory=list)

    @property
    def pid(self) -> int | None:
        return self.races[0].pid if self.races else None
```

- [ ] **Step 4: Прогнать тест**

Run: `.venv/bin/python -m pytest tests/test_model.py -v`
Expected: `4 passed`

- [ ] **Step 5: Коммит**

```bash
git add tsan_animation/model.py tests/test_model.py && git commit -m "feat: модели данных отчёта TSan (Access, Location, RaceReport, ReportMeta)

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>"
```

---

### Task 3: Демо-программа, золотая фикстура и парсер (основа)

**Files:**
- Create: `examples/race_demo.c`
- Create: `tsan_animation/parser.py`
- Create: `tests/fixtures/golden_apple_clang.log` (генерируется)
- Test: `tests/test_parser.py`

**Interfaces:**
- Consumes: `tsan_animation.model` (Task 2)
- Produces: `parse_report(text: str) -> list[RaceReport]` (используют Tasks 5, 6, 11); фикстура `tests/fixtures/golden_apple_clang.log`

- [ ] **Step 1: Демо-программа с гонкой**

`examples/race_demo.c`:
```c
#include <pthread.h>
#include <stdio.h>

int counter = 0;

void *worker(void *arg) {
    for (int i = 0; i < 100000; i++) counter++;
    return NULL;
}

int main(void) {
    pthread_t t1, t2;
    pthread_create(&t1, NULL, worker, NULL);
    pthread_create(&t2, NULL, worker, NULL);
    pthread_join(t1, NULL);
    pthread_join(t2, NULL);
    printf("counter=%d\n", counter);
    return 0;
}
```

- [ ] **Step 2: Снять золотую фикстуру с реального TSan**

Run:
```bash
mkdir -p tests/fixtures && clang -fsanitize=thread -g -o /tmp/race_demo examples/race_demo.c && (/tmp/race_demo 2>tests/fixtures/golden_apple_clang.log; true) && grep -c "WARNING: ThreadSanitizer: data race" tests/fixtures/golden_apple_clang.log
```
Expected: `1` (должен быть ровно один WARNING-блок; если 0 — проверить, что clang с TSan работает)

Заглянуть в файл глазами: формат блока `==================` → `WARNING: … (pid=N)` → доступы со стеками → `Location is global 'counter' …` → `Thread T1/T2 (tid=…) created by main thread at:` → `SUMMARY: …` → `==================`.

- [ ] **Step 3: Тест парсера золотой фикстуры**

`tests/test_parser.py`:
```python
from pathlib import Path

from tsan_animation.parser import parse_report

FIXTURES = Path(__file__).parent / "fixtures"


def golden() -> str:
    return (FIXTURES / "golden_apple_clang.log").read_text()


def test_golden_one_race():
    races = parse_report(golden())
    assert len(races) == 1
    r = races[0]
    assert r.pid is None or isinstance(r.pid, int)
    # оба доступа — write size 4 по одному адресу
    assert r.current.kind == "write" and r.previous.kind == "write"
    assert r.current.size == 4 and r.previous.size == 4
    assert r.current.addr.startswith("0x")
    assert r.current.addr == r.previous.addr
    # стеки: верхний кадр — worker в race_demo.c
    assert r.current.stack and r.current.stack[0].func == "worker"
    assert r.current.stack[0].file.endswith("race_demo.c")
    assert r.current.stack[0].line is not None
    assert r.previous.stack[0].func == "worker"
    # глобальная переменная counter
    assert r.location.kind == "global"
    assert r.location.name == "counter"
    assert r.location.addr == r.current.addr
    # оба потока созданы main, tid числовой
    labels = {t.label for t in r.threads}
    assert labels == {"T1", "T2"}
    for t in r.threads:
        assert t.creator == "main"
        assert t.tid is not None and t.tid > 0
        assert t.state in {"running", "finished"}
        assert t.stack  # есть creation-стек
    assert "worker" in r.summary


def test_golden_thread_labels_match_accesses():
    races = parse_report(golden())
    r = races[0]
    known = {t.label for t in r.threads} | {"main"}
    assert r.current.thread_label in known
    assert r.previous.thread_label in known
```

- [ ] **Step 4: Запустить — ожидаю падение импорта**

Run: `.venv/bin/python -m pytest tests/test_parser.py -v`
Expected: FAIL `ModuleNotFoundError: No module named 'tsan_animation.parser'`

- [ ] **Step 5: Реализовать parser.py**

`tsan_animation/parser.py`:
```python
"""Разбор текстового отчёта ThreadSanitizer v2 (stderr) — только stdlib."""
from __future__ import annotations

import logging
import re

from .model import Access, Frame, Location, RaceReport, ThreadInfo

log = logging.getLogger("tsan_animation.parser")

_BLOCK_RE = re.compile(
    r"^=+\nWARNING: ThreadSanitizer: data race \(pid=(\d+)\)\n(.*?)\n=+\n",
    re.DOTALL | re.MULTILINE,
)
_CUR_RE = re.compile(
    r"^  (Read|Write) of size (\d+) at (0x[0-9a-fA-F]+)"
    r" by (thread (T\d+)|main thread):$"
)
_PREV_RE = re.compile(
    r"^  Previous (read|write) of size (\d+) at (0x[0-9a-fA-F]+)"
    r" by (thread (T\d+)|main thread):$"
)
_GLOBAL_RE = re.compile(r"^  Location is global '([^']+)' at (0x[0-9a-fA-F]+)")
_HEAP_RE = re.compile(
    r"^  Location is heap block of size (\d+) at (0x[0-9a-fA-F]+)"
    r" allocated by (thread (T\d+)|main thread) at:$"
)
_THREAD_RE = re.compile(
    r"^  Thread (T\d+) \(tid=(\d+), (running|finished)\)"
    r" created by (main thread|thread (T\d+)) at:$"
)
_SUMMARY_RE = re.compile(r"^SUMMARY: ThreadSanitizer: data race (.+)$")
_FRAME_RE = re.compile(r"^    #(\d+) (.*)$")


def _label(who: str) -> str:
    return "main" if who == "main thread" else who.removeprefix("thread ")


def _parse_frame(idx: str, rest: str) -> Frame:
    module_off = ""
    if rest.endswith(")") and " (" in rest:
        cut = rest.rindex(" (")
        module_off = rest[cut + 2 : -1]
        rest = rest[:cut]
    parts = rest.split()
    func = parts[0] if parts else "?"
    file, line = "", None
    if len(parts) > 1:
        seg = parts[1].split(":")
        file = seg[0]
        if len(seg) > 1 and seg[1].isdigit():
            line = int(seg[1])
    return Frame(idx=int(idx), func=func, file=file, line=line, module_off=module_off)


def _frames(lines: list[str], i: int) -> tuple[list[Frame], int]:
    out: list[Frame] = []
    while i < len(lines):
        m = _FRAME_RE.match(lines[i])
        if not m:
            break
        out.append(_parse_frame(m.group(1), m.group(2)))
        i += 1
    return out, i


def _parse_block(pid: int, body: str) -> RaceReport | None:
    lines = body.split("\n")
    current: Access | None = None
    previous: Access | None = None
    location = Location(kind="unknown", name="", addr="", size=None, alloc_stack=[])
    threads: list[ThreadInfo] = []
    summary = ""
    i = 0
    while i < len(lines):
        line = lines[i]
        if m := _CUR_RE.match(line):
            stack, i = _frames(lines, i + 1)
            current = Access(
                kind=m.group(1).lower(), size=int(m.group(2)),
                addr=m.group(3), thread_label=_label(m.group(4)), stack=stack,
            )
            continue
        if m := _PREV_RE.match(line):
            stack, i = _frames(lines, i + 1)
            previous = Access(
                kind=m.group(1), size=int(m.group(2)),
                addr=m.group(3), thread_label=_label(m.group(4)), stack=stack,
            )
            continue
        if m := _GLOBAL_RE.match(line):
            location = Location(kind="global", name=m.group(1),
                                addr=m.group(2), size=None, alloc_stack=[])
            i += 1
            continue
        if m := _HEAP_RE.match(line):
            stack, i = _frames(lines, i + 1)
            location = Location(kind="heap", name="", addr=m.group(2),
                                size=int(m.group(1)), alloc_stack=stack)
            continue
        if m := _THREAD_RE.match(line):
            stack, i = _frames(lines, i + 1)
            threads.append(ThreadInfo(label=m.group(1), tid=int(m.group(2)),
                                      state=m.group(3), creator=_label(m.group(4)),
                                      stack=stack))
            continue
        if m := _SUMMARY_RE.match(line):
            summary = m.group(1)
            i += 1
            continue
        i += 1
    if current is None or previous is None:
        log.warning("неполный блок гонки пропущен (pid=%s)", pid)
        return None
    return RaceReport(pid=pid, current=current, previous=previous,
                      location=location, threads=threads, summary=summary)


def parse_report(text: str) -> list[RaceReport]:
    """Разбирает stderr-текст TSan. Возвращает список гонок.

    Непонятные/неполные блоки пропускаются с warning, никогда не бросает.
    """
    reports: list[RaceReport] = []
    for m in _BLOCK_RE.finditer(text):
        rep = _parse_block(int(m.group(1)), m.group(2))
        if rep is not None:
            reports.append(rep)
    skipped = text.count("WARNING: ThreadSanitizer") - len(reports)
    if skipped > 0:
        log.warning("пропущено предупреждений TSan (не data race/битых): %d", skipped)
    return reports
```

- [ ] **Step 6: Прогнать тесты**

Run: `.venv/bin/python -m pytest tests/test_parser.py -v`
Expected: `2 passed`

- [ ] **Step 7: Коммит**

```bash
git add examples/ tests/fixtures/golden_apple_clang.log tsan_animation/parser.py tests/test_parser.py && git commit -m "feat: парсер отчётов TSan + демо-программа + золотая фикстура реального лога

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>"
```

---

### Task 4: Парсер — варианты формата и устойчивость

**Files:**
- Create: `tests/fixtures/race_heap.log`, `tests/fixtures/race_main_rw.log`, `tests/fixtures/two_races.log`, `tests/fixtures/no_races.log`, `tests/fixtures/garbage.log`
- Modify: `tests/test_parser.py` (добавить тесты)

**Interfaces:**
- Consumes: `parse_report` (Task 3)
- Produces: фикстуры (использует Task 11 в CLI-тестах)

- [ ] **Step 1: Крафтовые фикстуры**

`tests/fixtures/race_heap.log` (heap-гонка, read×write, T3 + main):
```
==================
WARNING: ThreadSanitizer: data race (pid=4242)
  Read of size 8 at 0x7d48000c8060 by thread T3:
    #0 worker2 heap_demo.c:12:9 (heap_demo+0x100004a10)
    #1 thread_start <null> (libsystem_pthread.dylib+0x7d48)
  Previous write of size 8 at 0x7d48000c8060 by main thread:
    #0 init heap_demo.c:20:5 (heap_demo+0x100003f0c)
  Location is heap block of size 8 at 0x7d48000c8060 allocated by main thread at:
    #0 malloc <null> (libclang_rt.tsan_osx_dynamic.dylib:arm64e+0x6d610)
    #1 main heap_demo.c:8:15 (heap_demo+0x100003e8b)
  Thread T3 (tid=99124, running) created by main thread at:
    #0 pthread_create <null> (libclang_rt.tsan_osx_dynamic.dylib:arm64e+0x33bac)
    #1 main heap_demo.c:26:5 (heap_demo+0x1000040f0)

SUMMARY: ThreadSanitizer: data race heap_demo.c:12:9 in worker2
==================
```

`tests/fixtures/race_main_rw.log` (read у main, write у T1, колонки в стеке):
```
==================
WARNING: ThreadSanitizer: data race (pid=777)
  Read of size 4 at 0x100008040 by main thread:
    #0 main() main_rw.c:31:12 (main_rw+0x1000040dc)
  Previous write of size 4 at 0x100008040 by thread T1:
    #0 worker() main_rw.c:9:9 (main_rw+0x100003f88)
  Location is global 'flag' at 0x100008040 (main_rw+0x100008040)

SUMMARY: ThreadSanitizer: data race main_rw.c:31:12 in main
==================
```

`tests/fixtures/two_races.log` (два блока, разные переменные):
```
==================
WARNING: ThreadSanitizer: data race (pid=555)
  Write of size 4 at 0x100008010 by thread T2:
    #0 workerA two.c:7:5 (two+0x100003f00)
  Previous write of size 4 at 0x100008010 by thread T1:
    #0 workerB two.c:15:5 (two+0x100003fa4)
  Location is global 'a' at 0x100008010 (two+0x100008010)

SUMMARY: ThreadSanitizer: data race two.c:7:5 in workerA
==================
==================
WARNING: ThreadSanitizer: data race (pid=555)
  Read of size 8 at 0x100008020 by thread T2:
    #0 workerA two.c:8:7 (two+0x100003f28)
  Previous write of size 8 at 0x100008020 by thread T1:
    #0 workerB two.c:16:7 (two+0x100003fc8)
  Location is global 'b' at 0x100008020 (two+0x100008020)

SUMMARY: ThreadSanitizer: data race two.c:8:7 in workerA
==================
```

`tests/fixtures/no_races.log`:
```
counter=200000
```

`tests/fixtures/garbage.log`:
```
hello world
=== not a report ===
WARNING: ThreadSanitizer: something else entirely
    #0 nope
random trailing line
```

- [ ] **Step 2: Добавить тесты вариантов в tests/test_parser.py**

```python
def fixture(name: str) -> str:
    return (FIXTURES / name).read_text()


def test_heap_race():
    races = parse_report(fixture("race_heap.log"))
    assert len(races) == 1
    r = races[0]
    assert r.pid == 4242
    assert r.current.kind == "read" and r.current.thread_label == "T3"
    assert r.previous.kind == "write" and r.previous.thread_label == "main"
    assert r.current.size == 8
    assert r.location.kind == "heap" and r.location.size == 8
    assert r.location.alloc_stack and r.location.alloc_stack[0].func == "malloc"
    assert r.threads[0].label == "T3" and r.threads[0].tid == 99124
    assert r.current.stack[0].line == 12  # file:line:col → line, не колонка


def test_main_thread_rw_and_columns():
    races = parse_report(fixture("race_main_rw.log"))
    assert len(races) == 1
    r = races[0]
    assert r.current.kind == "read" and r.current.thread_label == "main"
    assert r.previous.kind == "write" and r.previous.thread_label == "T1"
    assert r.location.kind == "global" and r.location.name == "flag"
    # 'main() main_rw.c:31:12' → func='main()', line=31
    assert r.current.stack[0].func == "main()"
    assert r.current.stack[0].line == 31
    assert r.threads == []  # блоков создания потоков нет


def test_two_races():
    races = parse_report(fixture("two_races.log"))
    assert len(races) == 2
    assert {r.location.name for r in races} == {"a", "b"}
    assert all(r.pid == 555 for r in races)


def test_no_races_returns_empty():
    assert parse_report(fixture("no_races.log")) == []


def test_garbage_does_not_crash():
    assert parse_report(fixture("garbage.log")) == []
```

- [ ] **Step 3: Прогнать новые тесты**

Run: `.venv/bin/python -m pytest tests/test_parser.py -v`
Expected: часть новых тестов может проходить сразу (парсер из Task 3 уже умеет часть форматов) — это нормально: тесты фиксируют поведение крафтовых форматов. Упавшие тесты показывают, что именно нужно доработать в Step 4.

- [ ] **Step 4: Добиться зелёного (правки parser.py при необходимости)**

Если `test_heap_race` падает на `line == 12` — значит `_parse_frame` берёт колонку вместо строки: проверь, что используется `seg[1]` (первое число после `:`), а не последний сегмент.

Run: `.venv/bin/python -m pytest tests/test_parser.py -v`
Expected: `7 passed`

- [ ] **Step 5: Коммит**

```bash
git add tests/fixtures/ tests/test_parser.py && git commit -m "test: крафтовые фикстуры TSan (heap, main thread, две гонки, мусор) и тесты парсера

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>"
```

---

### Task 5: runner.py — запуск TSan-бинарника и --demo

**Files:**
- Create: `tsan_animation/runner.py`
- Test: `tests/test_runner.py`

**Interfaces:**
- Consumes: `examples/race_demo.c`, `parse_report` (Task 3)
- Produces (использует Task 11):
  - `run_tsan_binary(bin_path: str, args: list[str] | None = None, timeout: float = 60.0) -> tuple[int, str]` — запуск с `TSAN_OPTIONS="exitcode=66:symbolize=1"`, возврат `(код возврата, stderr)`; по таймауту — `(124, stderr_что_успели)`
  - `compile_demo(source: str | None = None, out_dir: str | None = None) -> str` — `clang -fsanitize=thread -g`, путь к бинарнику

- [ ] **Step 1: Тест раннера**

`tests/test_runner.py`:
```python
import shutil
import subprocess

import pytest

from tsan_animation.parser import parse_report
from tsan_animation.runner import compile_demo, run_tsan_binary

pytestmark = pytest.mark.skipif(shutil.which("clang") is None, reason="clang недоступен")


def test_compile_and_run_finds_race(tmp_path):
    binary = compile_demo(out_dir=str(tmp_path))
    assert binary.endswith("race_demo")
    rc, stderr = run_tsan_binary(binary)
    assert rc != 0  # TSan завершается с ненулевым кодом при ошибках
    assert "WARNING: ThreadSanitizer: data race" in stderr
    races = parse_report(stderr)
    assert len(races) == 1
    assert races[0].location.kind == "global"
    assert races[0].location.name == "counter"


def test_run_passes_args_and_captures_only_stderr(tmp_path):
    src = tmp_path / "noop.c"
    src.write_text("int main(void) { return 0; }\n")
    binary = compile_demo(source=str(src), out_dir=str(tmp_path / "out"))
    rc, stderr = run_tsan_binary(binary, [])
    assert rc == 0
    assert stderr == ""
```

- [ ] **Step 2: Запустить — падение импорта**

Run: `.venv/bin/python -m pytest tests/test_runner.py -v`
Expected: FAIL `ModuleNotFoundError: No module named 'tsan_animation.runner'` (или SKIP, если clang внезапно недоступен — тогда STOP и разобраться)

- [ ] **Step 3: Реализовать runner.py**

`tsan_animation/runner.py`:
```python
"""Запуск бинарников под ThreadSanitizer и компиляция демо-примера."""
from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path

TSAN_OPTIONS = "exitcode=66:symbolize=1"

DEMO_SOURCE = Path(__file__).resolve().parent.parent / "examples" / "race_demo.c"


def run_tsan_binary(bin_path: str, args: list[str] | None = None,
                    timeout: float = 60.0) -> tuple[int, str]:
    """Запускает TSan-бинарник, возвращает (код возврата, stderr)."""
    env = dict(os.environ, TSAN_OPTIONS=TSAN_OPTIONS)
    try:
        proc = subprocess.run(
            [bin_path, *(args or [])], env=env, capture_output=True,
            text=True, timeout=timeout,
        )
        return proc.returncode, proc.stderr
    except subprocess.TimeoutExpired as exc:
        stderr = exc.stderr or ""
        if isinstance(stderr, bytes):
            stderr = stderr.decode(errors="replace")
        return 124, stderr


def compile_demo(source: str | None = None, out_dir: str | None = None) -> str:
    """Компилирует пример с -fsanitize=thread. Возвращает путь к бинарнику."""
    src = Path(source) if source else DEMO_SOURCE
    out_path = Path(out_dir) if out_dir else Path(tempfile.mkdtemp(prefix="tsananim-"))
    out_path.mkdir(parents=True, exist_ok=True)
    binary = out_path / "race_demo"
    subprocess.run(
        ["clang", "-fsanitize=thread", "-g", "-o", str(binary), str(src)],
        check=True, capture_output=True, text=True,
    )
    return str(binary)
```

- [ ] **Step 4: Прогнать тесты**

Run: `.venv/bin/python -m pytest tests/test_runner.py -v`
Expected: `2 passed` (компиляция + реальный прогон TSan ~2–5 с)

- [ ] **Step 5: Коммит**

```bash
git add tsan_animation/runner.py tests/test_runner.py && git commit -m "feat: runner — запуск TSan-бинарников и компиляция демо

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>"
```

---

### Task 6: reconstruct.py — реконструкция механики детектирования

**Files:**
- Create: `tsan_animation/reconstruct.py`
- Test: `tests/test_reconstruct.py`

**Interfaces:**
- Consumes: `RaceReport`, `Access` (Task 2)
- Produces (использует Task 9):
  - `ShadowCell(tid: str, epoch: int, rw: str)`
  - `MechStep(kind: str, access: Access | None = None, shadow: ShadowCell | None = None, clock: dict[str, int] | None = None, ordered: bool | None = None, verdict: str | None = None)`; `kind ∈ {"access_prev","shadow_write","access_cur","clock_check","verdict"}`
  - `reconstruct_mechanism(report: RaceReport, prev_epoch: int = 5) -> list[MechStep]` — всегда 5 шагов указанного порядка; на шаге `clock_check`: `clock = {метка_потока_previous: 0}`, `ordered=False`, `access=report.current`

- [ ] **Step 1: Тест реконструкции**

`tests/test_reconstruct.py`:
```python
from pathlib import Path

from tsan_animation.parser import parse_report
from tsan_animation.reconstruct import reconstruct_mechanism

FIXTURES = Path(__file__).parent / "fixtures"


def golden_report():
    return parse_report((FIXTURES / "golden_apple_clang.log").read_text())[0]


def test_steps_sequence():
    steps = reconstruct_mechanism(golden_report())
    assert [s.kind for s in steps] == [
        "access_prev", "shadow_write", "access_cur", "clock_check", "verdict",
    ]


def test_shadow_and_clock_semantics():
    r = golden_report()
    steps = reconstruct_mechanism(r, prev_epoch=7)
    sw = steps[1].shadow
    assert sw.tid == r.previous.thread_label  # в shadow — предыдущий доступ
    assert sw.epoch == 7
    assert sw.rw == ("W" if r.previous.kind == "write" else "R")
    cc = steps[3]
    assert cc.clock == {r.previous.thread_label: 0}
    assert cc.ordered is False          # 7 > 0 → не упорядочен
    assert cc.access is r.current       # часы показываем потока текущего доступа
    assert steps[4].verdict == "RACE"
    assert steps[0].access is r.previous
    assert steps[2].access is r.current
```

- [ ] **Step 2: Запустить — падение импорта**

Run: `.venv/bin/python -m pytest tests/test_reconstruct.py -v`
Expected: FAIL `ModuleNotFoundError: No module named 'tsan_animation.reconstruct'`

- [ ] **Step 3: Реализовать reconstruct.py**

`tsan_animation/reconstruct.py`:
```python
"""Реконструкция механики детектирования для визуализации (эпохи иллюстративны)."""
from __future__ import annotations

from dataclasses import dataclass

from .model import Access, RaceReport


@dataclass(frozen=True)
class ShadowCell:
    tid: str   # "T1"
    epoch: int  # например 5
    rw: str     # "W" | "R"


@dataclass(frozen=True)
class MechStep:
    kind: str  # access_prev | shadow_write | access_cur | clock_check | verdict
    access: Access | None = None
    shadow: ShadowCell | None = None
    clock: dict[str, int] | None = None
    ordered: bool | None = None
    verdict: str | None = None


def reconstruct_mechanism(report: RaceReport, prev_epoch: int = 5) -> list[MechStep]:
    """Строит шаги: предыдущий доступ → запись shadow → текущий доступ →
    проверка часов → вердикт. Эпохи иллюстративны (в логе их нет)."""
    shadow = ShadowCell(
        tid=report.previous.thread_label,
        epoch=prev_epoch,
        rw="W" if report.previous.kind == "write" else "R",
    )
    return [
        MechStep(kind="access_prev", access=report.previous),
        MechStep(kind="shadow_write", shadow=shadow),
        MechStep(kind="access_cur", access=report.current),
        MechStep(
            kind="clock_check", shadow=shadow, access=report.current,
            clock={report.previous.thread_label: 0},
            ordered=prev_epoch <= 0,
        ),
        MechStep(kind="verdict", verdict="RACE"),
    ]
```

- [ ] **Step 4: Прогнать тесты**

Run: `.venv/bin/python -m pytest tests/test_reconstruct.py -v`
Expected: `2 passed`

- [ ] **Step 5: Коммит**

```bash
git add tsan_animation/reconstruct.py tests/test_reconstruct.py && git commit -m "feat: реконструкция механики детектирования (shadow + часы + вердикт)

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>"
```

---

### Task 7: theme.py и entities.py — визуальные примитивы

**Files:**
- Create: `tsan_animation/theme.py`, `tsan_animation/entities.py`
- Test: `tests/test_entities.py`

**Interfaces:**
- Consumes: `thread_color` из theme
- Produces (используют Tasks 8–10):
  - `theme.thread_color(label: str) -> ManimColor`; константа `theme.RACE_RED`
  - `entities.thread_lane(label: str, subtitle: str = "") -> VGroup`
  - `entities.memory_cell(name: str, addr: str) -> VGroup`
  - `entities.shadow_entry(tid: str | None, epoch: int | None, rw: str | None) -> VGroup`
  - `entities.clock_bar(title: str, entries: dict[str, int]) -> VGroup`
  - `entities.report_panel(lines: list[str]) -> VGroup`
  - `entities.code_panel(lines: list[str], highlight: str = "") -> VGroup`

- [ ] **Step 1: Тесты фабрик**

`tests/test_entities.py`:
```python
from manim import GREY_B

from tsan_animation.entities import (
    clock_bar,
    code_panel,
    memory_cell,
    report_panel,
    shadow_entry,
    thread_lane,
)
from tsan_animation.theme import PALETTE, thread_color


def test_thread_color_mapping():
    assert thread_color("T1") == PALETTE[0]
    assert thread_color("T2") == PALETTE[1]
    assert thread_color("T7") == PALETTE[(7 - 1) % len(PALETTE)]  # цикл
    assert thread_color("main") == GREY_B


def test_factories_build_visible_groups():
    lane = thread_lane("T1", "tid=123")
    cell = memory_cell("counter", "0x000104a88000")
    sh = shadow_entry("T1", 5, "W")
    empty = shadow_entry(None, None, None)
    bar = clock_bar("clock T2", {"T1": 0, "T2": 3})
    panel = report_panel(["WARNING: ThreadSanitizer: data race", "  #0 worker a.c:5"])
    code = code_panel(["x = x + 1;", "__tsan_write8(&x);"], highlight="__tsan_write8")
    for g in (lane, cell, sh, empty, bar, panel, code):
        assert g.width > 0 and g.height > 0
    assert empty.width > 0  # плейсхолдер «(—, —, —)» тоже видим
```

- [ ] **Step 2: Запустить — падение импорта**

Run: `.venv/bin/python -m pytest tests/test_entities.py -v`
Expected: FAIL `ModuleNotFoundError: No module named 'tsan_animation.theme'`

- [ ] **Step 3: Реализовать theme.py**

`tsan_animation/theme.py`:
```python
"""Палитра и стили анимации."""
from manim import (
    BLUE,
    GREY_B,
    GREEN,
    MAROON,
    ORANGE,
    PURPLE,
    RED,
    TEAL,
    ManimColor,
)

PALETTE = [BLUE, TEAL, GREEN, PURPLE, MAROON, ORANGE]
RACE_RED = RED
MAIN_COLOR = GREY_B


def thread_color(label: str) -> ManimColor:
    """Цвет потока по метке: T1..Tn — из палитры циклически, main — серый."""
    if label.startswith("T") and label[1:].isdigit():
        return PALETTE[(int(label[1:]) - 1) % len(PALETTE)]
    return MAIN_COLOR
```

- [ ] **Step 4: Реализовать entities.py**

`tsan_animation/entities.py`:
```python
"""Фабрики mobject-ов сущностей TSan (дорожки, ячейки, часы, панели)."""
from __future__ import annotations

from manim import (
    BLACK,
    GREY_A,
    GREY_B,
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


def thread_lane(label: str, subtitle: str = "") -> VGroup:
    rect = RoundedRectangle(width=2.4, height=0.7, corner_radius=0.12)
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


def report_panel(lines: list[str]) -> VGroup:
    texts = VGroup(
        *[Text(line, font_size=16) for line in lines],
    ).arrange(DOWN, aligned_edge=LEFT, buff=0.1)
    return _box(texts, BLACK, pad_w=0.55, pad_h=0.5)


def code_panel(lines: list[str], highlight: str = "") -> VGroup:
    texts = []
    for line in lines:
        if highlight and highlight in line:
            texts.append(Text(line, font_size=19, t2c={highlight: YELLOW}))
        else:
            texts.append(Text(line, font_size=19))
    body = VGroup(*texts).arrange(DOWN, aligned_edge=LEFT, buff=0.14)
    return _box(body, _PANEL_FILL)
```

- [ ] **Step 5: Прогнать тесты**

Run: `.venv/bin/python -m pytest tests/test_entities.py -v`
Expected: `2 passed`

- [ ] **Step 6: Коммит**

```bash
git add tsan_animation/theme.py tsan_animation/entities.py tests/test_entities.py && git commit -m "feat: тема и визуальные примитивы (дорожки, shadow-ячейки, часы, панели)

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>"
```

---

### Task 8: scenes/title.py — заставка и сводка

**Files:**
- Create: `tsan_animation/scenes/title.py`
- Test: `tests/test_scenes_title.py`

**Interfaces:**
- Consumes: `ReportMeta` (Task 2), `entities`, фикстура `render_scene` (Task 1)
- Produces (использует Task 11): `play_title(scene: Scene, meta: ReportMeta) -> None`, `play_summary(scene: Scene, meta: ReportMeta) -> None`

- [ ] **Step 1: Рендер-тесты**

`tests/test_scenes_title.py`:
```python
from pathlib import Path

from tsan_animation.model import ReportMeta
from tsan_animation.parser import parse_report
from tsan_animation.scenes.title import play_summary, play_title

FIXTURES = Path(__file__).parent / "fixtures"


def _meta():
    races = parse_report((FIXTURES / "two_races.log").read_text())
    return ReportMeta(source="two_races.log", races=races)


def test_title_renders(render_scene):
    def build(scene):
        play_title(scene, _meta())

    assert render_scene(build, name="title").exists()


def test_summary_renders(render_scene):
    def build(scene):
        play_summary(scene, _meta())

    assert render_scene(build, name="summary").exists()
```

- [ ] **Step 2: Запустить — падение импорта**

Run: `.venv/bin/python -m pytest tests/test_scenes_title.py -v`
Expected: FAIL `ModuleNotFoundError` (нет `tsan_animation.scenes.title`)

- [ ] **Step 3: Реализовать title.py**

`tsan_animation/scenes/title.py`:
```python
"""Заставка ролика и сводная таблица гонок."""
from __future__ import annotations

from manim import (
    DOWN,
    FadeIn,
    FadeOut,
    LaggedStart,
    RIGHT,
    Scene,
    Text,
    VGroup,
    Write,
    YELLOW,
)

from ..model import ReportMeta


def _fade_all(scene: Scene) -> None:
    scene.play(*[FadeOut(m) for m in scene.mobjects])
    scene.clear()


def play_title(scene: Scene, meta: ReportMeta) -> None:
    rows = [
        Text("ThreadSanitizer", font_size=48),
        Text("анимация отчёта", font_size=28),
        Text(f"источник: {meta.source}", font_size=22),
    ]
    if meta.pid is not None:
        rows.append(Text(f"pid: {meta.pid}", font_size=22))
    rows.append(Text(f"обнаружено гонок: {len(meta.races)}", font_size=26, color=YELLOW))
    group = VGroup(*rows).arrange(DOWN, buff=0.35).move_to(scene.camera.get_center())
    scene.play(Write(rows[0]))
    scene.play(*[FadeIn(r, shift=DOWN * 0.3) for r in rows[1:]])
    scene.wait(1.2)
    _fade_all(scene)


def _race_where(meta: ReportMeta, i: int) -> str:
    r = meta.races[i]
    if r.current.stack and r.current.stack[0].line is not None:
        f = r.current.stack[0]
        return f"{f.file}:{f.line}"
    return r.summary or "-"


def play_summary(scene: Scene, meta: ReportMeta) -> None:
    title = Text("Сводка гонок", font_size=34).to_edge(UP, buff=0.5)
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
    table.next_to(title, DOWN, buff=0.6)
    table.to_edge(RIGHT, buff=0.8)
    scene.play(Write(title))
    scene.play(LaggedStart(*[FadeIn(r, shift=RIGHT * 0.3) for r in rows], lag_ratio=0.25))
    scene.wait(2.0)
    _fade_all(scene)
```

- [ ] **Step 4: Прогнать тесты**

Run: `.venv/bin/python -m pytest tests/test_scenes_title.py -v`
Expected: `2 passed` (каждый рендер ~5–10 c)

- [ ] **Step 5: Коммит**

```bash
git add tsan_animation/scenes/title.py tests/test_scenes_title.py && git commit -m "feat: сцены заставки и сводки гонок

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>"
```

---

### Task 9: scenes/race.py — динамическая сцена гонки

**Files:**
- Create: `tsan_animation/scenes/race.py`
- Test: `tests/test_scenes_race.py`

**Interfaces:**
- Consumes: `RaceReport` (Task 2), `reconstruct_mechanism` (Task 6), `entities` (Task 7), `thread_color`/`RACE_RED` (Task 7), `render_scene`
- Produces (использует Task 11): `play_race(scene: Scene, report: RaceReport, index: int, total: int) -> None`

- [ ] **Step 1: Рендер-тест (золотая гонка и heap-гонка)**

`tests/test_scenes_race.py`:
```python
from pathlib import Path

from tsan_animation.parser import parse_report
from tsan_animation.scenes.race import play_race

FIXTURES = Path(__file__).parent / "fixtures"


def test_race_scene_renders_golden(render_scene):
    report = parse_report((FIXTURES / "golden_apple_clang.log").read_text())[0]

    def build(scene):
        play_race(scene, report, index=1, total=1)

    assert render_scene(build, name="race_golden").exists()


def test_race_scene_renders_heap(render_scene):
    report = parse_report((FIXTURES / "race_heap.log").read_text())[0]

    def build(scene):
        play_race(scene, report, index=1, total=2)

    assert render_scene(build, name="race_heap").exists()
```

- [ ] **Step 2: Запустить — падение импорта**

Run: `.venv/bin/python -m pytest tests/test_scenes_race.py -v`
Expected: FAIL `ModuleNotFoundError` (нет `tsan_animation.scenes.race`)

- [ ] **Step 3: Реализовать race.py**

`tsan_animation/scenes/race.py`:
```python
"""Динамическая сцена одной гонки (строится из RaceReport)."""
from __future__ import annotations

from manim import (
    DOWN,
    FadeIn,
    FadeOut,
    Flash,
    Indicate,
    LEFT,
    ORIGIN,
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
    ITALIC,
)

from ..entities import clock_bar, memory_cell, report_panel, shadow_entry, thread_lane
from ..model import Access, RaceReport
from ..reconstruct import reconstruct_mechanism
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


def play_race(scene: Scene, report: RaceReport, index: int, total: int) -> None:
    header = Text(
        f"Гонка {index}/{total}: {report.location.describe()}",
        font_size=30,
    ).to_edge(UP, buff=0.3)
    scene.play(Write(header))

    # --- дорожки потоков: main + все из отчёта + участники доступов ---
    labels: list[str] = []
    for lbl in (
        ["main"]
        + [report.previous.thread_label, report.current.thread_label]
        + [t.label for t in report.threads]
    ):
        if lbl not in labels:
            labels.append(lbl)
    lanes: dict[str, VGroup] = {}
    lane_group = VGroup()
    for lbl in labels:
        info = next((t for t in report.threads if t.label == lbl), None)
        sub = f"tid={info.tid}" if info and info.tid else ("создатель" if lbl == "main" else "")
        lane = thread_lane(lbl, sub)
        lanes[lbl] = lane
        lane_group.add(lane)
    lane_group.arrange(DOWN, buff=0.5).to_edge(LEFT, buff=0.6).shift(DOWN * 0.8)
    note = Text(
        "потоки и стеки — из реального отчёта TSan; механика ниже — иллюстрация",
        font_size=16, slant=ITALIC,
    ).next_to(lane_group, DOWN, buff=0.25)
    scene.play(*[Create(l) for l in lane_group], Write(note))

    # --- ячейка памяти и 4 shadow-ячейки ---
    cell = memory_cell(report.location.name or report.location.addr, report.location.addr)
    cell.next_to(lane_group, RIGHT, buff=1.4)
    shadow_title = Text("shadow (4 ячейки на 8 байт)", font_size=18)
    cells = VGroup(*[shadow_entry(None, None, None) for _ in range(4)]).arrange(RIGHT, buff=0.12)
    shadow = VGroup(shadow_title, cells).arrange(DOWN, buff=0.2)
    shadow.next_to(cell, DOWN, buff=0.8)
    scene.play(FadeIn(cell), FadeIn(shadow))
    scene.wait(0.4)

    # --- механика по шагам реконструкции ---
    bar = cmp_text = verdict = None
    for st in reconstruct_mechanism(report):
        if st.kind == "access_prev":
            acc = st.access
            arrow = Arrow(
                lanes[acc.thread_label].get_right(), cell.get_left(),
                color=thread_color(acc.thread_label), buff=0.08,
            )
            lbl = Text(f"{acc.kind}×{acc.size} @ {_short_loc(acc)}", font_size=18)
            lbl.next_to(arrow, UP, buff=0.05)
            scene.play(Create(arrow), Write(lbl))
        elif st.kind == "shadow_write":
            new_cell = shadow_entry(st.shadow.tid, st.shadow.epoch, st.shadow.rw)
            scene.play(ReplacementTransform(cells[0], new_cell))
            cells[0].become(new_cell)
        elif st.kind == "access_cur":
            acc = st.access
            arrow = Arrow(
                lanes[acc.thread_label].get_right(), cell.get_left() + DOWN * 0.15,
                color=thread_color(acc.thread_label), buff=0.08,
            )
            lbl = Text(f"{acc.kind}×{acc.size} @ {_short_loc(acc)}", font_size=18)
            lbl.next_to(arrow, DOWN, buff=0.05)
            scene.play(Create(arrow), Write(lbl), Indicate(cell, color=YELLOW))
        elif st.kind == "clock_check":
            bar = clock_bar(
                f"clock {st.access.thread_label}", st.clock,
            ).to_corner(DOWN + LEFT, buff=0.5)
            cmp_text = Text(
                f"E={st.shadow.epoch} > clock[{st.shadow.tid}]=0"
                f" → не упорядочен (нет happens-before)",
                font_size=20, color=YELLOW,
            ).next_to(bar, RIGHT, buff=0.4)
            scene.play(FadeIn(bar), Write(cmp_text))
        elif st.kind == "verdict":
            verdict = Text("DATA RACE", font_size=44, color=RACE_RED)
            verdict.next_to(cell, UP, buff=0.4)
            scene.play(Write(verdict), Flash(verdict.get_center(), color=RACE_RED))
        scene.wait(0.4)

    # --- реальный текст отчёта ---
    panel = report_panel(_report_lines(report)).to_corner(UP + RIGHT, buff=0.7)
    scene.play(FadeIn(panel, shift=RIGHT * 0.3))
    scene.wait(2.0)
    _fade_all(scene)
```

- [ ] **Step 4: Прогнать тесты**

Run: `.venv/bin/python -m pytest tests/test_scenes_race.py -v`
Expected: `2 passed` (каждый рендер ~10–20 c)

Если в кадре что-то перекрывается (panel наезжает на header) — поправить `buff` у `to_corner(UP + RIGHT, ...)`; структурно код не менять.

- [ ] **Step 5: Коммит**

```bash
git add tsan_animation/scenes/race.py tests/test_scenes_race.py && git commit -m "feat: динамическая сцена гонки из RaceReport (дорожки, доступы, shadow, часы, отчёт)

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>"
```

---

### Task 10: scenes/intro.py — обучающий пролог

**Files:**
- Create: `tsan_animation/scenes/intro.py`
- Test: `tests/test_scenes_intro.py`

**Interfaces:**
- Consumes: `entities` (Task 7), `RACE_RED` (Task 7), `render_scene`
- Produces (использует Task 11): `play_intro(scene: Scene) -> None` — все 3 части подряд

- [ ] **Step 1: Рендер-тест**

`tests/test_scenes_intro.py`:
```python
from tsan_animation.scenes.intro import play_intro


def test_intro_renders(render_scene):
    def build(scene):
        play_intro(scene)

    assert render_scene(build, name="intro").exists()
```

- [ ] **Step 2: Запустить — падение импорта**

Run: `.venv/bin/python -m pytest tests/test_scenes_intro.py -v`
Expected: FAIL `ModuleNotFoundError`

- [ ] **Step 3: Реализовать intro.py**

`tsan_animation/scenes/intro.py`:
```python
"""Обучающий пролог: инструментация → shadow memory → векторные часы."""
from __future__ import annotations

from manim import (
    BLACK,
    DOWN,
    FadeIn,
    FadeOut,
    GrowArrow,
    GREEN_E,
    ITALIC,
    LEFT,
    RIGHT,
    ReplacementTransform,
    RoundedRectangle,
    Scene,
    Text,
    UP,
    VGroup,
    WHITE,
    Write,
    Arrow,
    Create,
    YELLOW,
)

from ..entities import clock_bar, code_panel, shadow_entry
from ..theme import RACE_RED

_MEM_FILL = "#22303f"


def _fade_all(scene: Scene) -> None:
    scene.play(*[FadeOut(m) for m in scene.mobjects])
    scene.clear()


def play_intro(scene: Scene) -> None:
    _instrumentation(scene)
    _shadow(scene)
    _clocks(scene)


def _instrumentation(scene: Scene) -> None:
    title = Text("1. Инструментация", font_size=30).to_edge(UP, buff=0.4)
    src = code_panel([
        "int x = 0;",
        "",
        "T1: x = x + 1;    T2: x = x + 1;",
    ]).to_edge(LEFT, buff=0.7).shift(DOWN * 0.6)
    arrow = Arrow(
        src.get_right() + RIGHT * 0.35, src.get_right() + RIGHT * 2.5, stroke_width=5,
    )
    clang = Text("clang\n-fsanitize=thread", font_size=17).next_to(arrow, UP, buff=0.1)
    dst = code_panel([
        "x = x + 1;",
        "__tsan_write8(&x);   // вставлено",
        "__tsan_func_exit();",
    ], highlight="__tsan_write8").to_edge(RIGHT, buff=0.7).shift(DOWN * 0.6)
    cap = Text(
        "перед каждым доступом к памяти — вызов runtime TSan",
        font_size=20,
    ).to_edge(DOWN, buff=0.5)
    scene.play(Write(title), FadeIn(src))
    scene.wait(0.8)
    scene.play(GrowArrow(arrow), Write(clang))
    scene.wait(0.5)
    scene.play(FadeIn(dst, shift=RIGHT * 0.4), Write(cap))
    scene.wait(1.6)
    _fade_all(scene)


def _shadow(scene: Scene) -> None:
    title = Text("2. Теневая память (shadow memory)", font_size=30).to_edge(UP, buff=0.4)
    rect = RoundedRectangle(width=3.6, height=1.1, corner_radius=0.1)
    rect.set_stroke(WHITE, 2).set_fill(_MEM_FILL, 0.9)
    app = VGroup(rect, Text("app: 8 байт (x)", font_size=20).move_to(rect)).shift(UP * 1.2)
    cells = VGroup(
        *[shadow_entry(None, None, None) for _ in range(4)],
    ).arrange(RIGHT, buff=0.2)
    arrow = Arrow(app.get_bottom() + DOWN * 0.15, cells.get_top() + UP * 0.15, stroke_width=4)
    caps = VGroup(
        Text("1 гранул (8 байт) → 4 shadow-ячейки", font_size=20),
        Text("ячейка = (TID, E, R/W): кто, в какую эпоху, чем", font_size=19),
    ).arrange(DOWN, buff=0.2).to_edge(DOWN, buff=0.5)
    cells.next_to(arrow, DOWN, buff=0.3)
    example = shadow_entry("T1", 5, "W").next_to(cells, RIGHT, buff=0.7)
    expl = Text("«T1 писал в эпоху 5»", font_size=18, slant=ITALIC).next_to(example, DOWN, buff=0.2)
    scene.play(Write(title), FadeIn(app))
    scene.play(GrowArrow(arrow))
    scene.play(FadeIn(cells), Write(caps))
    scene.wait(0.8)
    scene.play(FadeIn(example), Write(expl))
    scene.wait(1.6)
    _fade_all(scene)


def _clocks(scene: Scene) -> None:
    title = Text("3. Векторные часы и happens-before", font_size=30).to_edge(UP, buff=0.4)
    rule = Text(
        "доступ упорядочен (старый) ⇔ E ≤ clock[TID]", font_size=22,
    ).next_to(title, DOWN, buff=0.3)
    c1 = clock_bar("clock T1", {"T1": 5, "T2": 0}).shift(LEFT * 3.8 + DOWN * 0.9)
    m0 = clock_bar("mutex m", {"T1": 0, "T2": 0}).shift(UP * 0.3)
    c2 = clock_bar("clock T2", {"T1": 0, "T2": 3}).shift(RIGHT * 3.8 + DOWN * 0.9)
    a1 = Arrow(c1.get_top() + UP * 0.2, m0.get_left() + LEFT * 0.1, stroke_width=4)
    a2 = Arrow(m0.get_right() + RIGHT * 0.1, c2.get_top() + UP * 0.2, stroke_width=4)
    l1 = Text("unlock(m): release", font_size=17).next_to(a1, UP, buff=0.05)
    l2 = Text("lock(m): acquire", font_size=17).next_to(a2, UP, buff=0.05)
    ok = Text(
        "после acquire: clock T2[T1] = 5 → запись T1 «видна» → гонки нет",
        font_size=19, color=GREEN_E,
    ).to_edge(DOWN, buff=0.95)
    race = Text(
        "без lock: clock T2[T1] = 0, а E = 5 > 0 → DATA RACE",
        font_size=20, color=RACE_RED,
    ).to_edge(DOWN, buff=0.4)
    scene.play(Write(title), Write(rule))
    scene.play(Create(c1), Create(m0), Create(c2))
    scene.wait(0.6)
    scene.play(GrowArrow(a1), Write(l1))
    m1 = clock_bar("mutex m", {"T1": 5, "T2": 0}).move_to(m0)
    scene.play(ReplacementTransform(m0, m1))
    scene.play(GrowArrow(a2), Write(l2))
    c2b = clock_bar("clock T2", {"T1": 5, "T2": 4}).move_to(c2)
    scene.play(ReplacementTransform(c2, c2b))
    scene.play(Write(ok))
    scene.wait(1.0)
    scene.play(Write(race))
    scene.wait(1.8)
    _fade_all(scene)
```

- [ ] **Step 4: Прогнать тест**

Run: `.venv/bin/python -m pytest tests/test_scenes_intro.py -v`
Expected: `1 passed` (~15–25 c)

- [ ] **Step 5: Коммит**

```bash
git add tsan_animation/scenes/intro.py tests/test_scenes_intro.py && git commit -m "feat: обучающий пролог (инструментация, shadow, векторные часы)

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>"
```

---

### Task 11: scenes/movie.py, cli.py — сборка фильма и CLI

**Files:**
- Create: `tsan_animation/scenes/movie.py`, `tsan_animation/cli.py`, `tsan_animation/__main__.py`
- Test: `tests/test_cli.py`

**Interfaces:**
- Consumes: `play_title`/`play_summary` (Task 8), `play_race` (Task 9), `play_intro` (Task 10), `parse_report` (Task 3), `run_tsan_binary`/`compile_demo` (Task 5), `ReportMeta` (Task 2)
- Produces:
  - `movie.MovieScene(meta: ReportMeta, with_intro: bool = False, max_races: int | None = None, **kwargs)` — класс сцены, `construct()` проигрывает [intro?] → title → гонки (первые `max_races`) → summary
  - `movie.render_movie(meta: ReportMeta, with_intro: bool = False, max_races: int | None = None, quality: str = "qm", out: str | None = None, media_root: str = ".") -> Path` — рендерит через `tempconfig`, копирует в `out`, возвращает финальный путь
  - `cli.build_parser() -> argparse.ArgumentParser`, `cli.main(argv: list[str] | None = None) -> int`
  - `python -m tsan_animation` → `__main__.py`
  - Флаги: `--log FILE | --run BIN | --demo` (взаимоисключающие), `--intro`, `--max-races N`, `-q {ql,qm}` (по умолчанию `qm`), `-o OUT` (по умолчанию `tsan_report.mp4`), `run_args` (хвост после `--`)

- [ ] **Step 1: Тесты CLI**

`tests/test_cli.py`:
```python
import shutil
from pathlib import Path

import pytest

from tsan_animation.cli import main

FIXTURES = Path(__file__).parent / "fixtures"


def test_log_mode_renders_mp4(tmp_path):
    out = tmp_path / "out.mp4"
    rc = main([
        "--log", str(FIXTURES / "two_races.log"),
        "-q", "ql", "-o", str(out),
        "--max-races", "1",
    ])
    assert rc == 0
    assert out.exists() and out.stat().st_size > 10_000


def test_log_no_races_exits_1(tmp_path):
    rc = main([
        "--log", str(FIXTURES / "no_races.log"),
        "-q", "ql", "-o", str(tmp_path / "x.mp4"),
    ])
    assert rc == 1  # гонок нет — вежливая ошибка


def test_mutually_exclusive_sources(capsys):
    with pytest.raises(SystemExit):
        main(["--log", "a.log", "--demo"])


@pytest.mark.skipif(shutil.which("clang") is None, reason="clang недоступен")
def test_demo_mode_e2e(tmp_path):
    out = tmp_path / "demo.mp4"
    rc = main(["--demo", "-q", "ql", "-o", str(out)])
    assert rc == 0
    assert out.exists() and out.stat().st_size > 10_000
```

- [ ] **Step 2: Запустить — падение импорта**

Run: `.venv/bin/python -m pytest tests/test_cli.py -v`
Expected: FAIL `ModuleNotFoundError: No module named 'tsan_animation.cli'`

- [ ] **Step 3: Реализовать movie.py**

`tsan_animation/scenes/movie.py`:
```python
"""Сборка всех частей в один ролик и программный рендер."""
from __future__ import annotations

import shutil
from pathlib import Path

from manim import Scene, tempconfig

from ..model import ReportMeta
from .intro import play_intro
from .race import play_race
from .title import play_summary, play_title

_QUALITY = {"ql": "low_quality", "qm": "medium_quality"}


class MovieScene(Scene):
    def __init__(
        self,
        meta: ReportMeta,
        with_intro: bool = False,
        max_races: int | None = None,
        **kwargs,
    ):
        super().__init__(**kwargs)
        self.meta = meta
        self.with_intro = with_intro
        races = meta.races if max_races is None else meta.races[:max_races]
        self.races = races

    def construct(self) -> None:
        if self.with_intro:
            play_intro(self)
        play_title(self, self.meta)
        total = len(self.races)
        for i, report in enumerate(self.races, 1):
            play_race(self, report, index=i, total=total)
        play_summary(self, self.meta)


def render_movie(
    meta: ReportMeta,
    with_intro: bool = False,
    max_races: int | None = None,
    quality: str = "qm",
    out: str | None = None,
    media_root: str = ".",
) -> Path:
    """Рендерит ролик; при out — копирует результат туда и возвращает его путь."""
    with tempconfig(
        {
            "quality": _QUALITY[quality],
            "preview": False,
            "media_dir": media_root,
            "disable_caching": True,
            "output_file": "tsan_movie",
        }
    ):
        scene = MovieScene(meta=meta, with_intro=with_intro, max_races=max_races)
        scene.render()
        mp4 = Path(scene.renderer.file_writer.movie_file_path)
    if out:
        shutil.copyfile(mp4, out)
        return Path(out)
    return mp4
```

- [ ] **Step 4: Реализовать cli.py и __main__.py**

`tsan_animation/cli.py`:
```python
"""CLI: tsan_animation — анимация отчётов ThreadSanitizer."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .model import ReportMeta
from .parser import parse_report
from .runner import compile_demo, run_tsan_binary
from .scenes.movie import render_movie


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="tsan_animation",
        description="Анимация гонок данных из отчётов ThreadSanitizer (manim).",
    )
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--log", metavar="FILE", help="готовый stderr-лог TSan")
    src.add_argument("--run", metavar="BIN", help="запустить TSan-бинарник")
    src.add_argument("--demo", action="store_true",
                     help="скомпилировать и прогнать examples/race_demo.c")
    p.add_argument("run_args", nargs=argparse.REMAINDER, default=[],
                   help=argparse.SUPPRESS)  # аргументы после '--' для --run
    p.add_argument("--intro", action="store_true",
                   help="добавить обучающий пролог (~90 c)")
    p.add_argument("--max-races", type=int, default=None, metavar="N",
                   help="анимировать только первые N гонок")
    p.add_argument("-q", choices=["ql", "qm"], default="qm",
                   help="качество: ql=480p15 (черновик), qm=720p60 (финал)")
    p.add_argument("-o", "--output", default="tsan_report.mp4", metavar="OUT",
                   help="итоговый MP4 (по умолчанию tsan_report.mp4)")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.log:
        source = Path(args.log).name
        text = Path(args.log).read_text()
    elif args.run:
        source = Path(args.run).name
        _, text = run_tsan_binary(args.run, args.run_args)
    else:  # --demo
        source = "race_demo.c"
        binary = compile_demo()
        _, text = run_tsan_binary(binary)

    races = parse_report(text)
    if not races:
        print("Гонок не найдено — нечего анимировать.", file=sys.stderr)
        return 1

    meta = ReportMeta(source=source, races=races)
    print(f"Источник: {source}; найдено гонок: {len(races)}; рендер ({args.quality})…")
    out = render_movie(
        meta, with_intro=args.intro, max_races=args.max_races,
        quality=args.quality, out=args.output,
    )
    print(f"Готово: {out}")
    return 0
```

`tsan_animation/__main__.py`:
```python
import sys

from .cli import main

sys.exit(main())
```

- [ ] **Step 5: Прогнать все тесты**

Run: `.venv/bin/python -m pytest -v`
Expected: все PASS (CLI-рендеры добавят ~30–60 c; `test_demo_mode_e2e` ~20–40 c)

- [ ] **Step 6: Ручная проверка CLI из терминала**

Run: `.venv/bin/python -m tsan_animation --demo --intro -q ql -o /tmp/demo_check.mp4 && ls -la /tmp/demo_check.mp4`
Expected: `Готово: /tmp/demo_check.mp4`, файл > 100 КБ; открыть глазами (open /tmp/demo_check.mp4)

- [ ] **Step 7: Коммит**

```bash
git add tsan_animation/scenes/movie.py tsan_animation/cli.py tsan_animation/__main__.py tests/test_cli.py && git commit -m "feat: сборка фильма MovieScene + CLI (--log/--run/--demo/--intro/--max-races)

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>"
```

---

### Task 12: README и финальный рендер

**Files:**
- Create: `README.md`
- Modify: ничего в коде (только документация и артефакт рендера, не в git)

**Interfaces:**
- Consumes: готовый инструмент (Task 11)
- Produces: README; финальный MP4 `race_report.mp4` (в корне, gitignored) для проверки

- [ ] **Step 1: Написать README.md**

`README.md`:
```markdown
# tsan_animation — анимация отчётов ThreadSanitizer

Строит видео-анимацию (MP4) гонок данных **по реальным результатам работы
ThreadSanitizer**: дорожки потоков, конфликтующие доступы со стеками из
отчёта, механика детектирования (shadow memory, векторные часы) и текст
WARNING. Учебный проект по реверс-инжинирингу (TSan v2, happens-before).

## Установка

```bash
python3.14 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

Нужен `ffmpeg` в PATH (`brew install ffmpeg`). Для режимов `--run`/`--demo` —
clang с `-fsanitize=thread` (на macOS: `clang -fsanitize=thread` работает).

## Использование

```bash
# по готовому логу (снятым на любой машине, например на Linux):
.venv/bin/python -m tsan_animation --log race.log --intro -q qm -o race.mp4

# прогнать свой TSan-бинарник (аргументы после --):
.venv/bin/python -m tsan_animation --run ./my_bench -- -n 4

# встроенное демо: компилирует examples/race_demo.c и анимирует его гонку
.venv/bin/python -m tsan_animation --demo
```

Флаги: `--intro` (обучающий пролог ~90 c), `--max-races N`, `-q ql|qm`
(черновик/финал), `-o OUT.mp4` (по умолчанию `tsan_report.mp4`).

Как снять лог на другой машине:

```bash
clang -fsanitize=thread -g -o prog prog.c   # или gcc
./prog 2>race.log                            # гонки пишутся в stderr
```

## Что показывает анимация

1. **Заставка** — источник, pid, число гонок.
2. **Для каждой гонки** — дорожки потоков (создание из отчёта), оба
   конфликтующих доступа (`файл:строка` из стеков), теневая память
   (4 ячейки `(TID, E, R/W)` на 8 байт), проверка `E ≤ clock[TID]`,
   вердикт DATA RACE и реальный текст WARNING со стеками.
3. **Сводка** — таблица всех гонок.

## Разработка

```bash
.venv/bin/python -m pytest -v   # все тесты, включая рендер-смоуки
```

Структура: `parser.py`/`runner.py`/`reconstruct.py` — логика без manim;
`entities.py`/`scenes/` — визуализация; `cli.py` — связка.
```

- [ ] **Step 2: Финальный рендер qm**

Run: `.venv/bin/python -m tsan_animation --demo --intro -q qm -o race_report.mp4 && ls -la race_report.mp4`
Expected: `Готово: race_report.mp4`, размер в единицы–десятки МБ; открыть (`open race_report.mp4`) и глазами проверить: пролог → заставка → одна гонка (counter, T1/T2) → сводка. Длительность ≈ 3–4 мин.

- [ ] **Step 3: Полный прогон тестов**

Run: `.venv/bin/python -m pytest -v`
Expected: все PASS, ни одного skip (кроме машин без clang)

- [ ] **Step 4: Коммит**

```bash
git add README.md && git commit -m "docs: README — установка, использование, снятие лога, структура

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>"
```

---

## Self-Review (выполнен при написании)

1. **Покрытие спеки:** CLI-флаги (§2) — Task 11; формат входа/парсер (§3) — Tasks 3–4; сущности (§4) — Task 7 + сцены; основной ролик (§5.1) — Tasks 8, 9, 11; пролог (§5.2) — Task 10; сборка в один MP4 (§6) — Task 11 (`MovieScene`); окружение (§7) — Task 1; тесты (§8) — Tasks 3–5, 11 + рендер-смоуки; README (§6) — Task 12. Пропусков нет.
2. **Плейсхолдеры:** код приведён полностью для каждого шага; «поправить buff при наложении» в Task 9 — осознанная инструкция по визуальной доводке, не заглушка.
3. **Типы/имена:** `parse_report(text)->list[RaceReport]`, `reconstruct_mechanism(report, prev_epoch=5)->list[MechStep]`, `play_race(scene, report, index, total)`, `render_movie(meta, with_intro, max_races, quality, out, media_root)` — едины во всех задачах.
