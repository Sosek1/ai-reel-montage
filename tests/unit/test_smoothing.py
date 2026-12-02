from fractions import Fraction

import numpy as np
import pytest
from numpy.typing import NDArray

from ai_reel_montage.core.smoothing import penalty_for_cutoff, smooth


def _ones(n: int) -> NDArray[np.float64]:
    return np.ones(n, dtype=np.float64)


@pytest.mark.parametrize("penalty", [0.0, 1.0, 12_692.8, 342_706.0, 1e8])
def test_a_straight_line_is_returned_unchanged(penalty: float) -> None:
    index = np.arange(200, dtype=np.float64)
    line = 3.0 + 1.7 * index
    out = smooth(line, _ones(200), penalty)
    assert np.max(np.abs(out - line)) < 1e-6


def test_gain_is_one_half_at_the_cutoff() -> None:
    fps, cutoff, n = Fraction(50), 0.25, 2000
    penalty = penalty_for_cutoff(cutoff, fps, 1)
    t = np.arange(n, dtype=np.float64) / 50.0
    sine = np.sin(2.0 * np.pi * cutoff * t)
    out = smooth(sine, _ones(n), penalty)
    middle = out[500:1500]
    amplitude = (middle.max() - middle.min()) / 2.0
    assert amplitude == pytest.approx(0.5, rel=0.02)


def test_penalty_for_the_product_grid_matches_research() -> None:
    assert penalty_for_cutoff(0.25, Fraction(50), 3) == pytest.approx(342_706, rel=1e-3)
    assert penalty_for_cutoff(0.25, Fraction(50, 3), 1) == pytest.approx(12_692.8, rel=1e-3)


def test_data_at_every_third_point_matches_the_sample_grid_solve() -> None:
    rng = np.random.default_rng(7)
    n_samples = 400
    t = np.arange(n_samples, dtype=np.float64) * 3.0 / 50.0
    samples = 900.0 + 300.0 * np.sin(2.0 * np.pi * 0.07 * t) + rng.normal(0.0, 8.0, n_samples)
    coarse = smooth(samples, _ones(n_samples), penalty_for_cutoff(0.25, Fraction(50, 3), 1))

    fine_length = 3 * (n_samples - 1) + 1
    values = np.zeros(fine_length, dtype=np.float64)
    weights = np.zeros(fine_length, dtype=np.float64)
    values[::3] = samples
    weights[::3] = 1.0
    fine = smooth(values, weights, penalty_for_cutoff(0.25, Fraction(50), 3))

    assert np.max(np.abs(fine[::3] - coarse)) < 0.5


def test_points_with_zero_weight_do_not_pull_the_result() -> None:
    rng = np.random.default_rng(1)
    values = rng.normal(0.0, 50.0, 120)
    weights = _ones(120)
    weights[40:70] = 0.0
    weights[100] = 0.0
    base = smooth(values, weights, 500.0)
    changed = values.copy()
    changed[40:70] += 1e4
    changed[100] = -7e5
    assert np.array_equal(smooth(changed, weights, 500.0), base)


def test_a_run_of_zero_weights_is_bridged_without_a_corner() -> None:
    values = np.zeros(120, dtype=np.float64)
    values[70:] = 100.0
    weights = _ones(120)
    weights[40:70] = 0.0
    out = smooth(values, weights, 2000.0)
    second = np.diff(out, n=2)
    # The bridge is a smooth cubic: no second difference in it approaches a kink.
    assert np.max(np.abs(second[38:70])) < 0.5
    assert np.all(np.diff(out[38:72]) >= -1e-9)


def test_a_raised_weight_pulls_the_result_towards_its_point() -> None:
    values = np.zeros(101, dtype=np.float64)
    values[50] = 100.0
    weights = _ones(101)
    plain = smooth(values, weights, 100.0)
    weights[50] = 10.0
    raised = smooth(values, weights, 100.0)
    assert abs(raised[50] - 100.0) < abs(plain[50] - 100.0)


def test_nan_at_zero_weight_is_rejected() -> None:
    values = _ones(10)
    weights = _ones(10)
    values[4] = np.nan
    weights[4] = 0.0
    with pytest.raises(ValueError, match="finite"):
        smooth(values, weights, 10.0)


@pytest.mark.parametrize("positive", [0, 1])
def test_fewer_than_two_weighted_points_is_rejected(positive: int) -> None:
    weights = np.zeros(10, dtype=np.float64)
    weights[:positive] = 1.0
    with pytest.raises(ValueError, match="two"):
        smooth(_ones(10), weights, 10.0)


def test_same_input_gives_identical_bytes() -> None:
    rng = np.random.default_rng(3)
    values = rng.normal(0.0, 30.0, 500)
    weights = (rng.random(500) > 0.4).astype(np.float64)
    first = smooth(values, weights, 12_345.0)
    second = smooth(values.copy(), weights.copy(), 12_345.0)
    assert first.tobytes() == second.tobytes()


@pytest.mark.parametrize(
    ("cutoff", "fps", "step"),
    [(25.0, Fraction(50), 1), (8.4, Fraction(50), 3), (0.0, Fraction(50), 1)],
)
def test_cutoff_at_or_above_the_nyquist_frequency_is_rejected(
    cutoff: float, fps: Fraction, step: int
) -> None:
    with pytest.raises(ValueError, match="cut-off"):
        penalty_for_cutoff(cutoff, fps, step)


def test_non_positive_fps_or_step_is_rejected() -> None:
    with pytest.raises(ValueError, match="positive"):
        penalty_for_cutoff(0.25, Fraction(0), 1)
    with pytest.raises(ValueError, match="positive"):
        penalty_for_cutoff(0.25, Fraction(50), 0)


def test_unequal_lengths_negative_weights_and_non_finite_inputs_are_rejected() -> None:
    with pytest.raises(ValueError, match="length"):
        smooth(_ones(5), _ones(6), 1.0)
    negative = _ones(5)
    negative[2] = -1.0
    with pytest.raises(ValueError, match="negative"):
        smooth(_ones(5), negative, 1.0)
    infinite = _ones(5)
    infinite[0] = np.inf
    with pytest.raises(ValueError, match="finite"):
        smooth(_ones(5), infinite, 1.0)
    with pytest.raises(ValueError, match="finite"):
        smooth(_ones(5), _ones(5), float("nan"))
