"""Command-line entry point (IO shell). Argument parsing and wiring only; no montage logic.

Two kinds of error are kept apart. Usage errors (a missing, unknown or repeated argument) keep
argparse's own behaviour: ``parser.error`` prints the usage line and raises ``SystemExit(2)``.
Engine errors are returned by ``main`` as an exit code with one ``error: ...`` line on stderr:
2 for a bad input, tracking file, output or window, 1 for a probe, join, or a window that could
not be read or rendered (the tracking, camera-path and render failures of a window).
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from importlib.metadata import version
from pathlib import Path

from ai_reel_montage.core.framing import FramingError
from ai_reel_montage.core.reel import ReelWindow
from ai_reel_montage.core.window import WindowError, parse_window, to_frame_range
from ai_reel_montage.shell.reel import make_reel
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
        help="window to render; each side is seconds or [h:]mm:ss[.fff], e.g. 10:04.78-10:14.78",
    )
    parser.add_argument(
        "--tracking",
        type=Path,
        metavar="PATH",
        help="ball tracking JSON; the crop follows the ball (optional, default: centre crop)",
    )
    parser.add_argument("--output", type=Path, metavar="PATH", help="clip file to write")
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
    if len(args.window) > 1:
        parser.error("--window may be given only once")

    return _run(args.input, args.window[0], args.output, args.tracking)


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


def _run(source: Path, window_text: str, output: Path, tracking: Path | None) -> int:
    problem = _path_problem(source, output, tracking)
    if problem is not None:
        return _fail(problem, 2)

    try:
        # Parsed before the probe: a malformed window is the caller's error (exit 2) whatever
        # the input turns out to be, and costs no subprocess.
        window = parse_window(window_text)
        info = probe_source(source)
        frames = to_frame_range(window, info.fps, info.total_frames)
        reel = make_reel(source, info, [ReelWindow(window_text, frames)], tracking, output)
    except (WindowError, FramingError) as exc:
        return _fail(str(exc), 2)
    except VideoError as exc:
        return _fail(str(exc), 1)

    if not reel.kept:
        # Every window was dropped: nothing was written.
        for drop in reel.dropped:
            _fail(drop.message, 1)
        return 1
    (part,) = reel.kept
    seconds = float(frames.n_frames / info.fps)
    print(f"wrote {output}: {frames.n_frames} frames, {seconds:.2f} s, {part.summary}")
    return 0
