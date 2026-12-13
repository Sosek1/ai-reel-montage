"""Integration tests on 2 s windows of the real AV1 recording."""

import hashlib
import itertools
import json
import subprocess
from fractions import Fraction
from pathlib import Path

import numpy as np
import pytest

from ai_reel_montage.core.camera import (
    PathParams,
    RenderWindows,
    camera_path,
    context_frames,
    scale_geometry,
)
from ai_reel_montage.core.framing import centre_crop
from ai_reel_montage.core.window import FrameRange, parse_window, seek_time, to_frame_range
from ai_reel_montage.shell.tracking import load_ball_track
from ai_reel_montage.shell.video import (
    SourceInfo,
    VideoError,
    _count_frames,
    join_parts,
    probe_source,
    render_clip,
    render_part,
)

pytestmark = pytest.mark.integration

FPS = Fraction(50)


def _render(source: Path, window: str, output: Path) -> SourceInfo:
    info = probe_source(source)
    frames = to_frame_range(parse_window(window), info.fps, info.total_frames)
    render_clip(source, frames, info.fps, centre_crop(info.width, info.height), output)
    return info


def _ffprobe(path: Path, entries: str, stream: str, *extra: str) -> dict[str, str]:
    out = subprocess.run(
        [
            *["ffprobe", "-v", "error", "-select_streams", stream, *extra],
            *["-show_entries", entries, "-of", "json", str(path)],
        ],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    result: dict[str, str] = json.loads(out)["streams"][0]
    return result


def _video(path: Path) -> dict[str, str]:
    return _ffprobe(
        path,
        "stream=width,height,sample_aspect_ratio,display_aspect_ratio,r_frame_rate,"
        "codec_name,pix_fmt,nb_read_frames",
        "v:0",
        "-count_frames",
    )


def test_probe_reports_source_properties(source_video: Path) -> None:
    info = probe_source(source_video)
    assert (info.width, info.height) == (1920, 1080)
    assert info.fps == 50
    assert info.total_frames == 297_469


def test_clip_is_9_16_with_exact_frame_count(source_video: Path, tmp_path: Path) -> None:
    out = tmp_path / "clip.mp4"
    _render(source_video, "604.78-606.78", out)
    v = _video(out)
    assert (int(v["width"]), int(v["height"])) == (1080, 1920)
    assert v["sample_aspect_ratio"] == "1:1"
    assert v["display_aspect_ratio"] == "9:16"
    assert v["nb_read_frames"] == "100"
    assert Fraction(v["r_frame_rate"]) == 50
    assert v["codec_name"] == "h264"
    assert v["pix_fmt"] == "yuv420p"


def test_audio_matches_video_length(source_video: Path, tmp_path: Path) -> None:
    out = tmp_path / "clip.mp4"
    _render(source_video, "604.78-606.78", out)
    audio = _ffprobe(out, "stream=codec_name,start_time,duration", "a:0")
    video = _ffprobe(out, "stream=start_time,duration", "v:0")
    assert audio["codec_name"] == "aac"
    assert float(audio["start_time"]) == 0
    assert float(audio["duration"]) == pytest.approx(float(video["duration"]), abs=0.001)


def test_off_grid_start_still_gives_exact_frame_count(source_video: Path, tmp_path: Path) -> None:
    out = tmp_path / "clip.mp4"
    _render(source_video, "604.785-606.785", out)
    assert _video(out)["nb_read_frames"] == "100"


def test_two_renders_are_byte_identical(source_video: Path, tmp_path: Path) -> None:
    a, b = tmp_path / "a.mp4", tmp_path / "b.mp4"
    _render(source_video, "604.78-606.78", a)
    _render(source_video, "604.78-606.78", b)
    assert hashlib.sha256(a.read_bytes()).hexdigest() == hashlib.sha256(b.read_bytes()).hexdigest()


def test_last_frames_of_recording_render(source_video: Path, tmp_path: Path) -> None:
    out = tmp_path / "clip.mp4"
    _render(source_video, "5947.38-5949.38", out)
    assert _video(out)["nb_read_frames"] == "100"


def test_seek_time_lands_on_requested_source_frame(source_video: Path) -> None:
    result = subprocess.run(
        [
            *["ffmpeg", "-nostdin", "-v", "error", "-ss", seek_time(30239, FPS)],
            *["-i", str(source_video), "-map", "0:v:0", "-frames:v", "1", "-copyts"],
            *["-f", "framecrc", "-"],
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    rows = [ln for ln in result.stdout.splitlines() if ln and not ln.startswith("#")]
    assert len(rows) == 1
    pts = int(rows[0].split(",")[2].strip())
    assert pts == 30239


def test_failed_render_leaves_no_file(source_video: Path, tmp_path: Path) -> None:
    info = probe_source(source_video)
    out = tmp_path / "sub" / "clip.mp4"
    beyond = FrameRange(start_frame=info.total_frames - 50, n_frames=100)
    # The message proves the engine's own frame count fired, not some other failure.
    with pytest.raises(VideoError, match="produced 50 frames instead of 100"):
        render_clip(source_video, beyond, info.fps, centre_crop(info.width, info.height), out)
    assert not out.exists()
    assert not out.with_name("clip.mp4.partial").exists()


def test_failed_render_leaves_existing_output_untouched(source_video: Path, tmp_path: Path) -> None:
    info = probe_source(source_video)
    out = tmp_path / "clip.mp4"
    out.write_bytes(b"EARLIER CLIP")
    beyond = FrameRange(start_frame=info.total_frames - 50, n_frames=100)
    with pytest.raises(VideoError, match="produced 50 frames instead of 100"):
        render_clip(source_video, beyond, info.fps, centre_crop(info.width, info.height), out)
    assert out.read_bytes() == b"EARLIER CLIP"
    assert not out.with_name("clip.mp4.partial").exists()


def test_source_named_as_the_partial_file_survives(tmp_path: Path) -> None:
    source = tmp_path / "clip.mp4.partial"
    source.write_bytes(b"RECORDING")
    with pytest.raises(VideoError, match="refusing to render"):
        render_clip(source, FrameRange(0, 10), FPS, centre_crop(1920, 1080), tmp_path / "clip.mp4")
    assert source.read_bytes() == b"RECORDING"
    assert not (tmp_path / "clip.mp4").exists()


def test_output_under_a_regular_file_raises_video_error(source_video: Path, tmp_path: Path) -> None:
    blocker = tmp_path / "afile"
    blocker.write_text("x")
    with pytest.raises(VideoError, match="render failed"):
        render_clip(
            source_video, FrameRange(0, 10), FPS, centre_crop(1920, 1080), blocker / "clip.mp4"
        )
    assert blocker.read_text() == "x"


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _scale_windows(tracking_file: Path, frames: FrameRange) -> RenderWindows:
    params = PathParams(rule="operator")
    track = load_ball_track(tracking_file, frames, FPS, context_frames(FPS, params))
    return scale_geometry(camera_path(frames, track, 1920, 1080, FPS, params), 1920, 1080)


def test_scale_route_render_is_byte_identical_twice(
    source_video: Path, tracking_file: Path, tmp_path: Path
) -> None:
    frames = FrameRange(55_750, 500)  # 10 s of window B
    crop = centre_crop(1920, 1080)
    windows = _scale_windows(tracking_file, frames)
    # A still geometry would pass the comparison, so the width must really move.
    assert len(set(windows.scaled_w.tolist())) > 20
    a, b = tmp_path / "a.mp4", tmp_path / "b.mp4"
    render_clip(source_video, frames, FPS, crop, a, windows)
    render_clip(source_video, frames, FPS, crop, b, windows)
    assert _sha(a) == _sha(b)
    v = _video(a)
    assert (int(v["width"]), int(v["height"]), v["nb_read_frames"]) == (1080, 1920, "500")
    assert v["sample_aspect_ratio"] == "1:1"


BAR_LEFT, BAR_WIDTH = 900, 20
BAR_CENTRE = BAR_LEFT + BAR_WIDTH / 2  # in source pixel-edge coordinates


def _bar_source(path: Path) -> None:
    """One second of 1920x1080 black with a white vertical bar, lossless, from ffmpeg's lavfi."""
    bar = f"drawbox=x={BAR_LEFT}:y=0:w={BAR_WIDTH}:h=1080:color=white:t=fill"
    graph = f"color=c=black:s=1920x1080:r=50:d=1,{bar}"
    subprocess.run(
        [
            *["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i", graph],
            *["-c:v", "libx264", "-crf", "0", "-pix_fmt", "yuv420p", "-threads", "1", str(path)],
        ],
        check=True,
        capture_output=True,
    )


def _bar_centroids(clip: Path) -> list[float]:
    """Luma centroid (pixel-index coordinates) of the bar in every frame of ``clip``."""
    raw = subprocess.run(
        [
            *["ffmpeg", "-nostdin", "-v", "error", "-i", str(clip)],
            *["-map", "0:v:0", "-f", "rawvideo", "-pix_fmt", "gray", "-"],
        ],
        check=True,
        capture_output=True,
    ).stdout
    frames = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 1920, 1080).astype(np.float64)
    columns = frames.mean(axis=1)
    weights = columns - columns.min(axis=1, keepdims=True)
    index = np.arange(1080)
    return [float((w * index).sum() / w.sum()) for w in weights]


def test_rendered_bar_sits_where_the_geometry_says(tmp_path: Path) -> None:
    # The one test that looks at pixels: ffmpeg clamps and ignores bad commands while exiting 0,
    # and some (a misspelt target, a late timestamp) leave stderr empty too.
    source = tmp_path / "bar.mp4"
    _bar_source(source)
    n = 50
    scaled_w = np.full(n, 3413, dtype=np.int64)
    scaled_h = np.full(n, 1920, dtype=np.int64)
    x = np.full(n, 1300, dtype=np.int64)
    x[10:25] = 1350  # the pan changes at frame 10
    scaled_w[25:], scaled_h[25:], x[25:] = 3840, 2160, 1500  # the scale changes at frame 25
    y = (scaled_h - 1920) // 2
    windows = RenderWindows(scaled_w=scaled_w, scaled_h=scaled_h, x=x, y=y)
    out = tmp_path / "bar-out.mp4"
    render_clip(source, FrameRange(0, n), FPS, centre_crop(1920, 1080), out, windows)
    got = _bar_centroids(out)
    assert len(got) == n
    expected = BAR_CENTRE * scaled_w / 1920 - x - 0.5
    for k in range(n):
        assert got[k] == pytest.approx(expected[k], abs=0.5), f"frame {k}"
    # The commanded changes land on their frames, not one later or earlier.
    assert abs(got[9] - expected[10]) > 40 and abs(got[24] - expected[25]) > 40


def _part(source: Path, start: int, n: int, output: Path) -> FrameRange:
    frames = FrameRange(start, n)
    render_part(source, frames, FPS, centre_crop(1920, 1080), output)
    return frames


def test_part_is_matroska_with_pcm_audio_and_the_requested_frames(
    source_video: Path, tmp_path: Path
) -> None:
    part = tmp_path / "p0.mkv"
    _part(source_video, 30_239, 100, part)
    assert _count_frames(part) == 100
    audio = _ffprobe(part, "stream=codec_name", "a:0")
    assert audio["codec_name"] == "pcm_s16le"
    fmt = subprocess.run(
        [
            *["ffprobe", "-v", "error", "-show_entries", "format=format_name"],
            *["-of", "csv=p=0", str(part)],
        ],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    assert "matroska" in fmt


def test_join_of_two_parts_sums_frames_at_a_constant_step(
    source_video: Path, tmp_path: Path
) -> None:
    a, b, out = tmp_path / "a.mkv", tmp_path / "b.mkv", tmp_path / "reel.mp4"
    _part(source_video, 30_239, 100, a)
    _part(source_video, 60_000, 75, b)
    join_parts(source_video, [(a, 100), (b, 75)], FPS, out, 175)
    v = _video(out)
    assert v["nb_read_frames"] == "175"
    assert Fraction(v["r_frame_rate"]) == 50
    assert (int(v["width"]), int(v["height"])) == (1080, 1920)
    assert v["codec_name"] == "h264"
    audio = _ffprobe(out, "stream=codec_name", "a:0")
    assert audio["codec_name"] == "aac"
    pts = subprocess.run(
        [
            *["ffprobe", "-v", "error", "-select_streams", "v:0"],
            *["-show_entries", "packet=pts", "-of", "csv=p=0", str(out)],
        ],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    ordered = sorted(int(p) for p in pts)
    steps = {b - a for a, b in itertools.pairwise(ordered)}
    assert len(steps) == 1


def test_join_is_byte_identical_twice(source_video: Path, tmp_path: Path) -> None:
    a, b = tmp_path / "a.mkv", tmp_path / "b.mkv"
    _part(source_video, 30_239, 100, a)
    _part(source_video, 60_000, 75, b)
    one, two = tmp_path / "one.mp4", tmp_path / "two.mp4"
    join_parts(source_video, [(a, 100), (b, 75)], FPS, one, 175)
    join_parts(source_video, [(a, 100), (b, 75)], FPS, two, 175)
    assert _sha(one) == _sha(two)


def test_join_with_a_wrong_expected_total_leaves_no_output(
    source_video: Path, tmp_path: Path
) -> None:
    a, b, out = tmp_path / "a.mkv", tmp_path / "b.mkv", tmp_path / "reel.mp4"
    _part(source_video, 30_239, 100, a)
    _part(source_video, 60_000, 75, b)
    with pytest.raises(VideoError, match="produced 175 frames instead of 200"):
        join_parts(source_video, [(a, 100), (b, 75)], FPS, out, 200)
    assert not out.exists()
    assert not out.with_name("reel.mp4.partial").exists()


def test_join_refuses_when_the_recording_is_the_output_or_its_partial(tmp_path: Path) -> None:
    recording = tmp_path / "reel.mp4.partial"
    recording.write_bytes(b"RECORDING")
    with pytest.raises(VideoError, match="refusing to render"):
        join_parts(recording, [(tmp_path / "a.mkv", 10)], FPS, tmp_path / "reel.mp4", 10)
    assert recording.read_bytes() == b"RECORDING"
    same = tmp_path / "same.mp4"
    same.write_bytes(b"RECORDING")
    with pytest.raises(VideoError, match="refusing to render"):
        join_parts(same, [(tmp_path / "a.mkv", 10)], FPS, same, 10)
    assert same.read_bytes() == b"RECORDING"
