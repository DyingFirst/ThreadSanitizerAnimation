# Дизайн: анимация отчётов ThreadSanitizer (data-driven)

**Дата:** 2026-09-26
**Статус:** v2, одобрен пользователем (v1 с фиксированным сценарием отклонена
в пользу анимации произвольных процессов по реальным отчётам TSan)
**Целевая среда:** Python 3.14.6 (Homebrew), macOS arm64, manim 0.21.0,
ffmpeg (Homebrew), Apple clang 21 с рабочим `-fsanitize=thread` (проверено)

## 1. Цель

Инструмент на Python, который **по реальным результатам работы
ThreadSanitizer** строит видео-анимацию (MP4) найденных гонок данных — для
любого процесса: берёт готовый лог TSan или сам прогоняет TSan-бинарник.
Визуализируются потоки, конфликтующие доступы, механизм детектирования
(shadow memory, векторные часы) и реальный текст отчёта со стеками.

Вторично (флаг `--intro`): короткий обучающий пролог о том, как устроен TSan.

## 2. Пайплайн и CLI

```
[TSan-бинарник] --run ──> stderr ─┐
                                  ├─> parser.py ─> RaceReport[] ─> scenes ─> MP4
[готовый race.log] --- --log ─────┘
```

Интерфейс (запуск: `python -m tsan_animation`):

- `--log FILE` — разобрать готовый текстовый отчёт TSan (основной режим;
  лог можно принести с любой машины, включая Linux).
- `--run BIN [-- ARG…]` — самому запустить бинарник, скомпилированный с
  `-fsanitize=thread`, с `TSAN_OPTIONS` (предсказуемый `exitcode`,
  включённая символизация стеков), захватить stderr и далее как `--log`.
- `--demo` — сам компилирует (`clang -fsanitize=thread`) и прогоняет
  `examples/race_demo.c`, затем анимирует результат. Проверка end-to-end.
- `--intro` — добавить обучающий пролог (~90 c).
- `--max-races N` — ограничить число анимируемых гонок (по умолчанию все;
  TSan сам дедуплицирует по уникальным местам).
- `-q ql|qm` — качество рендера: черновик 480p15 / финал 720p60.
- `-o OUT.mp4` — итоговый файл.

## 3. Формат входа (что парсим)

Текстовый отчёт TSan v2 в stderr. Реальный образец снят на целевой машине
(Apple clang 21) и используется как золотая фикстура. Из каждого блока
`================== … WARNING: ThreadSanitizer: data race … ==================`
извлекаем:

- `pid` процесса;
- **текущий доступ**: `(Read|Write) of size N at 0xADDR by thread T#|main thread`
  + стек `#K function file:line[:col] (module+offset)`;
- **предыдущий доступ**: строка `Previous (read|write) of size …` + стек;
- **location**: `Location is global 'name' at 0x…` | `Location is heap block
  of size N at 0x… allocated by thread T# at:` (+стек) | stack;
- **создание потоков**: `Thread T# (tid=…, running|finished) created by
  main thread|thread T# at:` + стек;
- `SUMMARY: …` (файл:строка и функция).

Модель (`model.py`, dataclass-ы): `RaceReport(pid, current: Access,
previous: Access, location: Location, threads: list[ThreadInfo], summary)`;
`Access(kind: R|W, size, addr, thread_label, stack: list[Frame])`;
`Frame(idx, func, file, line, module_off)`; `Location(kind: global|heap|stack,
name, addr, size, alloc_stack)`; `ThreadInfo(label, tid, state, creator, stack)`.

Парсер — stdlib (`re`), без внешних зависимостей. Нестандартные/непонятные
блоки пропускаются с предупреждением (parser никогда не падает на
несформленном логе; лог без гонок → вежливая ошибка «гонок не найдено»).

## 4. Сущности (изображаемые объекты)

| Сущность | Представление |
|----------|---------------|
| Потоки (T1, T2, …, main) | Цветные дорожки-таймлайны; подписи из отчёта (`thread T2`, `tid`) |
| Память (переменная/адрес) | Ячейка с именем из location (`counter @ 0x000104a88000`) |
| Доступ | Стрелка от дорожки потока к ячейке; иконка R/W; подпись `файл:строка` из стека |
| Shadow-ячейка | `(TID, E, R/W)` — «кто, в какую эпоху, чем трогал последним»; 4 ячейки на гранул |
| Векторные часы | Строка `clock[T1, T2, …]`; правило упорядоченности `E ≤ clock[TID]` |
| Отчёт | Панель с реальным текстом WARNING + стеками из лога |
| Сводка | Таблица всех гонок: location, доступы, потоки, файл:строка |

## 5. Сцены

### 5.1. Основной ролик (из данных отчёта)

1. **TitleScene** — имя программы/лога, pid, «обнаружено гонок: N».
2. **RaceScene(report)** — по одной на гонку:
   а. заголовок «Гонка i/N: `counter` (global) @ 0x000104a88000»;
   б. дорожки потоков: main создаёт T1, T2 (из creation-стеков), подписи tid;
   в. доступ 1 (previous): подсветка дорожки, стрелка к ячейке, стек file:line;
   г. shadow-механика: ячейка ← `(TID₁, E, W/R)`;
   д. доступ 2 (current) на другой дорожке: стрелка к той же ячейке;
   е. проверка: `E > clock[TID₁]` → доступ не упорядочен (happens-before
      нет) + конфликтная пара (минимум один W) ⇒ **RACE**;
   ж. панель реального отчёта: WARNING + стеки обоих доступов.
   Пункты в–е — концептуальная реконструкция (эпохи иллюстративны, в логе их
   нет); на экране честная подпись «механизм детектирования (иллюстрация)».
3. **SummaryScene** — таблица всех гонок + SUMMARY-строки из лога.

### 5.2. Обучающий пролог `--intro` (~90 c, 3 сцены)

1. **Инструментация** — исходник C → `clang -fsanitize=thread` → код с
   вызовами `__tsan_read8`/`__tsan_write8` перед доступами.
2. **Shadow memory** — 8-байтовый гранул app-памяти → 4 shadow-ячейки
   `(TID, E, R/W)`.
3. **Векторные часы и happens-before** — инкремент своей компоненты; правило
   `E ≤ clock[TID]`; мьютекс: release (`m.clock ← T.clock`) / acquire
   (`T.clock ← max`) делает доступы упорядоченными; без синхронизации — гонка.

### 5.3. Уровень упрощения (осознанный)

Битовая раскладка shadow-ячейки не анимируется; в реконструкции используются
иллюстративные эпохи; реальные данные (потоки, адреса, стеки, размеры) —
только из лога.

## 6. Архитектура

```
ThreadSanitizer/
├── README.md               # установка, примеры запуска, скриншот
├── requirements.txt        # manim==0.21.0, pytest
├── .gitignore              # .venv/, media/, __pycache__/, *.mp4
├── tsan_animation/
│   ├── __init__.py
│   ├── __main__.py         # python -m tsan_animation → cli.main()
│   ├── cli.py              # argparse, оркестрация пайплайна
│   ├── model.py            # dataclass-ы отчёта
│   ├── parser.py           # текстовый лог → RaceReport[] (stdlib re)
│   ├── runner.py           # subprocess: запуск TSan-бинарника, TSAN_OPTIONS
│   ├── reconstruct.py      # RaceReport → MechStep[] (шаги механики для сцены)
│   ├── theme.py            # палитра, шрифты
│   ├── entities.py         # фабрики mobject-ов: ThreadLane, MemoryCell,
│   │                       #   ShadowCell, VectorClockView, ReportPanel, …
│   └── scenes/
│       ├── __init__.py
│       ├── title.py        # TitleScene, SummaryScene
│       ├── intro.py        # 3 сцены пролога
│       └── race.py         # RaceScene(report) — динамическая
├── examples/
│   └── race_demo.c         # программа с гонкой для --demo
└── tests/
    ├── fixtures/           # золотой реальный лог + крафтовые варианты
    ├── test_parser.py
    ├── test_reconstruct.py
    └── test_cli.py         # --log на фикстуре → MP4 создан (формат ql)
```

Разделение: `parser/runner/model/reconstruct` — чистая логика без manim
(тестируется pytest-ом); `scenes/entities/theme` — только визуализация;
`cli` их связывает. Несколько сцен собираются в один ролик через
`manim` API (`scene.render()` в цикле + ffmpeg concat, либо один класс
`ReportMovie`, собирающий под-сцены — детали на усмотрение плана).

## 7. Окружение и сборка

- Venv: `python3.14 -m venv .venv`; `pip install -r requirements.txt`.
- Git: репозиторий уже инициализирован (`main`), спека и код коммитятся.
- Рендер: `-ql` для итераций, `-qm` для финала; вывод `media/videos/…`,
  итоговый файл копируется в путь из `-o` (по умолчанию `tsan_report.mp4`).
- Для `--demo`/`--run` нужен clang с TSan — на целевой macOS-машине есть;
  на машинах без него режим `--log` полностью самодостаточен.

## 8. Тестирование и критерии готовности

- `pytest` зелёный:
  - parser: золотой лог (реальный, с этой машины) → ровно 1 гонка, корректные
    доступы (W×W, size 4, адрес), `global 'counter'`, оба потока T1/T2 с
    tid, creation-стеки от main, SUMMARY-строка;
  - parser: крафтовые логи — heap-гонка (Location is heap block + alloc
    stack), гонка с участием main thread, Read×Write, лог без гонок →
    пустой список/внятная ошибка, мусорный лог → не падает;
  - reconstruct: из golden-гонки строится последовательность шагов с
    вердиктом RACE и корректными подписями потоков;
  - cli: `--log fixtures/golden.log -q ql` завершается успехом, MP4 создан.
- E2E на этой машине: `--demo` → бинарник скомпилирован, гонка поймана,
  MP4 отрендерен и открывается; содержимое сцены соответствует логу
  (потоки, адрес, имена переменных).
- Ручная прикидка длительности: ролик с одной гонкой ≈ 1,5–2 мин + пролог.

## 9. Риски и меры

- **Формат лога варьируется** (Linux/GCC vs Apple clang, heap vs global,
  symbolization on/off): парсер толерантен к непарсящимся блокам; фикстуры
  покрывают основные варианты; при отсутствии symbolization стеки показываются
  как `module+offset`.
- **Manim 0.21 на Python 3.14**: установка/импорт/кириллица проверены;
  полный рендер — первым делом плана (smoke-тест); откат — Python 3.11 без
  изменения кода.
- **Сборка нескольких Scene в один MP4**: выбран путь одного класса-фильма
  либо concat через ffmpeg — решается в плане имплементации; риск низкий.
- **Долгий рендер при многих гонках**: `--max-races` + `-ql` для итераций.
