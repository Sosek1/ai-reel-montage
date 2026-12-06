"""Tracking reader on small in-memory documents: windowing, early stop and every rejection."""

import io
import json
from typing import Any

import numpy as np
import pytest

from ai_reel_montage.core.window import FrameRange
from ai_reel_montage.shell.tracking import (
    TrackingError,
    read_ball_track,
    read_metadata,
)


def _doc(samples: list[tuple[int, float | None]], **metadata: Any) -> io.BytesIO:
    meta = {"video_fps": 50.0, "stride": 3, **metadata}
    frames: list[dict[str, Any]] = [
        {"frame_idx": i, "ball": None if x is None else {"x": x, "y": 1.0}, "players": []}
        for i, x in samples
    ]
    return io.BytesIO(json.dumps({"metadata": meta, "frames": frames}).encode())


def _grid(xs: list[float | None], start: int = 0) -> list[tuple[int, float | None]]:
    return [(start + 3 * k, x) for k, x in enumerate(xs)]


def test_returns_samples_from_the_position_before_to_the_position_after_the_window() -> None:
    doc = _doc(_grid([10, 20, 30, 40, 50, 60, 70, 80]))  # frames 0, 3, ..., 21
    track = read_ball_track(doc, FrameRange(7, 6), 3, context_frames=0)  # frames 7..12
    assert track.frame_idx.tolist() == [6, 9, 12]
    assert track.x.tolist() == [30.0, 40.0, 50.0]


def test_null_ball_becomes_nan() -> None:
    doc = _doc(_grid([10, None, 30]))
    track = read_ball_track(doc, FrameRange(0, 7), 3, context_frames=0)
    assert track.frame_idx.tolist() == [0, 3, 6]
    assert np.isnan(track.x[1])
    assert track.x[[0, 2]].tolist() == [10.0, 30.0]


def test_window_inside_a_run_reaches_back_and_forward_to_positions() -> None:
    doc = _doc(_grid([10, 20, None, None, None, 60, 70]))  # frames 0..18
    track = read_ball_track(
        doc, FrameRange(7, 4), 3, context_frames=0
    )  # frames 7..10, all inside the run
    assert track.frame_idx.tolist() == [3, 6, 9, 12, 15]
    assert np.isnan(track.x[1:4]).all()
    assert track.x[[0, 4]].tolist() == [20.0, 60.0]


def test_file_without_a_position_before_the_window_starts_at_its_first_sample() -> None:
    doc = _doc(_grid([None, None, None, 40, 50]))
    track = read_ball_track(doc, FrameRange(6, 4), 3, context_frames=0)  # frames 6..9
    assert track.frame_idx.tolist() == [0, 3, 6, 9]
    assert np.isnan(track.x[:3]).all()


def test_file_ending_before_the_window_end_stops_at_its_last_sample() -> None:
    doc = _doc(_grid([10, 20, 30, None]))  # frames 0..9, last without ball
    track = read_ball_track(doc, FrameRange(4, 100), 3, context_frames=0)
    assert track.frame_idx.tolist() == [3, 6, 9]
    assert np.isnan(track.x[2])


def test_stops_reading_after_the_track_is_complete() -> None:
    good = json.dumps({"metadata": {"video_fps": 50.0, "stride": 3}, "frames": []})[:-2]
    records = [
        {"frame_idx": 3 * k, "ball": {"x": 100.0 + k, "y": 1.0}, "players": []} for k in range(4)
    ]
    body = ",".join(json.dumps(r) for r in records)
    # Valid up to the sample at frame 9; everything after it is garbage.
    doc = io.BytesIO((good + body + ",{ this is not json").encode())
    track = read_ball_track(
        doc, FrameRange(0, 8), 3, context_frames=0
    )  # last frame 7: complete at 9
    assert track.frame_idx.tolist() == [0, 3, 6, 9]


def test_one_frame_window_on_a_positioned_sample_needs_that_sample_only() -> None:
    body = json.dumps({"frame_idx": 6, "ball": {"x": 100.0, "y": 1.0}, "players": []})
    doc = io.BytesIO(('{"frames": [' + body + ",{ this is not json").encode())
    track = read_ball_track(doc, FrameRange(6, 1), 3, context_frames=0)
    assert track.frame_idx.tolist() == [6]


def test_non_increasing_frame_idx_is_rejected() -> None:
    doc = _doc([(0, 1.0), (3, 1.0), (3, 1.0)])
    with pytest.raises(TrackingError, match="frame 3"):
        read_ball_track(doc, FrameRange(0, 100), 3, context_frames=0)
    doc = _doc([(0, 1.0), (6, 1.0), (3, 1.0)])
    with pytest.raises(TrackingError, match="frame 3"):
        read_ball_track(doc, FrameRange(0, 100), 3, context_frames=0)


def test_gap_in_frame_idx_is_rejected() -> None:
    doc = _doc([(0, 1.0), (3, 1.0), (9, 1.0)])
    with pytest.raises(TrackingError, match="frame 9"):
        read_ball_track(doc, FrameRange(0, 100), 3, context_frames=0)


def test_ball_without_x_is_rejected() -> None:
    raw = {"metadata": {"video_fps": 50.0, "stride": 3}, "frames": [{"frame_idx": 0, "ball": {}}]}
    with pytest.raises(TrackingError, match="frame 0"):
        read_ball_track(
            io.BytesIO(json.dumps(raw).encode()), FrameRange(0, 10), 3, context_frames=0
        )


def test_invalid_json_is_rejected() -> None:
    with pytest.raises(TrackingError):
        read_ball_track(
            io.BytesIO(b'{"frames": [{"frame_idx": 0, '), FrameRange(0, 10), 3, context_frames=0
        )


def test_missing_video_fps_is_rejected() -> None:
    doc = io.BytesIO(json.dumps({"metadata": {"stride": 3}, "frames": []}).encode())
    with pytest.raises(TrackingError, match="video_fps"):
        read_metadata(doc)


def test_missing_stride_is_rejected() -> None:
    doc = io.BytesIO(json.dumps({"metadata": {"video_fps": 50.0}, "frames": []}).encode())
    with pytest.raises(TrackingError, match="stride"):
        read_metadata(doc)


def test_metadata_is_read_exactly() -> None:
    meta = read_metadata(_doc([]))
    assert meta.video_fps == 50
    assert meta.stride == 3


def test_window_starting_on_a_sample_starts_at_that_sample() -> None:
    doc = _doc(_grid([10, 20, 30, 40, 50]))  # frames 0, 3, ..., 12
    track = read_ball_track(doc, FrameRange(6, 4), 3, context_frames=0)  # frames 6..9
    assert track.frame_idx.tolist() == [6, 9]


def test_context_extends_the_track_on_both_sides() -> None:
    doc = _doc(_grid([float(10 * k) for k in range(12)]))  # frames 0, 3, ..., 33
    track = read_ball_track(doc, FrameRange(15, 4), 3, context_frames=6)  # frames 15..18
    # before = frame 15, after = frame 18; two samples of context each way.
    assert track.frame_idx.tolist() == [9, 12, 15, 18, 21, 24]


def test_context_is_counted_from_the_position_before_a_run_without_ball() -> None:
    xs: list[float | None] = [10, 20, 30, 40, 50, None, None, None, None, None, 110, 120, 130, 140]
    doc = _doc(_grid(xs))  # frames 0, 3, ..., 39; the run is frames 15..27
    track = read_ball_track(doc, FrameRange(21, 4), 3, context_frames=6)  # frames 21..24
    # before = frame 12, after = frame 30: the context is counted from them, not from the window.
    assert track.frame_idx.tolist() == [6, 9, 12, 15, 18, 21, 24, 27, 30, 33, 36]
    assert np.isnan(track.x[3:8]).all()


def test_context_start_is_the_last_position_at_or_before_the_threshold() -> None:
    xs: list[float | None] = [10, None, None, None, 50, 60, 70, 80]
    doc = _doc(_grid(xs))  # frames 0..21; before = frame 18
    track = read_ball_track(doc, FrameRange(18, 2), 3, context_frames=9)  # threshold 9
    # No position at or before frame 9 except frame 0, so the track starts there.
    assert track.frame_idx.tolist() == [0, 3, 6, 9, 12, 15, 18, 21]


def test_context_stops_at_the_ends_of_the_file() -> None:
    doc = _doc(_grid([10, 20, 30, 40, 50]))  # frames 0..12
    track = read_ball_track(doc, FrameRange(6, 3), 3, context_frames=300)
    assert track.frame_idx.tolist() == [0, 3, 6, 9, 12]


def test_reading_stops_once_the_context_is_complete() -> None:
    good = json.dumps({"metadata": {"video_fps": 50.0, "stride": 3}, "frames": []})[:-2]
    records = [
        {"frame_idx": 3 * k, "ball": {"x": 100.0 + k, "y": 1.0}, "players": []} for k in range(8)
    ]
    body = ",".join(json.dumps(r) for r in records)
    # Valid up to frame 21; everything after it is garbage.
    doc = io.BytesIO((good + body + ",{ this is not json").encode())
    track = read_ball_track(doc, FrameRange(0, 8), 3, context_frames=9)  # after = 9, ends at 18
    assert track.frame_idx.tolist() == [0, 3, 6, 9, 12, 15, 18]


def test_zero_context_is_the_position_before_to_the_position_after() -> None:
    doc = _doc(_grid([10, 20, None, None, 50, 60, 70]))
    track = read_ball_track(doc, FrameRange(7, 4), 3, context_frames=0)  # frames 7..10
    assert track.frame_idx.tolist() == [3, 6, 9, 12]


def test_negative_context_is_rejected() -> None:
    with pytest.raises(ValueError, match="context_frames"):
        read_ball_track(_doc(_grid([10, 20])), FrameRange(0, 2), 3, context_frames=-1)


def _players_doc(players: Any, ball: Any = None) -> io.BytesIO:
    ball = {"x": 10.0, "y": 20.0} if ball is None else ball
    record = {"frame_idx": 0, "ball": ball, "players": players}
    text = json.dumps({"metadata": {}, "frames": [record]}).replace('"HUGE"', "1e999")
    return io.BytesIO(text.encode())  # 1e999 is valid JSON; it parses to a non-finite float


def _read_one(doc: io.BytesIO) -> Any:
    return read_ball_track(doc, FrameRange(0, 1), 3, context_frames=0)


def _box(top: float, bottom: float) -> dict[str, Any]:
    return {"bbox": [0.0, top, 10.0, bottom]}


def test_reader_returns_median_box_height_per_record() -> None:
    track = _read_one(_players_doc([_box(0, 60), _box(10, 80), _box(5, 105)]))  # 60, 70, 100
    assert track.box_height.tolist() == [70.0]
    even = _read_one(_players_doc([_box(0, 60), _box(0, 80)]))
    assert even.box_height.tolist() == [70.0]


def test_record_without_players_list_is_an_error() -> None:
    record = {"frame_idx": 0, "ball": {"x": 1.0, "y": 1.0}}
    doc = io.BytesIO(json.dumps({"metadata": {}, "frames": [record]}).encode())
    with pytest.raises(TrackingError, match=r"frame 0.*players"):
        _read_one(doc)
    with pytest.raises(TrackingError, match="players"):
        _read_one(_players_doc(None))


def test_empty_players_array_gives_nan() -> None:
    assert np.isnan(_read_one(_players_doc([])).box_height).all()


@pytest.mark.parametrize(
    "player",
    [
        {},
        {"bbox": [1, 2, 3]},
        {"bbox": [1, 2, 3, "x"]},
        {"bbox": None},
        "player",
        {"bbox": [0, 0, 1, "HUGE"]},
    ],
)
def test_malformed_bbox_is_an_error(player: Any) -> None:
    with pytest.raises(TrackingError, match="frame 0"):
        _read_one(_players_doc([player]))


def test_ball_y_is_read_with_the_same_rules_as_x() -> None:
    track = read_ball_track(_doc(_grid([10, None, 30])), FrameRange(0, 7), 3, context_frames=0)
    assert track.y[[0, 2]].tolist() == [1.0, 1.0] and np.isnan(track.y[1])
    for ball in ({"x": 1.0}, {"x": 1.0, "y": "up"}, {"x": 1.0, "y": "HUGE"}, {"x": 1.0, "y": None}):
        with pytest.raises(TrackingError, match="frame 0"):
            _read_one(_players_doc([], ball=ball))
