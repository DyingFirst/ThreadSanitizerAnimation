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
        return _race_run() if "no_race" not in str(source) else safe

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
