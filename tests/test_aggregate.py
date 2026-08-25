"""Aggregation tests: counting, tie-break, top-0, determinism, bounded memory.

These exercise the single-pass ``aggregate`` over byte-line iterables (AC-9/10/
11/22/23) plus the ambiguity resolutions carried by ``Report.top_paths``.
"""

from __future__ import annotations

import inspect
import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import loganalyze.aggregate as aggregate_mod
from loganalyze.aggregate import Report, aggregate
from loganalyze.temporal import parse_bound

_SOLUTION_DIR = Path(__file__).resolve().parent.parent / "solution"


def _lines(*rows: str) -> list[bytes]:
    return [r.encode("utf-8") for r in rows]


VALID = 'h - - [10/Oct/2024:13:55:36 -0700] "GET {path} HTTP/1.1" {status} 55'


def _line(path: str, status: int) -> bytes:
    return VALID.format(path=path, status=status).encode("utf-8")


def test_counts_totals_classes_and_errors() -> None:
    report = aggregate(
        [
            _line("/a", 200),
            _line("/a", 200),
            _line("/b", 404),
            _line("/c", 500),
            _line("/d", 302),
            b"totally malformed line",
            b"",  # blank -> ignored
        ],
        None,
        None,
    )
    assert report.total == 5
    assert report.malformed == 1
    assert report.errors == 2  # 404 + 500
    assert report.path_counts["/a"] == 2
    assert report.status_counts[200] == 2
    # class rollup keyed by leading digit; sums to total
    assert report.class_counts[2] == 2
    assert report.class_counts[3] == 1
    assert report.class_counts[4] == 1
    assert report.class_counts[5] == 1
    assert sum(report.class_counts.values()) == report.total


def test_error_rate_zero_total_no_zerodivision() -> None:
    report = aggregate([b"junk", b""], None, None)
    assert report.total == 0
    assert report.error_rate() == 0.0  # defined as 0.0, no ZeroDivisionError


def test_error_rate_value() -> None:
    report = aggregate([_line("/a", 200), _line("/b", 500)], None, None)
    assert report.error_rate() == 0.5


def test_top_paths_descending_by_count() -> None:
    report = aggregate(
        [_line("/big", 200)] * 3 + [_line("/mid", 200)] * 2 + [_line("/low", 200)],
        None,
        None,
    )
    assert report.top_paths(10) == [("/big", 3), ("/mid", 2), ("/low", 1)]


def test_top_paths_tie_break_ascending_path() -> None:
    """Equal counts tie-break by ascending path lexicographic (AC-27)."""
    report = aggregate(
        [_line("/zebra", 200), _line("/alpha", 200), _line("/mango", 200)],
        None,
        None,
    )
    assert report.top_paths(10) == [("/alpha", 1), ("/mango", 1), ("/zebra", 1)]


def test_top_paths_respects_n() -> None:
    report = aggregate(
        [_line("/a", 200), _line("/b", 200), _line("/c", 200)],
        None,
        None,
    )
    assert report.top_paths(2) == [("/a", 1), ("/b", 1)]


def test_top_paths_zero_returns_empty() -> None:
    """--top 0 => no rows (AC-27)."""
    report = aggregate([_line("/a", 200)], None, None)
    assert report.top_paths(0) == []


def test_top_paths_negative_guarded_to_empty() -> None:
    report = aggregate([_line("/a", 200)], None, None)
    assert report.top_paths(-5) == []


def test_window_filters_entries(temporal_log) -> None:
    since = parse_bound("2021-01-01T00:00:00Z")
    until = parse_bound("2021-01-01T12:00:00Z")
    with temporal_log.open("rb") as fh:
        report = aggregate(fh, since, until)
    assert report.total == 7
    assert report.errors == 2
    assert report.malformed == 2


def test_inverted_window_yields_zero(temporal_log) -> None:
    """since > until => empty window, total 0, no crash (AC-13)."""
    since = parse_bound("2021-01-01T12:00:00Z")
    until = parse_bound("2021-01-01T00:00:00Z")
    with temporal_log.open("rb") as fh:
        report = aggregate(fh, since, until)
    assert report.total == 0
    assert report.error_rate() == 0.0
    assert report.top_paths(10) == []


def test_bad_utf8_does_not_crash() -> None:
    """Bad bytes decode with errors=replace; must not raise (AC-4)."""
    report = aggregate(
        [b'h - - [10/Oct/2024:13:55:36 -0700] "GET /a\xffb HTTP/1.1" 200 55'],
        None,
        None,
    )
    assert report.total == 1


def test_determinism_across_hashseed(tie_fixture: Path) -> None:
    """Same input under different PYTHONHASHSEED => identical top_paths (AC-22)."""

    def run(seed: str) -> str:
        code = (
            f"import sys;"
            f"sys.path.insert(0, {str(_SOLUTION_DIR)!r});"
            "from loganalyze.aggregate import aggregate;"
            f"data=open({str(tie_fixture)!r},'rb').read().splitlines();"
            "r=aggregate(data, None, None);"
            "print(r.top_paths(10))"
        )
        env = dict(os.environ)
        env["PYTHONHASHSEED"] = seed
        out = subprocess.run(
            [sys.executable, "-c", code],
            stdout=subprocess.PIPE,
            env=env,
            check=True,
        )
        return out.stdout.decode()

    assert run("0") == run("1") == run("42")


def test_aggregate_streams_without_materializing() -> None:
    """AC-23: aggregate must not call read()/readlines()/list() on the log.

    Static check: the source of ``aggregate`` contains no whole-file
    materialization calls. Plus a dynamic proof that a generator that never
    supports len()/indexing streams fine.
    """
    src = inspect.getsource(aggregate_mod.aggregate)
    for banned in (".read()", ".readlines()", "list("):
        assert banned not in src, f"aggregate must not use {banned} (AC-23)"

    consumed = {"n": 0}

    def gen() -> Iterator[bytes]:
        for _ in range(100_000):
            consumed["n"] += 1
            yield _line("/stream", 200)

    report = aggregate(gen(), None, None)
    assert report.total == 100_000
    assert consumed["n"] == 100_000


def test_report_dataclass_defaults() -> None:
    """A fresh Report is empty and well-defined."""
    r = Report()
    assert r.total == 0
    assert r.malformed == 0
    assert r.errors == 0
    assert r.error_rate() == 0.0
    assert r.top_paths(10) == []
