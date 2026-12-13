"""The reel's pure part: match order, the frame total, and what a failure does to the run.

Rules fixed here (each has a named test):

- Windows are put in match order by ``(start_frame, n_frames)``; exact ties keep the order they
  were given in (``sorted`` is stable). The result does not depend on the order typed.
- Overlapping, touching and repeated windows are kept as given: nothing is merged or removed.
- The reel's expected frame total is the sum of its windows' frames, overlaps counted every time.
- A failure either drops only its own window or refuses the whole run (settled decision V1).
- Every run-level refusal is a ``RunRefused`` raised here, the unusable crop included, and its
  message names the window as the user typed it.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from enum import Enum
from fractions import Fraction

from ai_reel_montage.core.camera import BallTrack
from ai_reel_montage.core.framing import CropBox, FramingError, centre_crop
from ai_reel_montage.core.window import (
    EmptyWindowError,
    FrameRange,
    OutsideRecordingError,
    Window,
    WindowError,
    parse_window,
    recording_seconds,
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


def resolve_crop(width: int, height: int) -> CropBox:
    """The recording's 9:16 crop; a source that has none refuses the run (V1, unusable crop)."""
    try:
        return centre_crop(width, height)
    except FramingError as exc:
        raise RunRefused(FailureReason.UNUSABLE_CROP, str(exc)) from exc


def parse_windows(texts: Sequence[str]) -> tuple[Window, ...]:
    """Parse every window as typed; the first malformed one refuses the run.

    ``parse_window`` already quotes the typed text in every message it raises.
    """
    try:
        return tuple(parse_window(text) for text in texts)
    except WindowError as exc:
        raise RunRefused(FailureReason.MALFORMED_WINDOW, str(exc)) from exc


def resolve_windows(
    texts: Sequence[str], windows: Sequence[Window], fps: Fraction, total_frames: int
) -> tuple[ReelWindow, ...]:
    """The windows as frames of the recording, in match order; the first bad one refuses the run.

    The refusal names the window as the user typed it, not as it was normalised to seconds.
    """
    resolved: list[ReelWindow] = []
    for text, window in zip(texts, windows, strict=True):
        try:
            resolved.append(ReelWindow(text, to_frame_range(window, fps, total_frames)))
        except EmptyWindowError as exc:
            raise RunRefused(
                FailureReason.EMPTY_OR_REVERSED_WINDOW,
                f"window {text} is empty or reversed: it must cover at least one frame",
            ) from exc
        except OutsideRecordingError as exc:
            raise RunRefused(
                FailureReason.OUTSIDE_RECORDING,
                f"window {text} is outside the recording "
                f"({recording_seconds(total_frames, fps)} s)",
            ) from exc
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

    Why the last sample stands for the file and not for the ball: the reader keeps every record
    it passes, with a ball or without one, and checks that they advance by the file's stride. So
    the last two indices always differ by exactly the stride, and the last index is where the
    file ended (or where the reader stopped, which is past the window) - never where the ball was
    last seen. A window inside a run without a ball therefore still counts as reached.
    """
    if len(track.frame_idx) == 0:
        return False
    last = frames.start_frame + frames.n_frames - 1
    end = int(track.frame_idx[-1])
    if len(track.frame_idx) == 1:
        return end >= last
    stride = int(track.frame_idx[-1] - track.frame_idx[-2])
    return end + stride > last
