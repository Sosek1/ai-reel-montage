"""The camera path on the delivered tracking file: evaluation windows and the whole match."""

import hashlib
import math
import subprocess
import sys
import textwrap
import time
from fractions import Fraction
from pathlib import Path

import numpy as np
import pytest

from ai_reel_montage.core.camera import (
    BallTrack,
    CameraPath,
    FollowCheck,
    PathParams,
    ball_centre,
    ball_centre_y,
    camera_centre,
    camera_path,
    check_follow,
    context_frames,
    scale_geometry,
)
from ai_reel_montage.core.window import FrameRange
from ai_reel_montage.shell.tracking import load_ball_track
from tests.metrics import (
    Tremor,
    acceleration_samples,
    pan_speed_samples,
    peak,
    reversals_per_minute,
    rms,
    tremor,
)

pytestmark = pytest.mark.integration

FPS = Fraction(50)
SOURCE_WIDTH = 1920
SOURCE_HEIGHT = 1080
WINDOW_A = FrameRange(18_500, 3_000)  # 06:10-07:10, starts inside a run without a ball
WINDOW_B = FrameRange(55_750, 3_000)  # 18:35-19:35, fully tracked
# The phase-3 figures below were measured at the 426 px floor with the operator rule; the product
# default is now operator-travel at 486 px (user verdict, phase 4), so these pass both explicitly.
OPERATOR = PathParams(rule="operator", w_min=426.0)
# Measured in plan review with a prototype of this rule and the product context:
# window A 19 / 341 / 2 711, window B 18 / 176 / 1 114. The bounds are tight on purpose: a
# deliberate change of the cut-off, the offset limit, the weight step or the context length
# re-measures them and moves them in the same commit.
MAX_REVERSALS_PER_MINUTE = 24.0
MAX_RMS_ACCELERATION = 450.0
MAX_PEAK_ACCELERATION = 3_500.0
CUT_INDEPENDENCE_PX = 2.0
LONG_CONTEXT_S = 30
# How many frames must survive the acceleration measure's exclusions (fallback frames and frames
# where the centre sits on a clamp bound). Without a floor the two acceleration bounds can be met
# by measuring less: a path that spends more time at a touchline shrinks the measured set instead
# of failing. Measured with this rule and the product context: 2 691 of 2 998 on window A (276
# clamped, 25 fallback), 2 936 of 2 998 on window B (60 clamped). Moves with the bounds, in the
# same commit.
MIN_ACCELERATION_SAMPLES_A = 2_600
MIN_ACCELERATION_SAMPLES_B = 2_900


def _crop_width() -> float:
    return SOURCE_HEIGHT * 9 / 16


FIXED = PathParams(rule="fixed")


def _path(
    tracking_file: Path, frames: FrameRange, params: PathParams = FIXED
) -> tuple[BallTrack, CameraPath]:
    track = load_ball_track(tracking_file, frames, FPS, context_frames(FPS, params))
    return track, camera_path(frames, track, SOURCE_WIDTH, SOURCE_HEIGHT, FPS, params)


def _check(frames: FrameRange, track: BallTrack, path: CameraPath) -> FollowCheck:
    windows = scale_geometry(path, SOURCE_WIDTH, SOURCE_HEIGHT)
    return check_follow(
        windows,
        path,
        ball_centre(frames, track),
        ball_centre_y(frames, track),
        SOURCE_WIDTH,
        SOURCE_HEIGHT,
    )


@pytest.mark.parametrize(
    ("frames", "min_samples"),
    [(WINDOW_A, MIN_ACCELERATION_SAMPLES_A), (WINDOW_B, MIN_ACCELERATION_SAMPLES_B)],
    ids=["window-A", "window-B"],
)
def test_evaluation_windows_meet_the_smoothness_bounds(
    tracking_file: Path, frames: FrameRange, min_samples: int
) -> None:
    track, path = _path(tracking_file, frames, FIXED)
    acceleration = acceleration_samples(path.centre, path.fallback, FPS, SOURCE_WIDTH, path.width)
    reversals = reversals_per_minute(np.round(path.centre), FPS)
    figures = f"{reversals:.1f} / {rms(acceleration):.0f} / {peak(acceleration):.0f}"
    # The bounds below mean nothing unless the measure was applied to most of the window.
    assert len(acceleration) >= min_samples, f"{len(acceleration)} of {frames.n_frames - 2} frames"
    assert reversals <= MAX_REVERSALS_PER_MINUTE, figures
    assert rms(acceleration) <= MAX_RMS_ACCELERATION, figures
    assert peak(acceleration) <= MAX_PEAK_ACCELERATION, figures
    assert _check(frames, track, path).passed


def test_window_a_starts_on_the_fallback(tracking_file: Path) -> None:
    track, path = _path(tracking_file, WINDOW_A, FIXED)
    result = _check(WINDOW_A, track, path)
    assert result.passed
    assert result.fallback == 25
    assert result.tracked == 2_975
    assert result.inside == 2_975


def test_window_b_is_fully_tracked(tracking_file: Path) -> None:
    track, path = _path(tracking_file, WINDOW_B, FIXED)
    result = _check(WINDOW_B, track, path)
    assert result.passed
    assert result.fallback == 0
    assert result.tracked == 3_000
    assert result.inside == 3_000


@pytest.mark.parametrize("frames", [WINDOW_A, WINDOW_B], ids=["window-A", "window-B"])
def test_window_path_does_not_depend_on_where_the_track_was_cut(
    tracking_file: Path, frames: FrameRange
) -> None:
    width = _crop_width()
    product = load_ball_track(tracking_file, frames, FPS, context_frames(FPS))
    long = load_ball_track(tracking_file, frames, FPS, LONG_CONTEXT_S * int(FPS))
    assert len(long.frame_idx) > len(product.frame_idx)
    a = camera_centre(frames, product, SOURCE_WIDTH, np.full(len(product.frame_idx), width), FPS)
    b = camera_centre(frames, long, SOURCE_WIDTH, np.full(len(long.frame_idx), width), FPS)
    assert float(np.max(np.abs(a - b))) < CUT_INDEPENDENCE_PX


# --- the operator rule on the evaluation windows (S-04) -------------------------------------


@pytest.mark.parametrize(
    ("frames", "tracked"), [(WINDOW_A, 2_975), (WINDOW_B, 3_000)], ids=["window-A", "window-B"]
)
def test_operator_rule_keeps_the_ball_inside_in_x_and_y(
    tracking_file: Path, frames: FrameRange, tracked: int
) -> None:
    track, path = _path(tracking_file, frames, OPERATOR)
    result = _check(frames, track, path)
    assert (result.tracked, result.inside) == (tracked, tracked)


@pytest.mark.parametrize("frames", [WINDOW_A, WINDOW_B], ids=["window-A", "window-B"])
def test_operator_rule_width_spans_its_range(tracking_file: Path, frames: FrameRange) -> None:
    _, path = _path(tracking_file, frames, OPERATOR)
    assert round(float(path.width.min())) == 426
    assert int(path.width.max()) == 607


def _median_width(path: CameraPath, start_s: float, end_s: float) -> float:
    return float(np.median(path.width[int(start_s * 50) : int(end_s * 50)]))


def test_operator_rule_is_wide_in_the_build_up_and_tight_at_the_decisive_moment(
    tracking_file: Path,
) -> None:
    # Measured on this build: A 606 / 465, B 580 / 426; the plan review's prototype gave
    # 607 / 466 / 578 / 426. What separates the operator signal from the rejected ones is
    # research finding 6 (the only candidate that marks the decisive moment in both windows) and
    # finding 7's tables; a ball-travel-only rule is not implemented, so that comparison lives in
    # `research.md`, not here. On window B the bound sits just above the 426 px floor this rule
    # runs at, so there it asserts "the width reaches its floor on this stretch".
    _, a = _path(tracking_file, WINDOW_A, OPERATOR)
    _, b = _path(tracking_file, WINDOW_B, OPERATOR)
    assert _median_width(a, 0, 14) >= 590
    assert _median_width(a, 16, 34) <= 500
    assert _median_width(b, 0, 52) >= 550
    assert _median_width(b, 54, 58) <= 440


def test_width_does_not_depend_on_where_the_window_is_cut(tracking_file: Path) -> None:
    short_frames = FrameRange(WINDOW_A.start_frame + 24 * 50, 500)  # t = 24-34 s of window A
    _, short = _path(tracking_file, short_frames, OPERATOR)
    _, whole = _path(tracking_file, WINDOW_A, OPERATOR)
    shared = whole.width[24 * 50 : 24 * 50 + 500]
    # The review measured at most 3 px with this constant reference; 1.3x of it.
    assert float(np.max(np.abs(short.width - shared))) <= 4.0


# Tremor is measured in both axes (the horizontal half is the plan's; the vertical half was added
# by the implementation review, which found that a width varying in time rounds `scaled_h` and the
# crop's `y` too — motion that is exactly zero at a constant width). Measured on this build, all
# rules, both windows, as RMS / worst frame-to-frame jump in output pixels:
#   horizontal  centre 0.27-0.29 / 0.96-0.99     crop edge 0.28-0.30 / 0.99-1.21
#   vertical    centre 0.21-0.31 / 0.00-0.50     band edge 0.24-0.33 / 0.00-0.99
#   fixed rule  vertical is 0.000 in every figure; horizontal is unchanged at 0.28 / 0.99
# The per-axis RMS bound stays the plan's 0.5 px. The corner bound is the honest total — the
# displacement of a point at the crop's corner is sqrt(x^2 + y^2), measured 0.37 (A) and 0.44 (B)
# at the default, against 0.28 for a fixed width. It is bounded at the plan's 0.5 px rather than at
# 1.3x the measurement, because 0.5 px is the claim the README and roadmap Question 7 make; note
# that the headroom behind that claim is 0.06 px, not the 0.22 px the horizontal figure alone
# suggested, and that the plan's "independent of width" does not hold in the corner. Jump bounds
# are about 1.3x their measurement.
MAX_TREMOR_RMS = 0.5
MAX_CORNER_TREMOR_RMS = 0.5
MAX_TREMOR_JUMP = 1.6
MAX_VERTICAL_TREMOR_JUMP = 1.3


def _assert_tremor(measured: Tremor) -> None:
    assert measured.x_centre_rms <= MAX_TREMOR_RMS, measured
    assert measured.x_edge_rms <= MAX_TREMOR_RMS, measured
    assert measured.y_centre_rms <= MAX_TREMOR_RMS, measured
    assert measured.y_edge_rms <= MAX_TREMOR_RMS, measured
    assert measured.x_centre_jump <= MAX_TREMOR_JUMP, measured
    assert measured.x_edge_jump <= MAX_TREMOR_JUMP, measured
    assert measured.y_centre_jump <= MAX_VERTICAL_TREMOR_JUMP, measured
    assert measured.y_edge_jump <= MAX_VERTICAL_TREMOR_JUMP, measured
    corner = math.hypot(measured.x_edge_rms, measured.y_edge_rms)
    assert corner <= MAX_CORNER_TREMOR_RMS, f"corner {corner:.3f}: {measured}"


@pytest.mark.parametrize("rule", ["fixed", "operator"])
@pytest.mark.parametrize("frames", [WINDOW_A, WINDOW_B], ids=["window-A", "window-B"])
def test_tremor_of_a_motionless_point_is_below_half_a_pixel(
    tracking_file: Path, frames: FrameRange, rule: str
) -> None:
    params = PathParams(rule=rule, w_min=426.0)  # type: ignore[arg-type]
    _, path = _path(tracking_file, frames, params)
    windows = scale_geometry(path, SOURCE_WIDTH, SOURCE_HEIGHT)
    _assert_tremor(tremor(path, windows, SOURCE_WIDTH, SOURCE_HEIGHT))


@pytest.mark.parametrize("frames", [WINDOW_A, WINDOW_B], ids=["window-A", "window-B"])
def test_tremor_still_holds_at_the_default_rule_and_floor(
    tracking_file: Path, frames: FrameRange
) -> None:
    _, path = _path(tracking_file, frames, PathParams())
    windows = scale_geometry(path, SOURCE_WIDTH, SOURCE_HEIGHT)
    _assert_tremor(tremor(path, windows, SOURCE_WIDTH, SOURCE_HEIGHT))


# --- the default rule on the evaluation windows (verdict of phase 4) --------------------------
# Measured in phase 5 with PathParams() (operator-travel, 486 px floor) and the product context,
# as pan reversals/min, zoom reversals/min, RMS and peak acceleration in px/s^2, peak pan in
# crop-widths/s, frames measured:
#   window A  19 / 6 / 337 / 2 711 / 1.74 / 2 705      window B  18 / 4 / 176 / 1 114 / 1.23 / 2 936
# Each bound is about 1.3x its figure. A deliberate change of the rule, the floor, the cut-offs or
# the rate re-measures them and moves them in the same commit.
_MOTION_BOUNDS = {
    "window-A": (25.0, 8.0, 440.0, 3_520.0, 2.26, 2_600),
    "window-B": (24.0, 6.0, 230.0, 1_450.0, 1.60, 2_850),
}


@pytest.mark.parametrize("frames", [WINDOW_A, WINDOW_B], ids=["window-A", "window-B"])
def test_evaluation_windows_meet_the_motion_bounds(tracking_file: Path, frames: FrameRange) -> None:
    pan_max, zoom_max, rms_max, peak_acc_max, peak_pan_max, min_samples = _MOTION_BOUNDS[
        "window-A" if frames is WINDOW_A else "window-B"
    ]
    track, path = _path(tracking_file, frames, PathParams())
    acceleration = acceleration_samples(path.centre, path.fallback, FPS, SOURCE_WIDTH, path.width)
    pan = reversals_per_minute(np.round(path.centre), FPS)
    zoom = reversals_per_minute(np.round(path.width), FPS)
    pan_speed = peak(pan_speed_samples(path.centre, path.fallback, FPS, path.width))
    figures = (
        f"{pan:.1f} / {zoom:.1f} / {rms(acceleration):.0f} / {peak(acceleration):.0f} / "
        f"{pan_speed:.2f}"
    )
    assert len(acceleration) >= min_samples, f"{len(acceleration)} of {frames.n_frames - 2} frames"
    assert pan <= pan_max, figures
    assert zoom <= zoom_max, figures
    assert rms(acceleration) <= rms_max, figures
    assert peak(acceleration) <= peak_acc_max, figures
    assert pan_speed <= peak_pan_max, figures
    assert float(path.width.min()) >= 486.0 - 1e-9  # the literal floor, not PathParams()'s
    assert _check(frames, track, path).passed


# Measured in the implementation review on this build, with PathParams() — the phase-4 verdict,
# operator-travel at the 486 px floor — as median width per named stretch, floor, and the span
# between the widest and the tightest frame:
#   window A  608 / 537 px, floor 486.0, span 121.5
#   window B  580 / 608 px, floor 532.6, span 74.9
# Every other bound in this file is an upper bound that a constant width satisfies more easily, so
# without this test the whole suite stays green with the verdict reverted to the fixed rule or to
# the 426 px floor the user rejected (both measured: 262 and 241 passing). This is the test that
# says the shipped rule is the one that was watched.
def test_the_default_rule_is_the_verdict_that_was_watched(tracking_file: Path) -> None:
    _, a = _path(tracking_file, WINDOW_A, PathParams())
    _, b = _path(tracking_file, WINDOW_B, PathParams())
    # Window A carries the build-up / decisive contrast the slice set out to deliver.
    assert _median_width(a, 0, 14) >= 590, _median_width(a, 0, 14)
    assert _median_width(a, 16, 34) <= 560, _median_width(a, 16, 34)
    # Window B deliberately does not, and that is the chosen behaviour, not a shortfall: the ball
    # travels fast through its decisive moment, the travel envelope holds the frame wide so the
    # action is not lost, and the user preferred that by watching (roadmap S-04, 2026-12-12). A
    # rule that tightens here instead — the operator rule, which this file also measures — fails
    # the second assertion rather than passing this test silently.
    assert _median_width(b, 0, 52) <= 600, _median_width(b, 0, 52)
    assert _median_width(b, 54, 58) >= 590, _median_width(b, 54, 58)
    # The width really moves, and it stops at the floor that was chosen, not at the rejected one.
    for path, floor in ((a, 486.0), (b, 530.0)):
        span = float(path.width.max() - path.width.min())
        assert span >= 55.0, span
        assert float(path.width.min()) >= floor, path.width.min()
    assert float(a.width.min()) <= 487.0, a.width.min()  # window A reaches the floor itself


_CHILD = textwrap.dedent(
    """
    import hashlib
    import sys
    from fractions import Fraction
    from pathlib import Path

    from ai_reel_montage.core.camera import PathParams, camera_path, context_frames, scale_geometry
    from ai_reel_montage.core.window import FrameRange
    from ai_reel_montage.shell.tracking import load_ball_track

    fps = Fraction(50)
    frames = FrameRange(55750, 3000)
    params = PathParams(rule="operator", w_min=426.0)
    track = load_ball_track(Path(sys.argv[1]), frames, fps, context_frames(fps, params))
    windows = scale_geometry(camera_path(frames, track, 1920, 1080, fps, params), 1920, 1080)
    digest = hashlib.sha256()
    for a in (windows.scaled_w, windows.scaled_h, windows.x, windows.y):
        digest.update(a.tobytes())
    print(digest.hexdigest())
    """
)


def test_geometry_is_identical_in_a_fresh_process(tracking_file: Path) -> None:
    digests = []
    for _ in range(2):
        result = subprocess.run(
            [sys.executable, "-c", _CHILD, str(tracking_file)],
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode == 0, result.stderr
        digests.append(result.stdout.strip())
    assert len(digests[0]) == len(hashlib.sha256().hexdigest())
    assert digests[0] == digests[1]


# --- the whole match, minute by minute -------------------------------------------------------


def _cut(full: BallTrack, frames: FrameRange, context: int) -> BallTrack:
    """The track the reader would return for ``frames``, sliced from the whole-match track."""
    first, last = frames.start_frame, frames.start_frame + frames.n_frames - 1
    idx = full.frame_idx
    positioned = np.flatnonzero(~np.isnan(full.x))
    pos_frames = idx[positioned]

    def at_or_before(frame: int) -> int:
        k = int(np.searchsorted(pos_frames, frame, side="right")) - 1
        return int(positioned[k]) if k >= 0 else 0

    def at_or_after(frame: int) -> int:
        k = int(np.searchsorted(pos_frames, frame, side="left"))
        return int(positioned[k]) if k < len(positioned) else len(idx) - 1

    before = at_or_before(first)
    after = at_or_after(last)
    lo = at_or_before(int(idx[before]) - context)
    hi = at_or_after(int(idx[after]) + context)
    keep = slice(lo, hi + 1)
    return BallTrack(
        frame_idx=idx[keep], x=full.x[keep], y=full.y[keep], box_height=full.box_height[keep]
    )


@pytest.mark.parametrize(
    "params", [OPERATOR, PathParams()], ids=["operator-426", "default-operator-travel-486"]
)
def test_the_zoom_rules_keep_the_ball_inside_over_the_whole_match(
    tracking_file: Path, match_track: BallTrack, params: PathParams
) -> None:
    started = time.perf_counter()
    context = context_frames(FPS, params)
    # The slicing helper stands in for the reader here (one pass instead of ninety-nine); it must
    # agree with the reader on a window it can be compared against.
    probe = load_ball_track(tracking_file, WINDOW_B, FPS, context)
    cut = _cut(match_track, WINDOW_B, context)
    assert probe.frame_idx.tolist() == cut.frame_idx.tolist()
    n_windows = 297_469 // 3_000
    tracked = 0
    for k in range(n_windows):
        frames = FrameRange(k * 3_000, 3_000)
        track = _cut(match_track, frames, context)
        path = camera_path(frames, track, SOURCE_WIDTH, SOURCE_HEIGHT, FPS, params)
        result = _check(frames, track, path)
        assert result.passed, f"minute {k}: {result}"
        tracked += result.tracked
    assert tracked > 250_000  # the check was applied to most of the match, not vacuously
    print(f"whole-match {params.rule} check: {time.perf_counter() - started:.1f} s")
