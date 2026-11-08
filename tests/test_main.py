"""Оркестрация main.py: демо → парсинг → рендер (компоненты замоканы)."""
from pathlib import Path

import main
from tsan_animation.parser import parse_report

FIXTURES = Path(__file__).parent / "fixtures"


def test_main_renders_demo(monkeypatch, tmp_path, capsys):
    log = (FIXTURES / "golden_apple_clang.log").read_text()
    monkeypatch.setattr(main, "compile_demo", lambda: "/tmp/demo")
    monkeypatch.setattr(main, "run_tsan_binary", lambda b: (66, log))
    rendered = {}

    def fake_render(meta, out=None):
        rendered["meta"], rendered["out"] = meta, out
        return tmp_path / "out.mp4"

    monkeypatch.setattr(main, "render_movie", fake_render)
    assert main.main() == 0
    assert rendered["out"] == "tsan_report.mp4"
    assert len(rendered["meta"].races) == 1
    assert "Найдено гонок: 1" in capsys.readouterr().out


def test_main_no_races(monkeypatch, capsys):
    monkeypatch.setattr(main, "compile_demo", lambda: "/tmp/demo")
    monkeypatch.setattr(main, "run_tsan_binary", lambda b: (0, ""))
    assert main.main() == 1
    assert "Гонок не найдено" in capsys.readouterr().err
