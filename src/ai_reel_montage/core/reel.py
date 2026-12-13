"""The reel's pure part: match order, the frame total, and what a failure does to the run.

Rules fixed here (each has a named test):

- Windows are put in match order by ``(start_frame, n_frames)``; exact ties keep the order they
  were given in (``sorted`` is stable). The result does not depend on the order typed.
- Overlapping, touching and repeated windows are kept as given: nothing is merged or removed.
- The reel's expected frame total is the sum of its windows' frames, overlaps counted every time.
- A failure either drops only its own window or refuses the whole run (settled decision V1).
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from enum import Enum
from fractions import Fraction

from ai_reel_montage.core.camera import BallTrack
from ai_reel_montage.core.window import (
    EmptyWindowError,
    FrameRange,
    OutsideRecordingError,
    Window,
    WindowError,
    parse_window,
    to_frame_range,
)


@dataclass(frozen=True)
class ReelWindow:
    """A window as the user typed it, plus the source frames it resolves to."""

    text: str
    frames: FrameRange


class FailureReason(Enum):
    """Why a window cannot be part of the reel."""

    MALFORMED_WINDOW = "malformed window"
    EMPTY_OR_REVERSED_WINDOW = "empty or reversed window"
    OUTSIDE_RECORDING = "window outside the recording"
    UNUSABLE_CROP = "unusable crop"
    TRACKING_READ = "tracking read failure"
    CAMERA_PATH = "camera path failure"
    RENDER = "render failure"


# V1: known in under a second and before anything renders, so they refuse the whole run.
_RUN_LEVEL = frozenset(
    {
        FailureReason.MALFORMED_WINDOW,
        FailureReason.EMPTY_OR_REVERSED_WINDOW,
        FailureReason.OUTSIDE_RECORDING,
        FailureReason.UNUSABLE_CROP,
    }
)


def refuses_run(reason: FailureReason) -> bool:
    """True when ``reason`` refuses the whole run; False when it drops only its own window."""
    return reason in _RUN_LEVEL


class RunRefused(Exception):
    """A window the run cannot start with; ``reason`` is the run-level reason, str() the message."""

    def __init__(self, reason: FailureReason, message: str) -> None:
        super().__init__(message)
        self.reason = reason


def parse_windows(texts: Sequence[str]) -> tuple[Window, ...]:
    """Parse every window as typed; the first malformed one refuses the run."""
    try:
        return tuple(parse_window(text) for text in texts)
    except WindowError as exc:
        raise RunRefused(FailureReason.MALFORMED_WINDOW, str(exc)) from exc


def resolve_windows(
    texts: Sequence[str], windows: Sequence[Window], fps: Fraction, total_frames: int
) -> tuple[ReelWindow, ...]:
    """The windows as frames of the recording, in match order; the first bad one refuses the run."""
    resolved: list[ReelWindow] = []
    for text, window in zip(texts, windows, strict=True):
        try:
            resolved.append(ReelWindow(text, to_frame_range(window, fps, total_frames)))
        except EmptyWindowError as exc:
            raise RunRefused(FailureReason.EMPTY_OR_REVERSED_WINDOW, str(exc)) from exc
        except OutsideRecordingError as exc:
            raise RunRefused(FailureReason.OUTSIDE_RECORDING, str(exc)) from exc
    return order_windows(resolved)


def order_windows(windows: Iterable[ReelWindow]) -> tuple[ReelWindow, ...]:
    """Windows in match order: by ``(start_frame, n_frames)``, input order kept on exact ties."""
    return tuple(sorted(windows, key=lambda w: (w.frames.start_frame, w.frames.n_frames)))


def total_frames(windows: Iterable[ReelWindow]) -> int:
    """The frames the reel should hold: the sum over its windows, overlaps counted each time."""
    return sum(w.frames.n_frames for w in windows)


def track_reaches(track: BallTrack, frames: FrameRange) -> bool:
    """True when the tracking file covers the window's last frame (settled decision V4).

    The reader stops at the end of the file, so a track whose last sample, plus the stride the
    samples are spaced by, still falls short of the window's last frame means the file ended
    before the window did. A track of one sample has no stride; it must hold the frame itself.
    """
    if len(track.frame_idx) == 0:
        return False
    last = frames.start_frame + frames.n_frames - 1
    end = int(track.frame_idx[-1])
    if len(track.frame_idx) == 1:
        return end >= last
    stride = int(track.frame_idx[-1] - track.frame_idx[-2])
    return end + stride > last
