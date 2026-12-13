"""The reel's pure part: match order, the frame total and the drop decision."""

import random
from fractions import Fraction

import numpy as np
import pytest

from ai_reel_montage.core.camera import BallTrack
from ai_reel_montage.core.framing import CropBox
from ai_reel_montage.core.reel import (
    FailureReason,
    ReelWindow,
    RunRefused,
    order_windows,
    parse_windows,
    refuses_run,
    resolve_crop,
    resolve_windows,
    total_frames,
    track_reaches,
)
from ai_reel_montage.core.window import FrameRange


def _w(text: str, start: int, n: int) -> ReelWindow:
    return ReelWindow(text=text, frames=FrameRange(start_frame=start, n_frames=n))


def test_windows_typed_out_of_order_come_back_in_match_order() -> None:
    late, early, middle = _w("c", 900, 50), _w("a", 10, 50), _w("b", 400, 50)

    assert order_windows([late, early, middle]) == (early, middle, late)


def test_any_shuffle_gives_the_same_sequence_as_the_sorted_input() -> None:
    windows = [_w("a", 10, 50), _w("b", 10, 80), _w("c", 400, 20), _w("d", 900, 5)]
    expected = order_windows(windows)
    rng = random.Random(7)

    for _ in range(20):
        shuffled = list(windows)
        rng.shuffle(shuffled)
        assert order_windows(shuffled) == expected


def test_same_start_orders_by_length_and_exact_ties_keep_input_order() -> None:
    long_, short = _w("long", 100, 90), _w("short", 100, 10)
    first, second = _w("first", 500, 30), _w("second", 500, 30)

    assert order_windows([long_, short]) == (short, long_)
    assert order_windows([second, first]) == (second, first)
    assert order_windows([first, second]) == (first, second)


def test_overlapping_touching_and_repeated_windows_all_survive() -> None:
    overlap_a, overlap_b = _w("a", 100, 100), _w("b", 150, 100)  # overlap
    touch = _w("t", 250, 40)  # starts where b ends
    repeat = _w("a", 100, 100)  # the same window again

    ordered = order_windows([touch, repeat, overlap_b, overlap_a])

    assert len(ordered) == 4
    assert ordered == (repeat, overlap_a, overlap_b, touch)


def test_order_does_not_mutate_or_alias_its_input() -> None:
    windows = [_w("b", 50, 5), _w("a", 10, 5)]

    ordered = order_windows(windows)

    assert [w.text for w in windows] == ["b", "a"]
    assert isinstance(ordered, tuple)


def test_total_frames_is_the_sum_even_when_windows_overlap() -> None:
    windows = [_w("a", 100, 100), _w("b", 150, 100), _w("a", 100, 100)]

    assert total_frames(windows) == 300


def test_total_frames_of_a_single_window_and_of_none() -> None:
    assert total_frames([_w("a", 0, 42)]) == 42
    assert total_frames([]) == 0


def test_the_run_level_set_is_exactly_v1() -> None:
    refusing = {reason for reason in FailureReason if refuses_run(reason)}

    assert refusing == {
        FailureReason.MALFORMED_WINDOW,
        FailureReason.EMPTY_OR_REVERSED_WINDOW,
        FailureReason.OUTSIDE_RECORDING,
        FailureReason.UNUSABLE_CROP,
    }


def test_the_window_level_reasons_drop_only_their_window() -> None:
    for reason in (
        FailureReason.TRACKING_READ,
        FailureReason.CAMERA_PATH,
        FailureReason.RENDER,
    ):
        assert not refuses_run(reason)


def _track(*frames: int) -> BallTrack:
    return BallTrack(frame_idx=np.array(frames, dtype=np.int64), x=np.full(len(frames), 1.0))


def test_a_track_reaches_a_window_it_covers_to_the_last_frame() -> None:
    # Window 100..199; samples every 3 frames, the last at 198 covers frame 199.
    assert track_reaches(_track(*range(90, 199, 3)), FrameRange(100, 100))


def test_a_track_that_ended_before_the_window_does_not_reach_it() -> None:
    assert not track_reaches(_track(30, 33, 36), FrameRange(100, 100))


def test_a_track_that_ends_inside_the_window_does_not_reach_its_end() -> None:
    assert not track_reaches(_track(*range(90, 150, 3)), FrameRange(100, 100))


def test_an_empty_track_does_not_reach() -> None:
    assert not track_reaches(_track(), FrameRange(100, 100))


def test_the_reach_boundary_is_one_stride_before_the_last_frame() -> None:
    # Window 100..199, stride 3. A last record at 196 stands for frames 196-198: one short.
    assert not track_reaches(_track(190, 193, 196), FrameRange(100, 100))
    # A last record at 197 stands for 197-199 and holds the window's last frame.
    assert track_reaches(_track(191, 194, 197), FrameRange(100, 100))


def test_a_single_sample_reaches_only_when_it_is_at_or_past_the_last_frame() -> None:
    # One sample carries no stride, so it cannot stand for the frames after it.
    assert not track_reaches(_track(198), FrameRange(100, 100))
    assert track_reaches(_track(199), FrameRange(100, 100))
    assert track_reaches(_track(250), FrameRange(100, 100))


def test_a_malformed_window_refuses_the_run_under_its_own_reason() -> None:
    with pytest.raises(RunRefused) as info:
        parse_windows(["10-20", "nonsense"])

    assert info.value.reason is FailureReason.MALFORMED_WINDOW
    assert refuses_run(info.value.reason)
    assert str(info.value) == "invalid window 'nonsense': expected <start>-<end>"


def test_windows_resolve_in_match_order_with_their_typed_text() -> None:
    texts = ["30-40", "10-20", "50-60"]

    resolved = resolve_windows(texts, parse_windows(texts), Fraction(50), 297_469)

    assert [w.text for w in resolved] == ["10-20", "30-40", "50-60"]
    assert [w.frames.start_frame for w in resolved] == [500, 1500, 2500]


def test_a_reversed_or_empty_window_refuses_the_run() -> None:
    texts = ["10-20", "30-30"]

    with pytest.raises(RunRefused) as info:
        resolve_windows(texts, parse_windows(texts), Fraction(50), 297_469)

    assert info.value.reason is FailureReason.EMPTY_OR_REVERSED_WINDOW
    assert str(info.value) == (
        "window 30-30 is empty or reversed: it must cover at least one frame"
    )


def test_a_window_outside_the_recording_refuses_the_run() -> None:
    texts = ["10-20", "5945-5955"]

    with pytest.raises(RunRefused) as info:
        resolve_windows(texts, parse_windows(texts), Fraction(50), 297_469)

    assert info.value.reason is FailureReason.OUTSIDE_RECORDING
    assert str(info.value) == "window 5945-5955 is outside the recording (5949.38 s)"


def test_a_refusal_names_the_window_as_typed_not_as_normalised() -> None:
    texts = ["10-20", "1:39:05-1:39:15"]  # 5945-5955 s

    with pytest.raises(RunRefused) as info:
        resolve_windows(texts, parse_windows(texts), Fraction(50), 297_469)

    assert str(info.value) == "window 1:39:05-1:39:15 is outside the recording (5949.38 s)"


def test_a_bad_time_refuses_the_run_naming_its_window() -> None:
    with pytest.raises(RunRefused) as info:
        parse_windows(["10-20", "7:99-8:10"])

    assert info.value.reason is FailureReason.MALFORMED_WINDOW
    assert str(info.value) == (
        "invalid window '7:99-8:10': invalid time '7:99': seconds must be below 60"
    )


def test_a_usable_source_resolves_to_its_centre_crop() -> None:
    assert resolve_crop(1920, 1080) == CropBox(608, 1080, 656, 0)


def test_a_source_without_a_9_16_crop_refuses_the_run_as_an_unusable_crop() -> None:
    with pytest.raises(RunRefused) as info:
        resolve_crop(600, 1080)

    assert info.value.reason is FailureReason.UNUSABLE_CROP
    assert refuses_run(info.value.reason)
    assert str(info.value).startswith("source 600x1080 is narrower than 9:16")


def test_overlapping_touching_and_repeated_windows_are_all_accepted() -> None:
    texts = ["10-20", "10-20", "20-30", "15-25"]

    resolved = resolve_windows(texts, parse_windows(texts), Fraction(50), 297_469)

    assert len(resolved) == 4
