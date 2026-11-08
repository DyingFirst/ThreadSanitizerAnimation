import shutil

import pytest

from tsan_animation.runner import (
    NO_RACE_DEMO,
    RACE_DEMO,
    compile_demo,
    run_example,
    run_tsan_binary,
)

pytestmark = pytest.mark.skipif(shutil.which("clang") is None, reason="clang недоступен")


def test_run_example_race():
    run = run_example(RACE_DEMO)
    assert len(run.races) == 1
    assert run.races[0].location.name == "counter"
    assert any(
        ln.startswith("counter=") and ln != "counter=200000"
        for ln in run.stdout.splitlines()
    )


def test_run_example_no_race():
    run = run_example(NO_RACE_DEMO)
    assert run.races == []
    assert "counter=200000" in run.stdout


def test_run_captures_stdout_and_stderr(tmp_path):
    src = tmp_path / "noop.c"
    src.write_text('#include <stdio.h>\nint main(void){printf("ok\\n");return 0;}\n')
    binary = compile_demo(source=str(src), out_dir=str(tmp_path / "out"))
    rc, out, err = run_tsan_binary(binary)
    assert rc == 0
    assert out == "ok\n"
    assert err == ""
