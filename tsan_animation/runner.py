"""Компиляция примеров и запуск под ThreadSanitizer."""
from __future__ import annotations

import os
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from .model import RaceReport
from .parser import parse_report

TSAN_OPTIONS = "exitcode=66:symbolize=1"

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
RACE_DEMO = EXAMPLES / "race_demo.c"
NO_RACE_DEMO = EXAMPLES / "no_race_demo.c"


@dataclass(frozen=True)
class ExampleRun:
    """Результат запуска примера: stdout (counter=…), stderr TSan и гонки."""

    stdout: str
    stderr: str
    races: list[RaceReport] = field(default_factory=list)


def run_tsan_binary(bin_path: str, timeout: float = 60.0) -> tuple[int, str, str]:
    """Запускает TSan-бинарник, возвращает (код возврата, stdout, stderr)."""
    env = dict(os.environ, TSAN_OPTIONS=TSAN_OPTIONS)
    try:
        proc = subprocess.run(
            [bin_path], env=env, capture_output=True,
            text=True, timeout=timeout,
        )
        return proc.returncode, proc.stdout, proc.stderr
    except subprocess.TimeoutExpired as exc:
        stderr = exc.stderr or ""
        if isinstance(stderr, bytes):
            stderr = stderr.decode(errors="replace")
        return 124, "", stderr


def compile_demo(source: str | None = None, out_dir: str | None = None) -> str:
    """Компилирует пример с -fsanitize=thread. Возвращает путь к бинарнику."""
    src = Path(source) if source else RACE_DEMO
    out_path = Path(out_dir) if out_dir else Path(tempfile.mkdtemp(prefix="tsananim-"))
    out_path.mkdir(parents=True, exist_ok=True)
    binary = out_path / "demo"
    subprocess.run(
        ["clang", "-fsanitize=thread", "-g", "-o", str(binary), str(src)],
        check=True, capture_output=True, text=True,
    )
    return str(binary)


def run_example(source: Path) -> ExampleRun:
    """Компилирует пример с TSan, прогоняет, парсит гонки из stderr."""
    _, out, err = run_tsan_binary(compile_demo(source=str(source)))
    return ExampleRun(stdout=out, stderr=err, races=parse_report(err))
