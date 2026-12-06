import itertools
from fractions import Fraction

import numpy as np
import pytest
from numpy.typing import ArrayLike, NDArray

from ai_reel_montage.core.camera import (
    DEFAULT_PARAMS,
    BallTrack,
    CameraPath,
    CameraPathError,
    CropPath,
    FollowCheck,
    PathParams,
    RenderWindows,
    ball_centre,
    ball_centre_y,
    ball_inside,
    camera_centre,
    camera_path,
    check_follow,
    check_window_follow,
    context_frames,
    crop_path,
    crop_x_expression,
    even_round_up,
    scale_geometry,
    sendcmd_text,
)
from ai_reel_montage.core.framing import CropBox, centre_crop
from ai_reel_montage.core.smoothing import penalty_for_cutoff, smooth
from ai_reel_montage.core.window import FrameRange
from ai_reel_montage.core.zoom import ZoomParams, width_series

SOURCE_WIDTH = 1920
SOURCE_HEIGHT = 1080
CENTRE = centre_crop(SOURCE_WIDTH, 1080)  # 608 wide at x 656
FPS = Fraction(50)
NAN = float("nan")


def _track(frames: list[int], xs: list[float]) -> BallTrack:
    return BallTrack(frame_idx=np.array(frames, dtype=np.int64), x=np.array(xs, dtype=np.float64))


def _sampled(xs: ArrayLike, first: int = 0) -> BallTrack:
    """A track with a sample every third frame from ``first``."""
    values = np.asarray(xs, dtype=np.float64)
    return BallTrack(frame_idx=first + 3 * np.arange(len(values), dtype=np.int64), x=values)


def _frames_of(track: BallTrack) -> FrameRange:
    return FrameRange(int(track.frame_idx[0]), int(track.frame_idx[-1] - track.frame_idx[0]) + 1)


def _path(
    track: BallTrack,
    start: int,
    n: int,
    centre: CropBox = CENTRE,
    params: PathParams = DEFAULT_PARAMS,
) -> CropPath:
    return crop_path(FrameRange(start, n), track, SOURCE_WIDTH, centre, FPS, params)


def _centre(
    track: BallTrack, frames: FrameRange, params: PathParams = DEFAULT_PARAMS
) -> NDArray[np.float64]:
    widths = np.full(len(track.frame_idx), float(CENTRE.width))
    return camera_centre(frames, track, SOURCE_WIDTH, widths, FPS, params)


def _unconstrained(track: BallTrack) -> NDArray[np.float64]:
    """The bare smoother over the track's grid: no inclusion, no clamp (what the rule corrects)."""
    first, last = int(track.frame_idx[0]), int(track.frame_idx[-1])
    values = np.zeros(last - first + 1)
    weights = np.zeros(last - first + 1)
    values[track.frame_idx - first] = track.x
    weights[track.frame_idx - first] = 1.0
    return smooth(values, weights, penalty_for_cutoff(0.25, FPS, 3))


def _hand_path(xs: list[int], fallback: list[bool] | None = None) -> CropPath:
    flags = fallback if fallback is not None else [False] * len(xs)
    return CropPath(x=np.array(xs, dtype=np.int64), fallback=np.array(flags, dtype=np.bool_))


def _gap_track() -> BallTrack:
    # Ball at 600, then two samples without a ball, then 1500.
    return _track([0, 3, 6, 9], [600.0, NAN, NAN, 1500.0])


def _jump_track() -> BallTrack:
    """800 px in 0.3 s (five samples), the ball still before and after."""
    xs = np.r_[np.full(40, 500.0), np.linspace(500.0, 1300.0, 7)[1:-1], np.full(60, 1300.0)]
    return _sampled(xs)


# --- the rule -------------------------------------------------------------------------------


def test_crop_is_centred_on_the_ball_at_a_sample_frame() -> None:
    path = _path(_track([0], [1000.0]), 0, 1)
    assert path.x.tolist() == [696]


def test_a_still_ball_gives_a_still_centred_crop() -> None:
    track = _sampled(np.full(100, 1000.0))
    frames = _frames_of(track)
    path = crop_path(frames, track, SOURCE_WIDTH, CENTRE, FPS)
    assert set(path.x.tolist()) == {696}
    assert not path.fallback.any()
    assert np.abs(_centre(track, frames) - 1000.0).max() < 1e-6


def test_a_straight_run_is_followed_without_lag() -> None:
    track = _sampled(400.0 + 12.0 * np.arange(100))  # 4 px per frame, 200 px/s
    frames = _frames_of(track)
    assert np.abs(_centre(track, frames) - ball_centre(frames, track)).max() < 0.01


def test_jitter_around_a_slow_run_is_removed() -> None:
    k = np.arange(100)
    track = _sampled(400.0 + 12.0 * k + 5.0 * (-1.0) ** k)
    path = crop_path(_frames_of(track), track, SOURCE_WIDTH, CENTRE, FPS)
    assert (np.diff(path.x) >= 0).all()


def test_ball_is_never_farther_than_the_limit_from_the_crop_centre() -> None:
    track = _jump_track()
    frames = _frames_of(track)
    # Without the rule the smoother lets the ball escape: this is what makes the test able to fail.
    lag = np.abs(_unconstrained(track)[track.frame_idx] - track.x)
    assert lag.max() > CENTRE.width / 2
    centres = _centre(track, frames)
    assert np.abs(centres[track.frame_idx] - track.x).max() <= 280.0 + 1e-9
    path = crop_path(frames, track, SOURCE_WIDTH, CENTRE, FPS)
    assert check_follow(path, ball_centre(frames, track), SOURCE_WIDTH, CENTRE.width).passed


@pytest.mark.parametrize(("start", "end", "expected_x"), [(1000.0, 5.0, 0), (920.0, 1915.0, 1312)])
def test_inclusion_converges_with_the_ball_at_the_touchline(
    start: float, end: float, expected_x: int
) -> None:
    xs = np.r_[np.full(30, start), np.linspace(start, end, 12)[1:-1], np.full(60, end)]
    track = _sampled(xs)
    frames = _frames_of(track)
    path = crop_path(frames, track, SOURCE_WIDTH, CENTRE, FPS)
    assert path.x[-1] == expected_x
    assert check_follow(path, ball_centre(frames, track), SOURCE_WIDTH, CENTRE.width).passed


def test_smoothed_path_at_the_right_touchline_stays_inside_the_picture() -> None:
    # The F4 case of the S-02 review: a fast run to the line. The bare smoother's centre goes
    # beyond the clamp range; only the clamp keeps the crop inside, and check_follow's refusal of
    # an x past the right edge is what would catch a path that did not.
    xs = np.r_[np.full(30, 1000.0), np.linspace(1000.0, 1800.0, 12)[1:-1], np.full(60, 1800.0)]
    track = _sampled(xs)
    frames = _frames_of(track)
    assert _unconstrained(track).max() > SOURCE_WIDTH - CENTRE.width / 2
    path = crop_path(frames, track, SOURCE_WIDTH, CENTRE, FPS)
    assert path.x.max() <= 1312
    result = check_follow(path, ball_centre(frames, track), SOURCE_WIDTH, CENTRE.width)
    assert result.passed


def test_a_two_sample_track_comes_out_as_a_straight_line() -> None:
    # Not the rule, a consequence of it: a straight line is in the smoother's null space, so two
    # samples are fitted exactly. For a longer track the path turns between samples, which is why
    # the whole-match test no longer asserts the crop stays between its neighbours' crops.
    path = _path(_track([0, 3], [1000.0, 1030.0]), 0, 4)
    assert path.x.tolist() == [696, 706, 716, 726]


def test_crop_is_clamped_at_both_picture_edges() -> None:
    track = _track([0, 3], [3.51, 1917.05])
    path = _path(track, 0, 4)
    assert path.x[0] == 0
    assert path.x[3] == 1312
    centres = ball_centre(FrameRange(0, 4), track)
    assert ball_inside(path, centres, CENTRE.width)[[0, 3]].all()


def test_right_clamp_stays_even_when_the_margin_is_odd() -> None:
    # Source 1921 wide: the margin is 1313, the largest even x is 1312.
    path = crop_path(FrameRange(0, 1), _track([0], [1919.0]), 1921, CENTRE, FPS)
    assert path.x.tolist() == [1312]


def test_even_rounding_takes_ties_upward() -> None:
    values = np.array([655.0, 656.0, 657.0, 658.0, 659.0, 656.5, 0.0], dtype=np.float64)
    # numpy.round would send 657 to 656; ties go up.
    assert even_round_up(values).tolist() == [656, 656, 658, 658, 660, 656, 0]


def test_run_without_ball_is_bridged_without_a_jump_and_flagged_as_fallback() -> None:
    xs = np.r_[np.full(11, 600.0), np.full(9, NAN), np.full(11, 1000.0)]
    track = _sampled(xs)  # samples 0..30, a run without ball from 33 to 57, then 60..90
    frames = _frames_of(track)
    path = crop_path(frames, track, SOURCE_WIDTH, CENTRE, FPS)
    assert path.fallback[31:60].all()
    assert not path.fallback[:31].any()
    assert not path.fallback[60:].any()
    assert np.abs(np.diff(_centre(track, frames))).max() < 30.0  # a jump would be ~400


def test_window_starting_inside_a_run_without_ball() -> None:
    # Window A's shape: the window opens inside a run, the track has real motion beyond it.
    xs = np.r_[600.0 + 4.0 * np.arange(31), np.full(20, NAN), 800.0 + 12.0 * np.arange(60)]
    track = _sampled(xs)  # positioned 0..90, run 93..150, positioned again from 153
    frames = FrameRange(100, 231)  # to the last sample, frame 330
    path = crop_path(frames, track, SOURCE_WIDTH, CENTRE, FPS)
    junction = 153 - 100
    assert path.fallback[:junction].all()
    assert not path.fallback[junction:].any()
    centres = _centre(track, frames)
    across = abs(centres[junction] - centres[junction - 1])
    assert across <= np.abs(np.diff(centres[junction : junction + 50])).max() + 1e-9


def test_frames_before_the_first_position_hold_it() -> None:
    track = _track([0, 3, 6, 9], [NAN, 1000.0, 1030.0, 1060.0])
    centres = _centre(track, FrameRange(0, 10))
    assert (centres[:3] == centres[3]).all()
    path = _path(track, 0, 10)
    assert path.fallback.tolist()[:3] == [True, True, True]


def test_frames_after_the_last_position_hold_it() -> None:
    track = _track([0, 3, 6, 9], [1000.0, 1030.0, 1060.0, NAN])
    centres = _centre(track, FrameRange(0, 10))
    assert (centres[6:] == centres[6]).all()
    path = _path(track, 0, 10)
    assert path.fallback.tolist()[7:] == [True, True, True]


@pytest.mark.parametrize("track", [_track([0, 3], [NAN, NAN]), _track([], [])])
def test_track_without_any_position_gives_the_centre_crop(track: BallTrack) -> None:
    path = _path(track, 10, 5)
    assert path.x.tolist() == [656] * 5
    assert path.fallback.all()
    assert np.isnan(_centre(track, FrameRange(10, 5))).all()


def test_single_positioned_sample_gives_a_constant_crop() -> None:
    track = _track([0, 3, 6], [NAN, 1000.0, NAN])
    path = _path(track, 0, 7)
    assert path.x.tolist() == [696] * 7
    assert path.fallback.tolist() == [True, True, True, False, True, True, True]


def test_track_with_a_non_uniform_sample_step_is_rejected() -> None:
    with pytest.raises(CameraPathError):
        _path(_track([0, 3, 7], [1000.0, 1010.0, 1020.0]), 0, 8)


def test_offset_share_at_or_above_half_is_rejected() -> None:
    with pytest.raises(CameraPathError, match=r"0\.5"):
        _path(_sampled(np.full(10, 1000.0)), 0, 28, params=PathParams(max_offset_share=0.5))


def test_inclusion_that_does_not_converge_is_an_error() -> None:
    with pytest.raises(CameraPathError):
        _path(_jump_track(), 0, 300, params=PathParams(max_repeats=1))


def test_track_beyond_the_window_shapes_its_edge() -> None:
    t = np.arange(400)  # 60 s of samples
    track = _sampled(960.0 + 200.0 * np.sin(2 * np.pi * (3 * t) / (6 * 50.0)))
    frames = FrameRange(750, 1500)
    wide = _centre(track, frames)
    keep = (track.frame_idx >= 750 - 3) & (track.frame_idx <= 2250 + 3)
    short = BallTrack(frame_idx=track.frame_idx[keep], x=track.x[keep])
    narrow = _centre(short, frames)
    assert np.abs(wide[:50] - narrow[:50]).max() > 1.0
    assert np.abs(wide[450:1050] - narrow[450:1050]).max() < 1.0


def test_same_track_gives_identical_bytes() -> None:
    track = _jump_track()
    frames = _frames_of(track)
    assert _centre(track, frames).tobytes() == _centre(track, frames).tobytes()
    a = crop_path(frames, track, SOURCE_WIDTH, CENTRE, FPS)
    b = crop_path(frames, track, SOURCE_WIDTH, CENTRE, FPS)
    assert a.x.tobytes() == b.x.tobytes()


def test_context_is_six_seconds_at_the_default_cutoff() -> None:
    assert context_frames(FPS) == 300


def test_window_not_starting_on_the_sample_grid() -> None:
    track = _track([18999, 19002], [1000.0, 1030.0])
    path = _path(track, 19001, 1)
    assert ball_centre(FrameRange(19001, 1), track)[0] == pytest.approx(1020.0)
    assert path.x.tolist() == [716]
    assert not path.fallback[0]


def test_the_interpolated_ball_crosses_a_run_in_a_straight_line_and_its_frames_are_flagged() -> (
    None
):
    # About `ball_centre` and the flags, not the crop: the ball the check judges against is still
    # interpolated linearly across a run, while the crop bridges it along the smooth path.
    track = _gap_track()
    frames = FrameRange(0, 10)
    assert ball_centre(frames, track)[3] == 900.0
    path = _path(track, 0, 10)
    assert path.fallback.tolist() == [False] + [True] * 8 + [False]


def test_window_starting_inside_a_run_uses_the_sample_before_it() -> None:
    centres = ball_centre(FrameRange(4, 3), _gap_track())
    assert centres[0] == 1000.0  # 600 + (1500 - 600) * 4 / 9


def test_ball_inside_reports_a_ball_outside_the_crop() -> None:
    centres = np.array([1000.0, 1000.0, NAN])
    path = _hand_path([0, 696, 696])
    assert ball_inside(path, centres, 608).tolist() == [False, True, False]


def test_crop_path_arrays_are_read_only() -> None:
    path = _hand_path([0, 2])
    with pytest.raises(ValueError):
        path.x[0] = 4


# --- types ----------------------------------------------------------------------------------


def test_crop_path_with_odd_x_is_rejected() -> None:
    with pytest.raises(CameraPathError):
        _hand_path([0, 3])


def test_crop_path_with_negative_x_is_rejected() -> None:
    with pytest.raises(CameraPathError):
        _hand_path([-2])


def test_crop_path_with_unequal_array_lengths_is_rejected() -> None:
    with pytest.raises(CameraPathError):
        _hand_path([0, 2], [False])


def test_track_with_non_increasing_frames_is_rejected() -> None:
    with pytest.raises(CameraPathError):
        _track([0, 3, 3], [1.0, 2.0, 3.0])


def test_track_with_unequal_array_lengths_is_rejected() -> None:
    with pytest.raises(CameraPathError):
        _track([0, 3], [1.0])


# --- the check ------------------------------------------------------------------------------


def test_check_counts_only_frames_that_are_not_fallback() -> None:
    track = _gap_track()
    frames = FrameRange(0, 10)
    path = crop_path(frames, track, SOURCE_WIDTH, CENTRE, FPS)
    result = check_follow(path, ball_centre(frames, track), SOURCE_WIDTH, CENTRE.width)
    assert result == FollowCheck(tracked=2, inside=2, fallback=8)


def test_check_never_counts_a_fallback_frame_as_inside() -> None:
    # The fallback happens to assume a position that contains the centre; still not inside.
    path = _hand_path([696, 696], [True, True])
    result = check_follow(path, np.array([1000.0, 1000.0]), SOURCE_WIDTH, 608)
    assert result == FollowCheck(tracked=0, inside=0, fallback=2)


def test_check_of_a_track_without_any_position_counts_nothing_as_tracked() -> None:
    frames = FrameRange(0, 6)
    track = _track([], [])
    path = crop_path(frames, track, SOURCE_WIDTH, CENTRE, FPS)
    result = check_follow(path, ball_centre(frames, track), SOURCE_WIDTH, CENTRE.width)
    assert result == FollowCheck(tracked=0, inside=0, fallback=6)


def test_check_reports_a_tracked_frame_outside_the_crop() -> None:
    path = _hand_path([0, 696])
    result = check_follow(path, np.array([1000.0, 1000.0]), SOURCE_WIDTH, 608)
    assert result.inside < result.tracked
    assert result == FollowCheck(tracked=2, inside=1, fallback=0)
    assert not result.passed


def test_check_passes_when_every_tracked_frame_is_inside() -> None:
    assert FollowCheck(tracked=2, inside=2, fallback=8).passed
    assert FollowCheck(tracked=0, inside=0, fallback=5).passed


def test_check_rejects_a_path_beyond_the_right_edge() -> None:
    path = _hand_path([1314])
    with pytest.raises(CameraPathError):
        check_follow(path, np.array([1500.0]), SOURCE_WIDTH, 608)


def test_check_rejects_centres_of_a_different_length() -> None:
    with pytest.raises(CameraPathError):
        check_follow(_hand_path([0, 2]), np.array([1.0]), SOURCE_WIDTH, 608)


# --- the expression -------------------------------------------------------------------------


def _evaluate(expression: str, n: int) -> int:
    """Evaluate the flat sum the way ffmpeg's ``gte`` does, for one frame number ``n``."""
    total = 0
    sign = 1
    term = ""
    for ch in expression + "+":
        if ch in "+-":
            if term:
                if "*" in term:
                    value, condition = term.split("*")
                    threshold = int(condition.removeprefix("gte(n,").removesuffix(")"))
                    total += sign * int(value) * (1 if n >= threshold else 0)
                else:
                    total += sign * int(term)
            term = ""
            sign = 1 if ch == "+" else -1
        else:
            term += ch
    return total


def test_expression_of_a_constant_path_is_a_single_number() -> None:
    assert crop_x_expression(np.array([656, 656, 656], dtype=np.int64)) == "656"


def test_expression_has_one_term_per_change() -> None:
    x = np.array([656, 656, 660, 660, 658, 658, 658, 700], dtype=np.int64)
    assert crop_x_expression(x) == "656+4*gte(n,2)-2*gte(n,4)+42*gte(n,7)"


def test_expression_evaluates_back_to_the_path() -> None:
    rng = np.random.default_rng(7)
    x = (2 * rng.integers(0, 657, size=300)).astype(np.int64)
    x[50:80] = x[50]  # a constant stretch among the changes
    expression = crop_x_expression(x)
    assert " " not in expression
    assert [_evaluate(expression, n) for n in range(len(x))] == x.tolist()


def test_expression_of_an_empty_path_is_rejected() -> None:
    empty: NDArray[np.int64] = np.array([], dtype=np.int64)
    with pytest.raises(CameraPathError):
        crop_x_expression(empty)


# --- the per-frame width (S-04, phase 2) ----------------------------------------------------

W_MAX = SOURCE_HEIGHT * 9 / 16  # 607.5, the widest exactly-9:16 window


def _full_track(
    xs: ArrayLike,
    ys: ArrayLike | None = None,
    boxes: ArrayLike | None = None,
    first: int = 0,
) -> BallTrack:
    values = np.asarray(xs, dtype=np.float64)
    optional: dict[str, NDArray[np.float64]] = {}
    if ys is not None:
        optional["y"] = np.asarray(ys, dtype=np.float64)
    if boxes is not None:
        optional["box_height"] = np.asarray(boxes, dtype=np.float64)
    return BallTrack(
        frame_idx=first + 3 * np.arange(len(values), dtype=np.int64), x=values, **optional
    )


def _camera(
    track: BallTrack, frames: FrameRange | None = None, params: PathParams = DEFAULT_PARAMS
) -> CameraPath:
    return camera_path(frames or _frames_of(track), track, SOURCE_WIDTH, SOURCE_HEIGHT, FPS, params)


def _windows(
    centre: float, width: float, n: int = 1, source_width: int = SOURCE_WIDTH
) -> RenderWindows:
    path = CameraPath(
        centre=np.full(n, centre),
        width=np.full(n, width),
        fallback=np.zeros(n, dtype=np.bool_),
    )
    return scale_geometry(path, source_width, SOURCE_HEIGHT)


def test_ball_track_without_the_new_fields_has_nan_arrays() -> None:
    track = _track([0, 3, 6], [1.0, 2.0, 3.0])
    assert track.y.shape == (3,) and np.isnan(track.y).all()
    assert track.box_height.shape == (3,) and np.isnan(track.box_height).all()
    assert not track.y.flags.writeable


def test_ball_track_rejects_new_fields_of_the_wrong_length() -> None:
    with pytest.raises(CameraPathError):
        _full_track([1.0, 2.0, 3.0], ys=[1.0, 2.0])


def test_bounds_arrays_pass_through_the_seam() -> None:
    track = _jump_track()
    frames = _frames_of(track)
    width = np.where(np.arange(len(track.frame_idx)) < 30, 608.0, 426.0)
    params = DEFAULT_PARAMS
    centres = camera_centre(frames, track, SOURCE_WIDTH, width, FPS, params)
    at = centres[track.frame_idx - int(track.frame_idx[0])]
    low, high = width / 2, SOURCE_WIDTH - width / 2
    allowed = np.maximum(
        params.max_offset_share * width, np.abs(np.clip(track.x, low, high) - track.x)
    )
    assert (np.abs(at - track.x) <= allowed + 1e-9).all()
    # What makes the test able to fail: the bare smoother lags the ball by more than the tight
    # half's limit (196 px at 426 px), so the per-sample bound is what holds it back.
    lag = np.abs(_unconstrained(track)[track.frame_idx] - track.x)
    assert lag[30:].max() > params.max_offset_share * 426.0


def test_width_changes_the_clamp_per_output_frame() -> None:
    track = _track([0, 3], [10.0, 10.0])
    widths = np.array([600.0, 400.0])
    centres = camera_centre(FrameRange(0, 4), track, SOURCE_WIDTH, widths, FPS)
    assert centres[0] == pytest.approx(300.0)
    assert centres[3] == pytest.approx(200.0)
    assert 200.0 < centres[1] < 300.0


def test_width_samples_of_the_wrong_length_are_rejected() -> None:
    track = _track([0, 3], [10.0, 10.0])
    with pytest.raises(CameraPathError):
        camera_centre(FrameRange(0, 4), track, SOURCE_WIDTH, np.array([600.0]), FPS)


def test_ball_centre_y_is_interpolated_over_samples_with_a_y() -> None:
    track = _full_track([100.0, 100.0, 100.0], ys=[0.0, np.nan, 600.0])
    got = ball_centre_y(FrameRange(0, 7), track)
    assert got[0] == 0.0
    assert got[3] == pytest.approx(300.0)
    assert np.isnan(ball_centre_y(FrameRange(0, 3), _track([0, 3], [1.0, 2.0]))).all()


def test_the_fixed_rule_reproduces_a_constant_width_path() -> None:
    track = _sampled(400.0 + 12.0 * np.arange(100))
    frames = _frames_of(track)
    path = _camera(track, frames)
    assert (path.width == W_MAX).all()
    assert len(path.centre) == len(path.width) == len(path.fallback) == frames.n_frames
    same = camera_centre(frames, track, SOURCE_WIDTH, np.full(len(track.frame_idx), W_MAX), FPS)
    assert path.centre.tobytes() == same.tobytes()
    assert np.abs(path.centre - ball_centre(frames, track)).max() < 0.01
    assert (
        path.fallback.tolist()
        == crop_path(frames, track, SOURCE_WIDTH, CENTRE, FPS).fallback.tolist()
    )


def test_camera_path_carries_the_width_series_to_output_frames() -> None:
    boxes = np.r_[np.full(60, 68.0), np.full(60, 120.0)]
    track = _full_track(np.full(120, 960.0), ys=np.full(120, 540.0), boxes=boxes)
    frames = _frames_of(track)
    params = PathParams(rule="operator")
    path = _camera(track, frames, params)
    zoom = ZoomParams(
        w_min=params.w_min,
        ref_height=params.ref_height,
        signal_cutoff_hz=params.signal_cutoff_hz,
        rate=params.zoom_rate,
        max_offset_share=params.max_offset_share,
    )
    series = width_series(
        track.box_height, track.x, track.y, "operator", FPS, 3, SOURCE_HEIGHT, zoom
    )
    expected = np.interp(np.arange(frames.n_frames), track.frame_idx, series)
    assert np.abs(path.width - expected).max() < 1e-9
    assert path.width[-1] < path.width[0] - 50.0
    assert path.width.min() >= params.w_min - 1e-9


def test_camera_path_without_a_position_is_the_picture_centre_and_all_fallback() -> None:
    path = _camera(_track([0, 3], [NAN, NAN]), FrameRange(0, 4))
    assert (path.centre == SOURCE_WIDTH / 2).all()
    assert path.fallback.all()
    empty = _camera(_track([], []), FrameRange(0, 4))
    assert empty.fallback.all() and (empty.width == W_MAX).all()


def test_camera_path_arrays_are_read_only_and_equal_in_length() -> None:
    path = _camera(_jump_track())
    with pytest.raises(ValueError):
        path.width[0] = 1.0
    with pytest.raises(CameraPathError):
        CameraPath(centre=np.zeros(2), width=np.zeros(3), fallback=np.zeros(2, dtype=np.bool_))


# --- the geometry ---------------------------------------------------------------------------


def test_geometry_at_the_ceiling_is_the_full_height_window() -> None:
    windows = _windows(960.0, W_MAX)
    assert windows.scaled_h.tolist() == [1920]
    assert windows.scaled_w.tolist() == [3413]
    assert windows.y.tolist() == [0]
    assert windows.x.tolist() == [round(960.0 * 3413 / 1920 - 540)]


def test_geometry_y_is_the_floor_of_half_the_margin() -> None:
    # S_h = 1921, 1923, 1925 are ties of (S_h - 1920) / 2; numpy.round would send 1.5 to 2.
    widths = np.array([1080 * 1080 / s for s in (1921.0, 1922.0, 1923.0, 1924.0, 1925.0)])
    path = CameraPath(centre=np.full(5, 960.0), width=widths, fallback=np.zeros(5, dtype=np.bool_))
    windows = scale_geometry(path, SOURCE_WIDTH, SOURCE_HEIGHT)
    assert windows.scaled_h.tolist() == [1921, 1922, 1923, 1924, 1925]
    assert windows.y.tolist() == [0, 1, 1, 2, 2]


def test_geometry_window_never_leaves_the_source() -> None:
    rng = np.random.default_rng(3)
    n = 500
    path = CameraPath(
        centre=rng.uniform(-200.0, SOURCE_WIDTH + 200.0, n),
        width=rng.uniform(426.0, W_MAX, n),
        fallback=np.zeros(n, dtype=np.bool_),
    )
    w = scale_geometry(path, SOURCE_WIDTH, SOURCE_HEIGHT)  # construction validates the invariants
    left = w.x * SOURCE_WIDTH / w.scaled_w
    right = (w.x + 1080) * SOURCE_WIDTH / w.scaled_w
    top = w.y * SOURCE_HEIGHT / w.scaled_h
    bottom = (w.y + 1920) * SOURCE_HEIGHT / w.scaled_h
    assert (left >= 0).all() and (right <= SOURCE_WIDTH + 1e-9).all()
    assert (top >= 0).all() and (bottom <= SOURCE_HEIGHT + 1e-9).all()


def test_render_windows_reject_invalid_geometry() -> None:
    def build(sw: int, sh: int, x: int, y: int) -> RenderWindows:
        one = np.array([1], dtype=np.int64)
        return RenderWindows(scaled_w=one * sw, scaled_h=one * sh, x=one * x, y=one * y)

    build(3413, 1920, 0, 0)
    for bad in [(3413, 1919, 0, 0), (3413, 1920, 2334, 0), (3413, 1920, -1, 0), (3413, 1920, 0, 1)]:
        with pytest.raises(CameraPathError):
            build(*bad)
    with pytest.raises(CameraPathError):
        one = np.array([1], dtype=np.int64)
        RenderWindows(scaled_w=one, scaled_h=one, x=np.zeros(2, dtype=np.int64), y=one)


def test_tight_width_keeps_the_ball_inside_at_the_touchline() -> None:
    xs = np.r_[np.full(30, 1000.0), np.linspace(1000.0, 1915.0, 12)[1:-1], np.full(60, 1915.0)]
    ys = np.full(len(xs), 540.0)
    track = _full_track(xs, ys=ys, boxes=np.full(len(xs), 150.0))  # wants the floor
    frames = _frames_of(track)
    params = PathParams(rule="operator")
    path = _camera(track, frames, params)
    assert path.width.min() < 430.0
    windows = scale_geometry(path, SOURCE_WIDTH, SOURCE_HEIGHT)
    result = check_window_follow(
        windows,
        path,
        ball_centre(frames, track),
        ball_centre_y(frames, track),
        SOURCE_WIDTH,
        SOURCE_HEIGHT,
    )
    assert result.passed and result.tracked == frames.n_frames


def test_same_track_gives_identical_geometry_bytes() -> None:
    track = _full_track(
        np.linspace(400.0, 1500.0, 200),
        ys=np.full(200, 500.0),
        boxes=np.linspace(60.0, 130.0, 200),
    )
    params = PathParams(rule="operator-travel")
    a = scale_geometry(_camera(track, params=params), SOURCE_WIDTH, SOURCE_HEIGHT)
    b = scale_geometry(_camera(track, params=params), SOURCE_WIDTH, SOURCE_HEIGHT)
    for name in ("scaled_w", "scaled_h", "x", "y"):
        assert getattr(a, name).tobytes() == getattr(b, name).tobytes()


# --- the check on the rendered window -------------------------------------------------------


def _follow(
    windows: RenderWindows, cx: list[float], cy: list[float], fallback: list[bool] | None = None
) -> FollowCheck:
    n = len(cx)
    path = CameraPath(
        centre=np.full(n, 960.0),
        width=np.full(n, W_MAX),
        fallback=np.array(fallback if fallback is not None else [False] * n, dtype=np.bool_),
    )
    return check_window_follow(
        windows, path, np.array(cx), np.array(cy), SOURCE_WIDTH, SOURCE_HEIGHT
    )


def test_check_judges_the_rendered_window() -> None:
    # The ideal window of a centre at 1900 and 426 px reaches past the source; the rendered one is
    # clamped to 1494..1920. A ball at 1500 is outside the ideal one and inside the rendered one;
    # one at 1493 is outside both.
    windows = _windows(1900.0, 426.0, n=2)
    result = _follow(windows, [1500.0, 1493.0], [540.0, 540.0])
    assert result == FollowCheck(tracked=2, inside=1, fallback=0)


def test_check_fails_when_the_ball_leaves_in_y() -> None:
    # A hand-built tight window (S_h = 2560, y = 320 -> source rows 135..945), ball near the top.
    sw = round(2560 * SOURCE_WIDTH / SOURCE_HEIGHT)
    one = np.array([1, 1], dtype=np.int64)
    windows = RenderWindows(
        scaled_w=one * sw,
        scaled_h=one * 2560,
        x=one * round(960.0 * sw / SOURCE_WIDTH - 540),
        y=one * 320,
    )
    result = _follow(windows, [960.0, 960.0], [50.0, 540.0])
    assert result == FollowCheck(tracked=2, inside=1, fallback=0)
    assert not result.passed


def test_check_counts_a_nan_ball_y_as_inside_in_y() -> None:
    windows = _windows(960.0, 426.0, n=1)
    assert _follow(windows, [960.0], [NAN]).passed


def test_check_never_counts_a_fallback_frame_in_the_window_check() -> None:
    windows = _windows(960.0, W_MAX, n=2)
    result = _follow(windows, [960.0, 960.0], [540.0, 540.0], fallback=[True, False])
    assert result == FollowCheck(tracked=1, inside=1, fallback=1)


def test_window_check_rejects_arrays_of_different_lengths() -> None:
    windows = _windows(960.0, W_MAX, n=2)
    with pytest.raises(CameraPathError):
        _follow(windows, [960.0], [540.0])


# --- the command file -----------------------------------------------------------------------


def _stepped(xs: list[int], sw: int = 3413, sh: int = 1920) -> RenderWindows:
    n = len(xs)
    one = np.ones(n, dtype=np.int64)
    return RenderWindows(
        scaled_w=one * sw,
        scaled_h=one * sh,
        x=np.array(xs, dtype=np.int64),
        y=one * ((sh - 1920) // 2),
    )


def test_sendcmd_text_changes_only_what_changed() -> None:
    assert sendcmd_text(_stepped([1430] * 5), FPS) == (
        "0.000000 scale w 3413, scale h 1920, crop x 1430, crop y 0;\n"
    )
    text = sendcmd_text(_stepped([1430, 1430, 1434, 1434]), FPS)
    assert text.splitlines() == [
        "0.000000 scale w 3413, scale h 1920, crop x 1430, crop y 0;",
        "0.040000 crop x 1434;",
    ]


def test_sendcmd_lines_are_comma_separated_and_strictly_increasing() -> None:
    n = 40
    windows = RenderWindows(
        scaled_w=3413 + 11 * np.arange(n, dtype=np.int64),
        scaled_h=1920 + 6 * np.arange(n, dtype=np.int64),
        x=1000 + 3 * np.arange(n, dtype=np.int64),
        y=3 * np.arange(n, dtype=np.int64),
    )
    lines = sendcmd_text(windows, FPS).splitlines()
    assert len(lines) == n
    times = []
    for line in lines:
        assert line.endswith(";") and ";" not in line[:-1]
        stamp, commands = line[:-1].split(" ", 1)
        times.append(float(stamp))
        parts = commands.split(", ")
        targets = [" ".join(part.split(" ")[:2]) for part in parts]
        assert len(set(targets)) == len(targets)
    assert all(b > a for a, b in itertools.pairwise(times))


@pytest.mark.parametrize("fps", [Fraction(30000, 1001), Fraction(24), Fraction(60)])
def test_sendcmd_timestamps_never_run_ahead_of_the_frame(fps: Fraction) -> None:
    n = 300
    lines = sendcmd_text(_stepped([1000 + k for k in range(n)]), fps).splitlines()
    assert len(lines) == n
    for k, line in enumerate(lines):
        stamp = Fraction(line.split(" ", 1)[0])
        assert stamp <= Fraction(k) / fps
        assert Fraction(k) / fps - stamp <= Fraction(1, 10**6)


def test_sendcmd_text_of_an_empty_path_is_rejected() -> None:
    empty = np.array([], dtype=np.int64)
    with pytest.raises(CameraPathError):
        sendcmd_text(RenderWindows(scaled_w=empty, scaled_h=empty, x=empty, y=empty), FPS)
