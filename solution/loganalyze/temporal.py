"""Timestamp bounds and inclusive `--since`/`--until` window membership.

Adapted from slot_2/approach_1 (readable aware-datetime model) with the
"always anchor before compare" discipline from slot_2/approach_3.

Rule (AC-27): a naive (offset-less) ``--since``/``--until`` bound is interpreted
as UTC, applied identically in text and JSON. CLF entry timestamps produced by
``parser.classify`` are always aware (they carry ``+ZZZZ``), so every bound is
anchored to a tzinfo *before* any comparison -- an aware/naive ``TypeError`` is
therefore structurally impossible at compare time.
"""

from __future__ import annotations

from datetime import UTC, datetime


class BoundError(ValueError):
    """Raised when a ``--since``/``--until`` value cannot be parsed (=> exit 2)."""


def parse_bound(value: str) -> datetime:
    """Parse an ISO 8601 ``--since``/``--until`` bound into an aware datetime.

    Uses ``datetime.fromisoformat`` (Python 3.11 accepts a trailing ``Z``,
    offsets, date-only, space separator, and fractional seconds). A naive input
    (no offset) is anchored to UTC per AC-27. Raises :class:`BoundError` on
    anything ``fromisoformat`` rejects.
    """
    try:
        dt = datetime.fromisoformat(value)
    except (ValueError, TypeError) as exc:
        raise BoundError(f"unparseable time value: {value!r}") from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)  # AC-27: naive == UTC
    return dt


def in_window(ts: datetime, since: datetime | None, until: datetime | None) -> bool:
    """Test inclusive membership of ``ts`` in ``[since, until]``.

    Inclusive at both ends: reject iff ``ts < since`` or ``ts > until``; a
    ``None`` bound means that side is unbounded. Bounds passed here must already
    be aware (they come from :func:`parse_bound`, which anchors naive input to
    UTC), so comparing them against an aware entry ``ts`` never raises.
    """
    if since is not None and ts < since:
        return False
    if until is not None and ts > until:
        return False
    return True
