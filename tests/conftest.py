"""Shared pytest fixtures and the CLI subprocess helper.

The CLI is exercised the same way the grading harness runs it: as a real
subprocess ``python -m loganalyze`` with the documented cwd/PYTHONPATH (task_01),
capturing ``(returncode, stdout, stderr)``. Running it out-of-process is what
lets us assert the exit code AND which stream (stdout vs stderr) each message
lands on, plus verify determinism under differing ``PYTHONHASHSEED``.
"""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

import pytest

# solution/ is the package root that holds loganalyze/ (task_01). We put it on
# PYTHONPATH for the child so `python -m loganalyze` resolves without an install.
_SOLUTION_DIR = Path(__file__).resolve().parent.parent / "solution"
_FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"

# Make the package importable for the in-process unit tests too (test_parser,
# test_temporal, test_aggregate, test_report import `loganalyze.*` directly).
if str(_SOLUTION_DIR) not in sys.path:
    sys.path.insert(0, str(_SOLUTION_DIR))


@dataclass(frozen=True)
class CliResult:
    """Result of a CLI subprocess run."""

    returncode: int
    stdout: str
    stderr: str


def run_cli(
    args: Iterable[str],
    *,
    stdin: bytes | str | None = None,
    env: dict[str, str] | None = None,
) -> CliResult:
    """Run ``python -m loganalyze`` as a subprocess and capture its output.

    Args:
        args: CLI arguments (everything after the module name).
        stdin: Optional stdin payload. ``bytes`` is fed verbatim; ``str`` is
            UTF-8 encoded. ``None`` means no stdin is provided.
        env: Extra environment variables to overlay on the child's environment
            (e.g. ``{"PYTHONHASHSEED": "0"}`` for determinism checks).

    Returns:
        A :class:`CliResult` with ``returncode`` and decoded ``stdout``/``stderr``.
    """
    child_env = dict(os.environ)
    # Prepend solution/ so the package imports; keep any existing PYTHONPATH too.
    existing = child_env.get("PYTHONPATH", "")
    child_env["PYTHONPATH"] = str(_SOLUTION_DIR) + (
        os.pathsep + existing if existing else ""
    )
    if env:
        child_env.update(env)

    if isinstance(stdin, str):
        stdin_bytes: bytes | None = stdin.encode("utf-8")
    else:
        stdin_bytes = stdin

    completed = subprocess.run(
        [sys.executable, "-m", "loganalyze", *args],
        input=stdin_bytes,
        capture_output=True,
        env=child_env,
        check=False,
    )
    return CliResult(
        returncode=completed.returncode,
        stdout=completed.stdout.decode("utf-8", errors="replace"),
        stderr=completed.stderr.decode("utf-8", errors="replace"),
    )


@pytest.fixture
def cli():
    """Return the :func:`run_cli` helper as a fixture."""
    return run_cli


@pytest.fixture
def fixtures_dir() -> Path:
    """Path to the bundled ``tests/fixtures`` directory."""
    return _FIXTURES_DIR


@pytest.fixture
def temporal_log(fixtures_dir: Path) -> Path:
    """The reused slot_2 temporal fixture (7-in-window / 2-error / 2-malformed)."""
    return fixtures_dir / "fixtures.log"


@pytest.fixture
def tie_fixture(fixtures_dir: Path) -> Path:
    """A fixture where several paths share counts (drives tie-break/determinism)."""
    return fixtures_dir / "tie.log"


@pytest.fixture
def malformed_log(fixtures_dir: Path) -> Path:
    """A fixture whose lines are all malformed (drives all-malformed exit 0)."""
    return fixtures_dir / "malformed_only.log"
