# tsan_animation — анимация гонки данных ThreadSanitizer

Рендерит ДВА простейших обучающих ролика по двум настоящим примерам из
`examples/`: «Пример 1» — два потока без защиты ломают общий счётчик
(настоящий вывод программы и настоящий WARNING TSan), «Пример 2» — тот же
счётчик под мьютексом (всё сходится, TSan молчит). Учебный проект по
реверс-инжинирингу ThreadSanitizer.

## Установка

```bash
python3.14 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

Нужны `ffmpeg` в PATH (`brew install ffmpeg`) и `clang` с
`-fsanitize=thread` (на macOS входит в Xcode CLT).

## Запуск

```bash
.venv/bin/python main.py
```

Скрипт сам соберёт оба примера с `-fsanitize=thread` и отрендерит ДВА
ролика (720p, по ~минуте каждый):

- **`race_demo.mp4`** — «Как ThreadSanitizer ловит гонки данных» по
  официальной документации (wiki ThreadSanitizerAlgorithm): настоящий код
  `examples/race_demo.c`, и четыре шага детектирования — ШАГ 1
  инструментация (что clang вставил: `__tsan_func_entry`,
  `__tsan_read4`/`__tsan_write4`, `__tsan_func_exit`), ШАГ 2 shadow word
  (`TID | часы | IsWrite | size | offset`), ШАГ 3 state machine
  (`not HappensBefore` → `ReportRace`), ШАГ 4 event trace → настоящий
  WARNING со стеками обоих доступов. Итог: **TSan ПОЙМАЛ**.
- **`no_race_demo.mp4`** — «Пример 2: то же самое, но с мьютексом
  (замком)». Мьютекс пускает потоки по очереди, вывод ровно
  `counter=200000`, TSan молчит. Итог: **ЧИСТО**.

Имена файлов — константы `OUT_RACE` / `OUT_NO_RACE` в `main.py`.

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

## Разработка

```bash
.venv/bin/python -m pytest -v   # парсер, runner, движок, смоуки, аудит пересечений
```

Структура: `parser.py`/`runner.py` — логика без manim; `layout.py` —
подписи/подгонка ширины/проверка коллизий; `entities.py`/`scenes/` —
визуализация (движок `walkthrough.py` + два сюжета); `main.py` — вход.
Раскладка кадров проверяется автоматическим тестом на пересечения.
Спеки и планы — в `docs/superpowers/`.
