"""Command-line entrypoint for loganalyze.

This is the orchestration layer (task_05). It parses the exact argument
grammar, resolves the input source (FILE / ``-`` / stdin), pre-validates the
time bounds (fail-fast), drives the single streaming :func:`aggregate.aggregate`
pass, dispatches to a reporter (:mod:`loganalyze.report`), emits the malformed
warning, and maps every error class to the correct process exit code.

Exit-code contract:

* **0** - success, including empty input, all-malformed input, an empty or
  inverted time window, ``--help`` and ``--version``.
* **1** - runtime error: missing FILE, a directory given as FILE, an unreadable
  file, or any I/O error. Reported to stderr as ``loganalyze: error: <msg>``.
* **2** - usage error: unknown/invalid flag, bad ``--format``, an unparseable
  ``--since``/``--until``, a negative or non-integer ``--top``, or more than one
  positional argument. Usage text goes to stderr (argparse default).
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from typing import BinaryIO

from loganalyze import __version__
from loganalyze.aggregate import aggregate
from loganalyze.report import render_json, render_text
from loganalyze.temporal import BoundError, parse_bound

_PROG = "loganalyze"

# Self-sufficient --help epilogue (AC-24/AC-27). This text embeds the exit-code
# table and the three committed ambiguity resolutions so that `--help` alone
# fully documents the contract. It is reproduced VERBATIM in design/CLI_UX.md;
# a test (task_08) pins the two copies together. Keep this the single source of
# truth for the wording -- edit here, then re-sync CLI_UX.md.
_EPILOG = """\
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
"""


class _ArgumentParser(argparse.ArgumentParser):
    """``argparse.ArgumentParser`` that always exits ``2`` on usage errors.

    ``argparse`` already exits ``2`` from :meth:`error`, but subclassing keeps
    the program name stable and documents the contract in one place. Usage text
    is written to stderr by the base implementation.
    """

    def error(self, message: str) -> None:  # type: ignore[override]
        """Print usage + ``message`` to stderr and exit with code ``2``."""
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.prog}: error: {message}\n")


def _nonneg_int(value: str) -> int:
    """Parse ``--top``: a base-10 integer that must be ``>= 0``.

    Raises:
        argparse.ArgumentTypeError: If ``value`` is not an integer or is
            negative. argparse maps this to a usage error (exit 2).
    """
    try:
        parsed = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"invalid int value: {value!r}") from None
    if parsed < 0:
        raise argparse.ArgumentTypeError(f"must be >= 0, got {parsed}")
    return parsed


def _build_parser() -> _ArgumentParser:
    """Construct the argument parser for the exact grammar (AC-2)."""
    parser = _ArgumentParser(
        prog=_PROG,
        description="Analyze a Common Log Format access log.",
        epilog=_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--version",
        action="version",
        version=__version__,
        help="print the version and exit",
    )
    parser.add_argument(
        "--top",
        type=_nonneg_int,
        default=10,
        metavar="N",
        help="show the N most frequent paths (default: 10; 0 = no path rows)",
    )
    parser.add_argument(
        "--status",
        action="store_true",
        help="include the exact status-code breakdown in text output",
    )
    parser.add_argument(
        "--since",
        metavar="ISO",
        help="only count entries at or after this ISO-8601 instant",
    )
    parser.add_argument(
        "--until",
        metavar="ISO",
        help="only count entries at or before this ISO-8601 instant",
    )
    parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="output format (default: text)",
    )
    parser.add_argument(
        "file",
        nargs="?",
        metavar="FILE",
        help="log file to read; omit or use '-' to read stdin",
    )
    return parser


@contextmanager
def _open_source(path: str | None) -> Iterator[BinaryIO]:
    """Yield a binary line source for ``path`` (``None``/``-`` means stdin).

    stdin's buffer is yielded without being closed. A real file is opened in
    binary mode and closed on exit. I/O failures propagate as ``OSError``
    subclasses for the caller to map to exit code 1.
    """
    if path is None or path == "-":
        yield sys.stdin.buffer
        return
    handle = open(path, "rb")  # noqa: SIM115 - closed via the context manager
    try:
        yield handle
    finally:
        handle.close()


def main(argv: list[str]) -> int:
    """Parse ``argv``, run the pipeline, and return the process exit code.

    Args:
        argv: Argument list, typically ``sys.argv[1:]``.

    Returns:
        The process exit code: ``0`` on success, ``1`` on a runtime/I/O error,
        ``2`` on a usage error. ``--help``/``--version`` exit ``0`` via argparse
        (raising :class:`SystemExit`, which this function re-raises).
    """
    parser = _build_parser()
    args = parser.parse_args(argv)

    # Fail fast on bad bounds BEFORE opening or streaming the input (AC-14).
    try:
        since = parse_bound(args.since) if args.since is not None else None
        until = parse_bound(args.until) if args.until is not None else None
    except BoundError as exc:
        parser.error(str(exc))
        return 2  # unreachable: parser.error exits, but keeps types honest

    # Open the input and run the single streaming aggregation pass.
    try:
        with _open_source(args.file) as source:
            report = aggregate(source, since, until)
    except (FileNotFoundError, IsADirectoryError, PermissionError, OSError) as exc:
        message = getattr(exc, "strerror", None) or str(exc)
        name = getattr(exc, "filename", None) or args.file
        detail = f"{name}: {message}" if name else message
        print(f"{_PROG}: error: {detail}", file=sys.stderr)
        return 1

    # Render to stdout; keep stdout clean of diagnostics under --format json.
    if args.format == "json":
        sys.stdout.write(render_json(report, top=args.top, version=__version__))
    else:
        sys.stdout.write(
            render_text(
                report,
                top=args.top,
                status=args.status,
                version=__version__,
            )
        )

    # Exactly one malformed warning line, to stderr only (AC-8).
    if report.malformed >= 1:
        print(
            f"{_PROG}: warning: {report.malformed} malformed line(s) skipped",
            file=sys.stderr,
        )

    return 0
