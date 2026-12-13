"""The reel on the real recording: several 2 s windows, one file out.

Everything here renders bounded windows of the recording (never the whole source) and keeps its
fixtures in ``tmp_path``: the damaged recording and the damaged tracking file are generated, not
committed.
"""

import contextlib
import hashlib
import io
import json
import subprocess
import time
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import ijson
import numpy as np
import pytest

from ai_reel_montage.cli import main
from ai_reel_montage.shell.video import _count_frames, probe_source

pytestmark = pytest.mark.integration

FPS = 50
WINDOW_FRAMES = 2 * FPS
# Early-match windows of the recording, each known to be followed without a miss (the tracking
# reads are the cheap ones, 6-7 minutes in). Listed in match order.
A, B, C, D = "386-388", "396-398", "420-422", "430-432"
# A frame record that is removed from the tracking file: after B's read has ended, before C's.
DEFECT_FRAME = 20_760
# The tracking read of a window never goes beyond this frame (D's window plus its context).
TRACK_END_FRAME = 22_800
# Everything the reel's wall-clock measures is 2 s windows: the per-window cost (seek, tracking
# read) is fixed, so the ratio to the reel's own duration is worse than for long windows.
RENDER_TIME_FACTOR = 6


@dataclass(frozen=True)
class Run:
    """One call of the entry point: exit code, both streams and the wall-clock of the call."""

    code: int
    out: str
    err: str
    seconds: float


def _run(argv: list[str]) -> Run:
    stdout, stderr = io.StringIO(), io.StringIO()
    started = time.perf_counter()
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        code = main(argv)
    seconds = time.perf_counter() - started
    return Run(code, stdout.getvalue(), stderr.getvalue(), seconds)


def _windows(*windows: str) -> list[str]:
    return [arg for window in windows for arg in ("--window", window)]


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _ffprobe(path: Path, stream: str, entries: str) -> list[str]:
    result = subprocess.run(
        [
            *["ffprobe", "-v", "error", "-select_streams", stream],
            *["-show_entries", entries, "-of", "csv=p=0", str(path)],
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout.split()


def _video_steps(reel: Path) -> set[int]:
    """The distinct gaps between consecutive video timestamps (in the stream's time units)."""
    pts = sorted(int(value) for value in _ffprobe(reel, "v:0", "packet=pts"))
    return set(np.diff(pts).tolist())


def _audio(path: Path, start: float | None = None, seconds: float | None = None) -> np.ndarray:
    """Mono 48 kHz samples of the audio of ``path`` (a window of it when ``start`` is given)."""
    seek = [] if start is None else ["-ss", f"{start:.6f}", "-t", f"{seconds:.6f}"]
    raw = subprocess.run(
        [
            *["ffmpeg", "-nostdin", "-v", "error", *seek, "-i", str(path), "-vn"],
            *["-ac", "1", "-ar", "48000", "-f", "s16le", "-"],
        ],
        capture_output=True,
        check=True,
    ).stdout
    return np.frombuffer(raw, dtype="<i2").astype(np.float64)


def _lag(reference: np.ndarray, signal: np.ndarray, max_lag: int) -> int:
    """How many samples ``signal`` is late against ``reference`` (cross-correlation peak)."""
    size = 1 << int(np.ceil(np.log2(len(reference) + len(signal))))
    spectrum = np.fft.rfft(signal, size) * np.conj(np.fft.rfft(reference, size))
    corr = np.fft.irfft(spectrum, size)
    lags = np.concatenate([np.arange(0, max_lag + 1), np.arange(-max_lag, 0)])
    candidates = np.concatenate([corr[: max_lag + 1], corr[size - max_lag :]])
    return int(lags[int(np.argmax(candidates))])


# -- three windows out of order -----------------------------------------------------------------


@dataclass(frozen=True)
class ThreeWindowReel:
    first: Path
    second: Path
    run: Run


@pytest.fixture(scope="module")
def three_window_reel(
    source_video: Path, tracking_file: Path, tmp_path_factory: pytest.TempPathFactory
) -> ThreeWindowReel:
    """A, B, C typed as C, A, B and rendered twice; the first call is the one that is timed."""
    base = tmp_path_factory.mktemp("three")
    first, second = base / "first.mp4", base / "second.mp4"
    argv = ["--input", str(source_video), "--tracking", str(tracking_file)]
    run = _run([*argv, *_windows(C, A, B), "--output", str(first)])
    assert run.code == 0, run.err
    again = _run([*argv, *_windows(C, A, B), "--output", str(second)])
    assert again.code == 0, again.err
    return ThreeWindowReel(first, second, run)


def test_three_windows_typed_out_of_order_make_one_reel_in_match_order(
    three_window_reel: ThreeWindowReel,
) -> None:
    reel, run = three_window_reel.first, three_window_reel.run
    assert run.err == ""
    assert "3 of 3 windows" in run.out
    assert run.out.index(A) < run.out.index(B) < run.out.index(C)
    info = probe_source(reel)
    assert (info.width, info.height) == (1080, 1920)
    assert _count_frames(reel) == 3 * WINDOW_FRAMES


def test_the_same_three_window_command_twice_gives_identical_bytes(
    three_window_reel: ThreeWindowReel,
) -> None:
    assert _sha(three_window_reel.first) == _sha(three_window_reel.second)


def test_the_seams_hold_constant_frame_step_and_audio_in_step_with_picture(
    three_window_reel: ThreeWindowReel, source_video: Path
) -> None:
    reel = three_window_reel.first
    # One distinct gap between presentation timestamps over the whole reel, seams included.
    assert len(_video_steps(reel)) == 1
    audio = _audio(reel)
    # Audio as long as the picture, give or take the last AAC frame (1024 samples) that the
    # encoder rounds up to: nothing is lost or added at a seam.
    expected = 3 * WINDOW_FRAMES / FPS * 48_000
    assert expected <= len(audio) < expected + 1024
    first_frames = (19_300, 19_800, 21_000)  # A, B, C: start frames, in match order
    for position, start_frame in enumerate(first_frames):
        at = position * WINDOW_FRAMES
        wanted = _audio(source_video, start_frame / FPS, WINDOW_FRAMES / FPS)
        heard = audio[at * 48_000 // FPS : (at + WINDOW_FRAMES) * 48_000 // FPS]
        assert np.abs(heard).max() > 100, f"window {position} is silent: nothing to compare"
        # The window's sound starts on the sample of its first picture (AAC is lossy, so the
        # position is read off a cross-correlation rather than compared sample by sample).
        assert abs(_lag(wanted, heard, 4_800)) <= 1, f"window {position} audio is off its picture"


def test_a_short_three_window_reel_renders_in_a_bounded_time(
    three_window_reel: ThreeWindowReel,
) -> None:
    reel_seconds = 3 * WINDOW_FRAMES / FPS
    assert three_window_reel.run.seconds < RENDER_TIME_FACTOR * reel_seconds


# -- a window that cannot be rendered ----------------------------------------------------------


def _damaged_recording(source: Path, target: Path) -> None:
    """The first 30 s of ``source`` stream-copied, with 300 kB zeroed from the 21 s mark.

    ffmpeg decodes the damaged stretch, writes every frame and exits 0; only the engine's
    silent-stderr rule sees it. Windows 20-22 of this copy are therefore unrenderable.
    """
    subprocess.run(
        [
            *["ffmpeg", "-nostdin", "-v", "error", "-y", "-t", "30", "-i", str(source)],
            *["-map", "0", "-c", "copy", str(target)],
        ],
        check=True,
        capture_output=True,
    )
    packets = _ffprobe(target, "v:0", "packet=pts_time,pos")
    offset = next(int(row.split(",")[1]) for row in packets if float(row.split(",")[0]) >= 21.0)
    with target.open("r+b") as stream:
        stream.seek(offset)
        stream.write(bytes(300_000))


@pytest.fixture(scope="module")
def damaged_recording(source_video: Path, tmp_path_factory: pytest.TempPathFactory) -> Path:
    target = tmp_path_factory.mktemp("damaged") / "damaged.mp4"
    _damaged_recording(source_video, target)
    return target


def test_a_third_window_that_fails_to_render_costs_only_itself(
    damaged_recording: Path, tmp_path: Path
) -> None:
    reel = tmp_path / "reel.mp4"
    base = ["--input", str(damaged_recording)]
    run = _run([*base, *_windows("20-22", "2-4", "10-12"), "--output", str(reel)])
    assert run.code == 0, run.err
    assert "window 20-22 dropped" in run.err
    assert "window 2-4" not in run.err and "window 10-12" not in run.err
    assert "2 of 3 windows" in run.out
    assert "20-22" not in run.out.split("windows", 1)[1]
    assert _count_frames(reel) == 2 * WINDOW_FRAMES
    # Constraint 6: the result does not depend on whether the failed window was ever attempted.
    alone = tmp_path / "alone.mp4"
    assert _run([*base, *_windows("2-4", "10-12"), "--output", str(alone)]).code == 0
    assert _sha(reel) == _sha(alone)


def test_every_window_unreadable_writes_nothing_and_leaves_an_existing_reel(
    damaged_recording: Path, tmp_path: Path
) -> None:
    reel = tmp_path / "reel.mp4"
    reel.write_bytes(b"EARLIER REEL")
    run = _run(["--input", str(damaged_recording), *_windows("20-22"), "--output", str(reel)])
    assert run.code == 1
    assert run.err.startswith("error:")
    assert reel.read_bytes() == b"EARLIER REEL"
    assert not reel.with_name("reel.mp4.partial").exists()


# -- a tracking record that is missing ---------------------------------------------------------


def _write_damaged_tracking(real: Path, target: Path) -> None:
    """The real file's records up to ``TRACK_END_FRAME`` (boxes and ball only), one removed."""
    records: Iterator[dict[str, object]] = ijson.items(real.open("rb"), "frames.item")
    kept: list[dict[str, object]] = []
    for record in records:
        frame_idx = int(str(record["frame_idx"]))
        if frame_idx > TRACK_END_FRAME:
            break
        if frame_idx == DEFECT_FRAME:
            continue
        ball = record["ball"]
        players = record["players"]
        assert isinstance(players, list)
        kept.append(
            {
                "frame_idx": frame_idx,
                "ball": None if ball is None else {"x": ball["x"], "y": ball["y"]},  # type: ignore[index]
                "players": [{"bbox": player["bbox"]} for player in players],
            }
        )
    document = {"metadata": {"video_fps": 50.0, "stride": 3}, "frames": kept}
    target.write_text(json.dumps(document, default=float), encoding="utf-8")


def test_a_missing_tracking_record_drops_the_tail_not_one_window(
    source_video: Path, tracking_file: Path, tmp_path: Path
) -> None:
    damaged = tmp_path / "tracks.json"
    _write_damaged_tracking(tracking_file, damaged)
    reel = tmp_path / "reel.mp4"
    argv = ["--input", str(source_video), "--tracking", str(damaged)]
    run = _run([*argv, *_windows(D, A, C, B), "--output", str(reel)])
    # A tracking read streams from the top of the file and stops early, so a defect at frame F
    # fails every window whose read reaches F: the windows after B, here C *and* D, not just C.
    assert run.code == 0, run.err
    assert f"window {C} dropped" in run.err and f"window {D} dropped" in run.err
    assert f"window {A} dropped" not in run.err and f"window {B} dropped" not in run.err
    assert str(DEFECT_FRAME + 3) in run.err
    assert "2 of 4 windows" in run.out
    assert run.out.index(A) < run.out.index(B)
    assert _count_frames(reel) == 2 * WINDOW_FRAMES
