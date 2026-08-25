"""Temporal bounds parsing and inclusive window membership.

Covers ``parse_bound`` (ISO-8601 forms, naive=UTC anchoring, ``BoundError`` on
junk) and ``in_window`` (inclusive both ends, independent optional bounds,
same-instant cross-offset equivalence) per AC-12/13/14/15/27.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone

import pytest
from loganalyze.temporal import BoundError, in_window, parse_bound


def test_parse_bound_z_suffix_is_utc() -> None:
    dt = parse_bound("2021-01-01T00:00:00Z")
    assert dt == datetime(2021, 1, 1, tzinfo=UTC)


def test_parse_bound_explicit_offset_preserved() -> None:
    dt = parse_bound("2021-01-01T01:00:00+01:00")
    assert dt.utcoffset() == timedelta(hours=1)
    # 01:00+01:00 is the same instant as 00:00Z.
    assert dt == datetime(2021, 1, 1, tzinfo=UTC)


def test_parse_bound_naive_is_anchored_to_utc() -> None:
    """AC-27: a naive bound (no offset) is interpreted as UTC."""
    dt = parse_bound("2021-01-01T00:00:00")
    assert dt.tzinfo is not None
    assert dt == datetime(2021, 1, 1, tzinfo=UTC)


def test_parse_bound_date_only() -> None:
    dt = parse_bound("2021-01-01")
    assert dt == datetime(2021, 1, 1, tzinfo=UTC)


@pytest.mark.parametrize(
    "bad", ["", "not-a-date", "2021/01/01", "2021-13-01", "garbage"]
)
def test_parse_bound_rejects_junk(bad: str) -> None:
    """Unparseable bounds raise BoundError (CLI maps to exit 2, AC-14)."""
    with pytest.raises(BoundError):
        parse_bound(bad)


def test_bounderror_is_valueerror_subclass() -> None:
    assert issubclass(BoundError, ValueError)


def _utc(y: int, mo: int, d: int, h: int = 0, mi: int = 0, s: int = 0) -> datetime:
    return datetime(y, mo, d, h, mi, s, tzinfo=UTC)


def test_in_window_inclusive_both_ends() -> None:
    since = _utc(2021, 1, 1, 0, 0, 0)
    until = _utc(2021, 1, 1, 12, 0, 0)
    # exactly on since and on until -> IN (inclusive)
    assert in_window(since, since, until) is True
    assert in_window(until, since, until) is True
    # just outside on both ends -> OUT
    assert in_window(since - timedelta(seconds=1), since, until) is False
    assert in_window(until + timedelta(seconds=1), since, until) is False


def test_in_window_unbounded_sides() -> None:
    ts = _utc(2021, 6, 15)
    assert in_window(ts, None, None) is True
    assert in_window(ts, _utc(2021, 1, 1), None) is True
    assert in_window(ts, None, _utc(2021, 12, 31)) is True
    assert in_window(ts, _utc(2022, 1, 1), None) is False
    assert in_window(ts, None, _utc(2021, 1, 1)) is False


def test_in_window_same_instant_across_offsets() -> None:
    """A +0100 timestamp equal in UTC to the since bound is IN (AC-15)."""
    since = parse_bound("2021-01-01T00:00:00Z")
    until = parse_bound("2021-01-01T12:00:00Z")
    # 01:00+0100 == 00:00Z, so it is exactly on the (inclusive) lower bound.
    plus_one = datetime(2021, 1, 1, 1, 0, 0, tzinfo=timezone(timedelta(hours=1)))
    assert in_window(plus_one, since, until) is True


def test_in_window_never_raises_typeerror() -> None:
    """Aware entry vs parsed (anchored) bound never raises (AC-27)."""
    since = parse_bound("2021-01-01T00:00:00")  # naive input -> UTC
    # 05:00+0500 == 00:00Z, exactly on the inclusive lower bound -> IN.
    ts = datetime(2021, 1, 1, 5, 0, 0, tzinfo=timezone(timedelta(hours=5)))
    # Would raise TypeError if the bound were still naive; it must not, and the
    # comparison resolves to True (same instant, inclusive).
    assert in_window(ts, since, None) is True


def test_fixtures_window_expectation(temporal_log) -> None:
    """Reused slot_2 fixture: 7-in-window / 2-error under the documented window."""
    from loganalyze.aggregate import aggregate

    since = parse_bound("2021-01-01T00:00:00Z")
    until = parse_bound("2021-01-01T12:00:00Z")
    with temporal_log.open("rb") as fh:
        report = aggregate(fh, since, until)
    assert report.total == 7
    assert report.errors == 2
