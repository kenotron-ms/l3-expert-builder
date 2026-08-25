"""Parser classification tests.

The ``CASES`` truth table is copied verbatim from the spike
``.ai/hard_parts/slot_1/approach_1/run.py`` (the 39-case edge table that the
slot_1 SOLUTION recommended re-using as test data), driving the packaged
``loganalyze.parser.classify``. We decode each raw byte case exactly as the
streaming layer does (``errors="replace"`` then strip the terminator) so the
tests mirror real input handling (AC-4/AC-5/AC-6).

The F3 regression probes (tab / multi-space separators) pin the slot_1 SOLUTION
decision that only *single literal spaces* separate fields, so whitespace abuse
is malformed rather than silently accepted.
"""

from __future__ import annotations

import pytest
from loganalyze.parser import Entry, classify

# --- copied verbatim from .ai/hard_parts/slot_1/approach_1/run.py ------------
CASES: list[tuple[bytes, str]] = [
    # valid baseline
    (b'127.0.0.1 - - [10/Oct/2024:13:55:36 -0700] "GET /a HTTP/1.1" 200 55', "valid"),
    # status bounds
    (b'h - - [10/Oct/2024:13:55:36 -0700] "GET /a HTTP/1.1" 100 55', "valid"),
    (b'h - - [10/Oct/2024:13:55:36 -0700] "GET /a HTTP/1.1" 599 55', "valid"),
    (b'h - - [10/Oct/2024:13:55:36 -0700] "GET /a HTTP/1.1" 099 55', "malformed"),
    (b'h - - [10/Oct/2024:13:55:36 -0700] "GET /a HTTP/1.1" 600 55', "malformed"),
    (b'h - - [10/Oct/2024:13:55:36 -0700] "GET /a HTTP/1.1" 99 55', "malformed"),
    (b'h - - [10/Oct/2024:13:55:36 -0700] "GET /a HTTP/1.1" 4000 55', "malformed"),
    (b'h - - [10/Oct/2024:13:55:36 -0700] "GET /a HTTP/1.1" 04 55', "malformed"),
    (b'h - - [10/Oct/2024:13:55:36 -0700] "GET /a HTTP/1.1" abc 55', "malformed"),
    # bytes
    (b'h - - [10/Oct/2024:13:55:36 -0700] "GET /a HTTP/1.1" 200 0', "valid"),
    (b'h - - [10/Oct/2024:13:55:36 -0700] "GET /a HTTP/1.1" 200 -', "valid"),
    (b'h - - [10/Oct/2024:13:55:36 -0700] "GET /a HTTP/1.1" 200 -1', "malformed"),
    (b'h - - [10/Oct/2024:13:55:36 -0700] "GET /a HTTP/1.1" 200 1.5', "malformed"),
    (b'h - - [10/Oct/2024:13:55:36 -0700] "GET /a HTTP/1.1" 200 55 extra', "malformed"),
    # path
    (b'h - - [10/Oct/2024:13:55:36 -0700] "GET / HTTP/1.1" 200 55', "valid"),
    (b'h - - [10/Oct/2024:13:55:36 -0700] "GET /a/b?x=1&y=2 HTTP/1.1" 200 55', "valid"),
    (b'h - - [10/Oct/2024:13:55:36 -0700] "GET /p%20a%2Fb HTTP/1.1" 200 55', "valid"),
    (
        b'h - - [10/Oct/2024:13:55:36 -0700] "GET index.html HTTP/1.1" 200 55',
        "malformed",
    ),
    (b'h - - [10/Oct/2024:13:55:36 -0700] "GET /a b HTTP/1.1" 200 55', "malformed"),
    # method
    (b'h - - [10/Oct/2024:13:55:36 -0700] "PROPFIND /a HTTP/1.1" 200 55', "valid"),
    (b'h - - [10/Oct/2024:13:55:36 -0700] "get /a HTTP/1.1" 200 55', "malformed"),
    (b'h - - [10/Oct/2024:13:55:36 -0700] "Get /a HTTP/1.1" 200 55', "malformed"),
    # month case sensitivity
    (b'h - - [10/oct/2024:13:55:36 -0700] "GET /a HTTP/1.1" 200 55', "malformed"),
    (b'h - - [10/JAN/2024:13:55:36 -0700] "GET /a HTTP/1.1" 200 55', "malformed"),
    (b'h - - [10/Jne/2024:13:55:36 -0700] "GET /a HTTP/1.1" 200 55', "malformed"),
    # timestamp structure
    (b'h - - 10/Oct/2024:13:55:36 -0700 "GET /a HTTP/1.1" 200 55', "malformed"),
    (b'h - - [10/Oct/2024:13:55:36] "GET /a HTTP/1.1" 200 55', "malformed"),
    # quotes / version
    (b"h - - [10/Oct/2024:13:55:36 -0700] GET /a HTTP/1.1 200 55", "malformed"),
    (b'h - - [10/Oct/2024:13:55:36 -0700] "GET /a HTTP/1" 200 55', "malformed"),
    # blank vs malformed
    (b"", "blank"),
    (b"   ", "blank"),
    (b"\t\t", "blank"),
    (b" \t \t ", "blank"),
    (b"x", "malformed"),
    (b"   x   ", "malformed"),
    # CRLF valid line
    (b'h - - [10/Oct/2024:13:55:36 -0700] "GET /a HTTP/1.1" 200 55\r\n', "valid"),
    # bad UTF-8 (0xff) inside path -> U+FFFD, still non-space -> valid, must not crash
    (b'h - - [10/Oct/2024:13:55:36 -0700] "GET /a\xffb HTTP/1.1" 200 55', "valid"),
    # bad UTF-8 that breaks status field
    (b'h - - [10/Oct/2024:13:55:36 -0700] "GET /a HTTP/1.1" 2\xff0 55', "malformed"),
    # line of only invalid bytes -> non-blank -> malformed
    (b"\xff\xfe", "malformed"),
]
# --- end verbatim copy -------------------------------------------------------


def _decode(raw: bytes) -> str:
    """Decode a raw byte line exactly like the streaming layer (AC-4)."""
    return raw.decode("utf-8", errors="replace").rstrip("\n").rstrip("\r")


def test_case_table_has_expected_size() -> None:
    """The reused spike table is the full 39-case edge set."""
    assert len(CASES) == 39


@pytest.mark.parametrize(("raw", "expected"), CASES, ids=[repr(c[0]) for c in CASES])
def test_classify_matches_spike_table(raw: bytes, expected: str) -> None:
    """Every spike edge case classifies as the spike expects (AC-5/6/7)."""
    kind, entry = classify(_decode(raw))
    assert kind == expected
    # Contract: only "valid" yields an Entry; the others yield None.
    if expected == "valid":
        assert isinstance(entry, Entry)
    else:
        assert entry is None


def test_valid_entry_fields() -> None:
    """A valid line yields typed fields and an aware timestamp (AC-5)."""
    line = '127.0.0.1 - - [10/Oct/2024:13:55:36 -0700] "GET /a HTTP/1.1" 200 55'
    kind, entry = classify(line)
    assert kind == "valid"
    assert entry is not None
    assert entry.method == "GET"
    assert entry.path == "/a"
    assert entry.status == 200
    assert entry.nbytes == 55
    assert entry.ts.tzinfo is not None  # aware, carries the -0700 offset
    offset = entry.ts.utcoffset()
    assert offset is not None
    assert offset.total_seconds() == -7 * 3600


def test_dash_bytes_maps_to_none() -> None:
    """The ``-`` byte placeholder maps to ``None`` (not 0)."""
    line = 'h - - [10/Oct/2024:13:55:36 -0700] "GET /a HTTP/1.1" 200 -'
    _kind, entry = classify(line)
    assert entry is not None
    assert entry.nbytes is None


# --- F3 separator-abuse regression probes (slot_1 SOLUTION discard rationale) -
F3_PROBES: list[bytes] = [
    # single tab between host and ident instead of a space
    b'h\t- - [10/Oct/2024:13:55:36 -0700] "GET /a HTTP/1.1" 200 55',
    # double space before status
    b'h - - [10/Oct/2024:13:55:36 -0700] "GET /a HTTP/1.1"  200 55',
    # tab inside the request separators
    b'h - - [10/Oct/2024:13:55:36 -0700] "GET\t/a HTTP/1.1" 200 55',
    # multi-space between fields
    b'h  -  - [10/Oct/2024:13:55:36 -0700] "GET /a HTTP/1.1" 200 55',
]


@pytest.mark.parametrize("raw", F3_PROBES, ids=[repr(p) for p in F3_PROBES])
def test_f3_separator_abuse_is_malformed(raw: bytes) -> None:
    """Tab/multi-space separators must be malformed, never accepted (F3)."""
    kind, entry = classify(_decode(raw))
    assert kind == "malformed"
    assert entry is None


def test_calendar_invalid_timestamp_is_malformed() -> None:
    """A shape-valid but calendar-impossible timestamp is malformed (AC-7)."""
    # 32 January and 25:61:99 both match the regex shape but are impossible.
    bad_day = 'h - - [32/Jan/2021:00:00:00 +0000] "GET /a HTTP/1.1" 200 55'
    bad_time = 'h - - [01/Jan/2021:25:61:99 +0000] "GET /a HTTP/1.1" 200 55'
    assert classify(bad_day)[0] == "malformed"
    assert classify(bad_time)[0] == "malformed"


def test_classify_never_raises_on_arbitrary_text() -> None:
    """``classify`` must not raise on arbitrary decoded text (AC-4)."""
    for probe in ("\ufffd\ufffd", "random junk", "/only/path", "[]", '"'):
        kind, _ = classify(probe)
        assert kind in {"valid", "blank", "malformed"}
