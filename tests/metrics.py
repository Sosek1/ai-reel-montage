"""Smoothness measures of a camera path, defined once for every test that quotes them.

The figures in ``context/changes/smooth-camera-path`` (reversals per minute, RMS and peak
acceleration) are taken with exactly these functions, so a later change of the path's parameters
re-measures them here and moves the bounds in the same commit.

Those S-03 figures were taken with the scalar-width version: ``reversals_per_minute`` counted the
sign changes of the integer crop x only, and ``acceleration_samples`` masked with one crop width.
With a width that varies in time, "reversals" mixes pan and zoom (S-04 research, finding 10), so
it is taken twice: pan on ``np.round(centre)``, zoom on ``np.round(width)``. The S-03 numbers are
not comparable to either without that in mind.
"""

from dataclasses import dataclass
from fractions import Fraction

import numpy as np
from numpy.typing import NDArray

from ai_reel_montage.core.camera import OUT_W, CameraPath, RenderWindows


def reversals_per_minute(values: NDArray[np.int64] | NDArray[np.float64], fps: Fraction) -> float:
    """Sign changes among the non-zero steps of a series, scaled to 60 s of video.

    Pass ``np.round(centre)`` for the pan and ``np.round(width)`` for the zoom.
    """
    steps = np.diff(values)
    signs = np.sign(steps[steps != 0])
    changes = int(np.count_nonzero(signs[1:] != signs[:-1]))
    seconds = len(values) / float(fps)
    return changes * 60.0 / seconds


def acceleration_samples(
    centre: NDArray[np.float64],
    fallback: NDArray[np.bool_],
    fps: Fraction,
    source_width: int,
    width: NDArray[np.float64],
) -> NDArray[np.float64]:
    """Second difference of the unrounded centre times fps², in px/s², where it is meaningful.

    A frame counts only when neither it nor its two neighbours is a fallback frame and all three
    centres lie strictly inside ``width/2 ... source_width - width/2`` (``width`` is the crop width
    of each frame; a constant array for a fixed crop). The clamp puts a corner into the centre
    where the path reaches a touchline: the crop arrives and stops within one frame. That stop is
    deliberately outside this measure (it is judged by eye) and would give an artificial figure.
    """
    low, high = width / 2, source_width - width / 2
    second = (centre[2:] - 2 * centre[1:-1] + centre[:-2]) * float(fps) ** 2
    interior = (centre > low) & (centre < high)
    usable = ~fallback
    valid = usable[:-2] & usable[1:-1] & usable[2:] & interior[:-2] & interior[1:-1] & interior[2:]
    return np.asarray(second[valid], dtype=np.float64)


def pan_speed_samples(
    centre: NDArray[np.float64],
    fallback: NDArray[np.bool_],
    fps: Fraction,
    width: NDArray[np.float64],
) -> NDArray[np.float64]:
    """Pan speed in crop-widths per second (the unit that matters when the width varies).

    First difference of the unrounded centre times fps, divided by the crop width of the frame it
    arrives at; frames next to a fallback frame are left out, as in ``acceleration_samples``.
    """
    speed = np.diff(centre) * float(fps) / width[1:]
    usable = ~fallback
    return np.asarray(speed[usable[:-1] & usable[1:]], dtype=np.float64)


def rms(values: NDArray[np.float64]) -> float:
    return float(np.sqrt(np.mean(values**2)))


def peak(values: NDArray[np.float64]) -> float:
    return float(np.max(np.abs(values)))


@dataclass(frozen=True)
class Tremor:
    """Output-pixel error of a motionless point: RMS and worst frame-to-frame jump."""

    centre_rms: float
    centre_jump: float
    edge_rms: float
    edge_jump: float


def tremor(path: CameraPath, windows: RenderWindows, source_width: int) -> Tremor:
    """The residual tremor of the integer geometry against the unrounded path (F1's measure).

    A point held at a fixed place of the *ideal* crop (its centre, and its right edge) should
    stay put in the output. Its actual output x is ``source_x * S_w / source_width - x``; its ideal
    output x is ``(source_x - (centre - w/2)) * 1080 / w``. The difference is pure rounding.
    """
    low = path.centre - path.width / 2
    figures: list[tuple[float, float]] = []
    for fraction in (0.5, 1.0):
        source = low + fraction * path.width
        actual = source * windows.scaled_w / source_width - windows.x
        ideal = (source - low) * OUT_W / path.width
        error = actual - ideal
        jump = np.abs(np.diff(error))
        worst = float(jump.max()) if len(jump) else 0.0
        figures.append((rms(np.asarray(error, dtype=np.float64)), worst))
    return Tremor(figures[0][0], figures[0][1], figures[1][0], figures[1][1])
