"""The per-window sequence and the reel's orchestration; ffmpeg and the tracking file are faked."""

import ast
import builtins
import inspect
import tempfile
from fractions import Fraction
from pathlib import Path

import numpy as np
import pytest

from ai_reel_montage.core import camera
from ai_reel_montage.core.camera import BallTrack, CameraPath, RenderWindows
from ai_reel_montage.core.framing import CropBox
from ai_reel_montage.core.reel import FailureReason, ReelWindow, refuses_run
from ai_reel_montage.core.window import FrameRange
from ai_reel_montage.shell import reel
from ai_reel_montage.shell.reel import (
    DroppedWindow,
    ReelJoinError,
    RenderedPart,
    make_reel,
    render_window,
)
from ai_reel_montage.shell.tracking import TrackingError
from ai_reel_montage.shell.video import SourceInfo, VideoError

INFO = SourceInfo(width=1920, height=1080, fps=Fraction(50), total_frames=297_469)
CROP = CropBox(608, 1080, 656, 0)
FRAMES = FrameRange(30_239, 500)
WINDOW = ReelWindow("10:04.78-10:14.78", FRAMES)
TRACK = BallTrack(frame_idx=np.arange(30_237, 30_741, 3, dtype=np.int64), x=np.full(168, 1000.0))


class Fakes:
    """Replaces the tracking read, the render and the join; records what they were given."""

    def __init__(self) -> None:
        self.renders: list[tuple[FrameRange, Path, RenderWindows | None]] = []
        self.joins: list[tuple[list[tuple[Path, int]], Path, int]] = []
        self.render_errors: dict[FrameRange, Exception] = {}
        self.join_error: Exception | None = None
        self.track_error: Exception | None = None
        self.directories: list[Path] = []
        self.existed: list[bool] = []


@pytest.fixture
def fakes(monkeypatch: pytest.MonkeyPatch) -> Fakes:
    fake = Fakes()

    def render(  # noqa: PLR0913, PLR0917 - mirrors render_part
        source: Path,
        frames: FrameRange,
        fps: Fraction,
        crop: CropBox,
        output: Path,
        windows: RenderWindows | None = None,
    ) -> None:
        fake.directories.append(output.parent)
        fake.existed.append(output.parent.is_dir())
        if frames in fake.render_errors:
            raise fake.render_errors[frames]
        fake.renders.append((frames, output, windows))

    def join(
        source: Path,
        parts: list[tuple[Path, int]],
        fps: Fraction,
        output: Path,
        expected_frames: int,
    ) -> None:
        fake.joins.append((list(parts), output, expected_frames))
        if fake.join_error is not None:
            raise fake.join_error

    def load(path: Path, frames: FrameRange, fps: Fraction, context: int) -> BallTrack:
        if fake.track_error is not None:
            raise fake.track_error
        return TRACK

    monkeypatch.setattr(reel, "render_part", render)
    monkeypatch.setattr(reel, "join_parts", join)
    monkeypatch.setattr(reel, "load_ball_track", load)
    return fake


def _render(tracking: Path | None = Path("tracks.json")) -> RenderedPart | DroppedWindow:
    return render_window(Path("in.mp4"), INFO, CROP, WINDOW, tracking, Path("/t/part-000.mkv"))


# --- check_follow stays on the route to every render (S-02 review F4) -------------------------


def test_render_is_never_reached_when_check_follow_fails(
    fakes: Fakes, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(
        frames: FrameRange, track: BallTrack, width: int, height: int, fps: Fraction
    ) -> CameraPath:
        # The ball is at 1000; a centre at 200 puts the window far to its left.
        return CameraPath(
            centre=np.full(frames.n_frames, 200.0),
            width=np.full(frames.n_frames, 607.5),
            fallback=np.zeros(frames.n_frames, dtype=np.bool_),
        )

    monkeypatch.setattr(reel, "camera_path", broken)
    result = _render()
    assert fakes.renders == []
    assert isinstance(result, DroppedWindow)
    assert result.reason is FailureReason.CAMERA_PATH
    assert result.window == WINDOW
    assert result.message == "ball outside the crop in 500 of 500 tracked frames"


def test_render_receives_the_geometry_object_check_follow_was_given(
    fakes: Fakes, monkeypatch: pytest.MonkeyPatch
) -> None:
    checked: list[RenderWindows] = []
    real = camera.check_follow

    def spy(windows: RenderWindows, *rest: object) -> object:
        checked.append(windows)
        return real(windows, *rest)  # type: ignore[arg-type]

    monkeypatch.setattr(reel, "check_follow", spy)
    assert isinstance(_render(), RenderedPart)
    ((_, _, rendered_with),) = fakes.renders
    assert len(checked) == 1
    assert rendered_with is checked[0]  # the same object, not a geometry rebuilt after the check


# --- the exception -> reason mapping is total (F9) --------------------------------------------


def test_every_classified_exception_drops_only_its_window() -> None:
    for exc_type, reason in reel.EXCEPTION_REASONS.items():
        assert isinstance(reason, FailureReason)
        assert not refuses_run(reason)
        assert reel.reason_for(exc_type("x")) is reason


def test_an_unclassified_exception_is_not_swallowed() -> None:
    with pytest.raises(KeyError):
        reel.reason_for(KeyError("x"))


def _handler_names() -> list[str]:
    tree = ast.parse(inspect.getsource(reel))
    names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ExceptHandler) and node.type is not None:
            names += [n.id for n in ast.walk(node.type) if isinstance(n, ast.Name)]
    return names


def test_every_exception_caught_in_the_module_has_a_reason() -> None:
    caught = _handler_names()
    assert caught, "the module catches nothing: this test no longer looks at anything"
    for name in caught:
        resolved = getattr(reel, name, None) or getattr(builtins, name)
        if name == "_CAUGHT":
            continue  # built from the table itself
        assert any(
            isinstance(resolved, type) and issubclass(resolved, cls)
            for cls in reel.EXCEPTION_REASONS
        ), f"{name} is caught in shell/reel.py but has no FailureReason"


# --- one window, one result -------------------------------------------------------------------


def test_each_exception_comes_back_as_its_reason(fakes: Fakes) -> None:
    fakes.track_error = TrackingError("bad tracking")
    dropped = _render()
    assert isinstance(dropped, DroppedWindow)
    assert (dropped.reason, dropped.message) == (FailureReason.TRACKING_READ, "bad tracking")
    fakes.track_error = None
    fakes.render_errors[FRAMES] = VideoError("ffmpeg failed")
    dropped = _render()
    assert isinstance(dropped, DroppedWindow)
    assert (dropped.reason, dropped.message) == (FailureReason.RENDER, "ffmpeg failed")


def test_a_rendered_part_carries_its_summary_and_whether_the_track_reaches(fakes: Fakes) -> None:
    part = _render()
    assert isinstance(part, RenderedPart)
    assert part.summary.startswith("ball inside crop in 500/500 tracked frames")
    assert part.tracking_reached is True
    centred = _render(tracking=None)
    assert isinstance(centred, RenderedPart)
    assert (centred.summary, centred.tracking_reached) == ("centre crop", None)


# --- the reel ---------------------------------------------------------------------------------


def _windows(*starts: int) -> list[ReelWindow]:
    return [ReelWindow(f"w{s}", FrameRange(s, 100)) for s in starts]


def test_parts_are_named_by_position_and_joined_in_order(fakes: Fakes, tmp_path: Path) -> None:
    out = tmp_path / "reel.mp4"
    # A repeated window gives two entries the same text and the same frames.
    result = make_reel(Path("in.mp4"), INFO, CROP, _windows(100, 100, 500), None, out)
    ((parts, output, expected),) = fakes.joins
    assert [p.name for p, _ in parts] == ["part-000.mkv", "part-001.mkv", "part-002.mkv"]
    assert [n for _, n in parts] == [100, 100, 100]
    assert (output, expected) == (out, 300)
    assert [p.window.text for p in result.kept] == ["w100", "w100", "w500"]
    assert result.dropped == () and result.n_frames == 300


def test_a_dropped_window_is_named_and_the_rest_is_joined(fakes: Fakes, tmp_path: Path) -> None:
    fakes.render_errors[FrameRange(500, 100)] = VideoError("boom")
    result = make_reel(
        Path("in.mp4"), INFO, CROP, _windows(100, 500, 900), None, tmp_path / "r.mp4"
    )
    ((parts, _, expected),) = fakes.joins
    # Positions are those of the sorted list, so the survivors keep 000 and 002.
    assert [p.name for p, _ in parts] == ["part-000.mkv", "part-002.mkv"]
    assert expected == 200
    assert [d.window.text for d in result.dropped] == ["w500"]
    assert result.dropped[0].reason is FailureReason.RENDER


def test_the_parts_directory_is_gone_after_a_run(fakes: Fakes, tmp_path: Path) -> None:
    make_reel(Path("in.mp4"), INFO, CROP, _windows(100), None, tmp_path / "r.mp4")
    assert fakes.existed == [True]  # the directory was there while the part was rendered
    assert not fakes.directories[0].exists()


def test_the_parts_directory_is_gone_after_a_failed_join(fakes: Fakes, tmp_path: Path) -> None:
    fakes.join_error = VideoError("join failed")
    with pytest.raises(ReelJoinError, match="join failed") as info:
        make_reel(Path("in.mp4"), INFO, CROP, _windows(100), None, tmp_path / "r.mp4")
    assert info.value.dropped == ()
    assert fakes.existed == [True]  # the directory was there while the part was rendered
    assert not fakes.directories[0].exists()


def test_every_window_dropped_joins_nothing_and_leaves_the_output(
    fakes: Fakes, tmp_path: Path
) -> None:
    out = tmp_path / "reel.mp4"
    out.write_bytes(b"EARLIER REEL")
    fakes.track_error = TrackingError("bad tracking")
    result = make_reel(Path("in.mp4"), INFO, CROP, _windows(100, 500), Path("tracks.json"), out)
    assert result.kept == () and len(result.dropped) == 2
    assert fakes.joins == [] and fakes.renders == []
    assert out.read_bytes() == b"EARLIER REEL"


def test_a_failed_join_still_carries_the_windows_already_dropped(
    fakes: Fakes, tmp_path: Path
) -> None:
    fakes.render_errors[FrameRange(500, 100)] = VideoError("boom")
    fakes.join_error = VideoError("join failed")
    with pytest.raises(ReelJoinError, match="join failed") as info:
        make_reel(Path("in.mp4"), INFO, CROP, _windows(100, 500, 900), None, tmp_path / "r.mp4")
    (drop,) = info.value.dropped
    assert (drop.window.text, drop.reason, drop.message) == ("w500", FailureReason.RENDER, "boom")
    assert isinstance(info.value, VideoError)  # a caller that only knows VideoError still exits 1


def test_a_parts_directory_with_an_unsafe_path_is_refused_before_any_render(
    fakes: Fakes, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The directory's path is written into the concat list; a space in it must stop the run.
    spaced = tmp_path / "with space"
    spaced.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(spaced))
    with pytest.raises(VideoError, match="unsafe in a concat list"):
        make_reel(Path("in.mp4"), INFO, CROP, _windows(100), None, tmp_path / "r.mp4")
    assert fakes.renders == [] and fakes.joins == []
    assert list(spaced.iterdir()) == []  # the refused directory is removed too
