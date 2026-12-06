"""Streaming reader for the tracking JSON: only the part of the ball track a window needs.

Rules fixed here (each has a named test):

- The file is streamed with ijson over ``frames.item`` and never loaded whole; reading stops as
  soon as the track is complete, so a window early in the match never touches the rest.
- The track reaches beyond the window on both sides. Let ``before`` be the last positioned sample
  at or before the window's first frame and ``after`` the first at or after its last frame. The
  track starts at the last positioned sample at or before ``before - context_frames`` and ends at
  the first positioned sample at or after ``after + context_frames``; where the file has no such
  sample it starts or ends at its own first or last sample. The context is counted from the
  nearest positioned sample, so a window inside a run without a ball still gets real motion
  beyond the run, and the camera path does not depend on where the window was cut. With
  ``context_frames = 0`` the track is exactly ``before`` to ``after``. Samples without a ball in
  between stay, as NaN.
- ``frame_idx`` is taken from the file and must advance by exactly ``stride`` from record to
  record: a repeated, decreasing or skipped number is a broken file, never repaired on the fly.
- Each record also yields ``ball.y`` (NaN with no ball; a non-finite y is an error like x) and the
  median of ``bbox[3] - bbox[1]`` over its ``players`` array (referees and goalkeepers included;
  an empty array gives NaN). A record without a ``players`` list, or a player without a 4-number
  ``bbox``, is a ``TrackingError``: the zoom signal is never guessed.
- ijson hands back ``Decimal`` for non-integer numbers; everything is converted here, so only
  ``int``, ``float`` and ``None`` leave this module's ijson wrappers.
"""

import math
from collections.abc import Iterator
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import BinaryIO, NamedTuple

import ijson
import numpy as np

from ai_reel_montage.core.camera import BallTrack
from ai_reel_montage.core.window import FrameRange


class TrackingError(RuntimeError):
    """The tracking file cannot be read, is not the expected JSON, or contradicts the recording."""


@dataclass(frozen=True)
class TrackingMetadata:
    """The two header values the engine relies on."""

    video_fps: Fraction
    stride: int


class Sample(NamedTuple):
    """One record: frame, ball x and y (``None`` / NaN without a ball), median player box height."""

    frame_idx: int
    x: float | None
    y: float
    box_height: float


def _is_integer(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_number(value: object) -> bool:
    return isinstance(value, int | float | Decimal) and not isinstance(value, bool)


def _median_box_height(frame_idx: int, players: object) -> float:
    """Median of ``bbox[3] - bbox[1]`` over the players of one record; NaN with no player."""
    if not isinstance(players, list):
        raise TrackingError(f"frame {frame_idx}: record has no players list")
    heights: list[float] = []
    for player in players:
        bbox = player.get("bbox") if isinstance(player, dict) else None
        if not isinstance(bbox, list) or len(bbox) != 4 or not all(_is_number(v) for v in bbox):
            raise TrackingError(f"frame {frame_idx}: player without a bbox of four numbers")
        height = float(bbox[3]) - float(bbox[1])
        if not math.isfinite(height):
            raise TrackingError(f"frame {frame_idx}: player bbox is not finite")
        heights.append(height)
    return float(np.median(heights)) if heights else math.nan


def _sample(record: object) -> Sample:
    """One ``frames`` element as a ``Sample``; anything else is an error."""
    if not isinstance(record, dict) or "frame_idx" not in record:
        raise TrackingError(f"tracking record without frame_idx: {record!r:.80}")
    frame_idx = record["frame_idx"]
    if not _is_integer(frame_idx):
        raise TrackingError(f"frame {frame_idx!r}: frame_idx is not an integer")
    if "ball" not in record:
        raise TrackingError(f"frame {frame_idx}: record has no ball field")
    ball = record["ball"]
    box = _median_box_height(int(frame_idx), record.get("players"))
    if ball is None:
        return Sample(int(frame_idx), None, math.nan, box)
    if not isinstance(ball, dict) or not _is_number(ball.get("x")):
        raise TrackingError(
            f"frame {frame_idx}: ball is neither null nor an object with a number x"
        )
    x = float(ball["x"])
    if not math.isfinite(x):
        raise TrackingError(f"frame {frame_idx}: ball x is not finite")
    if not _is_number(ball.get("y")):
        raise TrackingError(f"frame {frame_idx}: ball has no number y")
    y = float(ball["y"])
    if not math.isfinite(y):
        raise TrackingError(f"frame {frame_idx}: ball y is not finite")
    return Sample(int(frame_idx), x, y, box)


def _samples(stream: BinaryIO, stride: int) -> Iterator[Sample]:
    """Stream ``frames.item`` as typed samples, checking that ``frame_idx`` advances by stride."""
    previous: int | None = None
    try:
        for record in ijson.items(stream, "frames.item"):
            sample = _sample(record)
            frame_idx = sample.frame_idx
            if previous is not None and frame_idx != previous + stride:
                raise TrackingError(
                    f"frame {frame_idx}: expected frame {previous + stride} after frame "
                    f"{previous} (stride {stride}); the file repeats, reverses or skips frames"
                )
            previous = frame_idx
            yield sample
    except ijson.JSONError as error:
        raise TrackingError(f"tracking file is not valid JSON: {error}") from error


def read_ball_track(
    stream: BinaryIO, frames: FrameRange, stride: int, context_frames: int
) -> BallTrack:
    """The ball track a window needs, with ``context_frames`` of track beyond each nearest position.

    One streaming pass; memory is bounded by the kept track. Stops reading at the first positioned
    sample at or after ``after + context_frames``, where ``after`` is the first positioned sample
    at or after the window's last frame.
    """
    if context_frames < 0:
        raise ValueError(f"context_frames must not be negative: {context_frames}")
    first = frames.start_frame
    last = frames.start_frame + frames.n_frames - 1
    kept: list[Sample] = []
    end_target: int | None = None
    for sample in _samples(stream, stride):
        frame_idx = sample.frame_idx
        kept.append(sample)
        if sample.x is None:
            continue
        if frame_idx <= first:
            # A nearer position at or before the window moves the start up to the last position
            # at or before it minus the context; the part of the track before that is dropped.
            threshold = frame_idx - context_frames
            start = 0
            for index, entry in enumerate(kept):
                if entry.frame_idx > threshold:
                    break
                if entry.x is not None:
                    start = index
            del kept[:start]
        if end_target is None and frame_idx >= last:
            end_target = frame_idx + context_frames
        if end_target is not None and frame_idx >= end_target:
            break
    return BallTrack(
        frame_idx=np.array([k.frame_idx for k in kept], dtype=np.int64),
        x=np.array([math.nan if k.x is None else k.x for k in kept], dtype=np.float64),
        y=np.array([k.y for k in kept], dtype=np.float64),
        box_height=np.array([k.box_height for k in kept], dtype=np.float64),
    )


def read_metadata(stream: BinaryIO) -> TrackingMetadata:
    """``metadata.video_fps`` (exact) and ``metadata.stride``; both are required."""
    try:
        metadata = next(iter(ijson.items(stream, "metadata")), None)
    except ijson.JSONError as error:
        raise TrackingError(f"tracking file is not valid JSON: {error}") from error
    if not isinstance(metadata, dict):
        raise TrackingError("tracking file has no metadata object")
    fps = metadata.get("video_fps")
    if isinstance(fps, bool) or not isinstance(fps, int | float | Decimal) or fps <= 0:
        raise TrackingError(f"metadata.video_fps is missing or not a positive number: {fps!r}")
    stride = metadata.get("stride")
    if isinstance(stride, bool) or not isinstance(stride, int) or stride <= 0:
        raise TrackingError(f"metadata.stride is missing or not a positive integer: {stride!r}")
    return TrackingMetadata(video_fps=Fraction(fps), stride=stride)


def load_ball_track(
    path: Path, frames: FrameRange, fps: Fraction, context_frames: int
) -> BallTrack:
    """Open the tracking file, check it matches the recording's fps, read the window's track."""
    try:
        with path.open("rb") as stream:
            metadata = read_metadata(stream)
            if metadata.video_fps != fps:
                raise TrackingError(
                    f"tracking file was made for {metadata.video_fps} fps, "
                    f"the recording has {fps} fps"
                )
            # ijson reads ahead in blocks: after the metadata read the handle sits far into the
            # file and a second ijson call on it fails with a lexical error.
            stream.seek(0)
            return read_ball_track(stream, frames, metadata.stride, context_frames)
    except OSError as error:
        raise TrackingError(f"cannot read tracking file {path}: {error}") from error
