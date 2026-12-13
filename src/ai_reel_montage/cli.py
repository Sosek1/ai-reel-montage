"""Command-line entry point (IO shell). Argument parsing and wiring only; no montage logic.

Two kinds of error are kept apart. Usage errors (a missing or unknown argument) keep argparse's
own behaviour: ``parser.error`` prints the usage line and raises ``SystemExit(2)``.
Engine errors are returned by ``main`` as an exit code with one ``error: ...`` line on stderr:
2 for a bad input, tracking file, output or window (a malformed, reversed or out-of-range window
refuses the whole run before anything is rendered), 1 for a probe, join, or a run that lost every
window.

A window that cannot be read or rendered (tracking, camera-path or render failure) drops only
itself. The reel is then built from the others and ``main`` returns 0 *with* one ``error: ...``
line on stderr per dropped window; exit 0 therefore does not mean every window is in the reel.
The stdout line states it: ``K of N windows``, then the windows the reel holds, in match order.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from fractions import Fraction
from importlib.metadata import version
from pathlib import Path

from ai_reel_montage.core.framing import FramingError
from ai_reel_montage.core.reel import RunRefused, parse_windows, refuses_run, resolve_windows
from ai_reel_montage.shell.reel import ReelResult, RenderedPart, make_reel
from ai_reel_montage.shell.video import VideoError, partial_path, probe_source


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ai-reel-montage",
        description="Build a vertical 9:16 reel from a match recording, tracking data and windows.",
    )
    parser.add_argument("--version", action="store_true", help="print version and exit")
    parser.add_argument("--input", type=Path, metavar="PATH", help="match recording to cut from")
    parser.add_argument(
        "--window",
        action="append",
        metavar="A-B",
        help="window to render, repeatable; each side is seconds or [h:]mm:ss[.fff], "
        "e.g. 10:04.78-10:14.78",
    )
    parser.add_argument(
        "--tracking",
        type=Path,
        metavar="PATH",
        help="ball tracking JSON; the crop follows the ball (optional, default: centre crop)",
    )
    parser.add_argument("--output", type=Path, metavar="PATH", help="reel file to write")
    return parser


def _input_exists(path: Path) -> bool:
    return path.is_file()


def _tracking_exists(path: Path) -> bool:
    return path.is_file()


def _fail(message: str, code: int) -> int:
    print(f"error: {message}", file=sys.stderr)
    return code


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.version:
        print(version("ai-reel-montage"))
        return 0
    if args.input is None and args.window is None and args.output is None and args.tracking is None:
        parser.print_help()
        return 0
    missing = [
        flag
        for flag, value in (
            ("--input", args.input),
            ("--window", args.window),
            ("--output", args.output),
        )
        if value is None
    ]
    if missing:
        parser.error(f"the following arguments are required: {', '.join(missing)}")

    return _run(args.input, args.window, args.output, args.tracking)


def _path_problem(source: Path, output: Path, tracking: Path | None) -> str | None:
    """The first reason the given paths cannot be used, checked before anything is probed."""
    if not _input_exists(source):
        return f"input file not found: {source}"
    if tracking is not None and not _tracking_exists(tracking):
        return f"tracking file not found: {tracking}"
    # Both inputs are protected alike: the output is renamed over, and its temporary file is
    # written and removed, so an input in either place would be destroyed.
    inputs = (
        [(source, "input")]
        if tracking is None
        else [(source, "input"), (tracking, "tracking file")]
    )
    for path, name in inputs:
        if output.resolve() == path.resolve():
            return f"output would overwrite the {name}"
        if partial_path(output).resolve() == path.resolve():
            return f"the output's temporary file would overwrite the {name}"
    return None


def _run(source: Path, window_texts: list[str], output: Path, tracking: Path | None) -> int:
    problem = _path_problem(source, output, tracking)
    if problem is not None:
        return _fail(problem, 2)

    try:
        # Every window is parsed before the probe and range-checked before anything renders:
        # which of these refuse the run is core.reel's call (V1), asked once, here.
        parsed = parse_windows(window_texts)
        info = probe_source(source)
        windows = resolve_windows(window_texts, parsed, info.fps, info.total_frames)
        reel = make_reel(source, info, windows, tracking, output)
    except RunRefused as exc:
        if not refuses_run(exc.reason):
            raise
        return _fail(str(exc), 2)
    except FramingError as exc:
        return _fail(str(exc), 2)
    except VideoError as exc:
        return _fail(str(exc), 1)

    # With one window asked there is nothing to tell its drop apart from; the message stands alone.
    named = len(windows) > 1
    for drop in reel.dropped:
        _fail(f"window {drop.window.text} dropped: {drop.message}" if named else drop.message, 1)
    if not reel.kept:
        return 1
    print(_success(output, reel, len(windows), info.fps))
    return 0


def _detail(part: RenderedPart) -> str:
    # ``tracking_reached`` is None without a tracking file, True when the file covers the window.
    note = ", tracking file does not reach this window" if part.tracking_reached is False else ""
    return f"{part.summary}{note}"


def _success(output: Path, reel: ReelResult, asked: int, fps: Fraction) -> str:
    seconds = float(reel.n_frames / fps)
    head = f"wrote {output}: {reel.n_frames} frames, {seconds:.2f} s"
    if asked == 1:
        return f"{head}, {_detail(reel.kept[0])}"
    lines = [f"{head}, {len(reel.kept)} of {asked} windows"]
    lines += [
        f"  {part.window.text}: {part.window.frames.n_frames} frames, {_detail(part)}"
        for part in reel.kept
    ]
    return "\n".join(lines)
