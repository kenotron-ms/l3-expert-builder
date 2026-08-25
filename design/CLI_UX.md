# `loganalyze` — CLI UX Contract

`loganalyze` reads a Common Log Format (CLF) access log from a file or stdin and
prints a summary (top paths, HTTP status classes, error rate) as human-readable
text or as a stable JSON document.

This document is the human-facing contract for the command-line surface. The
verbatim `--help` block, the exit-code table, the rendered text sample, and the
three ambiguity resolutions below are reproduced by the binary exactly; a test
suite (task_08) pins the docs to the actual behavior so they cannot drift.

---

## Grammar

```
loganalyze [-h] [--version] [--top N] [--status] [--since ISO]
           [--until ISO] [--format {text,json}] [FILE]
```

- `FILE` is optional; omit it or pass `-` to read from stdin.
- Input is decoded as UTF-8 with `errors="replace"` and streamed one line at a
  time (the log is never fully materialized in memory).

---

## Options

| Option | Argument | Default | Meaning |
|---|---|---|---|
| `-h`, `--help` | — | — | Print help (this contract) and exit 0. |
| `--version` | — | — | Print the version (`1.0.0`) and exit 0. |
| `--top` | `N` | `10` | List the `N` most frequent paths. `0` = no path rows; negative is a usage error (exit 2). |
| `--status` | — | off | Include the exact status-code histogram in text output. |
| `--since` | `ISO` | unbounded | Count only entries at or after this ISO-8601 instant (inclusive). |
| `--until` | `ISO` | unbounded | Count only entries at or before this ISO-8601 instant (inclusive). |
| `--format` | `text` \| `json` | `text` | Output format. `json` writes only JSON to stdout. |

---

## Verbatim `--help`

The following is the exact output of `python -m loganalyze --help` (exit 0):

```
usage: loganalyze [-h] [--version] [--top N] [--status] [--since ISO]
                  [--until ISO] [--format {text,json}]
                  [FILE]

Analyze a Common Log Format access log.

positional arguments:
  FILE                  log file to read; omit or use '-' to read stdin

options:
  -h, --help            show this help message and exit
  --version             print the version and exit
  --top N               show the N most frequent paths (default: 10; 0 = no
                        path rows)
  --status              include the exact status-code breakdown in text output
  --since ISO           only count entries at or after this ISO-8601 instant
  --until ISO           only count entries at or before this ISO-8601 instant
  --format {text,json}  output format (default: text)

exit codes:
  0  success (includes empty input, all-malformed input, an empty or inverted
     time window, and --help / --version)
  1  runtime error: missing FILE, a directory given as FILE, an unreadable
     file, or any other I/O error (reported as 'loganalyze: error: <msg>')
  2  usage error: unknown/invalid flag, a bad --format, an unparseable --since
     or --until, a negative or non-integer --top, or extra positional arguments

ambiguity resolutions (applied identically to text and JSON output):
  1. A naive --since/--until (one with no timezone offset) is interpreted as UTC.
  2. Paths with equal counts are tie-broken by ascending path (lexicographic).
  3. --top 0 prints no path rows; a negative --top is a usage error (exit 2).
```

---

## Exit codes

| Code | Class | Triggers |
|---|---|---|
| `0` | success | Normal run, including empty input, all-malformed input, an empty or inverted time window, and `--help` / `--version`. |
| `1` | runtime error | Missing `FILE`, a directory given as `FILE`, an unreadable file, or any other I/O error. Reported to stderr as `loganalyze: error: <msg>`. |
| `2` | usage error | Unknown/invalid flag, a bad `--format`, an unparseable `--since`/`--until`, a negative or non-integer `--top`, or more than one positional argument. Usage text goes to stderr. |

Diagnostics never pollute stdout: malformed-line warnings and error messages go
to stderr, and under `--format json` stdout carries only the JSON document.

The malformed warning, emitted once when one or more lines could not be parsed,
has the exact form:

```
loganalyze: warning: <N> malformed line(s) skipped
```

---

## Rendered text sample

Running the tool over the temporal fixture with the status histogram enabled:

```
python -m loganalyze fixtures.log --status
```

produces exactly (stdout, exit 0):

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

Note the ascending-path tie-break: all nine paths have count `1`, so they are
ordered lexicographically. The two unparseable lines (a bad month name and a
free-text line) are counted as `malformed` and trigger a single stderr warning;
`error_rate` is `(4xx + 5xx) / total = 2 / 9 = 0.2222` at fixed 4-decimal
precision.

---

## Ambiguity resolutions

These three choices are committed, documented once, and applied identically to
text and JSON output (AC-27). They match the `--help` epilogue verbatim and the
code behavior.

1. **Naive `--since`/`--until` are interpreted as UTC.** An ISO-8601 bound with
   no timezone offset (e.g. `2021-01-01T00:00:00`) is anchored to UTC before any
   comparison, so aware/naive mixing can never raise and results are stable
   regardless of the host timezone.
2. **Tie-break for equal path counts is ascending path (lexicographic).** When
   two paths share a count, the lexicographically smaller path is listed first,
   making `--top` output deterministic across hash seeds.
3. **`--top 0` prints no path rows; a negative `--top` is a usage error (exit
   2).** `0` is valid and suppresses the path rows (the header still prints);
   any negative value is rejected at the argument-parsing layer.
