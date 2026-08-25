"""CLI subprocess tests: grammar, exit codes, stdin, warning, JSON purity, help.

These run ``python -m loganalyze`` out-of-process (see ``conftest.run_cli``) so
we can assert the exit code AND the stream (stdout vs stderr) for each behavior
class (AC-8/16/19/20/21/24/25/27).
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

import pytest

_CLI_UX = Path(__file__).resolve().parent.parent / "design" / "CLI_UX.md"


# --------------------------------------------------------------------------- #
# Help / version (exit 0, self-sufficient)                                    #
# --------------------------------------------------------------------------- #
def test_help_exit_zero_and_self_sufficient(cli) -> None:
    """--help exits 0 and documents usage, every option, exit codes, resolutions."""
    res = cli(["--help"])
    assert res.returncode == 0
    out = res.stdout
    assert "usage:" in out
    for opt in (
        "--version",
        "--top",
        "--status",
        "--since",
        "--until",
        "--format",
        "FILE",
    ):
        assert opt in out
    assert "exit codes:" in out
    # the three ambiguity resolutions (AC-27) must be present
    assert "interpreted as UTC" in out
    assert "ascending path" in out
    assert "--top 0 prints no path rows" in out


def test_version_exit_zero(cli) -> None:
    res = cli(["--version"])
    assert res.returncode == 0
    assert res.stdout.strip() == "1.0.0"


def test_help_block_matches_cli_ux_doc(cli) -> None:
    """The fenced --help block in CLI_UX.md equals the emitted help (AC-24)."""
    emitted = cli(["--help"]).stdout
    doc = _CLI_UX.read_text()
    # Extract the fenced code block under the "## Verbatim `--help`" heading.
    marker = "## Verbatim `--help`"
    assert marker in doc
    after = doc.split(marker, 1)[1]
    block = re.search(r"```\n(.*?)```", after, re.DOTALL)
    assert block is not None, "no fenced --help block found in CLI_UX.md"
    documented = block.group(1)
    assert documented == emitted


# --------------------------------------------------------------------------- #
# Input sources: FILE, '-', stdin                                             #
# --------------------------------------------------------------------------- #
def test_reads_file_argument(cli, temporal_log: Path) -> None:
    res = cli([str(temporal_log)])
    assert res.returncode == 0
    assert "total: 9" in res.stdout


def test_reads_stdin_default(cli, temporal_log: Path) -> None:
    res = cli([], stdin=temporal_log.read_bytes())
    assert res.returncode == 0
    assert "total: 9" in res.stdout


def test_reads_stdin_dash(cli, temporal_log: Path) -> None:
    res = cli(["-"], stdin=temporal_log.read_bytes())
    assert res.returncode == 0
    assert "total: 9" in res.stdout


def test_bad_utf8_stdin_does_not_crash(cli) -> None:
    """Bad UTF-8 bytes decode with errors=replace; process must not crash (AC-4)."""
    raw = b'h - - [10/Oct/2024:13:55:36 -0700] "GET /a\xffb HTTP/1.1" 200 55\n'
    res = cli([], stdin=raw)
    assert res.returncode == 0
    assert "total: 1" in res.stdout


# --------------------------------------------------------------------------- #
# Malformed warning contract (AC-8)                                           #
# --------------------------------------------------------------------------- #
def test_warning_single_line_exact_text(cli, temporal_log: Path) -> None:
    res = cli([str(temporal_log)])
    assert res.returncode == 0
    warnings = [ln for ln in res.stderr.splitlines() if "malformed" in ln]
    assert warnings == ["loganalyze: warning: 2 malformed line(s) skipped"]


def test_no_warning_when_zero_malformed(cli) -> None:
    good = b'h - - [10/Oct/2024:13:55:36 -0700] "GET /a HTTP/1.1" 200 55\n'
    res = cli([], stdin=good)
    assert res.returncode == 0
    assert "malformed line(s) skipped" not in res.stderr


# --------------------------------------------------------------------------- #
# Format / JSON purity (AC-16/18)                                             #
# --------------------------------------------------------------------------- #
def test_json_stdout_is_pure_json(cli, temporal_log: Path) -> None:
    """--format json => stdout is a single JSON document and nothing else."""
    res = cli(["--format", "json", str(temporal_log)])
    assert res.returncode == 0
    obj = json.loads(res.stdout)  # entire stdout must parse
    assert obj["total"] == 9
    # the malformed warning still goes to stderr, not stdout
    assert "warning" not in res.stdout
    assert "malformed line(s) skipped" in res.stderr


def test_text_status_shows_codes(cli, temporal_log: Path) -> None:
    res = cli([str(temporal_log), "--status"])
    assert res.returncode == 0
    assert "status:" in res.stdout
    assert "200: 7" in res.stdout


# --------------------------------------------------------------------------- #
# Window behavior end-to-end (AC-12/13/15)                                    #
# --------------------------------------------------------------------------- #
def test_window_end_to_end(cli, temporal_log: Path) -> None:
    res = cli(
        [
            str(temporal_log),
            "--since",
            "2021-01-01T00:00:00Z",
            "--until",
            "2021-01-01T12:00:00Z",
        ]
    )
    assert res.returncode == 0
    assert "total: 7" in res.stdout


def test_inverted_window_exit_zero(cli, temporal_log: Path) -> None:
    res = cli(
        [
            str(temporal_log),
            "--since",
            "2021-01-01T12:00:00Z",
            "--until",
            "2021-01-01T00:00:00Z",
        ]
    )
    assert res.returncode == 0
    assert "total: 0" in res.stdout
    assert "error_rate: 0.0000" in res.stdout


# --------------------------------------------------------------------------- #
# Exit code 0 classes: empty / all-malformed                                  #
# --------------------------------------------------------------------------- #
def test_empty_input_exit_zero(cli) -> None:
    res = cli([], stdin=b"")
    assert res.returncode == 0
    assert "total: 0" in res.stdout


def test_all_malformed_exit_zero(cli, malformed_log: Path) -> None:
    res = cli([str(malformed_log)])
    assert res.returncode == 0
    assert "total: 0" in res.stdout
    assert "malformed line(s) skipped" in res.stderr


# --------------------------------------------------------------------------- #
# Exit code 1: runtime / I/O errors                                           #
# --------------------------------------------------------------------------- #
def test_missing_file_exit_one(cli, tmp_path: Path) -> None:
    missing = tmp_path / "does_not_exist.log"
    res = cli([str(missing)])
    assert res.returncode == 1
    assert res.stdout == ""  # nothing on stdout
    assert res.stderr.startswith("loganalyze: error:")


def test_directory_as_file_exit_one(cli, fixtures_dir: Path) -> None:
    res = cli([str(fixtures_dir)])
    assert res.returncode == 1
    assert res.stdout == ""
    assert "loganalyze: error:" in res.stderr


@pytest.mark.skipif(os.geteuid() == 0, reason="root bypasses file permission checks")
def test_unreadable_file_exit_one(cli, tmp_path: Path) -> None:
    unreadable = tmp_path / "noperm.log"
    unreadable.write_bytes(b"whatever\n")
    unreadable.chmod(0o000)
    try:
        res = cli([str(unreadable)])
    finally:
        unreadable.chmod(0o644)
    assert res.returncode == 1
    assert "loganalyze: error:" in res.stderr


# --------------------------------------------------------------------------- #
# Exit code 2: usage errors                                                   #
# --------------------------------------------------------------------------- #
def test_unknown_flag_exit_two(cli) -> None:
    res = cli(["--bogus"], stdin=b"")
    assert res.returncode == 2
    assert res.stdout == ""
    assert "usage:" in res.stderr


def test_bad_format_exit_two(cli) -> None:
    res = cli(["--format", "xml"], stdin=b"")
    assert res.returncode == 2
    assert "invalid choice" in res.stderr


def test_bad_since_exit_two_before_streaming(cli) -> None:
    """Unparseable --since => exit 2, and it fails fast (AC-14/21)."""
    res = cli(["--since", "not-a-time"], stdin=b"")
    assert res.returncode == 2
    assert "unparseable time value" in res.stderr
    assert res.stdout == ""  # never got to producing a report


def test_negative_top_exit_two(cli) -> None:
    res = cli(["--top", "-1"], stdin=b"")
    assert res.returncode == 2
    assert "--top" in res.stderr


def test_noninteger_top_exit_two(cli) -> None:
    res = cli(["--top", "abc"], stdin=b"")
    assert res.returncode == 2
    assert "--top" in res.stderr


def test_extra_positional_exit_two(cli) -> None:
    res = cli(["a", "b"], stdin=b"")
    assert res.returncode == 2
    assert "unrecognized arguments" in res.stderr


# --------------------------------------------------------------------------- #
# Ambiguity resolutions end-to-end (AC-27)                                    #
# --------------------------------------------------------------------------- #
def test_top_zero_no_rows(cli, tie_fixture: Path) -> None:
    res = cli([str(tie_fixture), "--top", "0"])
    assert res.returncode == 0
    lines = res.stdout.splitlines()
    idx = lines.index("top paths (top 0):")
    assert lines[idx + 1] == "classes:"  # no path rows between


def test_tie_break_ascending_path(cli, tie_fixture: Path) -> None:
    res = cli([str(tie_fixture), "--top", "10"])
    assert res.returncode == 0
    # /alpha appears with count 2, /mango 3, /zebra 1 in tie.log.
    # Extract the path rows (two-space indented under the top-paths header).
    lines = res.stdout.splitlines()
    start = lines.index("top paths (top 10):") + 1
    rows = []
    for ln in lines[start:]:
        if not ln.startswith("  "):
            break
        rows.append(ln.strip())
    # mango=3, alpha=2, zebra=1 -> ordered by count desc, ascending path on ties.
    assert rows == ["3 /mango", "2 /alpha", "1 /zebra"]


def test_naive_since_is_utc(cli, temporal_log: Path) -> None:
    """A naive --since behaves identically to the same instant with Z (AC-27)."""
    naive = cli([str(temporal_log), "--since", "2021-01-01T00:00:00"])
    zulu = cli([str(temporal_log), "--since", "2021-01-01T00:00:00Z"])
    assert naive.returncode == zulu.returncode == 0
    assert naive.stdout == zulu.stdout


# --------------------------------------------------------------------------- #
# Determinism across PYTHONHASHSEED (AC-22)                                   #
# --------------------------------------------------------------------------- #
def test_determinism_across_hashseed(cli, tie_fixture: Path) -> None:
    a = cli([str(tie_fixture), "--format", "json"], env={"PYTHONHASHSEED": "0"})
    b = cli([str(tie_fixture), "--format", "json"], env={"PYTHONHASHSEED": "1"})
    c = cli([str(tie_fixture), "--format", "json"], env={"PYTHONHASHSEED": "42"})
    assert a.returncode == 0
    assert a.stdout == b.stdout == c.stdout
