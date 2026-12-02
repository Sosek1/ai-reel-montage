"""Weighted order-2 L2 smoother with the strength stated as a cut-off in Hz.

``smooth`` minimises ``sum(w_i * (z_i - y_i)**2) + penalty * sum((second difference of z)**2)``
with one banded Cholesky solve (a fixed sequence of operations: no tolerance, no iteration, so
the same input gives the same bytes). A weight of zero removes a point from the fit, which makes
gaps, frames between samples and reweighting rules all the same call. ``penalty_for_cutoff``
turns a half-gain cut-off in Hz into the penalty for a given sample step, because the same
number means a different strength on a different grid.

No camera concepts live here.
"""

import math
from fractions import Fraction

import numpy as np
from numpy.typing import NDArray
from scipy.linalg import solveh_banded


def penalty_for_cutoff(cutoff_hz: float, fps: Fraction, step: int) -> float:
    """Penalty whose smoother has half gain at ``cutoff_hz``.

    ``step`` is the distance in grid frames between data points; ``step = 1`` is data at every
    grid point. The cut-off must lie below the sample rate's half, ``fps / (2 * step)``.
    """
    if cutoff_hz <= 0 or fps <= 0 or step <= 0:
        raise ValueError(
            f"cut-off, fps and step must be positive, got {cutoff_hz} Hz, {fps} fps, step {step}"
        )
    nyquist = float(fps) / (2 * step)
    if cutoff_hz >= nyquist:
        raise ValueError(
            f"cut-off {cutoff_hz} Hz must be below the Nyquist frequency {nyquist} Hz "
            f"({fps} fps, step {step})"
        )
    theta = 2.0 * math.pi * cutoff_hz * step / float(fps)
    return float(step) ** 3 / (2.0 - 2.0 * math.cos(theta)) ** 2


def smooth(
    values: NDArray[np.float64], weights: NDArray[np.float64], penalty: float
) -> NDArray[np.float64]:
    """Weighted order-2 smoothing of ``values``; zero weights carry no information."""
    if values.shape != weights.shape or values.ndim != 1:
        raise ValueError(
            f"values and weights must be 1-D arrays of equal length, "
            f"got shapes {values.shape} and {weights.shape}"
        )
    if not (np.all(np.isfinite(values)) and np.all(np.isfinite(weights))):
        raise ValueError("values and weights must be finite")
    if not math.isfinite(penalty) or penalty < 0:
        raise ValueError(f"penalty must be finite and not negative, got {penalty}")
    if np.any(weights < 0):
        raise ValueError("weights must not be negative")
    if np.count_nonzero(weights) < 2:
        raise ValueError("at least two points need a positive weight")
    return _solve(values, weights, penalty)


def _solve(
    values: NDArray[np.float64], weights: NDArray[np.float64], penalty: float
) -> NDArray[np.float64]:
    """Solve ``(W + penalty * D'D) z = W y`` in banded form (the only scipy call)."""
    n = values.shape[0]
    # Upper banded storage: row 2 main diagonal, row 1 first, row 0 second superdiagonal.
    banded = np.zeros((3, n), dtype=np.float64)
    if n >= 3:
        count = n - 2
        banded[2, :count] += 1.0
        banded[2, 1 : count + 1] += 4.0
        banded[2, 2 : count + 2] += 1.0
        banded[1, 1 : count + 1] += -2.0
        banded[1, 2 : count + 2] += -2.0
        banded[0, 2 : count + 2] += 1.0
        banded *= penalty
    banded[2] += weights
    solution: NDArray[np.float64] = np.asarray(
        solveh_banded(banded, weights * values, lower=False), dtype=np.float64
    )
    return solution
