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
