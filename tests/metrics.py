"""Smoothness measures of a camera path, defined once for every test that quotes them.

The figures in ``context/changes/smooth-camera-path`` (reversals per minute, RMS and peak
acceleration) are taken with exactly these functions, so a later change of the path's parameters
re-measures them here and moves the bounds in the same commit.
"""

from fractions import Fraction

import numpy as np
from numpy.typing import NDArray


def reversals_per_minute(x: NDArray[np.int64], fps: Fraction) -> float:
    """Sign changes among the non-zero steps of the crop x, scaled to 60 s of video."""
    steps = np.diff(x)
    signs = np.sign(steps[steps != 0])
    changes = int(np.count_nonzero(signs[1:] != signs[:-1]))
    seconds = len(x) / float(fps)
    return changes * 60.0 / seconds


def acceleration_samples(
    centre: NDArray[np.float64],
    fallback: NDArray[np.bool_],
    fps: Fraction,
    source_width: int,
    crop_width: int,
) -> NDArray[np.float64]:
    """Second difference of the unrounded centre times fps², in px/s², where it is meaningful.

    A frame counts only when neither it nor its two neighbours is a fallback frame and all three
    centres lie strictly inside ``crop_width/2 ... source_width - crop_width/2``. The clamp puts a
    corner into the centre where the path reaches a touchline: the crop arrives and stops within
    one frame. That stop is deliberately outside this measure (it is judged by eye) and would give
    an artificial figure.
    """
    low, high = crop_width / 2, source_width - crop_width / 2
    second = (centre[2:] - 2 * centre[1:-1] + centre[:-2]) * float(fps) ** 2
    interior = (centre > low) & (centre < high)
    usable = ~fallback
    valid = usable[:-2] & usable[1:-1] & usable[2:] & interior[:-2] & interior[1:-1] & interior[2:]
    return np.asarray(second[valid], dtype=np.float64)


def rms(values: NDArray[np.float64]) -> float:
    return float(np.sqrt(np.mean(values**2)))


def peak(values: NDArray[np.float64]) -> float:
    return float(np.max(np.abs(values)))
