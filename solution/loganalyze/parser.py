"""CLF line parser & malformed classification.

Adapted from spike ``.ai/hard_parts/slot_1/approach_1/parser.py`` (SOLUTION slot_1
Approach 1: a single fully-anchored regex grammar). The regex encodes the AC-5
grammar directly -- month case, method case, path shape, bytes shape, quote
structure, and offset -- so any near-miss fails to match. The numeric STATUS
*range* check (``100 <= status <= 599``) is a tiny post-match step because regex
digit-counting cannot express ``[100, 599]`` cleanly.

This module folds task_03's CLF-timestamp parse into the same match (reusing the
already-captured ``day/mon/year/h/mi/s/off`` groups), so a valid line yields its
aware :class:`datetime` in one pass. A line whose *shape* matches but whose
timestamp is a real calendar-invalid value (e.g. ``32/Jan`` or ``25:61:99``) is
counted **malformed** rather than raising.

Three-way ``classify(line)`` ->
``("valid", Entry) | ("blank", None) | ("malformed", None)``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

# Case-sensitive English month abbreviations (AC-5).
_MON = "Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec"

_MONTHS = {
    "Jan": 1,
    "Feb": 2,
    "Mar": 3,
    "Apr": 4,
    "May": 5,
    "Jun": 6,
    "Jul": 7,
    "Aug": 8,
    "Sep": 9,
    "Oct": 10,
    "Nov": 11,
    "Dec": 12,
}

# Fully anchored. Note:
#   HOST/IDENT/AUTHUSER: non-space runs
#   METHOD: uppercase ASCII letters only (A-Z)+
#   PATH: non-space run starting with '/'
#   BYTES: digits or a single '-'
#   STATUS: exactly 3 digits (range checked below)
#   Separators are single literal spaces so tab/multi-space lines fail (F3).
_LINE_RE = re.compile(
    r"^"
    r"(?P<host>\S+)[ ]"
    r"(?P<ident>\S+)[ ]"
    r"(?P<auth>\S+)[ ]"
    r"\[(?P<day>\d{2})/(?P<mon>" + _MON + r")/(?P<year>\d{4}):"
    r"(?P<h>\d{2}):(?P<mi>\d{2}):(?P<s>\d{2})[ ](?P<off>[+-]\d{4})\][ ]"
    r'"(?P<method>[A-Z]+)[ ](?P<path>/\S*)[ ]HTTP/(?P<ver>\d+\.\d+)"[ ]'
    r"(?P<status>\d{3})[ ]"
    r"(?P<bytes>\d+|-)"
    r"$"
)


@dataclass(frozen=True, slots=True)
class Entry:
    """A parsed, valid CLF access-log entry.

    Attributes:
        method: HTTP method, uppercase ASCII (e.g. ``"GET"``).
        path: Request path, kept verbatim (no decode/normalize), always starts ``/``.
        status: HTTP status code in ``[100, 599]``.
        nbytes: Response size in bytes; ``None`` represents the ``"-"`` placeholder.
        ts: Aware timestamp carrying the entry's ``+ZZZZ`` offset.
    """

    method: str
    path: str
    status: int
    nbytes: int | None
    ts: datetime


def classify(line: str) -> tuple[str, Entry | None]:
    """Classify one already-decoded log line.

    Args:
        line: One decoded line with any trailing ``\\r``/``\\n`` removed. May contain
            arbitrary characters (including U+FFFD from ``errors="replace"``).

    Returns:
        ``("valid", Entry)`` for a fully-conforming line, ``("blank", None)`` when
        the line is empty/whitespace-only (AC-6, never malformed), or
        ``("malformed", None)`` for any non-blank non-match, out-of-range status,
        or calendar-invalid timestamp.

    This function never raises on arbitrary ``str`` input.
    """
    # AC-6: strip only for the blank test; the terminator \r is treated as ws.
    if line.strip() == "":
        return ("blank", None)
    m = _LINE_RE.match(line)
    if m is None:
        return ("malformed", None)
    status = int(m.group("status"))
    if not (100 <= status <= 599):
        return ("malformed", None)
    # Fold in task_03's timestamp parse using the already-captured groups.
    off = m.group("off")
    sign = 1 if off[0] == "+" else -1
    tz = timezone(sign * timedelta(hours=int(off[1:3]), minutes=int(off[3:5])))
    try:
        ts = datetime(
            int(m.group("year")),
            _MONTHS[m.group("mon")],
            int(m.group("day")),
            int(m.group("h")),
            int(m.group("mi")),
            int(m.group("s")),
            tzinfo=tz,
        )
    except ValueError:
        # Shape matched but the calendar value is impossible (e.g. 32/Jan, 25:61:99).
        return ("malformed", None)
    raw_bytes = m.group("bytes")
    nbytes = None if raw_bytes == "-" else int(raw_bytes)
    entry = Entry(
        method=m.group("method"),
        path=m.group("path"),
        status=status,
        nbytes=nbytes,
        ts=ts,
    )
    return ("valid", entry)
