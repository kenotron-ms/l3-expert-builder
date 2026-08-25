"""Single streaming pass: classify -> window-filter -> accumulate aggregates.

This is the merge point of both spike slots. The streaming skeleton is adapted
from ``.ai/hard_parts/slot_1/approach_1/run.py::stream`` (raw byte-line
iteration, ``decode("utf-8", errors="replace")``, terminator stripping, an
incremental malformed counter) and the in-window / error counting shape from
``.ai/hard_parts/slot_2/approach_1/temporal.py::run``. They are merged into ONE
pass that also keeps :class:`~collections.Counter` tallies for paths, exact
status codes, and the 1xx..5xx class rollup.

Memory stays bounded: the log is consumed as an iterator and never materialized
with ``read()``/``readlines()``/``list(...)``; peak memory scales with the number
of *distinct* paths/status codes, not with the number of lines (AC-23).
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime

from loganalyze.parser import classify
from loganalyze.temporal import in_window


@dataclass
class Report:
    """Accumulated aggregates over the *in-window* entries of one stream.

    Attributes:
        total: Count of valid entries that fell inside the ``[since, until]``
            window. Only these contribute to counts, error rate, and top paths.
        malformed: Count of non-blank, non-matching lines. Blank/whitespace-only
            lines are never counted here.
        path_counts: Per-path request counts (in-window only).
        status_counts: Exact HTTP status-code counts (in-window only).
        class_counts: 1xx..5xx rollup keyed by the leading digit (``1``..``5``);
            sums to :attr:`total`.
        errors: In-window entries whose status is ``>= 400``.
    """

    total: int = 0
    malformed: int = 0
    path_counts: Counter[str] = field(default_factory=Counter)
    status_counts: Counter[int] = field(default_factory=Counter)
    class_counts: Counter[int] = field(default_factory=Counter)
    errors: int = 0

    def error_rate(self) -> float:
        """Return ``errors / total``; defined as ``0.0`` when ``total == 0``.

        An empty or inverted (``since > until``) window yields ``total == 0`` and
        therefore ``0.0`` with no ``ZeroDivisionError`` (AC-11/AC-13).
        """
        return (self.errors / self.total) if self.total else 0.0

    def top_paths(self, n: int) -> list[tuple[str, int]]:
        """Return the ``n`` most frequent paths as ``(path, count)`` pairs.

        Ordered by count descending; ties are broken by **ascending** path
        lexicographic order (sort key ``(-count, path)``). This is deterministic
        and independent of insertion order or ``PYTHONHASHSEED`` (AC-22).

        ``n == 0`` returns ``[]`` ("no path rows"). A negative ``n`` is a usage
        error handled upstream (task_05, exit 2); guarded here to ``[]``.
        """
        if n <= 0:
            return []
        ordered = sorted(self.path_counts.items(), key=lambda kv: (-kv[1], kv[0]))
        return ordered[:n]


def aggregate(
    byte_lines: Iterable[bytes],
    since: datetime | None,
    until: datetime | None,
) -> Report:
    """Consume raw byte lines in one streaming pass and return a :class:`Report`.

    Args:
        byte_lines: Iterable of raw ``bytes`` lines (each may include its line
            terminator). Consumed lazily; never materialized in full.
        since: Inclusive lower time bound (aware, from ``temporal.parse_bound``),
            or ``None`` for unbounded.
        until: Inclusive upper time bound (aware), or ``None`` for unbounded.

    Returns:
        A :class:`Report` whose counters reflect only the in-window entries, plus
        the total malformed-line count.

    Each line is decoded with ``errors="replace"`` (bad bytes -> U+FFFD, never a
    crash), has any trailing ``\\r``/``\\n`` removed, then classified. Valid
    entries are window-filtered via :func:`~loganalyze.temporal.in_window`; only
    survivors update the totals, path/status/class counters, and error tally.
    Malformed lines bump :attr:`Report.malformed`; blank lines are ignored.
    """
    report = Report()
    for raw in byte_lines:
        text = raw.decode("utf-8", errors="replace")
        text = text.rstrip("\n").rstrip("\r")
        kind, entry = classify(text)
        if kind == "valid":
            assert entry is not None  # narrow for type-checker; "valid" => Entry
            if not in_window(entry.ts, since, until):
                continue
            report.total += 1
            report.path_counts[entry.path] += 1
            report.status_counts[entry.status] += 1
            report.class_counts[entry.status // 100] += 1
            if entry.status >= 400:
                report.errors += 1
        elif kind == "malformed":
            report.malformed += 1
        # "blank" lines are never counted.
    return report
