# loganalyze

Stream a web access log and print an aggregate report — top paths, status breakdown, and error rate — as human text or JSON.

## What this is

`loganalyze` is a command-line tool that reads a Common Log Format (CLF) access
log from a file or from stdin and prints a summary: total requests, malformed
lines, error rate, the most frequently requested paths, an HTTP status-class
rollup, and (optionally) an exact status-code histogram. Output is either
human-readable text or a stable, versioned JSON document. The log is streamed one
line at a time, so peak memory scales with the number of distinct paths and status
codes rather than the size of the log. It is Python ≥ 3.11, standard-library only —
no third-party dependencies, no network access, and no filesystem writes.

## Install

No installation needed — standard library only, Python ≥ 3.11. The package lives
under `solution/`, so put that directory on the import path. Either install it
editable:

```
pip install -e solution/
```

...or run the module with `solution/` on `PYTHONPATH`:

```
PYTHONPATH=solution python -m loganalyze [options] [FILE]
```

## Usage

```
loganalyze [-h] [--version] [--top N] [--status] [--since ISO]
           [--until ISO] [--format {text,json}] [FILE]
```

`FILE` is optional; omit it or pass `-` to read from stdin.

### Text report with the status histogram

```
PYTHONPATH=solution python -m loganalyze --status .ai/hard_parts/slot_2/fixtures.log
```

Expected output (stdout; the malformed-line warning goes to stderr):

```
loganalyze 1.0.0 report
total: 9
malformed: 2
error_rate: 0.2222
top paths (top 10):
  1 /a
  1 /after-until
  1 /also-midnight-utc
  1 /at-until
  1 /before
  1 /in-until
  1 /just-in
  1 /kolkata-midnight-utc
  1 /same-instant-as-since
classes:
  1xx: 0
  2xx: 7
  3xx: 0
  4xx: 1
  5xx: 1
status:
  200: 7
  404: 1
  500: 1
```

### JSON output

```
PYTHONPATH=solution python -m loganalyze --format json .ai/hard_parts/slot_2/fixtures.log
```

Expected output (a single JSON document on stdout; diagnostics go only to stderr):

```
{"class_counts": {"1xx": 0, "2xx": 7, "3xx": 0, "4xx": 1, "5xx": 1}, "error_rate": 0.2222222222222222, "malformed": 2, "schema_version": "1.0", "status_counts": {"200": 7, "404": 1, "500": 1}, "top_paths": [{"count": 1, "path": "/a"}, {"count": 1, "path": "/after-until"}, {"count": 1, "path": "/also-midnight-utc"}, {"count": 1, "path": "/at-until"}, {"count": 1, "path": "/before"}, {"count": 1, "path": "/in-until"}, {"count": 1, "path": "/just-in"}, {"count": 1, "path": "/kolkata-midnight-utc"}, {"count": 1, "path": "/same-instant-as-since"}], "total": 9}
```

### Reading from stdin

```
cat access.log | PYTHONPATH=solution python -m loganalyze
```

## Notes

- Exit codes: `0` success, `1` runtime error (e.g. file cannot be opened), `2`
  usage error (bad arguments, unparseable `--since`/`--until`, negative `--top`).
- `--format json` writes only JSON to stdout; the malformed-line warning
  (`loganalyze: warning: <N> malformed line(s) skipped`) and all other diagnostics
  go to stderr.
- Run `python -m loganalyze --help` for the full contract, including the exit-code
  table and the three documented interpretation choices. `design/CLI_UX.md` is the
  authoritative design reference.
