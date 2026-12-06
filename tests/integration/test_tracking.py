"""Tracking reader against the delivered file: grid, runs without a ball, memory, whole match."""

import subprocess
import sys
import textwrap
from fractions import Fraction
from pathlib import Path

import numpy as np
import pytest

from ai_reel_montage.core.camera import (
    BallTrack,
    PathParams,
    ball_centre,
    ball_centre_y,
    camera_path,
    check_follow,
    scale_geometry,
)
from ai_reel_montage.core.window import FrameRange
from ai_reel_montage.shell.tracking import (
    TrackingError,
    load_ball_track,
    read_ball_track,
    read_metadata,
)

pytestmark = pytest.mark.integration

SOURCE_WIDTH = 1920
SOURCE_HEIGHT = 1080
_MEMORY_LIMIT_MB = 200


def _read(path: Path, frames: FrameRange) -> BallTrack:
    with path.open("rb") as stream:
        return read_ball_track(stream, frames, 3, context_frames=0)


def test_metadata_fps_matches_the_recording(tracking_file: Path) -> None:
    with tracking_file.open("rb") as stream:
        metadata = read_metadata(stream)
    assert metadata.video_fps == Fraction(50)
    assert metadata.stride == 3


def test_window_samples_lie_on_the_three_frame_grid(tracking_file: Path) -> None:
    track = _read(tracking_file, FrameRange(19000, 500))
    assert track.frame_idx[0] == 18999
    assert track.frame_idx[-1] == 19500
    assert np.all(np.diff(track.frame_idx) == 3)
    assert not np.isnan(track.x).any()
    # Two values of the delivered file itself, so the real-file tier pins the field that is read.
    assert track.x[0] == 310.05
    assert track.x[-1] == 1495.79


def test_load_ball_track_returns_the_window_track(tracking_file: Path) -> None:
    track = load_ball_track(tracking_file, FrameRange(19000, 500), Fraction(50), context_frames=0)
    assert len(track.frame_idx) == 168
    assert track.frame_idx[0] == 18999
    assert track.frame_idx[-1] == 19500


def test_window_starting_inside_a_run_without_ball(tracking_file: Path) -> None:
    track = _read(tracking_file, FrameRange(18200, 750))
    assert len(track.frame_idx) == 252
    assert track.frame_idx[0] == 18198
    assert track.frame_idx[-1] == 18951
    assert int(np.isnan(track.x).sum()) == 108


def test_fps_mismatch_is_rejected(tracking_file: Path) -> None:
    with pytest.raises(TrackingError, match="25"):
        load_ball_track(tracking_file, FrameRange(19000, 500), Fraction(25), context_frames=0)


def test_late_window_is_read_in_bounded_memory(tracking_file: Path) -> None:
    # The child imports numpy and ijson itself, so its peak is the reader's, not pytest's.
    code = textwrap.dedent(
        """
        import resource
        import sys
        from fractions import Fraction
        from pathlib import Path

        from ai_reel_montage.core.window import FrameRange
        from ai_reel_montage.shell.tracking import load_ball_track

        track = load_ball_track(Path(sys.argv[1]), FrameRange(270000, 750), Fraction(50), 300)
        assert len(track.frame_idx) > 200
        print(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
        """
    )
    result = subprocess.run(
        [sys.executable, "-c", code, str(tracking_file)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    peak_mb = int(result.stdout.strip()) / 1024  # ru_maxrss is in KiB on Linux
    assert peak_mb < _MEMORY_LIMIT_MB, f"peak {peak_mb:.0f} MB; a whole-file load takes ~2600 MB"


def test_reader_fills_ball_y_and_box_heights(tracking_file: Path) -> None:
    track = _read(tracking_file, FrameRange(19000, 500))
    assert not np.isnan(track.y).any()
    assert not np.isnan(track.box_height).any()
    assert 20.0 < float(np.median(track.box_height)) < 250.0
    assert float(track.y.min()) >= 0.0
    assert float(track.y.max()) <= SOURCE_HEIGHT


def test_ball_is_inside_the_crop_over_the_whole_match(match_track: BallTrack) -> None:
    frames = FrameRange(0, 297469)
    track = match_track
    assert len(track.frame_idx) == 99157
    positioned = ~np.isnan(track.x)
    assert int(positioned.sum()) == 94415

    path = camera_path(
        frames, track, SOURCE_WIDTH, SOURCE_HEIGHT, Fraction(50), PathParams(rule="fixed")
    )
    windows = scale_geometry(path, SOURCE_WIDTH, SOURCE_HEIGHT)
    assert len(windows) == frames.n_frames

    # Every tracked frame, between the samples too: the interpolated ball is inside its window,
    # in x and y. The counts are asserted as well, because `passed` is true when nothing was
    # checked.
    result = check_follow(
        windows,
        path,
        ball_centre(frames, track),
        ball_centre_y(frames, track),
        SOURCE_WIDTH,
        SOURCE_HEIGHT,
    )
    assert result.passed
    assert result.tracked == 283_155
    assert result.inside == 283_155
    assert result.fallback == 14_314
