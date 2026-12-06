"""The zoom rule: per-record box heights (and the ball) -> one crop width per track sample.

The width follows the source operator's own zoom, read from the median height of the player
boxes against a reference height that is a constant of the camera position. In order:

1. smooth ``log(box height)`` with the project's own smoother (``signal_cutoff_hz``);
2. required width ``w_max * (ref_height / h)**0.5`` clipped to ``[w_min, w_max]``;
3. for ``operator-travel`` join with the ball-travel envelope; for both operator rules join
   with the vertical term, the width whose 9:16 band holds the ball's y (``np.fmax``);
4. cone-dilate in log width, which never goes below the envelope and caps its rate.

Smoothing comes first: the other way round, the cone turns the noise of the raw signal into
hundreds of reversals a minute. Nothing is estimated from the clip, so the width at a frame does
not depend on where the window was cut.

Pure arithmetic on arrays: no file, no clock, no randomness.
"""

from dataclasses import dataclass
from fractions import Fraction
from typing import Literal

import numpy as np
from numpy.typing import NDArray

from ai_reel_montage.core.smoothing import penalty_for_cutoff, smooth

Rule = Literal["fixed", "operator", "operator-travel"]
_RULES = ("fixed", "operator", "operator-travel")
_EXPONENT = 0.5


@dataclass(frozen=True)
class ZoomParams:
    """The constants of the rule; the values are the plan's decision table."""

    w_min: float = 426.0
    ref_height: float = 68.0
    signal_cutoff_hz: float = 0.15
    rate: float = 0.1  # e-folds per second of log width
    max_offset_share: float = 0.4605
    travel_half_window_s: float = 1.5
    travel_margin: float = 160.0


def cone_dilate(values: NDArray[np.float64], rate: float, dt: float) -> NDArray[np.float64]:
    """Smallest envelope above ``values`` whose log changes by at most ``rate * dt`` a sample.

    ``v(t) = max_s values(s) * exp(-rate * |t - s|)``, by a forward and a backward pass. Never
    below the input, symmetric (it widens before a peak), O(n) and deterministic.
    """
    if rate <= 0 or dt <= 0:
        raise ValueError(f"rate and dt must be positive, got rate {rate}, dt {dt}")
    if values.size == 0:
        return values.copy()
    logs = np.log(values)
    decay = rate * dt
    forward = logs.tolist()
    for i in range(1, len(forward)):
        forward[i] = max(forward[i], forward[i - 1] - decay)
    backward = logs.tolist()
    for i in range(len(backward) - 2, -1, -1):
        backward[i] = max(backward[i], backward[i + 1] - decay)
    cone = np.exp(np.maximum(np.asarray(forward), np.asarray(backward)))
    return np.asarray(np.maximum(cone, values), dtype=np.float64)


def _log_smooth(
    values: NDArray[np.float64],
    weights: NDArray[np.float64],
    cutoff_hz: float,
    fps: Fraction,
    step: int,
) -> NDArray[np.float64]:
    return smooth(values, weights, penalty_for_cutoff(cutoff_hz, fps, step))


def _operator_envelope(
    box_height: NDArray[np.float64], fps: Fraction, step: int, w_max: float, params: ZoomParams
) -> NDArray[np.float64] | None:
    finite = np.isfinite(box_height) & (box_height > 0)
    if np.count_nonzero(finite) < 2:
        return None
    logs = np.where(finite, np.log(np.where(finite, box_height, 1.0)), 0.0)
    smoothed = np.exp(
        _log_smooth(logs, finite.astype(np.float64), params.signal_cutoff_hz, fps, step)
    )
    required = w_max * (params.ref_height / smoothed) ** _EXPONENT
    return np.asarray(np.clip(required, params.w_min, w_max), dtype=np.float64)


def _travel_envelope(
    ball_x: NDArray[np.float64],
    dt: float,
    penalty: float,
    w_max: float,
    params: ZoomParams,
) -> NDArray[np.float64] | None:
    finite = np.isfinite(ball_x)
    if np.count_nonzero(finite) < 2:
        return None
    index = np.arange(len(ball_x), dtype=np.float64)
    x = np.interp(index, index[finite], ball_x[finite])
    half = max(1, round(params.travel_half_window_s / dt))
    windows = np.lib.stride_tricks.sliding_window_view(np.pad(x, half, mode="edge"), 2 * half + 1)
    travel = windows.max(axis=1) - windows.min(axis=1) + params.travel_margin
    ones = np.ones(len(travel), dtype=np.float64)
    smoothed = np.exp(smooth(np.log(travel), ones, penalty))
    return np.asarray(np.clip(smoothed, params.w_min, w_max), dtype=np.float64)


def width_series(  # noqa: PLR0913, PLR0917 - signature fixed by the S-04 plan
    box_height: NDArray[np.float64],
    ball_x: NDArray[np.float64],
    ball_y: NDArray[np.float64],
    rule: Rule,
    fps: Fraction,
    step: int,
    source_height: float,
    params: ZoomParams = ZoomParams(),
) -> NDArray[np.float64]:
    """One width per track sample in ``[w_min, w_max]``, never below the envelope.

    ``box_height`` NaN means no player in that record; ``ball_x`` NaN is bridged for the travel
    envelope; ``ball_y`` NaN adds no vertical constraint. ``step`` is the sample distance in
    output frames, so the grid is ``step / fps`` seconds.
    """
    if rule not in _RULES:
        raise ValueError(f"unknown zoom rule {rule!r}, expected one of {_RULES}")
    if not (box_height.shape == ball_x.shape == ball_y.shape) or box_height.ndim != 1:
        raise ValueError("box_height, ball_x and ball_y must be 1-D arrays of the same length")
    w_max = source_height * 9 / 16
    ceiling = np.full(box_height.shape, w_max, dtype=np.float64)
    if rule == "fixed" or box_height.size == 0:
        return ceiling
    dt = step / float(fps)
    envelope = _operator_envelope(box_height, fps, step, w_max, params)
    if envelope is None:
        return ceiling
    if rule == "operator-travel":
        travel = _travel_envelope(
            ball_x, dt, penalty_for_cutoff(params.signal_cutoff_hz, fps, step), w_max, params
        )
        if travel is not None:
            envelope = np.fmax(envelope, travel)
    vertical = np.clip(
        np.abs(ball_y - source_height / 2) * (9 / 8) / (2 * params.max_offset_share),
        params.w_min,
        w_max,
    )
    envelope = np.fmax(envelope, vertical)
    return np.asarray(
        np.clip(cone_dilate(envelope, params.rate, dt), params.w_min, w_max), dtype=np.float64
    )


__all__ = ["Rule", "ZoomParams", "cone_dilate", "width_series"]
