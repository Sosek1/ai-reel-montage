from fractions import Fraction

import numpy as np

from ai_reel_montage.core.camera import CameraPath, scale_geometry
from tests.metrics import Tremor, acceleration_samples, reversals_per_minute, tremor

FPS = Fraction(50)


def test_reversals_count_pan_and_zoom_on_their_own_rounded_series() -> None:
    k = np.arange(500)
    centre = 960.0 + 0.4 * k  # a steady pan
    width = 500.0 + 0.3 * np.sin(k * 0.02)  # a sub-pixel breathing, rounds to a constant
    assert reversals_per_minute(np.round(centre), FPS) == 0.0
    assert reversals_per_minute(np.round(width), FPS) == 0.0
    zig = 500.0 + 4.0 * (-1.0) ** k  # a width that flips every frame
    assert reversals_per_minute(np.round(zig), FPS) > 0.0


def test_acceleration_uses_the_per_frame_width_for_its_interior_mask() -> None:
    centre = np.array([100.0, 130.0, 170.0, 230.0])
    fallback = np.zeros(4, dtype=np.bool_)
    wide = np.full(4, 400.0)  # interior from 200: nothing qualifies
    tight = np.full(4, 100.0)  # interior from 50: everything qualifies
    assert len(acceleration_samples(centre, fallback, FPS, 1920, wide)) == 0
    got = acceleration_samples(centre, fallback, FPS, 1920, tight)
    assert got.tolist() == [10.0 * 2500.0, 20.0 * 2500.0]


def test_tremor_of_a_still_camera_is_zero_jump() -> None:
    n = 100
    path = CameraPath(
        centre=np.full(n, 960.0), width=np.full(n, 607.5), fallback=np.zeros(n, dtype=np.bool_)
    )
    windows = scale_geometry(path, 1920, 1080)
    result = tremor(path, windows, 1920)
    assert isinstance(result, Tremor)
    assert result.centre_jump == 0.0 and result.edge_jump == 0.0


def test_tremor_of_a_moving_zooming_path_is_bounded_by_the_integer_rounding() -> None:
    k = np.arange(400)
    path = CameraPath(
        centre=960.0 + 300.0 * np.sin(k / 60.0),
        width=520.0 + 90.0 * np.sin(k / 90.0),
        fallback=np.zeros(len(k), dtype=np.bool_),
    )
    windows = scale_geometry(path, 1920, 1080)
    result = tremor(path, windows, 1920)
    assert 0.0 < result.centre_rms < 1.0
    assert 0.0 < result.edge_rms < 1.0
    assert result.edge_jump < 3.0
