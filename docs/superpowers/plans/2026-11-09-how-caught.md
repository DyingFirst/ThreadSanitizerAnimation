# Фаза «Как TSan ПОЙМАЛ» в ролике 1 — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** в ролик 1 добавляется фаза «Как ThreadSanitizer ПОЙМАЛ эту гонку?» — три экрана-приёма (инструментация, тень, векторные часы) на нашем `counter`, между симуляцией и терминалом.

**Architecture:** приватный хелпер `_how_caught(scene)` в `simple_race.py` (три экрана, каждый целиком с `fade_all` между ними) из готовых примитивов (`code_panel`, `report_panel`, `shadow_entry`, `thread_lane`, `memory_cell`, `big_caption`); движок `walkthrough.py` не трогается. Тест — численная контент-проверка строк фазы; аудит пересечений накрывает фазу автоматически.

**Tech Stack:** Python 3.14, manim CE, pytest. Новых зависимостей нет.

## Global Constraints

- Интерпретатор `.venv/bin/python` (корень `/Users/dyingfirst/projects/polytech/reverse/ThreadSanitizer`). Тесты `.venv/bin/python -m pytest -v`.
- Тексты в кадре — простые, «для даунов»; числа механики условные, в кадре сноска «числа условные — механика настоящая».
- Подписи внизу меняются по правилу инкремента: `FadeOut(старой)` и `Write(новой)` в ОДНОМ play; НИКОГДА не гасить уже погашенную подпись (повторный FadeOut ре-добавляет mobject — грабли инкремента).
- Ролик 2 (`simple_safe.py`) не трогать.
- Коммит-месседжи в стиле репо + `Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>`.
- Спека: `docs/superpowers/specs/2026-11-09-how-caught-design.md`.

---

### Task 1: `_how_caught(scene)` + контент-тест

**Files:**
- Modify: `tsan_animation/scenes/simple_race.py` (импорты + функция `_how_caught` + один вызов в `play_race_movie`)
- Test: `tests/test_scenes_simple.py` (добавить стаб-снималку текстов и тест)

**Interfaces:**
- Consumes: `code_panel`, `report_panel`, `shadow_entry`, `thread_lane`, `memory_cell` (`entities`); `big_caption`, `fade_all` (`walkthrough`); `RACE_DEMO` (runner); `RACE_RED`, `thread_color` (`theme`); manim `Arrow/BLUE/GrowArrow/LEFT/RoundedRectangle`.
- Produces: `_how_caught(scene: Scene) -> None` — приватный хелпер `simple_race.py`; вставка вызова в `play_race_movie` между `fade_all` фазы симуляции и фазой терминала.

- [ ] **Step 1: Write the failing test**

Добавить в `tests/test_scenes_simple.py` (в конец файла):

```python
class _TextSnap:
    """Собирает тексты всех mobject-ов, попадающих на сцену (без рендера)."""

    def __init__(self):
        self.mobjects, self.texts = [], set()

    def play(self, *anims, **kw):
        for a in anims:
            m = getattr(a, "mobject", None)
            if m is not None and m not in self.mobjects:
                self.mobjects.append(m)
                for sub in m.get_family():
                    t = getattr(sub, "text", None)
                    if t:
                        self.texts.add(t.replace(" ", ""))

    def wait(self, *a, **kw):
        pass

    def clear(self):
        pass


def test_race_movie_how_caught():
    scene = _TextSnap()
    play_race_movie(scene, _race_run())
    joined = "".join(scene.texts)
    for needle in [
        "КакThreadSanitizerПОЙМАЛ",
        "триприёма",
        "ПРИЁМ1",
        "ПРИЁМ2",
        "ПРИЁМ3",
        "__tsan_read8(&counter);",
        "__tsan_write8(&counter);",
        "(T1,5,W)",
        "5>0",
        "НЕВИДЕЛзаписьT1",
        "happens-before",
        "числаусловные—механиканастоящая",
    ]:
        assert needle in joined, f"в ролике нет строки: {needle!r}"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_scenes_simple.py::test_race_movie_how_caught -v`
Expected: FAIL — «в ролике нет строки: 'КакThreadSanitizer ПОЙМАЛ'» (фазы ещё нет).

- [ ] **Step 3: Implement**

В `tsan_animation/scenes/simple_race.py`:

3a. Обновить импорты. Manim-импорт (первый блок `from manim import (...)`) — добавить `Arrow`, `BLUE`, `GrowArrow`, `LEFT`, `RoundedRectangle` к существующим (`DOWN, FadeIn, FadeOut, GREY_A, Indicate, ITALIC, ORANGE, ReplacementTransform, RIGHT, Scene, Text, UP, VGroup, Write, YELLOW`). Импорт entities заменить на:

```python
from ..entities import (
    code_panel,
    memory_cell,
    report_panel,
    shadow_entry,
    thread_lane,
)
```

Импорт theme заменить на:

```python
from ..theme import RACE_RED, thread_color
```

3b. Добавить функцию (перед `play_race_movie`):

```python
def _how_caught(scene: Scene) -> None:
    """Фаза «Как TSan ПОЙМАЛ»: три приёма на нашем counter."""
    # титул фазы
    head = Text(
        "Как ThreadSanitizer ПОЙМАЛ эту гонку?", font_size=38,
    ).to_edge(UP, buff=1.0)
    sub = Text("три приёма", font_size=26, color=GREY_A).next_to(head, DOWN, buff=0.3)
    scene.play(Write(head), FadeIn(sub))
    scene.wait(1.5)
    fade_all(scene)

    # ПРИЁМ 1: инструментация — код до/после
    before = code_panel(
        ["counter++;"], font_size=24,
    ).to_edge(LEFT, buff=0.8).shift(UP * 0.3)
    after = code_panel(
        [
            "__tsan_read8(&counter);",
            "counter = counter + 1;",
            "__tsan_write8(&counter);",
        ],
        highlight="__tsan_", hl_color=ORANGE, font_size=20,
    ).to_edge(RIGHT, buff=0.8).shift(UP * 0.3)
    arrow = Arrow(
        before.get_right() + RIGHT * 0.4, after.get_left() + LEFT * 0.4,
        stroke_width=5, buff=0.05,
    )
    chip_bg = RoundedRectangle(width=3.2, height=0.6, corner_radius=0.12)
    chip_bg.set_stroke(BLUE, 1.5).set_fill(BLUE, 0.3)
    chip = VGroup(
        chip_bg, Text("clang -fsanitize=thread", font_size=16).move_to(chip_bg),
    ).next_to(arrow, UP, buff=0.15)
    cap = big_caption("каждое чтение и запись теперь проходит через TSan")
    scene.play(
        FadeIn(before), FadeIn(after, shift=RIGHT * 0.3),
        GrowArrow(arrow), FadeIn(chip), Write(cap),
    )
    scene.wait(1.5)
    # подгонка-правило: гасим старую подпись в том же play, что пишет новую
    scene.play(
        FadeOut(cap),
        Write(big_caption("ПРИЁМ 1: clang сам вставил вызовы TSan в каждый доступ к памяти")),
    )
    scene.wait(1.8)
    fade_all(scene)

    # ПРИЁМ 2: тень (shadow memory)
    lane = thread_lane("T1").to_edge(LEFT, buff=0.9).shift(UP * 0.6)
    cell = memory_cell("counter", "int").move_to([0.6, 0.6, 0])
    shadow = shadow_entry("T1", 5, "W").next_to(cell, RIGHT, buff=0.7)
    shadow_label = Text(
        "ТЕНЬ counter", font_size=16, color=GREY_A,
    ).next_to(shadow, UP, buff=0.15)
    a1 = Arrow(
        lane.get_right(), cell.get_left(),
        buff=0.08, stroke_width=5, color=thread_color("T1"),
    )
    cap = big_caption("запись T1 попала в ТЕНЬ: кто трогал последним")
    scene.play(FadeIn(lane), FadeIn(cell), FadeIn(a1), Write(cap))
    scene.play(FadeIn(shadow, shift=RIGHT * 0.2), FadeIn(shadow_label))
    scene.wait(1.5)
    scene.play(
        FadeOut(cap),
        Write(big_caption("ТЕНЬ: поток T1, эпоха 5, запись — (T1, 5, W)")),
    )
    scene.wait(1.5)
    scene.play(
        FadeOut(scene.mobjects[-1]),
        Write(big_caption("T2 лезет к counter → сначала СМОТРИТ в тень")),
    )
    scene.wait(1.5)
    scene.play(
        FadeOut(scene.mobjects[-1]),
        Write(big_caption("ПРИЁМ 2: у каждой ячейки есть ТЕНЬ — карточка «кто трогал последним»")),
    )
    scene.wait(1.8)
    fade_all(scene)

    # ПРИЁМ 3: векторные часы — видел/не видел
    left = report_panel(
        ["запись T1:", "эпоха 5"], font_size=24,
    ).move_to([-3.6, 0.5, 0])
    right = report_panel(
        ["часы T2:", "T1 = 0 — ничего не видел"], font_size=24,
    ).move_to([3.6, 0.5, 0])
    verdict = Text(
        "5 > 0  →  T2 НЕ ВИДЕЛ запись T1", font_size=30, color=RACE_RED,
    ).next_to(VGroup(left, right), DOWN, buff=0.6)
    cap = big_caption("доступы не упорядочены (нет happens-before) → ГОНКА")
    scene.play(FadeIn(left), FadeIn(right), Write(cap))
    scene.play(Write(verdict))
    scene.wait(2.0)
    scene.play(
        FadeOut(cap),
        Write(big_caption("ПРИЁМ 3: часы каждого потока помнят, чьи записи он ВИДЕЛ")),
    )
    note = Text(
        "числа условные — механика настоящая",
        font_size=16, color=GREY_A, slant=ITALIC,
    ).to_edge(UP, buff=0.3)
    scene.play(FadeIn(note))
    scene.wait(1.5)
    fade_all(scene)
```

Примечание к `scene.mobjects[-1]`: в ветке ПРИЁМа 2 подписи не сохранены в переменные — берём последнюю добавленную (это ровно текущая подпись, т.к. `big_caption` пишется последним play-ом и ничего после него не добавлялось). Альтернатива без магии — сохранить в переменные `cap2`/`cap3` и гасить их по имени; сделай так, если читаемость важнее:

```python
    cap2 = big_caption("ТЕНЬ: поток T1, эпоха 5, запись — (T1, 5, W)")
    ...
    scene.play(FadeOut(cap), Write(cap2))
    ...
    cap3 = big_caption("T2 лезет к counter → сначала СМОТРИТ в тень")
    scene.play(FadeOut(cap2), Write(cap3))
    ...
    cap4 = big_caption("ПРИЁМ 2: у каждой ячейки есть ТЕНЬ — карточка «кто трогал последним»")
    scene.play(FadeOut(cap3), Write(cap4))
```

(вариант с переменными предпочтителен — используй его, а не `scene.mobjects[-1]`).

3c. Вставить вызов в `play_race_movie` — после `fade_all(scene)`, которым заканчивается фаза симуляции («…и так каждый заход, 100 000 раз»), и ПЕРЕД комментарием «# 5. Вывод программы»:

```python
    # 4b. Как TSan это поймал: три приёма
    _how_caught(scene)
```

- [ ] **Step 4: Run tests to verify pass**

Run: `.venv/bin/python -m pytest tests/test_scenes_simple.py tests/test_anim_audit.py -v`
Expected: PASS — контент-тест (фаза на месте), оба смоука, аудит обеих сцен (новые экраны без пересечений). Если аудит красный — реальное наложение: чинить минимально константами позиций, не ослабляя аудит.

- [ ] **Step 5: Full suite + Commit**

Run: `.venv/bin/python -m pytest -q` → все зелёные.

```bash
git add tsan_animation/scenes/simple_race.py tests/test_scenes_simple.py
git commit -m "feat: ролик 1 — фаза «Как TSan ПОЙМАЛ»: инструментация, тень, векторные часы

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>"
```

---

### Task 2: README + приёмка

**Files:**
- Modify: `README.md` (секция «Что видно в роликах»)

**Interfaces:**
- Consumes: Task 1.

- [ ] **Step 1: Update README**

Заменить в `README.md` секцию «## Что видно в роликах» (от заголовка до заголовка «## Разработка») на:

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
4. **Как TSan поймал** (только ролик 1) — три приёма детектирования:
   инструментация (clang вставил `__tsan_read8`/`__tsan_write8` в наш
   `counter++`), теневая память (карточка «кто трогал последним»:
   `(T1, 5, W)`), векторные часы (`5 > 0` — T2 не видел запись T1,
   нет happens-before → гонка).
5. **Вывод программы** — настоящий stdout прогона (`counter=…`).
6. **ИТОГ на весь экран** — «ГОНКА (data race)» с настоящим WARNING из
   TSan (результат трёх приёмов вместе) либо «ЧИСТО. TSan молчит».
```

- [ ] **Step 2: Full suite**

Run: `.venv/bin/python -m pytest -q`
Expected: все зелёные.

- [ ] **Step 3: End-to-end**

Run: `.venv/bin/python main.py` (таймаут ≥600000 мс)
Expected: оба «Готово»; `race_demo.mp4` — ~85–105 с (было ~56), ≥1 МБ;
`no_race_demo.mp4` — длительность прежняя (~54 с). Снять длительности
ffprobe и зафиксировать в отчёте.

- [ ] **Step 4: Commit**

```bash
git add README.md
git commit -m "docs: README — пункт «Как TSan поймал» (три приёма детектирования)

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>"
```

- [ ] **Step 5: Кадровая проверка (контроллер)**

Не задача исполнителя: контроллер извлекает кадры фазы (инструментация
до/после, тень, часы) и проверяет визуально/численно.

---

## Self-Review (выполнен при написании)

- Покрытие спеки: три экрана-приёма + вставка (Task 1 Step 3), контент-тест со всеми строками спеки (Step 1), аудит автоматически (Step 4), README-пункт (Task 2), приёмка по длительности/размерам (Task 2 Step 3).
- Плейсхолдеров нет; правило подписей (FadeOut+Write в одном play, без повторных FadeOut) отражено в коде и в Global Constraints.
- Сигнатуры: `_how_caught(scene) -> None`; используются только существующие примитивы entities/walkthrough/theme — их сигнатуры не меняются.
