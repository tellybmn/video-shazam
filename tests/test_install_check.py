"""Runs the install check's own tests, which sit next to it."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

FOLDER = Path(__file__).parents[1] / ".claude/hooks/install-check"


def test_install_check() -> None:
    done = subprocess.run(  # noqa: S603
        [sys.executable, "-m", "unittest", "discover", "-s", str(FOLDER)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stderr
