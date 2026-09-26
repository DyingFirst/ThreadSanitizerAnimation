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
