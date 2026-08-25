# loganalyze

`loganalyze` is a standard-library-only CLI that reads a Common Log Format (CLF)
access log from a file or stdin and prints a summary — total requests, malformed
lines, error rate, the most frequent paths, HTTP status classes, and (optionally)
an exact status-code histogram — as human-readable text or as a stable JSON
document. The log is streamed one line at a time and is never fully materialized
in memory.

## Requirements

- Python ≥ 3.11
- No third-party dependencies (standard library only).

## How to run

```
python -m loganalyze [options] [FILE]
```

The package lives at `solution/loganalyze/`, so `solution/` must be on the import
path. Either install it editable:

```
pip install -e solution/
```

…or invoke the module with the working directory set to `solution/`
(equivalently `PYTHONPATH=solution`):

```
cd solution && python -m loganalyze access.log
```

`FILE` is optional; omit it or pass `-` to read from stdin.

## Grammar

```
loganalyze [-h] [--version] [--top N] [--status] [--since ISO]
           [--until ISO] [--format {text,json}] [FILE]
```

## Options

- `-h`, `--help` — print the full help contract (including the exit-code table and
  the ambiguity resolutions) and exit 0.
- `--version` — print the version (`1.0.0`) and exit 0.
- `--top N` — list the `N` most frequent paths (default `10`). `0` prints no path
  rows; a negative value is a usage error (exit 2).
- `--status` — include the exact status-code histogram in text output.
- `--since ISO` — count only entries at or after this ISO-8601 instant (inclusive).
- `--until ISO` — count only entries at or before this ISO-8601 instant (inclusive).
- `--format {text,json}` — choose the output format (default `text`). `json` writes
  only JSON to stdout.

## Documented choices

Three interpretation points are resolved consistently in both the text and JSON
output. `design/CLI_UX.md` is the authoritative contract; the summary is:

1. **Naive `--since`/`--until` are interpreted as UTC.** A bound without an explicit
   offset (e.g. `2021-01-01T00:00:00`) is anchored to UTC before comparison.
2. **Ties in path frequency break by ascending path (lexicographic).** Paths with
   equal counts are ordered alphabetically.
3. **`--top 0` prints no path rows; a negative `--top` is a usage error (exit 2).**

## Exit codes

- `0` — success.
- `1` — runtime error (e.g. the input file cannot be opened/read); a
  `loganalyze: error: <detail>` message is written to stderr.
- `2` — usage error (bad arguments, unparseable `--since`/`--until`, negative
  `--top`); argparse-style diagnostics are written to stderr.

JSON output goes **only** to stdout; all diagnostics and the malformed-line
warning (`loganalyze: warning: <N> malformed line(s) skipped`) go to stderr, so
`--format json` output stays machine-parseable.

## Guarantees

Standard-library only, Python ≥ 3.11. The tool performs **no network access**, makes
**no filesystem writes**, and uses **no `eval`/`exec`**. Input is read and analyzed
in a single streaming pass.
