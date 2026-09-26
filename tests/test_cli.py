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


def test_run_args_leading_separator_stripped(capsys):
    from tsan_animation import cli
    seen = {}
    orig = cli.run_tsan_binary
    cli.run_tsan_binary = lambda bin_path, args=None, timeout=60.0: seen.update(
        args=args) or (0, "counter=1")
    try:
        rc = cli.main(["--run", "/bin/true", "--", "-n", "4"])
    finally:
        cli.run_tsan_binary = orig
    assert rc in (0, 1)
    assert seen["args"] == ["-n", "4"]


def test_missing_log_file_friendly_error(capsys):
    rc = main(["--log", "/no/such/file.log"])
    assert rc == 1
    assert "не найден" in capsys.readouterr().err
