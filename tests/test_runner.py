import shutil
import subprocess

import pytest

from tsan_animation.parser import parse_report
from tsan_animation.runner import compile_demo, run_tsan_binary

pytestmark = pytest.mark.skipif(shutil.which("clang") is None, reason="clang недоступен")


def test_compile_and_run_finds_race(tmp_path):
    binary = compile_demo(out_dir=str(tmp_path))
    assert binary.endswith("race_demo")
    rc, stderr = run_tsan_binary(binary)
    assert rc != 0  # TSan завершается с ненулевым кодом при ошибках
    assert "WARNING: ThreadSanitizer: data race" in stderr
    races = parse_report(stderr)
    assert len(races) == 1
    assert races[0].location.kind == "global"
    assert races[0].location.name == "counter"


def test_run_passes_args_and_captures_only_stderr(tmp_path):
    src = tmp_path / "noop.c"
    src.write_text("int main(void) { return 0; }\n")
    binary = compile_demo(source=str(src), out_dir=str(tmp_path / "out"))
    rc, stderr = run_tsan_binary(binary, [])
    assert rc == 0
    assert stderr == ""
