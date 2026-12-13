"""The part command, the concat list and the join command: deterministic text, no ffmpeg run."""

import subprocess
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
    join_parts,
    partial_path,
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


def test_part_command_is_matroska_with_pcm_audio_and_the_engines_video_encode() -> None:
    part = _render_command(Path("/r.mp4"), FrameRange(0, 100), FPS, CROP, Path("/t/p.mkv.partial"))
    assert _after(part, "-f") == ["matroska"]
    assert _after(part, "-c:a") == ["pcm_s16le"]
    assert "aac" not in part and "-b:a" not in part and "mp4" not in part
    assert "-bitexact" in part
    # The video settings, as literal values: the part is the only profile this function builds.
    assert _after(part, "-c:v") == ["libx264"]
    assert _after(part, "-preset") == ["veryfast"]
    assert _after(part, "-crf") == ["20"]
    assert _after(part, "-pix_fmt") == ["yuv420p"]
    assert _after(part, "-threads") == ["1"]
    assert _after(part, "-vf") == ["crop=608:1080:656:0,scale=1080:1920,setsar=1"]
    assert _after(part, "-frames:v") == ["100"] and _after(part, "-t") == ["2.000000"]


class _FakeJoin:
    """Stands in for ``subprocess.run``: exit 0, with ``stderr``; records the list file it saw."""

    def __init__(self, stderr: str) -> None:
        self.stderr = stderr
        self.list_file: Path | None = None
        self.list_text = ""

    def __call__(self, args: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        assert args[0] == "ffmpeg", "a failed join must not reach the frame count"
        self.list_file = Path(args[args.index("-i") + 1])
        self.list_text = self.list_file.read_text(encoding="utf-8")
        return subprocess.CompletedProcess(args, 0, stdout="", stderr=self.stderr)


def test_join_fails_and_leaves_no_file_when_ffmpeg_writes_to_stderr_on_exit_0(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # A wrong join is silent at exit 0; anything on stderr is the only sign of it.
    fake = _FakeJoin("Non-monotonic DTS in output stream")
    monkeypatch.setattr(subprocess, "run", fake)
    out = tmp_path / "reel.mp4"
    out.write_bytes(b"EARLIER REEL")
    with pytest.raises(VideoError, match="Non-monotonic DTS"):
        join_parts(tmp_path / "in.mp4", [(tmp_path / "p0.mkv", 100)], FPS, out, 100)
    assert out.read_bytes() == b"EARLIER REEL"
    assert not partial_path(out).exists()


def test_concat_list_file_is_removed_after_a_failed_join(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fake = _FakeJoin("boom")
    monkeypatch.setattr(subprocess, "run", fake)
    with pytest.raises(VideoError, match="boom"):
        join_parts(tmp_path / "in.mp4", [(tmp_path / "p0.mkv", 100)], FPS, tmp_path / "r.mp4", 100)
    assert fake.list_file is not None and fake.list_file.name.startswith("reel-concat-")
    assert "duration 2.000000" in fake.list_text  # the file was there, with the list, for ffmpeg
    assert not fake.list_file.exists()
