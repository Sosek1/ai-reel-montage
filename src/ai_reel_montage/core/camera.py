"""Smoothed ball-following crop path: arrays in, arrays and text out.

Two routes live here until S-04 phase 3 removes the first:

- the **old route** (``crop_path`` -> ``CropPath`` -> ``crop_x_expression``): one fixed integer
  crop width, an even crop x per frame, ffmpeg ``crop`` with an expression. It still renders
  the product;
- the **new route** (``camera_path`` -> ``CameraPath`` -> ``scale_geometry`` -> ``RenderWindows``
  -> ``sendcmd_text``): a width per frame from ``core.zoom``, carried through the same smoother
  as per-sample bounds, and the render geometry of ffmpeg ``scale`` + a fixed 1080x1920 ``crop``
  as a pure function of the path. ``check_window_follow`` judges that integer geometry mapped
  back to source coordinates, in x and y.

Rules fixed here (each has a named test; "crop width" below is the width at that sample):

- The ball positions are fitted by an order-2 L2 smoother with a half-gain cut-off in Hz, on a
  grid of every source frame from the first to the last positioned sample: weight 1 at positioned
  samples and 0 elsewhere, so frames between samples, samples without a ball and the gap between
  tracked stretches are bridged by the same smooth path.
- The ball is kept near the crop centre by repeating the solve with the weight of every violating
  sample raised: a positioned sample violates when the clamped centre is farther from the ball than
  ``max_offset_share`` of the crop width (or than the centred, clamped crop would be at the
  picture edge). Failing to
  converge is an error.
- The centre is clamped to ``crop_width / 2 .. source_width - crop_width / 2`` (per sample for
  the solve, per output frame, with the interpolated width, for the result); before the first
  and after the last positioned sample the nearest value is held.
- Crop x is ``centre - crop_width / 2`` rounded to the nearest even integer, ties upward
  (``2 * floor(v / 2 + 1/2)``; ``numpy.round`` would round ties to even), then clamped to
  ``0 .. source_width - crop_width``, the upper bound rounded down to even. ffmpeg silently
  rounds an odd x down, so x is even here, and silently clamps an x past the right edge, which is
  why ``check_follow`` refuses one.
- Scale-route geometry, per output frame, with ``S_h = max(1920, round(H * 1080 / w))``,
  ``S_w = round(S_h * W / H)``, ``x = clip(round(centre * S_w / W - 540), 0, S_w - 1080)`` and
  ``y = (S_h - 1920) // 2`` (floor: odd ``S_h`` are ties, ``numpy.round`` would go to even).
- A frame is a fallback frame unless it coincides with a positioned sample or lies between two
  positioned samples that are neighbours in the track. With no position at all, every frame is a
  fallback frame at the centre crop's x.
- The check never counts a fallback frame as "inside", whatever position the fallback assumed.
"""

import math
from dataclasses import dataclass, field
from fractions import Fraction

import numpy as np
from numpy.typing import NDArray

from ai_reel_montage.core.framing import CropBox
from ai_reel_montage.core.smoothing import penalty_for_cutoff, smooth
from ai_reel_montage.core.window import FrameRange
from ai_reel_montage.core.zoom import Rule, ZoomParams, width_series

OUT_W = 1080
OUT_H = 1920


class CameraPathError(ValueError):
    """A ball track or a crop path is inconsistent."""


def _frozen_copy[T: np.generic](values: NDArray[T]) -> NDArray[T]:
    copy = values.copy()
    copy.flags.writeable = False
    return copy


_ABSENT: NDArray[np.float64] = np.empty(0, dtype=np.float64)


def _absent() -> NDArray[np.float64]:
    return _ABSENT


@dataclass(frozen=True, eq=False)
class BallTrack:
    """Ball x per sample; NaN means no ball in that sample. ``frame_idx`` strictly increases.

    ``y`` (ball y) and ``box_height`` (median player box height of the record) are optional
    inputs of the zoom rule; left out they become all-NaN arrays of the track's length. A
    positioned sample is still defined by ``x``.
    """

    frame_idx: NDArray[np.int64]
    x: NDArray[np.float64]
    y: NDArray[np.float64] = field(default_factory=_absent)
    box_height: NDArray[np.float64] = field(default_factory=_absent)

    def __post_init__(self) -> None:
        if self.frame_idx.ndim != 1 or self.x.ndim != 1 or len(self.frame_idx) != len(self.x):
            raise CameraPathError("frame_idx and x must be one-dimensional and of equal length")
        if np.any(np.diff(self.frame_idx) <= 0):
            raise CameraPathError("frame_idx must be strictly increasing")
        for name in ("y", "box_height"):
            given = getattr(self, name)
            if given is _ABSENT:
                given = np.full(len(self.x), np.nan, dtype=np.float64)
            elif given.ndim != 1 or len(given) != len(self.x):
                raise CameraPathError(f"{name} must be one-dimensional and as long as x")
            object.__setattr__(self, name, _frozen_copy(given))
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


@dataclass(frozen=True, eq=False)
class CameraPath:
    """Unrounded crop centre and width per output frame, and the fallback flags."""

    centre: NDArray[np.float64]
    width: NDArray[np.float64]
    fallback: NDArray[np.bool_]

    def __post_init__(self) -> None:
        sizes = {a.ndim for a in (self.centre, self.width, self.fallback)}
        if sizes != {1} or not len(self.centre) == len(self.width) == len(self.fallback):
            raise CameraPathError("centre, width and fallback must be 1-D and of equal length")
        for name in ("centre", "width", "fallback"):
            object.__setattr__(self, name, _frozen_copy(getattr(self, name)))


@dataclass(frozen=True, eq=False)
class RenderWindows:
    """Integer scale-route geometry per output frame: scaled size, crop x and crop y."""

    scaled_w: NDArray[np.int64]
    scaled_h: NDArray[np.int64]
    x: NDArray[np.int64]
    y: NDArray[np.int64]

    def __post_init__(self) -> None:
        arrays = (self.scaled_w, self.scaled_h, self.x, self.y)
        if any(a.ndim != 1 for a in arrays) or len({len(a) for a in arrays}) != 1:
            raise CameraPathError("render geometry arrays must be 1-D and of equal length")
        if np.any(self.scaled_h < OUT_H) or np.any(self.scaled_w < OUT_W):
            raise CameraPathError(f"scaled frame smaller than the {OUT_W}x{OUT_H} output")
        if np.any(self.x < 0) or np.any(self.x > self.scaled_w - OUT_W):
            raise CameraPathError("crop x outside the scaled frame")
        if np.any(self.y < 0) or np.any(self.y > self.scaled_h - OUT_H):
            raise CameraPathError("crop y outside the scaled frame")
        for a, name in zip(arrays, ("scaled_w", "scaled_h", "x", "y"), strict=True):
            object.__setattr__(self, name, _frozen_copy(a))

    def __len__(self) -> int:
        return len(self.x)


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


def ball_centre_y(frames: FrameRange, track: BallTrack) -> NDArray[np.float64]:
    """Ball y per output frame, interpolated over samples that have one; NaN with none."""
    known = ~np.isnan(track.y)
    if not known.any():
        return np.full(frames.n_frames, np.nan, dtype=np.float64)
    return np.asarray(
        np.interp(_frame_numbers(frames), track.frame_idx[known], track.y[known]),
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
    max_offset_share: float = 0.4605  # of the crop width; 280 / 608 of S-03
    weight_step: float = 1.3
    max_repeats: int = 200
    rule: Rule = "fixed"
    w_min: float = 426.0
    ref_height: float = 68.0
    signal_cutoff_hz: float = 0.15
    zoom_rate: float = 0.1

    def zoom(self) -> ZoomParams:
        """The zoom rule's constants as the rule module wants them."""
        return ZoomParams(
            w_min=self.w_min,
            ref_height=self.ref_height,
            signal_cutoff_hz=self.signal_cutoff_hz,
            rate=self.zoom_rate,
            max_offset_share=self.max_offset_share,
        )


DEFAULT_PARAMS = PathParams()


def context_frames(fps: Fraction, params: PathParams = DEFAULT_PARAMS) -> int:
    """Frames of track the smoother needs beyond a window's nearest positioned sample."""
    return math.ceil(1.5 / params.cutoff_hz * float(fps))


def _sample_step(track: BallTrack) -> int:
    steps = np.unique(np.diff(track.frame_idx))
    if len(steps) != 1:
        raise CameraPathError("track samples must be equally spaced to be smoothed")
    return int(steps[0])


def _smoothed_grid(  # noqa: PLR0913, PLR0917 - the seam; bounds are per positioned sample
    frame_idx: NDArray[np.int64],
    x: NDArray[np.float64],
    penalty: float,
    low: NDArray[np.float64],
    high: NDArray[np.float64],
    offset: NDArray[np.float64],
    params: PathParams,
) -> NDArray[np.float64]:
    """Unclamped centre on every frame from the first to the last positioned sample.

    The seam of the rule: a different way of producing the centre (a straight-pan path, say)
    replaces this function; the clamp, the rounding, the flags and the check do not depend on it.
    ``frame_idx``, ``x``, ``low``, ``high`` and ``offset`` are aligned arrays over the positioned
    samples only, at least two of them; ``offset`` is the offset limit at each sample. Inclusion
    is in here because another technique would get it another way (a box rather than
    reweighting).
    """
    first = int(frame_idx[0])
    size = int(frame_idx[-1]) - first + 1
    at = frame_idx - first
    values = np.zeros(size, dtype=np.float64)
    values[at] = x
    weights = np.zeros(size, dtype=np.float64)
    weights[at] = 1.0
    # How far a centred, clamped crop is from the ball; the limit cannot be tighter than that.
    allowed = np.maximum(offset, np.abs(np.clip(x, low, high) - x))
    for repeat in range(params.max_repeats + 1):
        z = smooth(values, weights, penalty)
        violating = np.abs(np.clip(z[at], low, high) - x) > allowed
        if not violating.any():
            return z
        if repeat == params.max_repeats:
            break
        weights[at[violating]] *= params.weight_step
    raise CameraPathError(
        f"the ball stays more than {params.max_offset_share} of the crop width from the crop "
        f"centre after {params.max_repeats} repeats"
    )


# The signatures below are fixed by the plan and read as data at their call sites, so the
# argument-count rules are silenced on them only.
def camera_centre(  # noqa: PLR0913, PLR0917
    frames: FrameRange,
    track: BallTrack,
    source_width: int,
    width_samples: NDArray[np.float64],
    fps: Fraction,
    params: PathParams = DEFAULT_PARAMS,
) -> NDArray[np.float64]:
    """Clamped, unrounded crop centre per output frame; all NaN when the track has no position.

    ``width_samples`` is the crop width at each track sample.
    """
    if params.max_offset_share >= 0.5:
        raise CameraPathError(
            f"offset share {params.max_offset_share} must be below 0.5 of the crop width"
        )
    if width_samples.shape != track.frame_idx.shape:
        raise CameraPathError("width_samples must have one value per track sample")
    if len(track.frame_idx) >= 2:
        # The step is rejected here, before the degenerate cases return: a non-uniform track is a
        # broken track whatever its ball positions are. It is read again where it is used.
        _sample_step(track)
    positioned = ~np.isnan(track.x)
    if not positioned.any():
        return np.full(frames.n_frames, np.nan, dtype=np.float64)
    width_frames = np.interp(_frame_numbers(frames), track.frame_idx, width_samples)
    low_frames, high_frames = width_frames / 2, source_width - width_frames / 2
    if positioned.sum() == 1:
        only = np.full(frames.n_frames, track.x[positioned][0])
        return np.asarray(np.clip(only, low_frames, high_frames), dtype=np.float64)
    width = width_samples[positioned]
    grid = _smoothed_grid(
        track.frame_idx[positioned],
        track.x[positioned],
        penalty_for_cutoff(params.cutoff_hz, fps, _sample_step(track)),
        width / 2,
        source_width - width / 2,
        params.max_offset_share * width,
        params,
    )
    first = int(track.frame_idx[positioned][0])
    index = np.clip(_frame_numbers(frames) - first, 0, len(grid) - 1)
    return np.asarray(np.clip(grid[index], low_frames, high_frames), dtype=np.float64)


def crop_path(  # noqa: PLR0913, PLR0917
    frames: FrameRange,
    track: BallTrack,
    source_width: int,
    centre: CropBox,
    fps: Fraction,
    params: PathParams = DEFAULT_PARAMS,
) -> CropPath:
    """One even, in-range crop x per output frame by the module docstring's rule (old route)."""
    widths = np.full(len(track.frame_idx), float(centre.width), dtype=np.float64)
    centres = camera_centre(frames, track, source_width, widths, fps, params)
    if np.isnan(centres).all():
        x = np.full(frames.n_frames, centre.x, dtype=np.int64)
    else:
        raw = even_round_up(centres - centre.width / 2)
        # The bound itself is kept even, so the clamp cannot produce an odd x on an odd margin.
        x = np.clip(raw, 0, 2 * ((source_width - centre.width) // 2))
    return CropPath(x=x, fallback=_fallback_flags(frames, track))


def camera_path(  # noqa: PLR0913, PLR0917
    frames: FrameRange,
    track: BallTrack,
    source_width: int,
    source_height: int,
    fps: Fraction,
    params: PathParams = DEFAULT_PARAMS,
) -> CameraPath:
    """Centre and width per output frame: the zoom rule's widths through the smoothed path."""
    w_max = source_height * 9 / 16
    samples = len(track.frame_idx)
    step = _sample_step(track) if samples >= 2 else 1
    series = width_series(
        track.box_height, track.x, track.y, params.rule, fps, step, source_height, params.zoom()
    )
    centre = camera_centre(frames, track, source_width, series, fps, params)
    if np.isnan(centre).all():
        centre = np.full(frames.n_frames, source_width / 2, dtype=np.float64)
    if samples:
        width = np.interp(_frame_numbers(frames), track.frame_idx, series)
    else:
        width = np.full(frames.n_frames, w_max, dtype=np.float64)
    return CameraPath(
        centre=centre,
        width=np.asarray(width, dtype=np.float64),
        fallback=_fallback_flags(frames, track),
    )


def scale_geometry(path: CameraPath, source_width: int, source_height: int) -> RenderWindows:
    """The integer scale-route geometry of a camera path (module docstring)."""
    if not (np.isfinite(path.centre).all() and np.isfinite(path.width).all()):
        raise CameraPathError("camera path has a non-finite centre or width")
    if np.any(path.width <= 0):
        raise CameraPathError("camera path has a non-positive width")
    scaled_h = np.maximum(OUT_H, np.round(source_height * OUT_W / path.width)).astype(np.int64)
    scaled_w = np.round(scaled_h * source_width / source_height).astype(np.int64)
    x = np.clip(
        np.round(path.centre * scaled_w / source_width - OUT_W / 2), 0, scaled_w - OUT_W
    ).astype(np.int64)
    y = (scaled_h - OUT_H) // 2
    return RenderWindows(scaled_w=scaled_w, scaled_h=scaled_h, x=x, y=y)


def check_window_follow(  # noqa: PLR0913, PLR0917
    windows: RenderWindows,
    path: CameraPath,
    centres_x: NDArray[np.float64],
    centres_y: NDArray[np.float64],
    source_width: int,
    source_height: int,
) -> FollowCheck:
    """Count tracked, inside and fallback frames against the window actually rendered.

    The integer geometry is mapped back to source coordinates; a tracked frame is inside when the
    ball's x and y lie in that window. A NaN ball y counts as inside in y. Fallback frames are
    never inside.
    """
    n = len(windows)
    if not len(centres_x) == len(centres_y) == len(path.fallback) == n:
        raise CameraPathError("centres, camera path and render geometry differ in length")
    left = windows.x * source_width / windows.scaled_w
    right = (windows.x + OUT_W) * source_width / windows.scaled_w
    top = windows.y * source_height / windows.scaled_h
    bottom = (windows.y + OUT_H) * source_height / windows.scaled_h
    in_x = (left <= centres_x) & (centres_x < right)
    in_y = np.isnan(centres_y) | ((top <= centres_y) & (centres_y < bottom))
    tracked = ~path.fallback
    inside = in_x & in_y & tracked
    return FollowCheck(
        tracked=int(tracked.sum()), inside=int(inside.sum()), fallback=int(path.fallback.sum())
    )


def sendcmd_text(windows: RenderWindows, fps: Fraction) -> str:
    """ffmpeg ``sendcmd`` file: one line per frame at which anything changes, frame 0 included.

    Frame ``n`` is at ``floor(n * 10**6 / fps)`` microseconds, six decimals, so a timestamp never
    runs ahead of its frame; commands on a line are comma-separated.
    """
    n = len(windows)
    if n == 0:
        raise CameraPathError("cannot build a command file for an empty path")
    targets = (
        ("scale w", windows.scaled_w),
        ("scale h", windows.scaled_h),
        ("crop x", windows.x),
        ("crop y", windows.y),
    )
    columns = [(name, values.tolist()) for name, values in targets]
    lines: list[str] = []
    last_us = -1
    for k in range(n):
        parts = [
            f"{name} {values[k]}"
            for name, values in columns
            if k == 0 or values[k] != values[k - 1]
        ]
        if not parts:
            continue
        us = k * 10**6 * fps.denominator // fps.numerator
        if us <= last_us:
            raise CameraPathError(f"frame rate {fps} is too high for microsecond timestamps")
        last_us = us
        lines.append(f"{us // 10**6}.{us % 10**6:06d} {', '.join(parts)};")
    return "\n".join(lines) + "\n"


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
