"""Запуск бинарников под ThreadSanitizer и компиляция демо-примера."""
from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path

TSAN_OPTIONS = "exitcode=66:symbolize=1"

DEMO_SOURCE = Path(__file__).resolve().parent.parent / "examples" / "race_demo.c"


def run_tsan_binary(bin_path: str, args: list[str] | None = None,
                    timeout: float = 60.0) -> tuple[int, str]:
    """Запускает TSan-бинарник, возвращает (код возврата, stderr)."""
    env = dict(os.environ, TSAN_OPTIONS=TSAN_OPTIONS)
    try:
        proc = subprocess.run(
            [bin_path, *(args or [])], env=env, capture_output=True,
            text=True, timeout=timeout,
        )
        return proc.returncode, proc.stderr
    except subprocess.TimeoutExpired as exc:
        stderr = exc.stderr or ""
        if isinstance(stderr, bytes):
            stderr = stderr.decode(errors="replace")
        return 124, stderr


def compile_demo(source: str | None = None, out_dir: str | None = None) -> str:
    """Компилирует пример с -fsanitize=thread. Возвращает путь к бинарнику."""
    src = Path(source) if source else DEMO_SOURCE
    out_path = Path(out_dir) if out_dir else Path(tempfile.mkdtemp(prefix="tsananim-"))
    out_path.mkdir(parents=True, exist_ok=True)
    binary = out_path / "race_demo"
    subprocess.run(
        ["clang", "-fsanitize=thread", "-g", "-o", str(binary), str(src)],
        check=True, capture_output=True, text=True,
    )
    return str(binary)
