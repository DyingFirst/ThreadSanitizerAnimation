# Дизайн: ролик 1 «Как TSan ловит гонки» — по официальной документации

Дата: 2026-11-12. Статус: одобрен пользователем.

## Контекст

Задание требует опоры на официальную документацию. Ролик 1 перестраивается
ЦЕЛИКОМ вокруг пошаговой логики ThreadSanitizer из wiki
«ThreadSanitizerAlgorithm» (github.com/google/sanitizers/wiki/ThreadSanitizerAlgorithm)
+ clang.llvm.org/docs/ThreadSanitizer.html: показываем code-сниппеты того,
что добавляется в код для ловли race condition. «Даунские» части (построчный
разбор worker и мультик-симуляция) ужаты до короткой вводной. 4 шага с
псевдокодом (выбор пользователя); ролик 2 не трогаем; сигнатура
`play_race_movie(scene, run)` не меняется.

## Источник — выдержки из документации (wiki ThreadSanitizerAlgorithm)

- Instrumentation: «Memory accesses are simply prepended with a function
  call like `__tsan_read4(addr)`»; function entry/exit инструментируются
  `__tsan_func_entry(caller_pc)` / `__tsan_func_exit`; `__tsan_init`
  вставляется перед всеми инициализаторами.
- Shadow State: каждые выровненные 8 байт памяти → N shadow-слов; shadow
  word — 64 бита: TID (16) | скалярные часы (42) | IsWrite (1) | size (2) |
  offset (3); адрес тени вычисляется прямым маппингом.
- State Machine: на каждый доступ — инкремент часов потока, создание нового
  shadow word, перебор старых shadow-слов; разные потоки + НЕ
  HappensBefore(old, new) → `ReportRace`; новое слово пишется в пустой
  слот или вместо happens-before-предшественника, иначе вытесняет случайное.
- Event Trace: `LogEvent(tid, pc)` пишет каждое событие доступа в большой
  thread-local кольцевой буфер — поэтому TSan восстанавливает стеки
  ПРЕДЫДУЩИХ доступов для отчёта.

## Сюжет (7 экранов, ~2 мин)

0. **Титул.** «Как ThreadSanitizer ловит гонки данных» + сноска мелко
   (GREY_A): «по официальной документации:
   github.com/google/sanitizers/wiki/ThreadSanitizerAlgorithm» + «пример
   настоящий: examples/race_demo.c».
1. **Пример (ужато).** (а) Панель кода worker (реальные строки), подсветка
   `counter++` → «counter++ — прочитать → +1 → записать»; ниже/рядом панель
   main с подсветкой двух `pthread_create` → «два потока одновременно».
   (б) Дорожки T1/T2 → ячейка counter, обе стрелки сразу → «оба лезут к
   counter без очереди. Если это гонка — TSan обязан её поймать. Как?».
2. **ШАГ 1 — Инструментация.** Сниппет-панель (что clang вставил в worker,
   псевдо-до/после слева «наш код» / справа «после clang»):
   слева `counter++;`; справа:
   `__tsan_func_entry(caller_pc);` / `__tsan_read4(&counter);` /
   `counter = counter + 1;` / `__tsan_write4(&counter);` /
   `__tsan_func_exit();` — вызовы `__tsan_*` ORANGE. Стрелка + чип
   `clang -fsanitize=thread`. Подписи: «дока: каждый доступ просто
   обрамляется вызовом вида `__tsan_read4(addr)`» → «`func_entry/exit` —
   чтобы знать стек; `__tsan_init` выполняется до main».
3. **ШАГ 2 — Shadow Word.** Карточка-таблица полей (report_panel):
   «8 байт памяти → N shadow-слов» и строки `TID | часы | IsWrite | size |
   offset`. Наш случай: после `write4` от T1 появляется карточка слова
   `(T1, 5, W, 4, 0)` + подпись «запись T1 запомнена в ТЕНИ: прямой
   маппинг адреса — без поиска».
4. **ШАГ 3 — State Machine.** Слева панель псевдокода (упрощённо дословно
   из вики, python-стиль), построчная подсветка цветом строки:
   `new = {tid, clock, is_write, size, offset}` /
   `for old in shadow_state:` / `    if пусто: store(new)` /
   `    if same_region(old, new) and not same_thread` /
   `       and not HappensBefore(old, new):` /
   `        ReportRace(old, new)   # ГОНКА`.
   Справа карточки `old = (T1, 5, W)` и `new = (T2, 6, R)`; красный
   вердикт «5 > 0 → ReportRace!» + подпись «часы T2 не видели запись T1 —
   happens-before нет».
5. **ШАГ 4 — Event Trace → WARNING.** Подпись: «LogEvent пишет КАЖДЫЙ
   доступ в кольцевой буфер — TSan помнит стек ПРОШЛОГО доступа»; панель с
   настоящим WARNING из прогона (из `run.races[0]`): заголовок WARNING,
   оба доступа (`Write … by T2` / `Previous write … by T1`) и место
   `race_demo.c:7`.
6. **ИТОГ.** result_screen: «Инструментация → тень → часы = WARNING» +
   настоящий `counter=…` (вместо 200000) + «TSan ПОЙМАЛ».

## Реализация

- `tsan_animation/scenes/simple_race.py`: `play_race_movie(scene, run)`
  переписывается целиком (сигнатура и хелперы `counter_line`/
  `warning_line`-семейство сохраняются/расширяются: добавляется
  `report_lines(run) -> list[str]` — строки WARNING-панели из
  `run.races[0]`); приватные хелперы по экранам (`_intro_example`,
  `_step_instrumentation`, `_step_shadow_word`, `_step_state_machine`,
  `_step_event_trace`). Используются только готовые примитивы
  (`code_panel` с построчной подсветкой через `CodeWalkthrough`,
  `report_panel`, `thread_lane`, `memory_cell`, `big_caption`,
  `result_screen`, `fade_all`); чип clang/стрелки — inline.
- Тесты (`tests/test_scenes_simple.py`): `test_race_movie_how_caught`
  переписывается под новые иголки: «КакThreadSanitizerловит», ссылка на
  вики (`ThreadSanitizerAlgorithm`), «ШАГ1»…«ШАГ4»,
  `__tsan_func_entry(caller_pc);`, `__tsan_read4(&counter);`,
  `__tsan_write4(&counter);`, `__tsan_func_exit();`, `ReportRace`,
  `HappensBefore`, `(T1,5,W,4,0)`, «5>0», `counter=`, «WARNING:
  ThreadSanitizer:datarace», «TSanПОЙМАЛ». Смоук и аудит — без изменений
  (та же функция), аудитом контролируются новые экраны.
- `README.md`: описание ролика 1 в «Запуск» и «Что видно в роликах»
  переписывается (дока-логика, 4 шага, ссылка на wiki).

## Приёмка

1. `.venv/bin/python -m pytest -q` — все зелёные; аудит ролика 1 зелёный.
2. `.venv/bin/python main.py` — `race_demo.mp4` ~100–130 с; ролик 2 без
   изменений.
3. Контент-тест: все иголки фазы в mobject-текстах.
4. Фактическая точность по доке: имена колбэков, поля shadow word, порядок
   проверки state machine, формулировка ReportRace — сверены ревью по
   выдержкам этой спеки.

## Не-цели

- Ролик 2 не трогаем.
- Полный (не упрощённый) псевдокод `UpdateOneShadowState` и fast/slow path
  — только упоминание не даём, не показываем (упрощение оговорено в кадре
  не требуется: сниппет помечен как «упрощённо по документации»).
- Движок `walkthrough.py` не расширяется.
