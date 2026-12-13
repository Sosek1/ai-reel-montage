"""The part command, the concat list and the join command: deterministic text, no ffmpeg run."""

from fractions import Fraction
from pathlib import Path

import pytest

from ai_reel_montage.core.framing import CropBox
from ai_reel_montage.core.window import FrameRange
from ai_reel_montage.shell.video import (
    VideoError,
    _join_command,
    _render_command,
    concat_list_text,
)

FPS = Fraction(50)
CROP = CropBox(width=608, height=1080, x=656, y=0)


def _after(args: list[str], flag: str) -> list[str]:
    """Every value that follows an occurrence of ``flag``."""
    return [args[i + 1] for i, a in enumerate(args[:-1]) if a == flag]


def test_list_has_one_file_and_one_duration_per_part_from_frame_counts() -> None:
    text = concat_list_text([(Path("/t/p0.mkv"), 100), (Path("/t/p1.mkv"), 75)], FPS)
    assert text == ("file '/t/p0.mkv'\nduration 2.000000\nfile '/t/p1.mkv'\nduration 1.500000\n")


def test_list_duration_ignores_the_files_entirely() -> None:
    # The paths do not exist: the durations can only come from the frame counts.
    text = concat_list_text([(Path("/nowhere/a.mkv"), 1)], FPS)
    assert "duration 0.020000" in text


def test_list_quotes_a_single_quote_in_a_path() -> None:
    text = concat_list_text([(Path("/t/it's.mkv"), 50)], FPS)
    assert text.splitlines()[0] == "file '/t/it'\\''s.mkv'"


def test_list_refuses_a_path_with_a_newline() -> None:
    with pytest.raises(VideoError, match="concat list"):
        concat_list_text([(Path("/t/a\nb.mkv"), 50)], FPS)


def test_join_copies_video_and_encodes_audio_exactly_once() -> None:
    cmd = _join_command(Path("/t/list.txt"), Path("/t/out.mp4.partial"))
    assert _after(cmd, "-c:v") == ["copy"]
    assert _after(cmd, "-c:a") == ["aac"]
    assert "libx264" not in cmd
    assert _after(cmd, "-safe") == ["0"]
    assert _after(cmd, "-f") == ["concat", "mp4"]
    assert _after(cmd, "-v") == ["error"]
    assert _after(cmd, "-threads") == ["1"]
    assert "-bitexact" in cmd


def test_part_command_is_matroska_with_pcm_audio_and_the_same_video_encode() -> None:
    args = (Path("/r.mp4"), FrameRange(0, 100), FPS, CROP, Path("/t/p.mkv.partial"))
    part = _render_command(*args, part=True)
    clip = _render_command(*args)
    assert _after(part, "-f") == ["matroska"]
    assert _after(part, "-c:a") == ["pcm_s16le"]
    assert "aac" not in part
    assert "-bitexact" in part
    # Only the audio codec and the container differ from today's clip.
    assert _after(part, "-c:v") == _after(clip, "-c:v") == ["libx264"]
    assert _after(part, "-vf") == _after(clip, "-vf")
    assert _after(part, "-threads") == ["1"]
