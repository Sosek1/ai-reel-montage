"""Command-line entry point (IO shell). Argument parsing and wiring only; no montage logic.

Two kinds of error are kept apart. Usage errors (a missing, unknown or repeated argument) keep
argparse's own behaviour: ``parser.error`` prints the usage line and raises ``SystemExit(2)``.
Engine errors are returned by ``main`` as an exit code with one ``error: ...`` line on stderr:
2 for a bad input, tracking file, output or window, 1 for a probe, tracking, camera-path or render
failure.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from fractions import Fraction
from importlib.metadata import version
from pathlib import Path

import numpy as np

from ai_reel_montage.core.camera import (
    OUT_W,
    CameraPathError,
    RenderWindows,
    ball_centre,
    ball_centre_y,
    camera_path,
    check_follow,
    context_frames,
    scale_geometry,
)
from ai_reel_montage.core.framing import FramingError, centre_crop
from ai_reel_montage.core.window import FrameRange, WindowError, parse_window, to_frame_range
from ai_reel_montage.shell.tracking import TrackingError, load_ball_track
from ai_reel_montage.shell.video import VideoError, partial_path, probe_source, render_clip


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


def _follow(
    tracking: Path, frames: FrameRange, fps: Fraction, width: int, height: int
) -> tuple[RenderWindows, str]:
    """Read the track, build the camera path, its geometry and the check; raises on a miss.

    Order is fixed: read -> path -> geometry -> check; the render only ever sees a geometry that
    passed the check, in x and y.
    """
    track = load_ball_track(tracking, frames, fps, context_frames(fps))
    path = camera_path(frames, track, width, height, fps)
    windows = scale_geometry(path, width, height)
    check = check_follow(
        windows,
        path,
        ball_centre(frames, track),
        ball_centre_y(frames, track),
        width,
        height,
    )
    if not check.passed:
        raise CameraPathError(
            f"ball outside the crop in {check.tracked - check.inside} of "
            f"{check.tracked} tracked frames"
        )
    # The crop width in source pixels, from the integer window actually rendered.
    shown = np.round(OUT_W * width / windows.scaled_w)
    summary = (
        f"ball inside crop in {check.inside}/{check.tracked} tracked frames, "
        f"{check.fallback} frames on fallback, "
        f"width {int(shown.min())}-{int(shown.max())} px (median {int(np.median(shown))})"
    )
    return windows, summary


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
        crop = centre_crop(info.width, info.height)
        windows = None
        summary = "centre crop"
        if tracking is not None:
            windows, summary = _follow(tracking, frames, info.fps, info.width, info.height)
        render_clip(source, frames, info.fps, crop, output, windows=windows)
    except (WindowError, FramingError) as exc:
        return _fail(str(exc), 2)
    except (VideoError, TrackingError, CameraPathError) as exc:
        return _fail(str(exc), 1)

    seconds = float(frames.n_frames / info.fps)
    print(f"wrote {output}: {frames.n_frames} frames, {seconds:.2f} s, {summary}")
    return 0
