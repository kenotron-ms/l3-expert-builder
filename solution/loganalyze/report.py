"""Text and JSON reporters for a :class:`~loganalyze.aggregate.Report`.

This module renders one aggregated :class:`~loganalyze.aggregate.Report`
(task_04) two ways:

* :func:`render_json` -- a stable, versioned JSON document (sorted keys, single
  trailing newline) that validates against ``design/report.schema.json``
  (JSON Schema draft 2020-12).
* :func:`render_text` -- a human-readable report; the exact status-code
  histogram is included only under ``--status`` (AC-17).

Both renderers apply the SAME ambiguity resolutions as the aggregate layer, so
text and JSON never disagree:

* ascending-path tie-break for equal path counts (via :meth:`Report.top_paths`);
* ``--top 0`` => no path rows;
* class rollup ALWAYS lists all five classes (``1xx``..``5xx``), including
  zeros, so the shape is stable and schema-checkable regardless of the data.

Determinism: :func:`render_json` uses ``json.dumps(..., sort_keys=True)`` and
only reads from deterministically-sorted structures, so its output is
byte-identical across ``PYTHONHASHSEED`` for identical input (AC-22).
"""

from __future__ import annotations

import json

from loganalyze.aggregate import Report

# Version of the JSON document shape. Bump on any incompatible schema change.
_SCHEMA_VERSION = "1.0"

# The five HTTP status classes, always emitted (including zero counts) so the
# document/text shape is stable and independent of the observed data.
_CLASSES: tuple[int, ...] = (1, 2, 3, 4, 5)


def _class_counts(report: Report) -> dict[str, int]:
    """Return the ``"1xx".."5xx"`` rollup, always all five keys (zeros incl.)."""
    return {f"{digit}xx": report.class_counts.get(digit, 0) for digit in _CLASSES}


def _json_obj(report: Report, *, top: int) -> dict[str, object]:
    """Build the stable JSON-serializable object for ``report``.

    ``top_paths`` honors ``--top`` (``0`` => empty) and the ascending-path
    tie-break. ``status_counts`` maps the exact code (as a string key) to its
    in-window count. ``class_counts`` always carries all five class keys.
    """
    top_paths = [{"path": path, "count": count} for path, count in report.top_paths(top)]
    status_counts = {str(code): report.status_counts[code] for code in sorted(report.status_counts)}
    return {
        "schema_version": _SCHEMA_VERSION,
        "total": report.total,
        "malformed": report.malformed,
        "error_rate": report.error_rate(),
        "top_paths": top_paths,
        "status_counts": status_counts,
        "class_counts": _class_counts(report),
    }


def render_json(report: Report, *, top: int, version: str) -> str:
    """Return a single stable JSON string (sorted keys, trailing newline).

    Args:
        report: The aggregated report to render.
        top: Number of top paths to include (``0`` => none). Honors the
            ascending-path tie-break via :meth:`Report.top_paths`.
        version: The tool version (reserved for future embedding; the document
            carries its own ``schema_version`` to identify its shape).

    Returns:
        A deterministic JSON document (``sort_keys=True``) terminated by a single
        ``"\\n"``. Byte-identical across ``PYTHONHASHSEED`` for identical input
        (AC-22). ``stdout`` receives this and nothing else (AC-16).
    """
    _ = version  # reserved; schema_version identifies the document shape
    obj = _json_obj(report, top=top)
    return json.dumps(obj, sort_keys=True) + "\n"


def render_text(report: Report, *, top: int, status: bool, version: str) -> str:
    """Return the human-readable report.

    Args:
        report: The aggregated report to render.
        top: Number of top paths to list (``0`` => no rows).
        status: When ``True``, include the exact status-code breakdown (AC-17).
        version: The tool version, shown in the header line.

    Returns:
        A multi-line string ending in a newline: a header, totals, the fixed
        precision error rate, the top-N paths block, the ``1xx``..``5xx`` class
        rollup, and -- only when ``status`` is set -- the exact status
        histogram. The layout is deterministic; the sample for the documented
        fixture is reproduced verbatim in ``design/CLI_UX.md`` (task_07).
    """
    lines: list[str] = []
    lines.append(f"loganalyze {version} report")
    lines.append(f"total: {report.total}")
    lines.append(f"malformed: {report.malformed}")
    lines.append(f"error_rate: {report.error_rate():.4f}")

    lines.append(f"top paths (top {top}):")
    for path, count in report.top_paths(top):
        lines.append(f"  {count} {path}")

    lines.append("classes:")
    for name, count in _class_counts(report).items():
        lines.append(f"  {name}: {count}")

    if status:
        lines.append("status:")
        for code in sorted(report.status_counts):
            lines.append(f"  {code}: {report.status_counts[code]}")

    return "\n".join(lines) + "\n"
