# `loganalyze` — User Stories

Eight user stories (US-1..US-8) driving the `loganalyze` CLI, each written as
"As a … I want … so that …" and traced to the acceptance criteria / functional
requirements it satisfies. Together they cover input sources, output formats,
time-window filtering, malformed tolerance, determinism, and the exit-code
contract.

---

## US-1 — Summarize a log file

**As a** site operator
**I want** to point `loganalyze` at a CLF access-log file and get a summary of
the most frequent paths, HTTP status classes, and the error rate
**so that** I can understand traffic and failures at a glance without writing
ad-hoc scripts.

- **Traces to:** AC-1 (file input), AC-5/AC-6 (top-N paths, status-class
  rollup), AC-9 (error rate), AC-2 (grammar).

---

## US-2 — Stream from stdin in a pipeline

**As a** DevOps engineer
**I want** to pipe log data into `loganalyze` (omit `FILE` or pass `-`) and have
it stream without loading the whole file into memory
**so that** I can analyze rotated, compressed-then-decompressed, or arbitrarily
large logs inside a shell pipeline.

- **Traces to:** AC-3 (stdin when `FILE` omitted), AC-4 (`-` means stdin),
  AC-23 (constant-memory streaming pass).

---

## US-3 — Machine-readable JSON for automation

**As a** platform / automation author
**I want** a `--format json` mode that prints only a stable, versioned JSON
document to stdout
**so that** I can feed the summary into dashboards, alerts, or other tools
without scraping human-formatted text.

- **Traces to:** AC-16 (JSON to stdout only), AC-18 (documented/versioned schema,
  `design/report.schema.json`), AC-17 (status detail available in both modes).

---

## US-4 — Restrict analysis to a time window

**As a** incident responder
**I want** to bound the analysis with `--since` and `--until` (inclusive,
independently optional)
**so that** I can focus on the exact window around an outage rather than the
whole file.

- **Traces to:** AC-12 (`--since`/`--until` filtering), AC-13 (inclusive
  boundaries), AC-15 (bounds independently optional; empty/inverted window is
  valid and yields zero in-window entries).

---

## US-5 — Predictable, timezone-safe bounds

**As a** operator working across regions
**I want** naive (offset-less) `--since`/`--until` values interpreted as UTC and
compared safely against timezone-aware log timestamps
**so that** results do not silently depend on the machine's local timezone and
the tool never crashes on aware/naive comparisons.

- **Traces to:** AC-27 (ambiguity resolution #1: naive bounds = UTC), AC-14
  (bad bounds rejected fail-fast before streaming, exit 2).

---

## US-6 — Tolerate malformed input

**As a** operator with imperfect logs
**I want** `loganalyze` to skip lines it cannot parse, count them, and warn once
on stderr rather than aborting
**so that** a few corrupt or non-CLF lines never prevent me from getting a
summary of the good ones.

- **Traces to:** AC-7 (malformed lines skipped, not fatal), AC-8 (single stderr
  warning `<N> malformed line(s) skipped`; blank lines ignored, not counted).

---

## US-7 — Deterministic, reproducible output

**As a** engineer diffing reports or writing tests
**I want** identical input to always produce byte-identical output, including a
stable ascending-path tie-break and a fixed class/`--top` shape
**so that** reports are diffable and CI assertions are reliable regardless of
`PYTHONHASHSEED`.

- **Traces to:** AC-22 (determinism across hash seeds), AC-27 (ambiguity
  resolution #2: ascending-path tie-break; resolution #3: `--top 0` = no rows).

---

## US-8 — Scriptable exit codes

**As a** shell-script / CI author
**I want** `loganalyze` to return `0` on success, `1` on runtime/I/O errors, and
`2` on usage errors, with a self-sufficient `--help`
**so that** I can branch on the outcome in scripts and learn the full contract
(options, exit codes, resolutions) from `--help` alone.

- **Traces to:** AC-19 (exit 0 success, incl. empty/all-malformed/empty-window),
  AC-20 (exit 1 runtime/I/O error), AC-21 (exit 2 usage error), AC-24 (`--help`
  is self-sufficient: exit-code table + three resolutions).
