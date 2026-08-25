"""Reporter tests: JSON stability, schema validation, text layout, --status.

Covers AC-10/11/16/17/18/22 for both renderers. The JSON schema lives at
``design/report.schema.json``; ``jsonschema`` may not be installed in this
environment, so schema validation is guarded and falls back to a structural
check (per the task_06 breadcrumb).
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

from loganalyze.aggregate import aggregate
from loganalyze.report import render_json, render_text

_SOLUTION_DIR = Path(__file__).resolve().parent.parent / "solution"
_SCHEMA_PATH = Path(__file__).resolve().parent.parent / "design" / "report.schema.json"


def _report(temporal_log: Path):
    with temporal_log.open("rb") as fh:
        return aggregate(fh, None, None)


def test_render_json_is_valid_json(temporal_log: Path) -> None:
    text = render_json(_report(temporal_log), top=10, version="1.0.0")
    assert text.endswith("\n")
    obj = json.loads(text)  # must parse
    assert obj["schema_version"] == "1.0"


def test_render_json_keys_and_shape(temporal_log: Path) -> None:
    obj = json.loads(render_json(_report(temporal_log), top=10, version="1.0.0"))
    assert set(obj) == {
        "schema_version",
        "total",
        "malformed",
        "error_rate",
        "top_paths",
        "status_counts",
        "class_counts",
    }
    assert obj["total"] == 9
    assert obj["malformed"] == 2
    assert round(obj["error_rate"], 4) == 0.2222
    # class_counts always carries exactly the five keys, zeros included
    assert set(obj["class_counts"]) == {"1xx", "2xx", "3xx", "4xx", "5xx"}
    assert obj["class_counts"]["2xx"] == 7
    assert obj["class_counts"]["4xx"] == 1
    assert obj["class_counts"]["5xx"] == 1
    # top_paths items are {path,count}
    assert all(set(item) == {"path", "count"} for item in obj["top_paths"])


def test_render_json_sorted_keys(temporal_log: Path) -> None:
    text = render_json(_report(temporal_log), top=10, version="1.0.0")
    obj = json.loads(text)
    # sort_keys=True => the serialized order is the sorted order.
    assert text.rstrip("\n") == json.dumps(obj, sort_keys=True)


def test_render_json_deterministic_across_hashseed(temporal_log: Path) -> None:
    """Byte-identical JSON across PYTHONHASHSEED (AC-22)."""

    def run(seed: str) -> str:
        code = (
            f"import sys;"
            f"sys.path.insert(0, {str(_SOLUTION_DIR)!r});"
            "from loganalyze.aggregate import aggregate;"
            "from loganalyze.report import render_json;"
            f"data=open({str(temporal_log)!r},'rb').read().splitlines();"
            "r=aggregate(data, None, None);"
            "sys.stdout.write(render_json(r, top=10, version='1.0.0'))"
        )
        env = dict(os.environ)
        env["PYTHONHASHSEED"] = seed
        out = subprocess.run(
            [sys.executable, "-c", code], stdout=subprocess.PIPE, env=env, check=True
        )
        return hashlib.md5(out.stdout).hexdigest()

    assert run("0") == run("1") == run("42")


def test_render_json_top_zero_empty(temporal_log: Path) -> None:
    obj = json.loads(render_json(_report(temporal_log), top=0, version="1.0.0"))
    assert obj["top_paths"] == []


def _structural_schema_check(obj: dict) -> None:
    """Minimal structural validation used when jsonschema isn't installed."""
    assert obj["schema_version"] == "1.0"
    assert isinstance(obj["total"], int) and obj["total"] >= 0
    assert isinstance(obj["malformed"], int) and obj["malformed"] >= 0
    assert isinstance(obj["error_rate"], (int, float))
    assert 0.0 <= obj["error_rate"] <= 1.0
    assert isinstance(obj["top_paths"], list)
    for item in obj["top_paths"]:
        assert set(item) == {"path", "count"}
        assert isinstance(item["path"], str) and item["path"].startswith("/")
        assert isinstance(item["count"], int) and item["count"] >= 1
    assert set(obj["class_counts"]) == {"1xx", "2xx", "3xx", "4xx", "5xx"}
    for code in obj["status_counts"]:
        assert code.isdigit() and 100 <= int(code) <= 599


def test_render_json_validates_against_schema(temporal_log: Path) -> None:
    """Validate against design/report.schema.json when jsonschema is available."""
    obj = json.loads(render_json(_report(temporal_log), top=10, version="1.0.0"))
    try:
        import jsonschema  # type: ignore[import-not-found]
    except ImportError:
        _structural_schema_check(obj)
        return
    schema = json.loads(_SCHEMA_PATH.read_text())
    jsonschema.validate(instance=obj, schema=schema)


def test_schema_file_is_valid_json() -> None:
    schema = json.loads(_SCHEMA_PATH.read_text())
    assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"
    assert set(schema["required"]) == {
        "schema_version",
        "total",
        "malformed",
        "error_rate",
        "top_paths",
        "status_counts",
        "class_counts",
    }


def test_render_text_sample_verbatim(temporal_log: Path) -> None:
    """The rendered text sample matches the documented CLI_UX.md sample."""
    text = render_text(_report(temporal_log), top=10, status=True, version="1.0.0")
    expected = (
        "loganalyze 1.0.0 report\n"
        "total: 9\n"
        "malformed: 2\n"
        "error_rate: 0.2222\n"
        "top paths (top 10):\n"
        "  1 /a\n"
        "  1 /after-until\n"
        "  1 /also-midnight-utc\n"
        "  1 /at-until\n"
        "  1 /before\n"
        "  1 /in-until\n"
        "  1 /just-in\n"
        "  1 /kolkata-midnight-utc\n"
        "  1 /same-instant-as-since\n"
        "classes:\n"
        "  1xx: 0\n"
        "  2xx: 7\n"
        "  3xx: 0\n"
        "  4xx: 1\n"
        "  5xx: 1\n"
        "status:\n"
        "  200: 7\n"
        "  404: 1\n"
        "  500: 1\n"
    )
    assert text == expected


def test_render_text_status_gated(temporal_log: Path) -> None:
    """The exact status histogram appears only under status=True (AC-17)."""
    without = render_text(_report(temporal_log), top=10, status=False, version="1.0.0")
    with_status = render_text(
        _report(temporal_log), top=10, status=True, version="1.0.0"
    )
    assert "status:" not in without
    assert "status:" in with_status
    # class rollup is always present in both
    assert "classes:" in without
    assert "classes:" in with_status


def test_render_text_top_zero_no_rows(temporal_log: Path) -> None:
    text = render_text(_report(temporal_log), top=0, status=False, version="1.0.0")
    assert "top paths (top 0):" in text
    # No indented path rows should follow the header.
    lines = text.splitlines()
    idx = lines.index("top paths (top 0):")
    assert lines[idx + 1] == "classes:"
