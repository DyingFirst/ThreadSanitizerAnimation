# Дизайн: анимация «для даунов» — два ролика по двум примерам

Дата: 2026-11-08. Статус: одобрен пользователем.

## Контекст

Цель снова изменилась: ролики должны понимать люди без подготовки («для
даунов»): построчная анимация **реального кода** из `examples/*.c`, простые
подписи без жаргона, пошаговые шаги и крупный ИТОГ, настоящий вывод
программы (`counter=…`) и настоящий WARNING TSan. Старое интро (механика
TSan: инструментация/shadow/vector clocks) и сцена гонки из отчёта
**удаляются** — полностью новый сюжет. `main.py` рендерит **два отдельных
MP4**: `race_demo.mp4` и `no_race_demo.mp4`.

Выбор пользователя: два отдельных файла; «для даунов» = всё из списка
(построчная анимация кода + простые подписи + шаги и ИТОГ + вывод
программы и WARNING); полностью новый сюжет; подход A — один движок,
две тонкие сцены.

## Сюжеты

### Ролик 1: `race_demo.mp4` — «Два потока ломают один счётчик»

1. **Титул.** «Пример 1: два потока, одна переменная — БЕЗ защиты»;
   подзаголовок: «код и гонка — настоящие, из examples/race_demo.c».
2. **Код worker** (реальные строки из файла, слева): построчная
   подсветка. У строки `counter++` — подпись-перевод крупно:
   «это ТРИ действия: прочитать → +1 → записать. Не одно!».
3. **Код main**: подсветка двух `pthread_create` → подпись «запустили
   ДВЕ копии worker ОДНОВРЕМЕННО».
4. **Исполнение**: дорожки T1/T2 слева, ячейка `counter = 5` справа.
   Шаги: T1 читает 5 → обе стрелки тянутся одновременно, ячейка мигает →
   «T2 прочитал ТО ЖЕ 5 — T1 ещё не записал!» → обе пишут 6 → «одно
   увеличение ПРОПАЛО» → «…и так 100 000 раз».
5. **Вывод программы**: плашка-терминал с настоящей строкой stdout из
   прогона (`counter=173521` и т.п.) + «должно быть 200 000 (2 × 100 000)».
6. **ИТОГ на весь экран**: «ИТОГ: ГОНКА (data race)» красным + настоящий
   `WARNING: ThreadSanitizer: data race … race_demo.c:7` (из parser) +
   «ThreadSanitizer нас ПОЙМАЛ».

### Ролик 2: `no_race_demo.mp4` — «Тот же счётчик, но с замком»

1. **Титул.** «Пример 2: то же самое, но с мьютексом (замком)».
2. **Код worker с мьютексом** (реальные строки): `lock` → «ЗАНЯЛ замок:
   теперь только я»; `counter++`; `unlock` → «ОСВОБОДИЛ: следующий,
   заходи».
3. **Исполнение**: над ячейкой плашка-замок «ЗАКРЫТ»; T1 работает;
   T2 подходит — замок красный «ЗАНЯТО — ждём»; T1 отпустил; T2 зашёл.
   Подпись: «по очереди = никто не теряется».
4. **Вывод**: `counter=200000` — «ровно столько, сколько должно».
5. **ИТОГ**: «ИТОГ: ЧИСТО. TSan молчит» зелёным + пустая плашка stderr
   «ни одной строки предупреждения».

## Модули

- **Новый `tsan_animation/scenes/walkthrough.py`** — движок:
  - `source_lines(path, start_marker, end_marker) -> list[str]` — вырезка
    строк реального файла (например, тело функции worker);
  - `CodeWalkthrough` — панель кода (по строкам, `layout.fit_text`),
    `highlight(i)` возвращает `SurroundingRectangle`-подсветку строки,
    `line_center(i)` для привязки стрелок;
  - `ExecSim` — дорожки T1/T2 (`entities.thread_lane`), ячейка
    (`entities.memory_cell` + значение), плашка-замок для ролика 2,
    мигание ячейки (`Indicate`);
  - `big_caption(text)` — крупная подпись-полоса внизу;
  - `result_screen(title, lines, color)` — ИТОГ на весь кадр.
- **Новые `scenes/simple_race.py` / `scenes/simple_safe.py`** — сценарии:
  шаги над движком, подписи, исход. Сигнатуры: `play_race_movie(scene,
  run: ExampleRun)` / `play_safe_movie(scene, run: ExampleRun)` — реальные
  данные (строка `counter=…` из stdout, WARNING из `races`) приходят
  параметром; `main.py` получает их из `runner.run_example`.
- **`scenes/movie.py`**: `render(build_scene, out) -> Path` (одна сцена,
  `QUALITY = "medium_quality"`); `MovieScene` удаляется.
- **`runner.py`**: `run_example(source: Path) -> ExampleRun` — frozen
  dataclass `ExampleRun(stdout: str, stderr: str, races: list[RaceReport])`;
  компилирует (`compile_demo`), запускает, парсит; `run_tsan_binary`
  возвращает `(rc, stdout, stderr)` (stdout нужен для `counter=…`).
- **`main.py`**: `OUT_RACE = "race_demo.mp4"`, `OUT_NO_RACE =
  "no_race_demo.mp4"`; рендерит оба ролика подряд; гонки не найдены в
  race-примере → rc 1 с прежним сообщением.

## Вырезается / остаётся

**Вырезается**: `scenes/intro.py`, `scenes/race.py`, `scenes/title.py`,
`reconstruct.py`, `entities.clock_bar`, тесты `test_scenes_intro.py`,
`test_scenes_race.py`, `test_scenes_title.py`, `test_reconstruct.py`,
`test_layout.py`, `test_movie.py`. Файлы примеров и фикстуры остаются.

**Остаётся**: `parser.py` (WARNING и стеки), `model.py`, `runner.py`,
`entities.py` (memory_cell, thread_lane, code_panel, report_panel),
`theme.py` (цвета потоков, RACE_RED), `layout.py` (fit_text/short_loc,
аудит коллизий), `conftest.py`, `tests/test_{parser,model,runner,entities,
textfit,smoke}.py`.

## Тесты

- Новые `tests/test_walkthrough.py`: `source_lines` вырезает функцию
  worker из обоих реальных файлов; подсветка `highlight(i)` не выходит
  за панель; `result_screen` в кадре (`layout.assert_in_frame`).
- Новые `tests/test_scenes_simple.py`: смоук-рендеры обеих сцен (ql) на
  детерминированных данных — `ExampleRun(stdout="counter=173521\n", …,
  races=parse_report(фикстура golden_apple_clang.log))` для ролика 1 и
  `ExampleRun("counter=200000\n", "", [])` для ролика 2 (clang не нужен).
- `tests/test_anim_audit.py` перестраивается: стаб-сцена гоняет
  `play_race_movie` / `play_safe_movie`, все пары mobject-ов без
  пересечений (`layout._hit`).
- `tests/test_main.py`: два ролика, ветка «гонок нет» сохраняется.
- `tests/test_runner.py`: `run_example` на race-примере даёт 1 гонку и
  непустой stdout с `counter=`; на no-race — 0 гонок и `counter=200000`.

## Приёмка

1. `.venv/bin/python -m pytest -q` — все зелёные.
2. `.venv/bin/python main.py` — два файла: `race_demo.mp4`,
   `no_race_demo.mp4` (каждый ≥1 МБ, длительность 40–90 с).
3. Кадровая проверка: построчная подсветка кода видна; в ролике 1
   присутствуют настоящий `counter=<число>` и строка `WARNING:
   ThreadSanitizer: data race`; в ролике 2 — ИТОГ «ЧИСТО» и
   `counter=200000`; наложений нет.
4. Аудит-тест пересечений для обеих сцен зелёный.

## Не-цели

- Терминология TSan (shadow memory, vector clocks) в ролики не
  возвращается.
- Сравнительная сцена «race vs no-race рядом» — нет.
- Пользовательские файлы и артефакты не трогаем.
