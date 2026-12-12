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

from ai_reel_montage.core.camera import OUT_H, OUT_W, CameraPath, RenderWindows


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
    """Output-pixel error of a motionless point: RMS and worst frame-to-frame jump, per axis.

    The axis is part of every name on purpose. Until S-04's implementation review this measure
    was horizontal only, which was invisible at the call sites and hid the fact that a width
    that varies in time rounds the *vertical* geometry too: ``scaled_h`` and the crop's ``y``
    step as the scale changes, and at a constant width they never move at all.

    The RMS includes any *static* offset between the rendered window and the ideal one, which is
    a placement error rather than motion and is invisible to the eye: at a constant width the
    vertical RMS is entirely that (one rounding of ``scaled_h``, never repeated), while on the
    evaluation windows at the default rule the offset is 0.09-0.18 px in y and about 0 in x, so
    the two readings nearly coincide. The jump is free of it by construction and is the figure to
    look at when the question is whether the picture moves.
    """

    x_centre_rms: float
    x_centre_jump: float
    x_edge_rms: float
    x_edge_jump: float
    y_centre_rms: float
    y_centre_jump: float
    y_edge_rms: float
    y_edge_jump: float


def _figures(error: NDArray[np.float64]) -> tuple[float, float]:
    jump = np.abs(np.diff(error))
    return rms(np.asarray(error, dtype=np.float64)), float(jump.max()) if len(jump) else 0.0


def tremor(
    path: CameraPath, windows: RenderWindows, source_width: int, source_height: int = 1080
) -> Tremor:
    """The residual tremor of the integer geometry against the unrounded path (F1's measure).

    A point held at a fixed place of the *ideal* crop should stay put in the output. Horizontally
    that place is the crop's centre and its right edge; vertically, the 9:16 band's centre and its
    bottom edge. Its actual output x is ``source_x * S_w / source_width - x`` and its ideal output
    x is ``(source_x - (centre - w/2)) * 1080 / w``; the vertical pair is the same arithmetic with
    ``S_h``, the crop's ``y``, the band height ``w * 16/9`` and ``1920``. The difference is pure
    rounding — which is why it is zero in both axes for a path whose centre and width never move,
    and why only the vertical half of it is new in S-04.
    """
    low_x = path.centre - path.width / 2
    band = path.width * 16 / 9
    low_y = source_height / 2 - band / 2
    figures: list[tuple[float, float]] = []
    for fraction in (0.5, 1.0):
        source = low_x + fraction * path.width
        actual = source * windows.scaled_w / source_width - windows.x
        figures.append(_figures(actual - (source - low_x) * OUT_W / path.width))
    for fraction in (0.5, 1.0):
        source = low_y + fraction * band
        actual = source * windows.scaled_h / source_height - windows.y
        figures.append(_figures(actual - (source - low_y) * OUT_H / band))
    return Tremor(*(value for pair in figures for value in pair))
