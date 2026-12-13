from fractions import Fraction
from pathlib import Path

import numpy as np
import pytest

from ai_reel_montage import cli
from ai_reel_montage.cli import main
from ai_reel_montage.core.camera import BallTrack, CameraPath, RenderWindows
from ai_reel_montage.core.framing import CropBox
from ai_reel_montage.core.window import FrameRange
from ai_reel_montage.shell import reel
from ai_reel_montage.shell.tracking import TrackingError
from ai_reel_montage.shell.video import SourceInfo, VideoError

INFO = SourceInfo(width=1920, height=1080, fps=Fraction(50), total_frames=297_469)


class Shell:
    """Replaces the shell-facing names the CLI reaches; records what reached the renderer."""

    def __init__(self) -> None:
        self.probed: list[Path] = []
        self.rendered: list[tuple[Path, FrameRange, Fraction, CropBox]] = []
        self.parts: list[Path] = []
        self.joined: list[tuple[Path, list[tuple[Path, int]], Fraction, Path, int]] = []
        self.paths: list[RenderWindows | None] = []
        self.track_reads: list[tuple[Path, FrameRange, Fraction, int]] = []
        self.track = BallTrack(
            frame_idx=np.arange(30_237, 30_741, 3, dtype=np.int64),
            x=np.full(168, 1000.0),
        )
        self.track_error: TrackingError | None = None
        self.render_error: VideoError | None = None
        self.render_errors: dict[int, VideoError] = {}  # by the window's first frame
        self.probe_error: VideoError | None = None
        self.info = INFO


@pytest.fixture
def shell(monkeypatch: pytest.MonkeyPatch) -> Shell:
    fake = Shell()

    def probe(path: Path) -> SourceInfo:
        fake.probed.append(path)
        if fake.probe_error is not None:
            raise fake.probe_error
        return fake.info

    def render(  # noqa: PLR0913, PLR0917 - mirrors render_part
        source: Path,
        frames: FrameRange,
        fps: Fraction,
        crop: CropBox,
        output: Path,
        windows: RenderWindows | None = None,
    ) -> None:
        if fake.render_error is not None:
            raise fake.render_error
        if frames.start_frame in fake.render_errors:
            raise fake.render_errors[frames.start_frame]
        fake.rendered.append((source, frames, fps, crop))
        fake.parts.append(output)
        fake.paths.append(windows)

    def join(
        source: Path,
        parts: list[tuple[Path, int]],
        fps: Fraction,
        output: Path,
        expected_frames: int,
    ) -> None:
        fake.joined.append((source, list(parts), fps, output, expected_frames))

    def load(path: Path, frames: FrameRange, fps: Fraction, context: int) -> BallTrack:
        fake.track_reads.append((path, frames, fps, context))
        if fake.track_error is not None:
            raise fake.track_error
        return fake.track

    monkeypatch.setattr(cli, "_input_exists", lambda path: True)
    monkeypatch.setattr(cli, "probe_source", probe)
    monkeypatch.setattr(reel, "render_part", render)
    monkeypatch.setattr(reel, "join_parts", join)
    monkeypatch.setattr(cli, "_tracking_exists", lambda path: True)
    monkeypatch.setattr(reel, "load_ball_track", load)
    return fake


def _args(window: str = "10:04.78-10:14.78", output: str = "out/clip.mp4") -> list[str]:
    return ["--input", "in.mp4", "--window", window, "--output", output]


def test_version_flag_exits_zero(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--version"]) == 0
    assert capsys.readouterr().out.strip() != ""


def test_valid_invocation_renders_expected_frame_range(
    shell: Shell, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(_args()) == 0
    assert shell.rendered == [
        (Path("in.mp4"), FrameRange(30239, 500), Fraction(50), CropBox(608, 1080, 656, 0))
    ]
    # The one window is a part in the temporary directory; the reel is the join at the output path.
    ((source, parts, fps, output, expected),) = shell.joined
    assert (source, fps, output, expected) == (
        Path("in.mp4"),
        Fraction(50),
        Path("out/clip.mp4"),
        500,
    )
    assert parts == [(shell.parts[0], 500)]
    out = capsys.readouterr().out
    assert "out/clip.mp4" in out and "500 frames" in out and "10.00 s" in out
    assert out.strip().endswith(", centre crop")


def test_window_past_end_exits_2_and_does_not_render(
    shell: Shell, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(_args("5945-5955")) == 2
    err = capsys.readouterr().err
    assert err.startswith("error: ")
    assert "5945-5955" in err and "5949.38" in err
    assert shell.rendered == []


def test_malformed_window_exits_2(shell: Shell, capsys: pytest.CaptureFixture[str]) -> None:
    shell.probe_error = VideoError("ffprobe failed")  # must not be reached, let alone win
    assert main(_args("nonsense")) == 2
    assert capsys.readouterr().err.startswith("error: invalid window")
    assert shell.probed == [] and shell.rendered == []


def test_render_failure_exits_1(shell: Shell, capsys: pytest.CaptureFixture[str]) -> None:
    shell.render_error = VideoError("ffmpeg failed")
    assert main(_args()) == 1
    assert capsys.readouterr().err == "error: ffmpeg failed\n"
    assert shell.joined == []


def test_missing_argument_exits_2(shell: Shell) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["--input", "in.mp4", "--output", "out.mp4"])
    assert exc.value.code == 2


def _windows(*texts: str) -> list[str]:
    argv = ["--input", "in.mp4", "--output", "out/reel.mp4"]
    for text in texts:
        argv += ["--window", text]
    return argv


def test_several_windows_are_accepted_and_joined_in_match_order(shell: Shell) -> None:
    assert main(_windows("30-40", "10-20", "50-60")) == 0
    assert [frames.start_frame for _, frames, _, _ in shell.rendered] == [500, 1500, 2500]
    ((_, parts, _, output, expected),) = shell.joined
    assert output == Path("out/reel.mp4") and expected == 1500
    assert parts == [(part, 500) for part in shell.parts]


def test_windows_typed_out_of_order_give_the_same_join_as_in_order(shell: Shell) -> None:
    assert main(_windows("50-60", "10-20", "30-40")) == 0
    first = shell.joined[0][1:]
    shell.joined.clear()
    assert main(_windows("10-20", "30-40", "50-60")) == 0
    assert [(n) for _, n in first[0]] == [n for _, n in shell.joined[0][1]]
    assert [f for _, f, _, _ in shell.rendered[:3]] == [f for _, f, _, _ in shell.rendered[3:]]


def test_a_malformed_window_among_valid_ones_exits_2_and_renders_nothing(
    shell: Shell, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(_windows("10-20", "nonsense", "30-40")) == 2
    assert capsys.readouterr().err == "error: invalid window 'nonsense': expected <start>-<end>\n"
    assert shell.probed == [] and shell.rendered == [] and shell.joined == []


def test_a_window_outside_the_recording_among_valid_ones_exits_2_and_renders_nothing(
    shell: Shell, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(_windows("10-20", "1:39:05-1:39:15", "30-40")) == 2
    # The window as typed, not as normalised to seconds (5945-5955).
    assert capsys.readouterr().err == (
        "error: window 1:39:05-1:39:15 is outside the recording (5949.38 s)\n"
    )
    assert shell.rendered == [] and shell.joined == []


def test_a_reversed_window_among_valid_ones_exits_2_and_renders_nothing(
    shell: Shell, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(_windows("10-20", "40-30")) == 2
    assert capsys.readouterr().err == (
        "error: window 40-30 is empty or reversed: it must cover at least one frame\n"
    )
    assert shell.rendered == [] and shell.joined == []


def test_overlapping_touching_and_repeated_windows_are_accepted_as_given(shell: Shell) -> None:
    assert main(_windows("10-20", "20-30", "10-20", "15-25")) == 0
    assert len(shell.rendered) == 4 and shell.joined[0][4] == 2000


def test_a_reel_from_a_subset_exits_0_names_the_dropped_window_and_the_kept_ones(
    shell: Shell, capsys: pytest.CaptureFixture[str]
) -> None:
    shell.render_errors[1500] = VideoError("ffmpeg failed")
    assert main(_windows("50-60", "30-40", "10-20")) == 0
    captured = capsys.readouterr()
    assert captured.err == "error: window 30-40 dropped: ffmpeg failed\n"
    assert captured.out == (
        "wrote out/reel.mp4: 1000 frames, 20.00 s, 2 of 3 windows\n"
        "  10-20: 500 frames, centre crop\n"
        "  50-60: 500 frames, centre crop\n"
    )
    assert shell.joined[0][4] == 1000


def test_every_dropped_window_gets_its_own_error_line(
    shell: Shell, capsys: pytest.CaptureFixture[str]
) -> None:
    shell.render_errors.update({500: VideoError("a"), 2500: VideoError("b")})
    assert main(_windows("10-20", "30-40", "50-60")) == 0
    captured = capsys.readouterr()
    assert captured.err == "error: window 10-20 dropped: a\nerror: window 50-60 dropped: b\n"
    assert "1 of 3 windows" in captured.out


def test_a_run_that_loses_every_window_exits_1_and_writes_nothing(
    shell: Shell, capsys: pytest.CaptureFixture[str]
) -> None:
    shell.render_error = VideoError("ffmpeg failed")
    assert main(_windows("10-20", "30-40")) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == (
        "error: window 10-20 dropped: ffmpeg failed\nerror: window 30-40 dropped: ffmpeg failed\n"
    )
    assert shell.joined == []


def test_a_bad_time_in_one_window_names_the_window_it_was_typed_in(
    shell: Shell, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(_windows("10-20", "7:99-8:10")) == 2
    assert capsys.readouterr().err == (
        "error: invalid window '7:99-8:10': invalid time '7:99': seconds must be below 60\n"
    )
    assert shell.probed == []


def test_a_failed_join_reports_the_dropped_windows_before_its_own_line(
    shell: Shell, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def failing_join(*args: object) -> None:
        raise VideoError("ffmpeg reported problems: join broke")

    monkeypatch.setattr(reel, "join_parts", failing_join)
    shell.render_errors[1500] = VideoError("ffmpeg failed")
    assert main(_windows("50-60", "30-40", "10-20")) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == (
        "error: window 30-40 dropped: ffmpeg failed\nerror: ffmpeg reported problems: join broke\n"
    )


def test_a_failed_join_of_a_complete_reel_prints_only_its_own_line(
    shell: Shell, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def failing_join(*args: object) -> None:
        raise VideoError("join broke")

    monkeypatch.setattr(reel, "join_parts", failing_join)
    assert main(_windows("10-20", "30-40")) == 1
    assert capsys.readouterr().err == "error: join broke\n"


def test_a_window_the_tracking_file_does_not_reach_stays_and_the_summary_says_so(
    shell: Shell, capsys: pytest.CaptureFixture[str]
) -> None:
    shell.track = BallTrack(
        frame_idx=np.arange(30_237, 30_300, 3, dtype=np.int64), x=np.full(21, 1000.0)
    )
    assert main(_tracked()) == 0
    out = capsys.readouterr().out
    assert out.endswith(", tracking file does not reach this window\n")
    assert "500 frames, 10.00 s" in out and len(shell.joined) == 1


def test_the_summary_says_nothing_about_reach_when_the_track_covers_the_window(
    shell: Shell, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(_tracked()) == 0
    assert "reach" not in capsys.readouterr().out


def test_the_reach_note_sits_on_the_window_that_lacks_it(
    shell: Shell, capsys: pytest.CaptureFixture[str]
) -> None:
    shell.track = BallTrack(
        frame_idx=np.arange(0, 1_200, 3, dtype=np.int64), x=np.full(400, 1000.0)
    )
    assert main([*_windows("10-20", "30-40"), "--tracking", "tracks.json"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert "reach" not in lines[1] and lines[2].endswith("tracking file does not reach this window")


def test_missing_input_exits_2_and_does_not_probe(
    shell: Shell, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(cli, "_input_exists", lambda path: False)
    assert main(_args()) == 2
    assert capsys.readouterr().err.startswith("error: ")
    assert shell.probed == []


def test_output_equal_to_input_exits_2_and_does_not_render(
    shell: Shell, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["--input", "in.mp4", "--window", "10-20", "--output", "./in.mp4"]) == 2
    assert capsys.readouterr().err == "error: output would overwrite the input\n"
    assert shell.probed == [] and shell.rendered == []


def test_input_named_as_the_partial_file_exits_2_and_does_not_render(
    shell: Shell, capsys: pytest.CaptureFixture[str]
) -> None:
    # The join writes and removes <output>.partial; an input with that name would be destroyed.
    argv = ["--input", "out/clip.mp4.partial", "--window", "10-20", "--output", "out/clip.mp4"]
    assert main(argv) == 2
    assert capsys.readouterr().err.startswith("error: ")
    assert shell.probed == [] and shell.rendered == []


def test_probe_failure_exits_1_and_does_not_render(
    shell: Shell, capsys: pytest.CaptureFixture[str]
) -> None:
    shell.probe_error = VideoError("ffprobe failed")
    assert main(_args()) == 1
    assert capsys.readouterr().err == "error: ffprobe failed\n"
    assert shell.rendered == []


def test_source_narrower_than_9_16_exits_2_and_does_not_render(
    shell: Shell, capsys: pytest.CaptureFixture[str]
) -> None:
    shell.info = SourceInfo(width=600, height=1080, fps=Fraction(50), total_frames=297_469)
    assert main(_args()) == 2
    assert capsys.readouterr().err.startswith("error: source 600x1080 is narrower than 9:16")
    assert shell.rendered == [] and shell.track_reads == []


def test_an_unusable_crop_wins_over_a_window_outside_the_recording(
    shell: Shell, capsys: pytest.CaptureFixture[str]
) -> None:
    # Both are run-level; the crop is a property of the recording and is checked first.
    shell.info = SourceInfo(width=600, height=1080, fps=Fraction(50), total_frames=297_469)
    assert main(_args("5945-5955")) == 2
    assert capsys.readouterr().err.startswith("error: source 600x1080 is narrower than 9:16")


def _tracked(*extra: str) -> list[str]:
    return [*_args(), "--tracking", "tracks.json", *extra]


def test_without_tracking_the_render_gets_no_path(shell: Shell) -> None:
    assert main(_args()) == 0
    assert shell.paths == [None] and shell.track_reads == []


def test_tracking_path_is_read_for_the_window_frame_range(shell: Shell) -> None:
    assert main(_tracked()) == 0
    assert shell.track_reads == [(Path("tracks.json"), FrameRange(30239, 500), Fraction(50), 500)]
    (path,) = shell.paths
    assert path is not None and len(path) == 500


def test_missing_tracking_file_exits_2_and_does_not_probe(
    shell: Shell, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(cli, "_tracking_exists", lambda path: False)
    assert main(_tracked()) == 2
    assert capsys.readouterr().err == "error: tracking file not found: tracks.json\n"
    assert shell.probed == [] and shell.rendered == []


def test_output_equal_to_tracking_exits_2_and_does_not_render(
    shell: Shell, capsys: pytest.CaptureFixture[str]
) -> None:
    argv = ["--input", "in.mp4", "--window", "10-20", "--tracking", "tracks.json"]
    assert main([*argv, "--output", "./tracks.json"]) == 2
    assert capsys.readouterr().err == "error: output would overwrite the tracking file\n"
    assert shell.probed == [] and shell.track_reads == [] and shell.rendered == []


def test_tracking_named_as_the_partial_file_exits_2_and_does_not_render(
    shell: Shell, capsys: pytest.CaptureFixture[str]
) -> None:
    # The join writes and removes <output>.partial; a tracking file there would be destroyed.
    argv = ["--input", "in.mp4", "--window", "10-20", "--tracking", "out/clip.mp4.partial"]
    assert main([*argv, "--output", "out/clip.mp4"]) == 2
    assert capsys.readouterr().err == (
        "error: the output's temporary file would overwrite the tracking file\n"
    )
    assert shell.probed == [] and shell.track_reads == [] and shell.rendered == []


def test_tracking_error_exits_1_and_does_not_render(
    shell: Shell, capsys: pytest.CaptureFixture[str]
) -> None:
    shell.track_error = TrackingError("bad tracking")
    assert main(_tracked()) == 1
    assert capsys.readouterr().err == "error: bad tracking\n"
    assert shell.rendered == [] and shell.joined == []


def test_tracking_alone_still_requires_the_other_arguments(shell: Shell) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["--tracking", "tracks.json"])
    assert exc.value.code == 2


def test_success_line_reports_check_and_fallback_counts(
    shell: Shell, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(_tracked()) == 0
    assert capsys.readouterr().out == (
        "wrote out/clip.mp4: 500 frames, 10.00 s, "
        "ball inside crop in 500/500 tracked frames, 0 frames on fallback, "
        "width 608-608 px (median 608)\n"
    )


def test_window_without_any_position_reports_zero_tracked_frames(
    shell: Shell, capsys: pytest.CaptureFixture[str]
) -> None:
    shell.track = BallTrack(
        frame_idx=np.arange(30_237, 30_741, 3, dtype=np.int64), x=np.full(168, np.nan)
    )
    assert main(_tracked()) == 0
    assert capsys.readouterr().out.endswith(
        "ball inside crop in 0/0 tracked frames, 500 frames on fallback, "
        "width 608-608 px (median 608)\n"
    )


def test_ball_outside_the_crop_exits_1_and_does_not_render(
    shell: Shell, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def broken(
        frames: FrameRange,
        track: BallTrack,
        source_width: int,
        source_height: int,
        fps: Fraction,
    ) -> CameraPath:
        # The ball is at 1000; a centre at 200 puts the window far to its left.
        return CameraPath(
            centre=np.full(frames.n_frames, 200.0),
            width=np.full(frames.n_frames, 607.5),
            fallback=np.zeros(frames.n_frames, dtype=np.bool_),
        )

    monkeypatch.setattr(reel, "camera_path", broken)
    assert main(_tracked()) == 1
    assert capsys.readouterr().err == "error: ball outside the crop in 500 of 500 tracked frames\n"
    assert shell.rendered == [] and shell.joined == []
