"""Guards of ``render_clip`` that fire before any file or subprocess, and its stderr rule.

ffmpeg exits 0 while ignoring an invalid command, so a render during which it wrote anything to
stderr must fail; here ``subprocess.run`` is replaced, so no video is involved.
"""

import subprocess
from fractions import Fraction
from pathlib import Path

import numpy as np
import pytest

from ai_reel_montage.core.camera import RenderWindows
from ai_reel_montage.core.framing import CropBox
from ai_reel_montage.core.window import FrameRange
from ai_reel_montage.shell.video import (
    VideoError,
    _render_command,
    crop_filter,
    partial_path,
    render_clip,
    video_filter,
)

FRAMES = FrameRange(start_frame=0, n_frames=10)
CROP = CropBox(width=608, height=1080, x=656, y=0)


def _windows(n: int, x0: int = 1430) -> RenderWindows:
    one = np.ones(n, dtype=np.int64)
    return RenderWindows(scaled_w=one * 3413, scaled_h=one * 1920, x=x0 + np.arange(n), y=one * 0)


def test_partial_path_appends_suffix_to_the_whole_name() -> None:
    assert partial_path(Path("out/clip.mp4")) == Path("out/clip.mp4.partial")


@pytest.mark.parametrize("source", ["out/clip.mp4", "out/./clip.mp4", "out/clip.mp4.partial"])
def test_source_that_is_the_output_or_its_partial_file_is_refused(source: str) -> None:
    with pytest.raises(VideoError, match="refusing to render"):
        render_clip(Path(source), FRAMES, Fraction(50), CROP, Path("out/clip.mp4"))


def test_crop_filter_is_the_fixed_crop_text() -> None:
    assert crop_filter(CROP) == "crop=608:1080:656:0"
    assert video_filter(CROP, None, None) == "crop=608:1080:656:0,scale=1080:1920,setsar=1"


def test_video_filter_with_windows_is_sendcmd_scale_and_the_fixed_crop() -> None:
    assert video_filter(CROP, _windows(3), Path("/tmp/cmds.txt")) == (
        "sendcmd=f=/tmp/cmds.txt,scale=3413:1920,crop=1080:1920:1430:0:exact=1,setsar=1"
    )


def test_render_command_carries_the_filter_of_the_windows() -> None:
    windows = _windows(3)
    command = _render_command(
        Path("in.mp4"), FrameRange(0, 3), Fraction(50), CROP, Path("out.partial"), windows,
        Path("/tmp/c.txt"),
    )  # fmt: skip
    assert command[command.index("-vf") + 1] == video_filter(CROP, windows, Path("/tmp/c.txt"))


def test_geometry_of_wrong_length_is_refused(tmp_path: Path) -> None:
    out = tmp_path / "sub" / "clip.mp4"
    with pytest.raises(VideoError, match="9 entries for 10 frames"):
        render_clip(Path("in.mp4"), FRAMES, Fraction(50), CROP, out, _windows(9))
    assert not out.parent.exists()


class _FakeFfmpeg:
    """Stands in for ``subprocess.run``: records the command file, returns a canned result."""

    def __init__(self, stderr: str) -> None:
        self.stderr = stderr
        self.command_file: Path | None = None
        self.existed_during_run = False

    def __call__(self, args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        graph = args[args.index("-vf") + 1]
        self.command_file = Path(graph.split(",")[0].removeprefix("sendcmd=f="))
        self.existed_during_run = self.command_file.is_file()
        return subprocess.CompletedProcess(args, 0, stdout="", stderr=self.stderr)


def test_render_fails_when_ffmpeg_writes_to_stderr(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = _FakeFfmpeg("[Parsed_sendcmd_0] Command reply: invalid target")
    monkeypatch.setattr(subprocess, "run", fake)
    out = tmp_path / "clip.mp4"
    with pytest.raises(VideoError, match="invalid target"):
        render_clip(tmp_path / "in.mp4", FRAMES, Fraction(50), CROP, out, _windows(10))
    assert not out.exists() and not partial_path(out).exists()


def test_command_file_is_removed_after_the_render(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = _FakeFfmpeg("boom")  # a failed render: the file must go on the failure path too
    monkeypatch.setattr(subprocess, "run", fake)
    with pytest.raises(VideoError, match="boom"):
        render_clip(
            tmp_path / "in.mp4", FRAMES, Fraction(50), CROP, tmp_path / "c.mp4", _windows(10)
        )
    assert fake.command_file is not None
    assert fake.existed_during_run
    assert not fake.command_file.exists()
