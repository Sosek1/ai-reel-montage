"""Smoothed ball-following crop path: arrays in, arrays and text out.

Rules fixed here (each has a named test):

- The ball positions are fitted by an order-2 L2 smoother with a half-gain cut-off in Hz, on a
  grid of every source frame from the first to the last positioned sample: weight 1 at positioned
  samples and 0 elsewhere, so frames between samples, samples without a ball and the gap between
  tracked stretches are bridged by the same smooth path.
- The ball is kept near the crop centre by repeating the solve with the weight of every violating
  sample raised: a positioned sample violates when the clamped centre is farther from the ball than
  ``max_offset`` (or than the centred, clamped crop would be at the picture edge). Failing to
  converge is an error.
- The centre is clamped to ``crop_width / 2 .. source_width - crop_width / 2``; before the first
  and after the last positioned sample the nearest value is held.
- Crop x is ``centre - crop_width / 2`` rounded to the nearest even integer, ties upward
  (``2 * floor(v / 2 + 1/2)``; ``numpy.round`` would round ties to even), then clamped to
  ``0 .. source_width - crop_width``, the upper bound rounded down to even. ffmpeg silently
  rounds an odd x down, so x is even here, and silently clamps an x past the right edge, which is
  why ``check_follow`` refuses one.
- A frame is a fallback frame unless it coincides with a positioned sample or lies between two
  positioned samples that are neighbours in the track. With no position at all, every frame is a
  fallback frame at the centre crop's x.
- The check never counts a fallback frame as "inside", whatever position the fallback assumed.
"""

import math
from dataclasses import dataclass
from fractions import Fraction

import numpy as np
from numpy.typing import NDArray

from ai_reel_montage.core.framing import CropBox
from ai_reel_montage.core.smoothing import penalty_for_cutoff, smooth
from ai_reel_montage.core.window import FrameRange


class CameraPathError(ValueError):
    """A ball track or a crop path is inconsistent."""


def _frozen_copy[T: np.generic](values: NDArray[T]) -> NDArray[T]:
    copy = values.copy()
    copy.flags.writeable = False
    return copy


@dataclass(frozen=True, eq=False)
class BallTrack:
    """Ball x per sample; NaN means no ball in that sample. ``frame_idx`` strictly increases."""

    frame_idx: NDArray[np.int64]
    x: NDArray[np.float64]

    def __post_init__(self) -> None:
        if self.frame_idx.ndim != 1 or self.x.ndim != 1 or len(self.frame_idx) != len(self.x):
            raise CameraPathError("frame_idx and x must be one-dimensional and of equal length")
        if np.any(np.diff(self.frame_idx) <= 0):
            raise CameraPathError("frame_idx must be strictly increasing")
        object.__setattr__(self, "frame_idx", _frozen_copy(self.frame_idx))
        object.__setattr__(self, "x", _frozen_copy(self.x))


@dataclass(frozen=True, eq=False)
class CropPath:
    """One even crop x per output frame and a flag saying whether the fallback framed it."""

    x: NDArray[np.int64]
    fallback: NDArray[np.bool_]

    def __post_init__(self) -> None:
        if self.x.ndim != 1 or self.fallback.ndim != 1 or len(self.x) != len(self.fallback):
            raise CameraPathError("x and fallback must be one-dimensional and of equal length")
        if np.any(self.x < 0) or np.any(self.x % 2 != 0):
            raise CameraPathError("crop x must be even and non-negative")
        object.__setattr__(self, "x", _frozen_copy(self.x))
        object.__setattr__(self, "fallback", _frozen_copy(self.fallback))


@dataclass(frozen=True)
class FollowCheck:
    """``tracked`` + ``fallback`` is the number of output frames; ``inside`` <= ``tracked``."""

    tracked: int
    inside: int
    fallback: int

    @property
    def passed(self) -> bool:
        """The ball is inside the crop in every tracked frame (vacuously so with none)."""
        return self.inside == self.tracked


def _frame_numbers(frames: FrameRange) -> NDArray[np.int64]:
    return np.arange(frames.start_frame, frames.start_frame + frames.n_frames, dtype=np.int64)


def ball_centre(frames: FrameRange, track: BallTrack) -> NDArray[np.float64]:
    """Ball centre per output frame; all NaN when the track has no positioned sample."""
    positioned = ~np.isnan(track.x)
    if not positioned.any():
        return np.full(frames.n_frames, np.nan, dtype=np.float64)
    return np.asarray(
        np.interp(_frame_numbers(frames), track.frame_idx[positioned], track.x[positioned]),
        dtype=np.float64,
    )


def _fallback_flags(frames: FrameRange, track: BallTrack) -> NDArray[np.bool_]:
    n_samples = len(track.frame_idx)
    if n_samples == 0:
        return np.ones(frames.n_frames, dtype=np.bool_)
    positioned = ~np.isnan(track.x)
    numbers = _frame_numbers(frames)
    # Last sample at or before each frame; -1 when the frame precedes the track.
    before = np.searchsorted(track.frame_idx, numbers, side="right") - 1
    has_before = before >= 0
    safe_before = np.where(has_before, before, 0)
    on_sample = has_before & (track.frame_idx[safe_before] == numbers)
    has_after = before + 1 < n_samples
    safe_after = np.where(has_after, before + 1, 0)
    both_sides = has_before & has_after & positioned[safe_before] & positioned[safe_after]
    tracked = np.where(on_sample, positioned[safe_before], both_sides)
    return np.asarray(~tracked, dtype=np.bool_)


def even_round_up(values: NDArray[np.float64]) -> NDArray[np.int64]:
    """Nearest even integer, ties upward."""
    return (2 * np.floor(values / 2 + 0.5)).astype(np.int64)


@dataclass(frozen=True)
class PathParams:
    """Constants of the smoothed path; data, so that a later version may choose them per clip."""

    cutoff_hz: float = 0.25
    max_offset: float = 280.0
    weight_step: float = 1.3
    max_repeats: int = 200


DEFAULT_PARAMS = PathParams()


def context_frames(fps: Fraction, params: PathParams = DEFAULT_PARAMS) -> int:
    """Frames of track the smoother needs beyond a window's nearest positioned sample."""
    return math.ceil(1.5 / params.cutoff_hz * float(fps))


def _sample_step(track: BallTrack) -> int:
    steps = np.unique(np.diff(track.frame_idx))
    if len(steps) != 1:
        raise CameraPathError("track samples must be equally spaced to be smoothed")
    return int(steps[0])


def _smoothed_grid(
    frame_idx: NDArray[np.int64],
    x: NDArray[np.float64],
    penalty: float,
    bounds: tuple[float, float],
    params: PathParams,
) -> NDArray[np.float64]:
    """Unclamped centre on every frame from the first to the last positioned sample.

    The seam of the rule: a different way of producing the centre (a straight-pan path, say)
    replaces this function; the clamp, the rounding, the flags and the check do not depend on it.
    ``frame_idx`` and ``x`` are the positioned samples only, at least two of them. Inclusion is
    in here because another technique would get it another way (a box rather than reweighting).
    """
    first = int(frame_idx[0])
    size = int(frame_idx[-1]) - first + 1
    at = frame_idx - first
    values = np.zeros(size, dtype=np.float64)
    values[at] = x
    weights = np.zeros(size, dtype=np.float64)
    weights[at] = 1.0
    low, high = bounds
    # How far a centred, clamped crop is from the ball; the limit cannot be tighter than that.
    allowed = np.maximum(params.max_offset, np.abs(np.clip(x, low, high) - x))
    for repeat in range(params.max_repeats + 1):
        z = smooth(values, weights, penalty)
        violating = np.abs(np.clip(z[at], low, high) - x) > allowed
        if not violating.any():
            return z
        if repeat == params.max_repeats:
            break
        weights[at[violating]] *= params.weight_step
    raise CameraPathError(
        f"the ball stays more than {params.max_offset} px from the crop centre after "
        f"{params.max_repeats} repeats"
    )


# The two signatures below are fixed by the plan and read as data at their call sites, so the
# argument-count rules are silenced on them only.
def camera_centre(  # noqa: PLR0913, PLR0917
    frames: FrameRange,
    track: BallTrack,
    source_width: int,
    crop_width: int,
    fps: Fraction,
    params: PathParams = DEFAULT_PARAMS,
) -> NDArray[np.float64]:
    """Clamped, unrounded crop centre per output frame; all NaN when the track has no position."""
    if params.max_offset >= crop_width / 2:
        raise CameraPathError(
            f"offset limit {params.max_offset} px must be below half the crop width "
            f"({crop_width} px)"
        )
    if len(track.frame_idx) >= 2:
        # The step is rejected here, before the degenerate cases return: a non-uniform track is a
        # broken track whatever its ball positions are. It is read again where it is used.
        _sample_step(track)
    positioned = ~np.isnan(track.x)
    if not positioned.any():
        return np.full(frames.n_frames, np.nan, dtype=np.float64)
    low, high = crop_width / 2, source_width - crop_width / 2
    if positioned.sum() == 1:
        return np.full(frames.n_frames, np.clip(track.x[positioned][0], low, high))
    grid = _smoothed_grid(
        track.frame_idx[positioned],
        track.x[positioned],
        penalty_for_cutoff(params.cutoff_hz, fps, _sample_step(track)),
        (low, high),
        params,
    )
    first = int(track.frame_idx[positioned][0])
    index = np.clip(_frame_numbers(frames) - first, 0, len(grid) - 1)
    return np.asarray(np.clip(grid[index], low, high), dtype=np.float64)


def crop_path(  # noqa: PLR0913, PLR0917
    frames: FrameRange,
    track: BallTrack,
    source_width: int,
    centre: CropBox,
    fps: Fraction,
    params: PathParams = DEFAULT_PARAMS,
) -> CropPath:
    """One even, in-range crop x per output frame by the rule in the module docstring."""
    centres = camera_centre(frames, track, source_width, centre.width, fps, params)
    if np.isnan(centres).all():
        x = np.full(frames.n_frames, centre.x, dtype=np.int64)
    else:
        raw = even_round_up(centres - centre.width / 2)
        # The bound itself is kept even, so the clamp cannot produce an odd x on an odd margin.
        x = np.clip(raw, 0, 2 * ((source_width - centre.width) // 2))
    return CropPath(x=x, fallback=_fallback_flags(frames, track))


def ball_inside(path: CropPath, centres: NDArray[np.float64], crop_width: int) -> NDArray[np.bool_]:
    """Per frame ``path.x <= centre < path.x + crop_width``; a NaN centre is never inside."""
    return np.asarray((path.x <= centres) & (centres < path.x + crop_width), dtype=np.bool_)


def check_follow(
    path: CropPath, centres: NDArray[np.float64], source_width: int, crop_width: int
) -> FollowCheck:
    """Count tracked, inside and fallback frames; fallback frames are never inside."""
    if len(centres) != len(path.x):
        raise CameraPathError("centres and crop path differ in length")
    if np.any(path.x > source_width - crop_width):
        raise CameraPathError("crop x beyond the right picture edge")
    tracked = ~path.fallback
    inside = ball_inside(path, centres, crop_width) & tracked
    return FollowCheck(
        tracked=int(tracked.sum()), inside=int(inside.sum()), fallback=int(path.fallback.sum())
    )


def crop_x_expression(x: NDArray[np.int64]) -> str:
    """Flat-sum ffmpeg expression in ``n``: the first value, then one term per change."""
    if len(x) == 0:
        raise CameraPathError("cannot build an expression for an empty crop path")
    parts = [str(int(x[0]))]
    for k in (np.flatnonzero(np.diff(x)) + 1).tolist():
        step = int(x[k]) - int(x[k - 1])
        parts.append(f"{'+' if step > 0 else '-'}{abs(step)}*gte(n,{k})")
    return "".join(parts)
