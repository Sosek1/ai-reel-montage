"""The smoothed camera path on the delivered tracking file, on the two evaluation windows."""

import hashlib
import subprocess
import sys
import textwrap
from fractions import Fraction
from pathlib import Path

import numpy as np
import pytest

from ai_reel_montage.core.camera import (
    ball_centre,
    camera_centre,
    check_follow,
    context_frames,
    crop_path,
)
from ai_reel_montage.core.framing import centre_crop
from ai_reel_montage.core.window import FrameRange
from ai_reel_montage.shell.tracking import load_ball_track
from tests.metrics import acceleration_samples, peak, reversals_per_minute, rms

pytestmark = pytest.mark.integration

FPS = Fraction(50)
SOURCE_WIDTH = 1920
WINDOW_A = FrameRange(18_500, 3_000)  # 06:10-07:10, starts inside a run without a ball
WINDOW_B = FrameRange(55_750, 3_000)  # 18:35-19:35, fully tracked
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
    return float(centre_crop(SOURCE_WIDTH, 1080).width)


@pytest.mark.parametrize(
    ("frames", "min_samples"),
    [(WINDOW_A, MIN_ACCELERATION_SAMPLES_A), (WINDOW_B, MIN_ACCELERATION_SAMPLES_B)],
    ids=["window-A", "window-B"],
)
def test_evaluation_windows_meet_the_smoothness_bounds(
    tracking_file: Path, frames: FrameRange, min_samples: int
) -> None:
    centre = centre_crop(SOURCE_WIDTH, 1080)
    track = load_ball_track(tracking_file, frames, FPS, context_frames(FPS))
    path = crop_path(frames, track, SOURCE_WIDTH, centre, FPS)
    widths = np.full(len(track.frame_idx), float(centre.width))
    centres = camera_centre(frames, track, SOURCE_WIDTH, widths, FPS)
    acceleration = acceleration_samples(
        centres, path.fallback, FPS, SOURCE_WIDTH, np.full(len(centres), float(centre.width))
    )
    reversals = reversals_per_minute(path.x, FPS)
    figures = f"{reversals:.1f} / {rms(acceleration):.0f} / {peak(acceleration):.0f}"
    # The bounds below mean nothing unless the measure was applied to most of the window.
    assert len(acceleration) >= min_samples, f"{len(acceleration)} of {frames.n_frames - 2} frames"
    assert reversals <= MAX_REVERSALS_PER_MINUTE, figures
    assert rms(acceleration) <= MAX_RMS_ACCELERATION, figures
    assert peak(acceleration) <= MAX_PEAK_ACCELERATION, figures
    assert check_follow(path, ball_centre(frames, track), SOURCE_WIDTH, centre.width).passed


def test_window_a_starts_on_the_fallback(tracking_file: Path) -> None:
    centre = centre_crop(SOURCE_WIDTH, 1080)
    track = load_ball_track(tracking_file, WINDOW_A, FPS, context_frames(FPS))
    path = crop_path(WINDOW_A, track, SOURCE_WIDTH, centre, FPS)
    result = check_follow(path, ball_centre(WINDOW_A, track), SOURCE_WIDTH, centre.width)
    assert result.passed
    assert result.fallback == 25
    assert result.tracked == 2_975
    assert result.inside == 2_975


def test_window_b_is_fully_tracked(tracking_file: Path) -> None:
    centre = centre_crop(SOURCE_WIDTH, 1080)
    track = load_ball_track(tracking_file, WINDOW_B, FPS, context_frames(FPS))
    path = crop_path(WINDOW_B, track, SOURCE_WIDTH, centre, FPS)
    result = check_follow(path, ball_centre(WINDOW_B, track), SOURCE_WIDTH, centre.width)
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


_CHILD = textwrap.dedent(
    """
    import hashlib
    import sys
    from fractions import Fraction
    from pathlib import Path

    from ai_reel_montage.core.camera import context_frames, crop_path
    from ai_reel_montage.core.framing import centre_crop
    from ai_reel_montage.core.window import FrameRange
    from ai_reel_montage.shell.tracking import load_ball_track

    fps = Fraction(50)
    frames = FrameRange(55750, 3000)
    track = load_ball_track(Path(sys.argv[1]), frames, fps, context_frames(fps))
    path = crop_path(frames, track, 1920, centre_crop(1920, 1080), fps)
    print(hashlib.sha256(path.x.tobytes()).hexdigest())
    """
)


def test_path_is_identical_in_a_fresh_process(tracking_file: Path) -> None:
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
