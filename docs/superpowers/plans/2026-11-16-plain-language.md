# Ролики без специфичных слов — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** убрать специфичные слова документации из подписей/заголовков/карточек/псевдокода обоих роликов, заменив простыми объяснениями; настоящий код `__tsan_*` и настоящий WARNING не трогаем; тест получает негативные иголки (жаргон запрещён).

**Architecture:** точечные текстовые замены в `simple_race.py` (17 замен), `simple_safe.py` (2 замены), переписанные иголки `test_race_movie_how_caught` + негативные проверки + новый `test_safe_movie_plain_language`, README-описания. Структура экранов, тайминги, данные — без изменений.

**Tech Stack:** Python 3.14, manim CE, pytest. Новых зависимостей нет.

## Global Constraints

- Интерпретатор `.venv/bin/python` (корень `/Users/dyingfirst/projects/polytech/reverse/ThreadSanitizer`). Тесты `.venv/bin/python -m pytest -v`.
- Настоящий код (`__tsan_func_entry(caller_pc);` и др.) и настоящий WARNING — БЕЗ изменений.
- Подписи меняются только по правилу `FadeOut(старой), Write(новой)` в одном play (замен — только текст, структура play не меняется).
- Запрещённые слова в текстах сцены (негативные иголки, нормализация без пробелов): `Shadow`, `shadow`, `StateMachine`, `HappensBefore`, `ReportRace`, `EventTrace`, `инструментаци`, `мьютекс`, `IsWrite`, `TID`, `маппинг`, `кольцевой`, `happens-before`, `стек`. Для ролика 2: `мьютекс` (латинское `mutex` в настоящем коде примера — разрешено).
- Коммит-месседжи в стиле репо + `Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>`.
- Спека: `docs/superpowers/specs/2026-11-16-plain-language-design.md`.

---

### Task 1: Дежаргонизация сцен + тесты

**Files:**
- Modify: `tsan_animation/scenes/simple_race.py`, `tsan_animation/scenes/simple_safe.py`
- Test: `tests/test_scenes_simple.py`

**Interfaces:**
- Consumes/Produces: сигнатуры не меняются (`play_race_movie(scene, run)`, `play_safe_movie(scene, run)`, `counter_line`, `warning_line`, `report_lines`); смоук/аудит/main не трогаются.

- [ ] **Step 1: Rewrite the failing tests**

1a. В `tests/test_scenes_simple.py` заменить `test_race_movie_how_caught` целиком на:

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
        "ШАГ1:Чтоclangвставил",
        "ШАГ2:Тенькаждойячейки—дневник",
        "ШАГ3:Проверкаприкаждомкасании",
        "ШАГ4:Дневниксобытий",
        "__tsan_func_entry(caller_pc);",
        "__tsan_read4(&counter);",
        "__tsan_write4(&counter);",
        "__tsan_func_exit();",
        "номерпотока|меткавремени|читалилиписал|размер|гдеименно",
        "укаждых8байтпамяти—своятень",
        "T1,метка5,писал,4байта",
        "старое:T1,метка5,писал",
        "сейчас:T2,метка6,читал",
        "метка5>увидено0",
        "НЕВИДЕЛстарый",
        "T2невиделзаписьT1—касанияодновременны",
        "КАЖДОЕкасаниепамятивдневник",
        "строкикодаОБОИХкасаний",
        "WARNING:ThreadSanitizer:datarace",
        "вместо200000",
        "TSanПОЙМАЛ",
        "вставленныепроверки→тень",
    ]:
        assert needle in joined, f"в ролике нет строки: {needle!r}"
    for forbidden in [
        "Shadow", "shadow", "StateMachine", "HappensBefore", "ReportRace",
        "EventTrace", "инструментаци", "мьютекс", "IsWrite", "TID",
        "маппинг", "кольцевой", "happens-before", "стек",
    ]:
        assert forbidden not in joined, f"в ролике остался жаргон: {forbidden!r}"
```

1b. Добавить в конец `tests/test_scenes_simple.py`:

```python
def test_safe_movie_plain_language():
    scene = _TextSnap()
    play_safe_movie(scene, _safe_run())
    joined = "".join(scene.texts)
    assert "сзамком" in joined
    assert "мьютекс" not in joined
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv/bin/python -m pytest tests/test_scenes_simple.py::test_race_movie_how_caught tests/test_scenes_simple.py::test_safe_movie_plain_language -v`
Expected: FAIL — позитивные иголки новых формулировок отсутствуют («ШАГ1:Чтоclangвставил»), негативные находят старый жаргон (`ReportRace` и др.).

- [ ] **Step 3: Apply replacements to `simple_race.py`**

Каждая замена — точная правка строки (Edit old → new):

1. `"ШАГ 1: Инструментация — что clang вставил в код", font_size=30,` → `"ШАГ 1: Что clang вставил в код", font_size=30,`
2. `cap = big_caption("дока: каждый доступ просто обрамляется вызовом вида __tsan_read4(addr)")` → `cap = big_caption("перед каждым чтением и записью clang вставил вызов-проверку")`
3. `cap2 = big_caption("func_entry/exit — чтобы знать стек; __tsan_init — до main")` → `cap2 = big_caption("метки входа/выхода — чтобы показать, из какой строки кода")`
4. `"ШАГ 2: Shadow Word — тень каждой ячейки", font_size=30,` → `"ШАГ 2: Тень каждой ячейки — дневник «кто трогал последним»", font_size=30,`
5. Блок `fields = report_panel([...])` — строки списка заменить на:

```python
        [
            "Тень (64 бита):  номер потока | метка времени | читал или писал | размер | где именно",
            "у каждых 8 байт памяти — своя тень; адрес тени вычисляется мгновенно",
        ],
```

6. `["(T1, 5, W, 4, 0)"], font_size=24,` → `["T1, метка 5, писал, 4 байта"], font_size=24,`
7. `cap = big_caption("после write4 от T1: запись запомнена в ТЕНИ — кто, когда, чем")` → `cap = big_caption("T1 записал counter — тень запомнила: кто, когда, чем")`
8. `"ШАГ 3: State Machine — проверка на каждый доступ (упрощённо по документации)",` → `"ШАГ 3: Проверка при каждом касании памяти (упрощённо)",`
9. Список строк `CodeWalkthrough([...])` в `_step_state_machine` заменить на:

```python
    code = CodeWalkthrough([
        "новый доступ: сейчас — T2, метка 6, читал",
        "для каждой старой записи в тени:",
        "    если место пустое → записать и запомнить",
        "    если те же байты и другой поток:",
        "        если новый НЕ ВИДЕЛ старый:",
        "            ГОНКА — нашёл!",
    ])
```

10. `for i in (0, 1, 4, 5, 6):` → `for i in (0, 1, 3, 4, 5):`
11. `old_c = report_panel(["old = (T1, 5, W)"], font_size=24)` → `old_c = report_panel(["старое: T1, метка 5, писал"], font_size=24)`
12. `new_c = report_panel(["new = (T2, 6, R)"], font_size=24)` → `new_c = report_panel(["сейчас: T2, метка 6, читал"], font_size=24)`
13. `"5 > 0  →  ReportRace!", font_size=26, color=RACE_RED,` → `"метка 5 > увидено 0 → ГОНКА!", font_size=26, color=RACE_RED,`
14. `cap = big_caption("часы T2 не видели запись T1 — happens-before нет")` → `cap = big_caption("T2 не видел запись T1 — касания одновременны")`
15. `"ШАГ 4: Event Trace — откуда стеки в отчёте", font_size=30,` → `"ШАГ 4: Дневник событий — откуда в отчёте строки кода", font_size=30,`
16. `"LogEvent пишет каждый доступ в кольцевой буфер",` → `"TSan записывает КАЖДОЕ касание памяти в дневник",`
17. `cap = big_caption("настоящий WARNING из нашего прогона: стеки ОБОИХ доступов")` → `cap = big_caption("настоящий WARNING из нашего прогона: строки кода ОБОИХ касаний")`
18. `"инструментация → тень → часы = WARNING",` → `"вставленные проверки → тень → «кто кого видел» = WARNING",`

- [ ] **Step 4: Apply replacements to `simple_safe.py`**

1. `"""Ролик 2: тот же счётчик, но с мьютексом (examples/no_race_demo.c)."""` → `"""Ролик 2: тот же счётчик, но с замком (examples/no_race_demo.c)."""`
2. `"Пример 2: то же самое, но с мьютексом (замком)", font_size=34,` → `"Пример 2: то же самое, но с замком", font_size=34,`

- [ ] **Step 5: Run tests to verify pass**

Run: `.venv/bin/python -m pytest tests/test_scenes_simple.py tests/test_anim_audit.py -v`
Expected: PASS — контент-тест (позитив + негатив), safe-plain-тест, смоуки, аудит. Если позитивная иголка не совпала из-за нормализации — сверить точный текст в сцене и в иголке, исправить иголку (не текст сцены). Если аудит красный (новые строки шире) — чинить только координатами/шрифтом, задокументировать.

- [ ] **Step 6: Full suite + Commit**

Run: `.venv/bin/python -m pytest -q` → все зелёные.

```bash
git add tsan_animation/scenes/simple_race.py tsan_animation/scenes/simple_safe.py tests/test_scenes_simple.py
git commit -m "feat!: ролики без специфичных слов — простые объяснения логики TSan (негативные иголки на жаргон)

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>"
```

---

### Task 2: README + приёмка

**Files:**
- Modify: `README.md`

**Interfaces:**
- Consumes: Task 1.

- [ ] **Step 1: Update README**

1a. Строку 6 (`счётчик под мьютексом (всё сходится, TSan молчит). Учебный проект по`) заменить на: `счётчик под замком (всё сходится, TSan молчит). Учебный проект по`.

1b. Буллет про `race_demo.mp4` в «## Запуск» (от `- **`race_demo.mp4`**` до строки с `**TSan ПОЙМАЛ**.` включительно) заменить на:

```markdown
- **`race_demo.mp4`** — «Как ThreadSanitizer ловит гонки данных»: настоящий
  код `examples/race_demo.c` и четыре шага простыми словами — ШАГ 1 что
  clang вставил в код (`__tsan_func_entry`, `__tsan_read4`/
  `__tsan_write4`, `__tsan_func_exit`), ШАГ 2 тень каждой ячейки —
  дневник «кто трогал последним», ШАГ 3 проверка при каждом касании
  памяти («новый не видел старый» → ГОНКА), ШАГ 4 дневник событий →
  настоящий WARNING со строками кода обоих касаний. Итог: **TSan
  ПОЙМАЛ**.
```

1c. Буллет про `no_race_demo.mp4` заменить на:

```markdown
- **`no_race_demo.mp4`** — «Пример 2: то же самое, но с замком». Замок
  пускает потоки по очереди (`lock`/`unlock`), вывод ровно
  `counter=200000`, TSan молчит. Итог: **ЧИСТО**.
```

1d. Секцию «## Что видно в роликах» привести к виду:

```markdown
## Что видно в роликах

**Ролик 1** — «Как ThreadSanitizer ловит гонки данных» (логика изучена по
официальной документации, объяснения — простыми словами):

1. **Титул** с ссылкой на wiki ThreadSanitizerAlgorithm.
2. **Пример** — настоящий код `race_demo.c` (worker + два
   `pthread_create`) и дорожки T1/T2 → counter без очереди.
3. **ШАГ 1: Что clang вставил в код** — сниппет «до/после clang»: перед
   каждым чтением и записью вставляется вызов-проверка, метки входа/выхода
   показывают, из какой строки кода.
4. **ШАГ 2: Тень каждой ячейки** — дневник «кто трогал последним»: номер
   потока, метка времени, читал или писал, размер. Наша запись: «T1,
   метка 5, писал, 4 байта».
5. **ШАГ 3: Проверка при каждом касании памяти** — простой псевдокод:
   те же байты, другой поток и «новый НЕ ВИДЕЛ старый» → ГОНКА (метка
   5 > увидено 0).
6. **ШАГ 4: Дневник событий** — TSan записывает каждое касание, поэтому
   в WARNING есть строки кода обоих касаний.
7. **ИТОГ** — «TSan ПОЙМАЛ»: вставленные проверки → тень → «кто кого
   видел» = WARNING; настоящий `counter=…` вместо 200000.

**Ролик 2** — «то же самое, но с замком»: замок пускает потоки по
очереди (`lock`/`unlock`), вывод ровно `counter=200000`, TSan молчит.
Итог: **ЧИСТО**.
```

- [ ] **Step 2: Full suite**

Run: `.venv/bin/python -m pytest -q` → все зелёные.

- [ ] **Step 3: End-to-end**

Run: `.venv/bin/python main.py` (таймаут ≥600000 мс)
Expected: оба «Готово»; `race_demo.mp4` ~60–70 с, `no_race_demo.mp4` ~54 с. Зафиксировать длительности/размеры.

- [ ] **Step 4: Чистота README от жаргона**

Run: `grep -n "мьютекс\|Shadow\|State Machine\|Event Trace\|ReportRace\|HappensBefore\|happens\|инструментация" README.md`
Expected: пусто.

- [ ] **Step 5: Commit**

```bash
git add README.md
git commit -m "docs: README без специфичных слов — простые объяснения шагов TSan

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>"
```

---

## Self-Review (выполнен при написании)

- Покрытие спеки: словарь замен — все 18 позиций simple_race + 2 simple_safe (Task 1 Steps 3–4), негативные иголки обеих сцен (Step 1), README (Task 2), приёмка (тесты/e2e/жаргон-grep).
- Плейсхолдеров нет; каждая замена — точная пара old/new из текущих файлов (сверено чтением).
- Геометрия: новая карточка «T1, метка 5, писал, 4 байта» (~5.9 шириной) при `next_to(cell, RIGHT, buff=0.8)` от x=-0.4 — правый край ~6.3, в кадре; псевдокод-строки короче старых — панель уже, карточки x=3.6 с запасом; при проблемах Step 5 разрешает правку координат.
- Правило подписей не затронуто (меняются только тексты внутри существующих play).
