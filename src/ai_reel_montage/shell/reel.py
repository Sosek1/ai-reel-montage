"""The reel's orchestration (IO shell): one window becomes a part or a named drop; the survivors
are joined.

Rules fixed here (each has a named test):

- The per-window sequence is read -> path -> geometry -> check -> render, in that order, and the
  render only ever receives the geometry object that passed ``check_follow`` (S-02 review F4).
- ``TrackingError``, ``CameraPathError`` and ``VideoError`` drop only their window, each under a
  reason of ``core.reel``; nothing else is caught here, and every exception caught has a reason.
- Parts are named by their position in the sorted list, in a temporary directory that is removed
  on every path, so the concat list does not depend on how a window was typed and a repeated
  window cannot collide with itself.
- With no surviving window nothing is joined and nothing is written.
- A join that fails still says which windows had already dropped (``ReelJoinError.dropped``).
"""

import re
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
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
from ai_reel_montage.core.framing import CropBox
from ai_reel_montage.core.reel import FailureReason, ReelWindow, total_frames, track_reaches
from ai_reel_montage.shell.tracking import TrackingError, load_ball_track
from ai_reel_montage.shell.video import SourceInfo, VideoError, join_parts, render_part

# The one place an exception becomes a reason. The ``except`` below is built from this table, so a
# class cannot be caught without being classified; a test also walks every handler in this module.
EXCEPTION_REASONS: dict[type[Exception], FailureReason] = {
    TrackingError: FailureReason.TRACKING_READ,
    CameraPathError: FailureReason.CAMERA_PATH,
    VideoError: FailureReason.RENDER,
}
_CAUGHT = tuple(EXCEPTION_REASONS)

# The parts' directory path ends up inside the concat list; only these characters are accepted.
_SAFE_DIRECTORY = re.compile(r"^[A-Za-z0-9_./-]+$")


@dataclass(frozen=True)
class RenderedPart:
    """A window rendered into ``path``; ``tracking_reached`` is None when no tracking was given."""

    window: ReelWindow
    path: Path
    summary: str
    tracking_reached: bool | None


@dataclass(frozen=True)
class DroppedWindow:
    """A window that cannot be part of the reel, with the reason and the message to show."""

    window: ReelWindow
    reason: FailureReason
    message: str


@dataclass(frozen=True)
class ReelResult:
    """What the reel holds, in order, and what it lost; with no ``kept`` nothing was written."""

    kept: tuple[RenderedPart, ...]
    dropped: tuple[DroppedWindow, ...]

    @property
    def n_frames(self) -> int:
        return total_frames(part.window for part in self.kept)


class ReelJoinError(VideoError):
    """The join failed; ``dropped`` holds the windows that had already dropped before it."""

    def __init__(self, message: str, dropped: tuple[DroppedWindow, ...]) -> None:
        super().__init__(message)
        self.dropped = dropped


def reason_for(exc: Exception) -> FailureReason:
    """The failure reason of a caught exception; an unclassified one is a bug, not a drop."""
    for cls, reason in EXCEPTION_REASONS.items():
        if isinstance(exc, cls):
            return reason
    raise exc


def _follow(
    tracking: Path, window: ReelWindow, info: SourceInfo
) -> tuple[RenderWindows, str, bool]:
    """Read the track, build the camera path, its geometry and the check; raises on a miss.

    Order is fixed: read -> path -> geometry -> check; the render only ever sees the geometry that
    passed the check, in x and y.
    """
    frames, fps = window.frames, info.fps
    track = load_ball_track(tracking, frames, fps, context_frames(fps))
    path = camera_path(frames, track, info.width, info.height, fps)
    windows = scale_geometry(path, info.width, info.height)
    check = check_follow(
        windows,
        path,
        ball_centre(frames, track),
        ball_centre_y(frames, track),
        info.width,
        info.height,
    )
    if not check.passed:
        raise CameraPathError(
            f"ball outside the crop in {check.tracked - check.inside} of "
            f"{check.tracked} tracked frames"
        )
    # The crop width in source pixels, from the integer window actually rendered.
    shown = np.round(OUT_W * info.width / windows.scaled_w)
    summary = (
        f"ball inside crop in {check.inside}/{check.tracked} tracked frames, "
        f"{check.fallback} frames on fallback, "
        f"width {int(shown.min())}-{int(shown.max())} px (median {int(np.median(shown))})"
    )
    return windows, summary, track_reaches(track, frames)


def render_window(  # noqa: PLR0913, PLR0917 - one argument per ingredient of a window's render
    source: Path,
    info: SourceInfo,
    crop: CropBox,
    window: ReelWindow,
    tracking: Path | None,
    part: Path,
) -> RenderedPart | DroppedWindow:
    """One window as a rendered part at ``part``, or the reason it dropped."""
    try:
        windows = None
        summary = "centre crop"
        reached: bool | None = None
        if tracking is not None:
            windows, summary, reached = _follow(tracking, window, info)
        render_part(source, window.frames, info.fps, crop, part, windows=windows)
    except _CAUGHT as exc:
        return DroppedWindow(window, reason_for(exc), str(exc))
    return RenderedPart(window, part, summary, reached)


def make_reel(  # noqa: PLR0913, PLR0917 - one argument per ingredient of the reel
    source: Path,
    info: SourceInfo,
    crop: CropBox,
    windows: Sequence[ReelWindow],
    tracking: Path | None,
    output: Path,
) -> ReelResult:
    """Render ``windows`` (already in match order) into parts, join the survivors into ``output``.

    ``crop`` is the recording's 9:16 crop, resolved by the caller's pre-check. Raises
    ``ReelJoinError`` (a ``VideoError`` carrying the windows already dropped) when the join itself
    fails. With no survivor nothing is joined and an existing ``output`` is untouched.
    """
    with tempfile.TemporaryDirectory(prefix="reel-parts-") as name:
        if not _SAFE_DIRECTORY.match(name):
            raise VideoError(f"temporary directory path {name!r} is unsafe in a concat list")
        directory = Path(name)
        kept: list[RenderedPart] = []
        dropped: list[DroppedWindow] = []
        for position, window in enumerate(windows):
            part = directory / f"part-{position:03d}.mkv"
            result = render_window(source, info, crop, window, tracking, part)
            if isinstance(result, RenderedPart):
                kept.append(result)
            else:
                dropped.append(result)
        if kept:
            try:
                join_parts(
                    source,
                    [(part.path, part.window.frames.n_frames) for part in kept],
                    info.fps,
                    output,
                    total_frames(part.window for part in kept),
                )
            except VideoError as exc:
                raise ReelJoinError(str(exc), tuple(dropped)) from exc
    return ReelResult(tuple(kept), tuple(dropped))
