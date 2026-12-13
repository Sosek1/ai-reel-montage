"""ffprobe and ffmpeg behind two typed functions.

ffmpeg exits 0 on a window it cannot honour, so ``render_clip`` renders to ``<output>.partial``,
counts the frames of the result itself and only then renames it over the output. The source may be
neither the output nor that temporary file: both are written or removed here. Both tools get
argument lists, never a shell string: the recording's file name holds spaces, brackets and
non-ASCII characters.

ffmpeg also fails silently while exiting 0 (it clamps a crop x it cannot honour and ignores an
invalid ``sendcmd`` command, logging it), so a render that wrote anything to stderr is a failed
render. What it ignores without a word (a misspelt target, a late timestamp) only a picture test
can see; the geometry is validated in the core before it gets here.
"""

import contextlib
import json
import os
import re
import subprocess
import tempfile
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

from ai_reel_montage.core.camera import OUT_H, OUT_W, RenderWindows, sendcmd_text
from ai_reel_montage.core.framing import OUTPUT_HEIGHT, OUTPUT_WIDTH, CropBox
from ai_reel_montage.core.window import FrameRange, duration_time, seek_time

# A command-file path goes into the filtergraph text, where ``:`` ``,`` ``'`` ``[`` ``\`` and
# spaces are special; only these characters are accepted in it.
_FILTER_SAFE_PATH = re.compile(r"^[A-Za-z0-9_./-]+$")


class VideoError(RuntimeError):
    """A probe or render failure; the message includes the tool's stderr."""


@dataclass(frozen=True)
class SourceInfo:
    """Properties of the first video stream of a recording."""

    width: int
    height: int
    fps: Fraction
    total_frames: int


def _run(args: list[str], *, silent: bool = False) -> str:
    """Run a tool; with ``silent``, anything on its stderr is a failure even on exit 0."""
    try:
        result = subprocess.run(args, capture_output=True, text=True, check=False)
    except OSError as exc:
        raise VideoError(f"cannot run {args[0]}: {exc}") from exc
    if result.returncode != 0:
        raise VideoError(
            f"{args[0]} failed with status {result.returncode}: {result.stderr.strip()}"
        )
    if silent and result.stderr.strip():
        raise VideoError(f"{args[0]} reported problems: {result.stderr.strip()}")
    return result.stdout


def _probe_streams(args: list[str], what: str) -> dict[str, str]:
    try:
        data = json.loads(_run(args))
        streams = data["streams"]
        if not streams:
            raise VideoError(f"{what}: no video stream")
        return {str(k): str(v) for k, v in streams[0].items()}
    except (json.JSONDecodeError, KeyError, TypeError) as exc:
        raise VideoError(f"{what}: unexpected ffprobe output") from exc


def probe_source(path: Path) -> SourceInfo:
    """Read size, frame rate and frame count from the container, without scanning frames."""
    info = _probe_streams(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height,r_frame_rate,nb_frames",
            "-of",
            "json",
            str(path),
        ],
        f"cannot probe {path}",
    )
    try:
        nb_frames = info["nb_frames"]
        if not nb_frames.isdigit():
            raise VideoError(f"{path} does not report a frame count")
        return SourceInfo(
            width=int(info["width"]),
            height=int(info["height"]),
            fps=Fraction(info["r_frame_rate"]),
            total_frames=int(nb_frames),
        )
    except (KeyError, ValueError, ZeroDivisionError) as exc:
        raise VideoError(f"{path} lacks usable video stream properties") from exc


def _count_frames(path: Path) -> int:
    info = _probe_streams(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-count_frames",
            "-show_entries",
            "stream=nb_read_frames",
            "-of",
            "json",
            str(path),
        ],
        f"cannot count frames of {path}",
    )
    value = info.get("nb_read_frames", "")
    if not value.isdigit():
        raise VideoError(f"cannot count frames of {path}")
    return int(value)


def partial_path(output: Path) -> Path:
    """The temporary file ``render_clip`` writes before renaming it over ``output``."""
    return output.with_name(output.name + ".partial")


@contextlib.contextmanager
def _publishing(source: Path, output: Path, n_frames: int) -> Iterator[Path]:
    """Yield the partial file to render into; publish it as ``output`` only when it is right.

    The publish step does not depend on how the frames are produced: the caller writes the partial
    file inside the ``with`` block, then the frame count is checked and the file renamed over
    ``output``. On any failure the partial file is removed and an existing ``output`` is left
    untouched.
    """
    partial = partial_path(output)
    # Checked before anything is created: the output is renamed over and the partial file is
    # removed on failure, so a source in either place would be destroyed.
    if source.resolve() in (output.resolve(), partial.resolve()):
        raise VideoError(f"refusing to render: {source} is the output or its temporary file")
    published = False
    try:
        output.parent.mkdir(parents=True, exist_ok=True)
        yield partial
        produced = _count_frames(partial)
        if produced != n_frames:
            raise VideoError(f"render produced {produced} frames instead of {n_frames}")
        partial.replace(output)
        published = True
    except OSError as exc:
        raise VideoError(f"render failed: {exc}") from exc
    finally:
        if not published:
            # Clean-up must not replace the error being reported.
            with contextlib.suppress(OSError):
                partial.unlink(missing_ok=True)


def crop_filter(crop: CropBox) -> str:
    """The fixed ``crop=...`` filter of the render without a camera path (S-01)."""
    return f"crop={crop.width}:{crop.height}:{crop.x}:{crop.y}"


def video_filter(crop: CropBox, windows: RenderWindows | None, command_file: Path | None) -> str:
    """The ``-vf`` text: the fixed crop, or ``sendcmd`` + ``scale`` + fixed crop on the path."""
    if windows is None or command_file is None:
        return f"{crop_filter(crop)},scale={OUTPUT_WIDTH}:{OUTPUT_HEIGHT},setsar=1"
    # Frame 0's values are baked in; the command file repeats them as belt and braces.
    return (
        f"sendcmd=f={command_file},scale={int(windows.scaled_w[0])}:{int(windows.scaled_h[0])},"
        f"crop={OUT_W}:{OUT_H}:{int(windows.x[0])}:{int(windows.y[0])}:exact=1,setsar=1"
    )


def _render_command(  # noqa: PLR0913, PLR0917 - one argument per command ingredient
    source: Path,
    frames: FrameRange,
    fps: Fraction,
    crop: CropBox,
    target: Path,
    windows: RenderWindows | None = None,
    command_file: Path | None = None,
    *,
    part: bool = False,
) -> list[str]:
    """The ffmpeg argument list; ``part`` swaps the finished MP4/AAC for Matroska/PCM."""
    audio = ["-c:a", "pcm_s16le"] if part else ["-c:a", "aac", "-b:a", "128k"]
    return [
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-y",
        "-ss",
        seek_time(frames.start_frame, fps),
        "-i",
        str(source),
        "-map",
        "0:v:0",
        "-map",
        "0:a:0?",
        "-frames:v",
        str(frames.n_frames),
        "-t",
        duration_time(frames.n_frames, fps),
        "-vf",
        video_filter(crop, windows, command_file),
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "20",
        "-pix_fmt",
        "yuv420p",
        "-threads",
        "1",
        *audio,
        "-bitexact",
        "-f",
        "matroska" if part else "mp4",
        str(target),
    ]


@contextlib.contextmanager
def _command_file(windows: RenderWindows, fps: Fraction) -> Iterator[Path]:
    """Write the ``sendcmd`` text to a filtergraph-safe temporary file; remove it afterwards."""
    text = sendcmd_text(windows, fps)
    handle, name = tempfile.mkstemp(prefix="reel-sendcmd-", suffix=".txt")
    path = Path(name)
    try:
        with os.fdopen(handle, "w", encoding="ascii") as stream:
            stream.write(text)
        if not _FILTER_SAFE_PATH.match(name):
            raise VideoError(f"temporary directory path {name!r} is unsafe in a filtergraph")
        yield path
    except OSError as exc:
        raise VideoError(f"cannot write the command file: {exc}") from exc
    finally:
        with contextlib.suppress(OSError):
            path.unlink(missing_ok=True)


def render_clip(  # noqa: PLR0913, PLR0917 - signature fixed by the S-02 plan
    source: Path,
    frames: FrameRange,
    fps: Fraction,
    crop: CropBox,
    output: Path,
    windows: RenderWindows | None = None,
) -> None:
    """Render ``frames`` of ``source`` as a 1080x1920 clip at ``output``, atomically.

    With ``windows`` the scale and crop follow them, one geometry per output frame; without, the
    crop is fixed. A render during which ffmpeg wrote anything to stderr fails, even on exit 0.
    """
    if windows is None:
        with _publishing(source, output, frames.n_frames) as partial:
            _run(_render_command(source, frames, fps, crop, partial), silent=True)
        return
    if len(windows) != frames.n_frames:
        raise VideoError(f"render geometry has {len(windows)} entries for {frames.n_frames} frames")
    with (
        _publishing(source, output, frames.n_frames) as partial,
        _command_file(windows, fps) as commands,
    ):
        _run(_render_command(source, frames, fps, crop, partial, windows, commands), silent=True)


def render_part(  # noqa: PLR0913, PLR0917 - same ingredients as render_clip
    source: Path,
    frames: FrameRange,
    fps: Fraction,
    crop: CropBox,
    output: Path,
    windows: RenderWindows | None = None,
) -> None:
    """Render ``frames`` of ``source`` as a Matroska part with PCM audio at ``output``.

    A part is an intermediate, not a deliverable: the video is encoded as ``render_clip`` does, the
    audio stays PCM so that ``join_parts`` can encode the sound exactly once. The frame count is
    checked with ffprobe's ``-count_frames`` (Matroska does not reliably carry ``nb_frames``) and
    ffmpeg writing anything to stderr fails the render.
    """
    if windows is None:
        with _publishing(source, output, frames.n_frames) as partial:
            _run(_render_command(source, frames, fps, crop, partial, part=True), silent=True)
        return
    if len(windows) != frames.n_frames:
        raise VideoError(f"render geometry has {len(windows)} entries for {frames.n_frames} frames")
    with (
        _publishing(source, output, frames.n_frames) as partial,
        _command_file(windows, fps) as commands,
    ):
        _run(
            _render_command(source, frames, fps, crop, partial, windows, commands, part=True),
            silent=True,
        )


def _quote_list_path(path: Path) -> str:
    """A path in the concat demuxer's single-quoted syntax (``'`` becomes ``'\\''``)."""
    text = str(path)
    if "\n" in text or "\r" in text:
        raise VideoError(f"part path {text!r} cannot be written into a concat list")
    return "'" + text.replace("'", "'\\''") + "'"


def concat_list_text(parts: Sequence[tuple[Path, int]], fps: Fraction) -> str:
    """The concat demuxer's list: a ``file`` line and an explicit ``duration`` per part.

    The durations come from the engine's own frame counts, not from the containers, so the joined
    timeline is the same whatever a part's container reports.
    """
    lines: list[str] = []
    for path, n_frames in parts:
        lines.append(f"file {_quote_list_path(path)}")
        lines.append(f"duration {duration_time(n_frames, fps)}")
    return "\n".join(lines) + "\n"


def _join_command(list_file: Path, target: Path) -> list[str]:
    return [
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-y",
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        str(list_file),
        "-map",
        "0:v:0",
        "-map",
        "0:a:0?",
        "-c:v",
        "copy",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        "-threads",
        "1",
        "-bitexact",
        "-f",
        "mp4",
        str(target),
    ]


def join_parts(
    source: Path,
    parts: Sequence[tuple[Path, int]],
    fps: Fraction,
    output: Path,
    expected_frames: int,
) -> None:
    """Join ``parts`` into the reel at ``output``: video copied, one AAC encode, atomic publish.

    ``source`` is the recording, passed on to ``_publishing`` so that a recording which is the
    output or its temporary file is refused here, where the deliverable is written. The reel
    appears only when its frame count equals ``expected_frames``.
    """
    with _publishing(source, output, expected_frames) as partial:
        handle, name = tempfile.mkstemp(prefix="reel-concat-", suffix=".txt")
        list_file = Path(name)
        try:
            with os.fdopen(handle, "w", encoding="utf-8") as stream:
                stream.write(concat_list_text(parts, fps))
            _run(_join_command(list_file, partial), silent=True)
        except OSError as exc:
            raise VideoError(f"cannot write the concat list: {exc}") from exc
        finally:
            with contextlib.suppress(OSError):
                list_file.unlink(missing_ok=True)
