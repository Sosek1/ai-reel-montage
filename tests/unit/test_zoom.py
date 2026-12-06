"""Properties of the zoom rule on synthetic arrays (S-04, phase 1).

Nothing here reads a file or a recording. The cone tests state its guarantees as properties of
the output; the width tests state what the camera rule and the verdict rely on.
"""

from fractions import Fraction

import numpy as np
import pytest
from numpy.typing import NDArray

from ai_reel_montage.core.zoom import ZoomParams, cone_dilate, width_series

FPS = Fraction(50)
STEP = 3  # the tracking JSON's stride: 16.67 Hz samples
DT = STEP / float(FPS)
SOURCE_HEIGHT = 1080
W_MAX = SOURCE_HEIGHT * 9 / 16  # 607.5
PARAMS = ZoomParams()

Floats = NDArray[np.float64]


def _full(n: int, value: float) -> Floats:
    return np.full(n, value, dtype=np.float64)


def _widths(
    box_height: Floats,
    rule: str = "operator",
    ball_x: Floats | None = None,
    ball_y: Floats | None = None,
    params: ZoomParams = PARAMS,
) -> Floats:
    n = len(box_height)
    return width_series(
        box_height,
        _full(n, 960.0) if ball_x is None else ball_x,
        _full(n, SOURCE_HEIGHT / 2) if ball_y is None else ball_y,
        rule,  # type: ignore[arg-type]
        FPS,
        STEP,
        SOURCE_HEIGHT,
        params,
    )


def _reversals(values: Floats) -> int:
    moves = np.diff(np.round(values))
    moves = moves[moves != 0]
    return int(np.count_nonzero(np.diff(np.sign(moves)) != 0))


def _noisy_heights(n: int, seed: int, centre: float = 100.0, sd: float = 0.15) -> Floats:
    rng = np.random.default_rng(seed)
    return np.asarray(centre * np.exp(rng.normal(0.0, sd, n)), dtype=np.float64)


# --- the cone ---------------------------------------------------------------------------------


@pytest.mark.parametrize("rate", [0.1, 0.2, 0.4])
def test_cone_output_is_never_below_its_input(rate: float) -> None:
    rng = np.random.default_rng(1)
    envelope = np.asarray(426.0 + 181.0 * rng.random(2000), dtype=np.float64)
    out = cone_dilate(envelope, rate, DT)
    assert np.count_nonzero(out < envelope) == 0


@pytest.mark.parametrize("rate", [0.1, 0.2, 0.4])
def test_cone_rate_never_exceeds_the_cap(rate: float) -> None:
    rng = np.random.default_rng(2)
    envelope = np.asarray(426.0 + 181.0 * rng.random(2000), dtype=np.float64)
    out = cone_dilate(envelope, rate, DT)
    assert np.max(np.abs(np.diff(np.log(out)))) <= rate * DT + 1e-12


def test_cone_widens_before_the_peak() -> None:
    envelope = _full(300, 400.0)
    envelope[150] = 600.0
    out = cone_dilate(envelope, 0.1, DT)
    assert out[150] == pytest.approx(600.0)
    assert out[120] > 400.0  # already rising 30 samples (1.8 s) ahead
    assert np.all(np.diff(out[100:151]) >= 0.0)
    # symmetric: the way down is the way up mirrored
    for d in range(1, 40):
        assert out[150 - d] == pytest.approx(out[150 + d], rel=1e-9)


def test_cone_is_the_tightest_envelope_that_keeps_the_cap() -> None:
    """Away from the floor the output is exactly the spike decayed at the cap, no looser."""
    envelope = _full(300, 400.0)
    envelope[150] = 600.0
    out = cone_dilate(envelope, 0.1, DT)
    for d in (1, 5, 20):
        assert out[150 + d] == pytest.approx(600.0 * np.exp(-0.1 * DT * d), rel=1e-9)
    assert out[0] == pytest.approx(400.0)  # far from the spike nothing is lifted


def test_cone_of_a_constant_is_the_constant() -> None:
    out = cone_dilate(_full(100, 500.0), 0.1, DT)
    assert np.allclose(out, 500.0, rtol=1e-12)


@pytest.mark.parametrize(("rate", "dt"), [(0.0, DT), (-0.1, DT), (0.1, 0.0), (0.1, -1.0)])
def test_cone_rejects_a_non_positive_rate_or_step(rate: float, dt: float) -> None:
    with pytest.raises(ValueError, match="positive"):
        cone_dilate(_full(10, 500.0), rate, dt)


# --- the width series -------------------------------------------------------------------------


def test_fixed_rule_gives_the_ceiling_everywhere() -> None:
    out = _widths(_noisy_heights(400, 3), rule="fixed")
    assert np.all(out == W_MAX)


def test_operator_rule_tightens_where_the_boxes_grow() -> None:
    heights = np.concatenate([_full(400, 68.0), _full(400, 120.0)])
    out = _widths(heights)
    before, after = out[100], out[700]
    assert before == pytest.approx(W_MAX, rel=1e-3)
    assert after == pytest.approx(W_MAX * (68.0 / 120.0) ** 0.5, rel=1e-3)
    assert after < before - 100.0
    assert PARAMS.w_min <= out.min() and out.max() <= W_MAX


def test_operator_rule_reads_the_reference_height() -> None:
    n = 300
    at_reference = _widths(_full(n, 68.0))
    assert at_reference == pytest.approx(W_MAX, rel=1e-6)
    bigger = _widths(_full(n, 68.0 * 1.5))
    assert bigger == pytest.approx(W_MAX * 1.5**-0.5, rel=1e-6)
    undone = _widths(_full(n, 68.0 * 1.5), params=ZoomParams(ref_height=68.0 * 1.5))
    assert undone == pytest.approx(W_MAX, rel=1e-6)


@pytest.mark.parametrize("rule", ["operator", "operator-travel"])
def test_width_does_not_depend_on_where_the_series_is_cut(rule: str) -> None:
    """The reference is a constant and the smoother's reach is bounded: cutting the series with
    ten seconds of context on both sides leaves the shared widths where they were."""
    n = 1500
    t = np.arange(n) * DT
    rng = np.random.default_rng(4)
    log_h = np.log(95.0) + 0.3 * np.sin(2 * np.pi * t / 40.0) + rng.normal(0.0, 0.1, n)
    heights = np.asarray(np.exp(log_h), dtype=np.float64)
    ball_x = np.asarray(960.0 + 400.0 * np.sin(2 * np.pi * t / 25.0), dtype=np.float64)
    ctx = round(10.0 / DT)  # ten seconds of context
    lo, hi = 400, 1100
    whole = _widths(heights, rule, ball_x=ball_x)
    piece = _widths(heights[lo:hi], rule, ball_x=ball_x[lo:hi])
    shared = slice(ctx, hi - lo - ctx)
    assert np.max(np.abs(whole[lo:hi][shared] - piece[shared])) < 1.0


def test_vertical_term_widens_for_a_ball_far_from_the_middle() -> None:
    n = 300
    ball_y = _full(n, SOURCE_HEIGHT / 2)
    ball_y[200] = 50.0  # near the top edge
    out = _widths(_full(n, 400.0), ball_y=ball_y)  # boxes ask for the floor
    vertical = abs(50.0 - SOURCE_HEIGHT / 2) * (9 / 8) / (2 * PARAMS.max_offset_share)
    assert out[200] >= vertical - 1e-9
    assert out[100] == pytest.approx(PARAMS.w_min, rel=1e-6)  # far before: still the floor
    assert out[170] > PARAMS.w_min + 1.0  # the widening has started well before the sample


@pytest.mark.parametrize("rule", ["operator", "operator-travel"])
def test_ball_y_is_inside_the_band_at_every_sample(rule: str) -> None:
    n = 3000
    rng = np.random.default_rng(5)
    heights = _noisy_heights(n, 6, centre=110.0, sd=0.4)
    ball_y = np.asarray(1.0 + 1078.0 * rng.random(n), dtype=np.float64)
    ball_x = np.asarray(960.0 + 800.0 * np.sin(np.arange(n) / 90.0), dtype=np.float64)
    out = _widths(heights, rule, ball_x=ball_x, ball_y=ball_y)
    assert np.all(np.abs(ball_y - SOURCE_HEIGHT / 2) < out * 8 / 9)


def test_nan_ball_y_adds_no_constraint() -> None:
    n = 300
    heights = _noisy_heights(n, 7, centre=80.0, sd=0.1)
    spiky = _full(n, np.nan)
    spiky[100] = 60.0
    same_but_middle = _full(n, SOURCE_HEIGHT / 2)
    same_but_middle[100] = 60.0
    assert np.array_equal(_widths(heights, ball_y=spiky), _widths(heights, ball_y=same_but_middle))


@pytest.mark.parametrize("rule", ["fixed", "operator", "operator-travel"])
def test_width_never_leaves_its_bounds(rule: str) -> None:
    n = 2000
    rng = np.random.default_rng(8)
    heights = _noisy_heights(n, 9, centre=90.0, sd=0.8)
    heights[rng.random(n) < 0.2] = np.nan
    ball_x = np.asarray(2000.0 * rng.random(n), dtype=np.float64)
    ball_x[rng.random(n) < 0.1] = np.nan
    ball_y = np.asarray(1080.0 * rng.random(n), dtype=np.float64)
    ball_y[rng.random(n) < 0.1] = np.nan
    out = _widths(heights, rule, ball_x=ball_x, ball_y=ball_y)
    assert out.shape == (n,)
    assert np.all(np.isfinite(out))
    assert PARAMS.w_min <= out.min() and out.max() <= W_MAX


def test_smoothing_comes_before_the_envelope() -> None:
    """Finding 8: smoothing the noisy signal first leaves a calm width; building the envelope
    from the raw signal and capping its rate afterwards does not."""
    heights = _noisy_heights(1000, 10, centre=100.0, sd=0.15)
    out = _widths(heights)
    raw = np.clip(W_MAX * (PARAMS.ref_height / heights) ** 0.5, PARAMS.w_min, W_MAX)
    wrong_order = cone_dilate(raw, PARAMS.rate, DT)
    assert _reversals(out) * 10 <= _reversals(raw)
    assert _reversals(out) * 5 <= _reversals(wrong_order)


def test_travel_envelope_widens_for_a_travelling_ball() -> None:
    n = 800
    t = np.arange(n) * DT
    # ball crosses 1200 px in 12 s (100 px/s) between t=14 s and t=26 s, still before and after
    ball_x = np.asarray(400.0 + 100.0 * np.clip(t - 14.0, 0.0, 12.0), dtype=np.float64)
    heights = _full(n, 400.0)  # boxes ask for the floor
    travel = _widths(heights, "operator-travel", ball_x=ball_x)
    operator = _widths(heights, "operator", ball_x=ball_x)
    middle = round(20.0 / DT)
    expected = 100.0 * 2 * PARAMS.travel_half_window_s + PARAMS.travel_margin  # 460 px
    assert travel[middle] >= expected - 5.0
    assert operator[middle] == pytest.approx(PARAMS.w_min, rel=1e-6)
    assert np.all(travel >= operator)


def test_travel_envelope_bridges_gaps_in_ball_x() -> None:
    n = 800
    t = np.arange(n) * DT
    ball_x = np.asarray(400.0 + 100.0 * np.clip(t - 14.0, 0.0, 12.0), dtype=np.float64)
    gappy = ball_x.copy()
    gappy[300:330] = np.nan
    heights = _full(n, 400.0)
    assert _widths(heights, "operator-travel", ball_x=gappy) == pytest.approx(
        _widths(heights, "operator-travel", ball_x=ball_x), abs=1.0
    )


@pytest.mark.parametrize("rule", ["operator", "operator-travel"])
@pytest.mark.parametrize("finite", [0, 1])
def test_fewer_than_two_box_heights_gives_the_ceiling(rule: str, finite: int) -> None:
    heights = _full(200, np.nan)
    heights[:finite] = 150.0
    out = _widths(heights, rule)
    assert np.all(out == W_MAX)


def test_nan_records_carry_no_information() -> None:
    """A straight line in log height has a straight-line smooth; records missing from the middle
    must not drag it anywhere, which they would if they entered the fit as values."""
    n = 600
    t = np.arange(n) * DT
    # log height rising 0.05 e-folds/s: log width falls slower than the cone's cap
    heights = np.asarray(68.0 * np.exp(0.05 * t), dtype=np.float64)
    gappy = heights.copy()
    gappy[250:350] = np.nan
    assert _widths(gappy) == pytest.approx(_widths(heights), rel=1e-6)


def test_mismatched_lengths_and_unknown_rules_are_rejected() -> None:
    with pytest.raises(ValueError, match="same length"):
        width_series(
            _full(10, 80.0), _full(9, 900.0), _full(10, 500.0), "operator", FPS, STEP, 1080
        )
    with pytest.raises(ValueError, match="rule"):
        _widths(_full(10, 80.0), rule="nope")


def test_same_input_gives_identical_bytes() -> None:
    heights = _noisy_heights(1500, 11, centre=95.0, sd=0.3)
    ball_x = np.asarray(960.0 + 700.0 * np.sin(np.arange(1500) / 70.0), dtype=np.float64)
    ball_y = np.asarray(540.0 + 400.0 * np.cos(np.arange(1500) / 90.0), dtype=np.float64)
    first = _widths(heights, "operator-travel", ball_x=ball_x, ball_y=ball_y)
    second = _widths(heights.copy(), "operator-travel", ball_x=ball_x.copy(), ball_y=ball_y.copy())
    assert first.tobytes() == second.tobytes()
