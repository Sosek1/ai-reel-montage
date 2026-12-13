# Multi-window Reel (S-05) Implementation Plan

> **Amended 2026-12-13 — the engine no longer joins.** Product owner's decision, recorded in the
> roadmap (v6, S-05 "Revised 2026-12-13") and the PRD (v2: FR-006 withdrawn, FR-007 and FR-008
> rewritten): N windows give **N separate clips in an output directory plus a manifest**; joining
> is montage work done downstream. Phases 1-5 below were implemented and reviewed in the old shape
> (code at `bf58aa9`) and are kept **as history, unedited**. Phases 6, 7 and 8 are the amendment and
> are the only work left. Where they disagree with anything above them, they win.
>
> **No longer in force** (the measurements stay true; the code they led to is removed by Phase 8):
> the joined file of `## Overview` and `## Desired End State`; the hybrid route, the concat list
> and the seam among the Key Discoveries; "One path, not two" as *part + join*; every item of
> `## Critical Implementation Details` except `-bitexact` on the render; the whole of Phase 2
> (the Matroska/PCM part, `concat_list_text`, `join_parts`); Phase 3's temporary parts directory
> (criteria 3.10, 3.11); the wording of V2 and V3 where they say "the reel" and "an existing
> output file is left untouched" (restated in Phase 8); Phase 5's reel, seam and subset-reel tests
> (5.5-5.7, 5.10) and its manual rows 5.13-5.16; the two levers recorded under "Measured after
> implementation" (packet count for the join, where the parts live); review amendments F5 (the
> render builds MP4/AAC again) and F8 (`ReelJoinError` becomes a manifest failure).
>
> **Still in force:** Phase 1 (match order, the failure reasons, `RunRefused`), the per-window
> sequence in the shell with `check_follow` on the route to every render (Phase 3, F5 and F4), the
> exception-to-reason table, V1, V4, V5, the exit codes 2 / 0 / 1, and determinism.

## Overview

The engine stops being a one-window clip renderer and becomes a reel engine: several `--window`
values on one invocation, rendered in match order, joined into one vertical 9:16 file with hard
cuts, byte-identical on a re-run, and surviving a window it cannot read — the reel is built from
the rest and the dropped window is named. This is roadmap slice S-05 (FR-004, FR-006, FR-007,
US-01) and it unblocks S-06.

Nothing inside a window changes. The camera path, the zoom and the `sendcmd` render route are
finished (S-02 to S-04) and this plan does not touch `core/camera.py`, `core/zoom.py`,
`sendcmd_text` or `video_filter`. What this plan builds is everything around a window: ordering,
assembly, failure isolation, and the exit-code and message contract that goes with them. It also
discharges F5 from the S-02 review, which has been carried since: the per-window sequence moves
out of `cli.py`, because in this slice it runs once per window rather than once per run.

**The assembly route is settled by measurement, not by this plan.** Research built and timed all
three candidates on the real recording; the hybrid route wins on the one axis that defines this
slice. The plan's job is to carry that route into product code with the guarantees the engine
already keeps.

## Current State Analysis

- **One window per run.** `cli.main` rejects a second `--window` as a usage error
  (`src/ai_reel_montage/cli.py:94`), and `_run` renders exactly one clip
  (`src/ai_reel_montage/cli.py:155-179`).
- **The per-window sequence lives in the CLI.** `cli._follow` (`src/ai_reel_montage/cli.py:100-131`)
  owns read -> path -> geometry -> check -> verdict, and since S-04 also the scale geometry and the
  width summary. This is F5 from the S-02 review, still open. `check_follow` is the only enforcement
  of the right edge (S-02 review F4) and must stay on the route to every render.
- **The per-window render is already a solid unit.** `render_clip`
  (`src/ai_reel_montage/shell/video.py:251-276`) renders through `_publishing`
  (`:135-163`): a `.partial` file, an ffprobe frame count, then a rename; and through
  `_run(silent=True)` (`:49-61`), under which anything ffmpeg writes to stderr fails the render
  even on exit 0. Output today is MP4 with AAC audio.
- **Exit codes today**: 2 for `WindowError`/`FramingError`, 1 for
  `VideoError`/`TrackingError`/`CameraPathError`, one `error: ...` line on stderr, nothing written
  (`src/ai_reel_montage/cli.py:172-175`).
- **Window maths already has what ordering needs.** `FrameRange` carries `start_frame` and
  `n_frames` (`src/ai_reel_montage/core/window.py:41-45`); `to_frame_range` validates a window
  against the recording and rejects it with a message naming the window and the recording length
  (`:90-101`); `duration_time` already prints an exact decimal duration from a frame count.
- **The tracking read streams per window and stops early**
  (`src/ai_reel_montage/shell/tracking.py:132-172`), so its cost is the window's position in the
  file — about 0.13 s per match minute. For 3-5 windows that is about 10% of a reel of 60 s
  windows and about 20% at the product's shape (see Performance Considerations).

## Desired End State

Running

```
uv run ai-reel-montage --input <recording.mp4> --tracking <full_match_tracks.json> \
  --window 1:00-1:10 --window 18:35-19:35 --window 6:10-7:10 --output out/reel.mp4
```

writes one 1080x1920 H.264 file holding all three windows **in match order** (1:00, 6:10, 18:35 —
the order typed is irrelevant), joined by hard cuts, with the match audio continuous across every
seam: each window's sound starts on the sample of its first video frame, the frame step is a
constant 20 ms, and the file's frame count is the sum of the windows' frame counts. A second run
with the same inputs gives byte-identical output. If one of the windows cannot be read or
rendered, the reel is built from the other two, stdout names the windows the reel holds in order,
and stderr carries one line naming the dropped window and why — exit status 0, never an empty
result.

Verify with `REEL_REQUIRE_SOURCE=1 uv run pytest` and the manual steps in Phase 5.

### Key Discoveries:

- **The hybrid route is the only measured one that has both a clean seam and per-window failure
  isolation** (research findings 4, 5, 10). Each window goes through the existing render into a
  part whose audio is PCM; the parts are joined by ffmpeg's concat demuxer with the video stream
  copied and one AAC encode. Measured on the five-window reel: 7 500 packets at a constant 20 ms
  step, audio offset 0.00 ms at every window, decoded audio 16 ms longer than the video at the
  very end only. Cost about 222 s for a 150 s reel, the join itself 5.2-5.6 s.
- **A plain copy-join of today's MP4/AAC parts is wrong and fails silently** (finding 4). Each
  part carries its own AAC start-up packet, which after the join sits in the middle of the reel:
  a ~30 ms hole in the sound at every seam and 27-32 ms of added lip-sync error per seam, 117.65 ms
  after four. ffmpeg reports it only at `-v warning`; at the engine's `-v error` the join is silent,
  so the "anything on stderr is a failure" rule would not catch it. This is why the part's audio
  must be PCM.
- **A render failure exits 0.** On a damaged stretch of the recording ffmpeg wrote the full frame
  count and 490 lines on stderr (finding 10). `_run(silent=True)` is what catches it. With one
  process per window that fails exactly one window; in a single-process route it fails the reel and
  attributing it needs log parsing.
- **The reel's expected frame total is the sum of the surviving windows' frames** (finding 5), which
  is what `_publishing` needs (`src/ai_reel_montage/shell/video.py:135`).
- **The concat list needs an explicit `duration` per entry** (finding 7). Without it the joined
  timeline depended on what the part's container reported; with it both measured containers gave
  450 frames at 50/1 and exactly 9.000 s. Matroska with `pcm_s16le` joins silently at `-v error`.
- **Byte identity holds at every level measured** (finding 2): each part is reproducible, the join
  is reproducible, and a join built from a second set of parts gives the same bytes as a join built
  from the first. That is what makes "the result does not depend on whether a failed window was
  attempted" hold, provided the parts live in a temporary directory that is always removed and the
  list is built from the sorted windows.
- **A tracking defect is not a per-window event** (finding 11). Because every read streams from the
  top and stops early, a missing record at frame F fails every window whose read reaches F — a
  contiguous tail of the reel, never one window in the middle. The requirement is still met (the
  earlier windows survive and the failed ones are named), but the message will name several windows
  for one cause.
- **A window beyond the tracking file's coverage is silent today** (finding 9): it renders on the
  fallback with exit 0 and prints the same summary as a window inside a run without a ball, which is
  pinned, intended behaviour (`tests/integration/test_cli_e2e.py:51-60`). The reader knows where the
  track ended and does not report it.
- **Two touching windows are not one merged window** (finding 13): 6:10-6:13 + 6:13-6:16 against
  6:10-6:16 differ in 137 of 300 frames before encoding, because the path and the zoom baseline are
  computed per window. Merging would change the framing of both.

## What We're NOT Doing

- Not touching the camera path, the zoom rule, `sendcmd_text` or `video_filter` — S-03 and S-04 are
  done and archived.
- Not designing audio rules. The sound stays as it is in the recording; whether the hard cut is
  audible belongs to S-06's viewing, not here.
- Not adding transitions other than hard cuts, music, text overlays or slow-motion (PRD non-goals).
- Not reordering windows for drama, not finding moments automatically, not rejecting implausible
  ball jumps (Open Roadmap Question 6), not reducing the corner tremor (Open Roadmap Question 8).
- Not extending the evaluation set. It stays at the two named windows; the tests get a third short
  window purely so that dropping one still leaves a seam.
- Not changing `load_ball_track` to a single pass over the tracking file. The guardrail is met at
  every measured shape — the reads are about 20% of the run at the product's shape, not the 10% the
  60 s development windows showed (Performance Considerations) — so the lever is recorded, not
  pulled.
- Not merging overlapping or touching windows, and not enforcing the PRD's 3-5 count on the input.
- Not judging watchability. That is S-06.

## Implementation Approach

**Assemble by the hybrid route.** For each window, in match order, run the per-window sequence and
render a part into a temporary directory, the part being Matroska with `pcm_s16le` audio and the
video encoded exactly as today. Join the surviving parts with the concat demuxer: video stream
copied, one AAC encode, explicit per-entry durations, `-v error`, under the same silent-stderr
rule. Publish the join through `_publishing` with the expected frame total equal to the sum of the
surviving windows' frames.

**One path, not two.** A single window goes through part + join like any other count. Its output
bytes differ from today's direct render, which breaks nothing (no test pins a hash — research
finding 6), and the stream profile is the same one today's clip has (finding 5). The gain is one
code path, one set of guarantees and one behaviour to test, instead of a special case for N = 1.
Consequently `render_clip` no longer produces the finished file: it produces a part, and the
MP4/AAC profile moves entirely into the join.

**Failures divide before they divide by type.** Research finding: today's exception classes do not
carry the run-level / window-level distinction, and that distinction is what this slice needs. The
plan makes it explicit and pure: a typed reason, and a decision over it, in `core`. Mapping an
exception to a reason stays in `shell`, where the exceptions are.

**The order of the run follows what each stage costs.** Parsing and the range check are known for
every window in under a second and before anything is rendered, so under the settled policy they
refuse the whole run there. Everything after that — the tracking read, the camera path, the check,
the render — is known one window at a time and drops only its own window.

## Settled decisions

These were decided with the user in planning; they are not open and the implementation follows
them literally.

- **V1 — what refuses the run and what drops a window.** A malformed window, a reversed or empty
  window and a window that reaches outside the recording refuse the **whole run** before anything
  is rendered: these are known in under a second and cost the user nothing to fix. A tracking read
  failure, a `CameraPathError` and a render failure drop **that window only**; the reel is built
  from the rest.
- **V2 — a reel built from a subset.** Exit status 0, the reel written, one line on stderr per
  dropped window naming the window and the reason, and the stdout success line names the windows
  the reel holds, in order.
- **V3 — every window dropped.** No file is written and an existing output file is left untouched,
  as `_publishing` already guarantees (pinned by `test_failed_render_leaves_existing_output_untouched`,
  `tests/integration/test_video.py:142`). The exit status follows today's split and needs no third
  code: an input mistake has already exited 2 at the pre-check under V1, so a run that reaches the
  per-window stage and loses every window exits 1.
- **V4 — a window the tracking file does not reach.** The window stays in the reel; the summary
  line says that the tracking file does not reach it. The pinned behaviour for a window inside a run
  without a ball is unchanged — the two cases are told apart by whether the track reaches the
  window, which the reader knows and does not report today.
- **V5 — order, overlap, count.** Windows are sorted by frame range regardless of the order typed.
  Overlapping, touching and repeated windows are accepted as given; the footage repeats in the reel
  and a touching pair shows a cut with a camera jump. The PRD's 3-5 count is not enforced: any count
  from one upwards is accepted, and today's single-window call is the N = 1 case.
- **N = 1 takes the same route** as any other count (part + join), as argued above.

## Critical Implementation Details

- **The part's audio must be PCM, and the join must be the only AAC encode.** This is the whole
  reason the route was chosen; a part that keeps AAC reintroduces the measured 30 ms hole and the
  lip-sync drift at every seam, and nothing in the engine would report it.
- **The concat list carries an explicit `duration` per entry**, and the join runs with `-safe 0`
  because the part paths are absolute. The list is a temporary file whose path goes to ffmpeg as an
  argument, not into a filtergraph, so it does not need `_FILTER_SAFE_PATH`; the part paths inside
  the list do need quoting care, and the simplest defence is the same one `_command_file` uses — a
  temporary directory whose path is checked against a conservative character set before anything is
  written into it.
- **The temporary directory is always removed**, on success and on every failure. Byte identity of
  the reel depends on the join seeing only the surviving parts, in sorted order, with nothing left
  over from an earlier run.
- **`-bitexact` stays on both the part render and the join**, so no encoder or muxer identification
  string lands in the output and the temporary paths cannot leak into the bytes.

---

## Phase 1: Core — window order, the reel's frame total, and the drop decision

**Route: `/10x-tdd`.** Pure `core/` logic with no IO — ordering, a sum and a decision table are
exactly what the project builds test-first.

### Overview

The pure part of the slice: putting windows in match order deterministically, knowing how many
frames the reel should hold, and deciding which failures drop a window and which refuse the run.
No IO, no ffmpeg, no files — this is `core/`, built test-first.

### Changes Required:

#### 1. The reel's window list

**File**: `src/ai_reel_montage/core/reel.py` (new)

**Intent**: Carry a window through the slice as what the user typed plus the frames it resolves to,
and put a list of them in match order the same way every time, so the output does not depend on the
order typed or on anything but the inputs.

**Contract**: A frozen dataclass pairing the window's source text with its `FrameRange`, and an
ordering function over a sequence of them that returns a new sequence sorted by
`(start_frame, n_frames)` with the input order preserved for exact ties. Duplicates and overlaps
are kept, not merged or removed (settled decision V5). A function returning the reel's expected
frame total as the sum of `n_frames` over a given sequence — the number `_publishing` will check the
join against.

#### 2. The drop decision

**File**: `src/ai_reel_montage/core/reel.py`

**Intent**: Make the run-level / window-level split explicit and pure, because today's exception
classes do not carry it and this slice's behaviour turns on it.

**Contract**: An enumeration of the reasons a window can fail — malformed or out-of-range window,
an unusable crop (`FramingError`, mapped to exit 2 today at `src/ai_reel_montage/cli.py:173`),
tracking read failure, camera-path failure, render failure — and a predicate saying whether a reason
drops only its window or refuses the whole run, encoding settled decision V1. The predicate is not
decoration: Phase 4's pre-check asks it whether to refuse the run, so V1 has exactly one home and
the run-level branch has a production caller. The enumeration is the vocabulary; mapping an
exception to one of its members belongs in `shell` (Phase 3), and the check that the mapping is
total belongs there too, where it can go red.

### Success Criteria:

#### Automated Verification:

- Unit tests pass: `uv run pytest -m "not integration"`
- Type checking passes: `uv run mypy`
- Linting passes: `uv run ruff check`
- Formatting is clean: `uv run ruff format --check src tests`
- `core/` imports none of `subprocess`, `os`, `pathlib`, `json`, `ijson`, `time`, `random`
- Windows given out of order come back in match order, and a shuffled input gives the same sequence
  as a sorted one
- Overlapping, touching and repeated windows all survive the ordering unchanged in count
- The reel's frame total equals the sum of its windows' frames, including when windows overlap
- The predicate classifies every member of the enumeration, and the run-level set is exactly V1's:
  a malformed window, a reversed or empty window, a window outside the recording, an unusable crop

---

## Phase 2: Shell — the part format and the concat join

**Route: `/10x-tdd`.** The command and list builders are deterministic text functions written
test-first; the join is then proved against ffmpeg in the integration tier.

**This phase is purely additive.** It adds the part render, the list builder and the join *next to*
today's `render_clip`, and changes no call site: `cli.py`, `tests/unit/test_cli.py` and
`tests/unit/test_render_guard.py` are untouched here. That is what lets the phase be committed on
green on its own — `cli.py:35` imports `render_clip` and `tests/integration/test_video.py:90`
asserts the output's audio is AAC, so renaming it here would redden the whole suite a phase before
anything can consume the replacement. Phase 3 switches the CLI over and retires the old function
together with its tests.

### Overview

The render stops producing the finished file and starts producing a part whose audio is PCM; a new
join turns a list of parts into the reel. Both run under the rules the engine already keeps: the
atomic publish, the frame-count check, and "anything on stderr is a failed render". The command and
list builders are deterministic text functions and are written test-first; the join itself is proved
against ffmpeg in the integration tier.

### Changes Required:

#### 1. The render produces a part

**File**: `src/ai_reel_montage/shell/video.py`

**Intent**: Change what a per-window render writes — Matroska with `pcm_s16le` audio instead of
MP4 with AAC — so that the join can copy the video and encode the sound exactly once. The video
encode, the `sendcmd` filter chain, the `-ss` trim, `-threads 1` and `-bitexact` are unchanged; only
the container and the audio codec move.

**Contract**: `render_part` is added with `render_clip`'s arguments, writing a Matroska part at the
given path through the existing `_publishing` and `_command_file` context managers. Its output is
not a deliverable; the MP4/AAC profile lives in the join. The frame-count check and the
silent-stderr rule apply to each part exactly as they do to a clip today. `render_clip` stays as it
is until Phase 3 deletes it.

#### 2. The concat list

**File**: `src/ai_reel_montage/shell/video.py`

**Intent**: Build the demuxer's list text so the joined timeline comes from the engine's own frame
counts rather than from what a part's container happens to report — the measured difference between
a correct 50 fps timeline and a wrong one.

**Contract**: A function from a sequence of (part path, frame count) and the frame rate to the list
text: one `file` line per part followed by its `duration`, the duration printed by the existing
exact decimal formatter in `core/window.py` so the same inputs always give the same text. Part paths
are quoted for the demuxer's syntax. This is a pure text function and is unit-tested without
ffmpeg.

#### 3. The join

**File**: `src/ai_reel_montage/shell/video.py`

**Intent**: Turn the parts into the reel in one stream-copying pass with one audio encode, published
atomically against the expected total frame count.

**Contract**: A function taking the recording, the parts with their frame counts, the frame rate,
the output path and the expected frame total; it writes the list to a temporary file, runs ffmpeg
with the concat demuxer (`-safe 0`), the video copied, audio encoded to AAC at the engine's existing
bitrate, `-bitexact`, MP4 output, at `-v error` and under `_run(silent=True)`, all inside
`_publishing` so the reel appears at the output path only once its frame count matches. The list
file is removed whatever happens.

The **recording** is what the join passes as `_publishing`'s `source`. That argument is not
bookkeeping: it is the shell's own refusal to render when the source is the output or its partial
file (`src/ai_reel_montage/shell/video.py:143-146`), deliberately duplicating `cli._path_problem`.
Once the per-window render writes into a temporary directory, its copy of that guard can never fire
for anything the user owns, so the deliverable's guard has to live here or nowhere.

### Success Criteria:

#### Automated Verification:

- Unit tests pass: `uv run pytest -m "not integration"`
- Type checking passes: `uv run mypy`
- Linting passes: `uv run ruff check`
- Formatting is clean: `uv run ruff format --check src tests`
- The concat list text carries one `file` line and one `duration` per part, and the durations come
  from the frame counts, not from the files
- The join command copies the video stream and encodes audio exactly once
- Full test suite passes with the source required: `REEL_REQUIRE_SOURCE=1 uv run pytest`
- A part renders as Matroska with PCM audio and the frame count the window asks for, counted with
  `_count_frames` (ffprobe `-count_frames`) and not with `probe_source`, which reads `nb_frames` —
  a field Matroska does not reliably carry
- A join of two parts yields their frame totals summed, at a constant frame step
- A join whose parts do not add up to the expected total leaves no output file
- The join refuses to run when the recording is the output or its partial file
- The phase is additive: `cli.py`, `tests/unit/test_cli.py` and `tests/unit/test_render_guard.py`
  are unchanged and `render_clip` still works

---

## Phase 3: F5 — the per-window sequence leaves the CLI, and the reel is orchestrated

**Route: `/10x-implement`.** This moves behaviour that already exists and is already covered, and
wires together pieces Phases 1 and 2 tested. The existing suite is the safety net; there is no new
rule to drive out with a failing test.

### Overview

The sequence read -> path -> geometry -> check -> render moves out of `cli._follow` into the shell,
where it now runs once per window and returns either a rendered part or the reason the window
dropped. Above it sits the orchestration: windows in match order, parts in a temporary directory,
survivors joined, the reel published. This discharges F5, carried since the S-02 review.

### Changes Required:

#### 1. One window, one result

**File**: `src/ai_reel_montage/shell/reel.py` (new)

**Intent**: Give the engine a single place where one window becomes either a part or a named
failure, so the CLI no longer owns montage logic and the per-window failure policy has one home.

**Contract**: A function taking the recording's properties, one window's `FrameRange` and its
source text, the tracking file and the destination part path, returning a result that is either a
rendered part (with its frame count and the summary line, including whether the tracking file
reaches the window — settled decision V4) or a drop carrying the window's text, the typed reason
from Phase 1 and the message. `TrackingError`, `CameraPathError` and `VideoError` are caught here
and mapped to reasons; nothing else is swallowed, and a test over the caught set keeps the mapping
total, so an exception added later without a reason fails rather than escaping.

`check_follow` stays on the route to the render, and the render only ever sees a geometry that
passed it in x and y (S-02 review F4). That is the one invariant this slice can lose by accident,
because the sequence changes file here and nothing pins it today — `check_follow` appears in the
tests only as the function under test. So it gets its own test rather than a claim:
`test_render_is_never_reached_when_check_follow_fails` monkeypatches the render, feeds a geometry
whose ball leaves the crop, and asserts the render was never called and the window came back as a
camera-path drop. A second assertion in the passing case pins the stronger property the drop test
cannot see: the `RenderWindows` handed to the render is the same object `check_follow` was given,
not a geometry rebuilt after the check.

#### 2. The reel

**File**: `src/ai_reel_montage/shell/reel.py`

**Intent**: Run the windows in match order, keep what succeeded, join it, and report what the reel
holds and what it lost — without the outcome depending on which windows were attempted.

**Contract**: A function taking the recording, the ordered windows, the tracking file and the
output path, returning a result that names the windows in the reel, in order, and the drops with
their reasons. Parts are rendered into a temporary directory that is removed on every path through
the function, each named by its **position in the sorted list** (`part-000.mkv`, `part-001.mkv`, …):
that is collision-free when V5's repeated windows give two entries the same text or the same frame
range, and it keeps the concat list's text — the artefact byte identity runs through — independent
of how the user typed the window. The join is called with the surviving parts in the same order and
the expected frame total from Phase 1. With no survivor, nothing is written and no join runs, so an existing output
file is untouched (settled decision V3).

#### 3. The CLI gives up the sequence

**File**: `src/ai_reel_montage/cli.py`

**Intent**: Reduce `cli.py` to argument parsing, path checks and formatting, as the module's own
docstring already claims it is.

**Contract**: `_follow` is removed and its callers use the shell function; `_run` delegates the work
to the reel function and keeps only the exit-code mapping and the printed text. The path checks in
`_path_problem` stay where they are and keep protecting both inputs from the output and its partial
file.

#### 4. The old render and its tests retire

**Files**: `src/ai_reel_montage/shell/video.py`, `tests/integration/test_video.py`,
`tests/unit/test_render_guard.py`, `tests/unit/test_cli.py`

**Intent**: Delete `render_clip` in the same commit that removes its last caller, and move the
guarantees it carries onto the two functions that now carry them — so the tests travel with the
code they pin instead of trailing two phases behind it.

**Contract**: `render_clip` goes. The tests asserting the atomic publish, the frame count and the
silent-stderr rule follow the **part**;
`test_failed_render_leaves_existing_output_untouched` (`tests/integration/test_video.py:142`) and
`test_source_named_as_the_partial_file_survives` (`:151`) follow the **join**, keeping their names
and their assertions, now against the reel's output path. `tests/unit/test_render_guard.py` moves to
`render_part`, and the `monkeypatch.setattr(cli, "render_clip", …)` seam in
`tests/unit/test_cli.py:67` moves to the reel function the CLI now calls.

### Success Criteria:

#### Automated Verification:

- Full test suite passes with the source required: `REEL_REQUIRE_SOURCE=1 uv run pytest`
- Type checking passes: `uv run mypy`
- Linting passes: `uv run ruff check`
- Formatting is clean: `uv run ruff format --check src tests`
- `cli.py` holds no montage logic: no tracking read, no camera path, no geometry, no render call
- `test_render_is_never_reached_when_check_follow_fails` passes: a geometry failing `check_follow`
  never reaches the render and comes back as a camera-path drop, and in the passing case the render
  receives the geometry object the check was given
- Every exception class caught in `shell/reel.py` maps to a failure reason; one added without a
  reason fails the test
- `render_clip` no longer exists and nothing imports it; its guarantees are pinned against
  `render_part` and the join
- `core/` imports neither `shell` nor `cli`
- The temporary parts directory does not exist after a run, whether it succeeded or failed
- A run where every window drops writes no file and leaves an existing output untouched

---

## Phase 4: The CLI contract — several windows, exit codes, messages

**Route: `/10x-tdd`.** The settled failure policy is new user-visible behaviour with named cases —
written test-first against the CLI, the way the existing end-to-end tests are.

### Overview

The user-visible behaviour, written test-first against the CLI the way the existing end-to-end tests
are: several `--window` values accepted, the settled failure policy enforced, and messages that say
what the reel holds and what it lost.

### Changes Required:

#### 1. Several windows

**File**: `src/ai_reel_montage/cli.py`

**Intent**: Accept repeated `--window` and treat the collected list as the reel, in match order
rather than in the order typed.

**Contract**: The "may be given only once" usage error is removed; `--window` already appends. All
windows are parsed and range-checked against the recording before anything is rendered, and the
list is ordered by the Phase 1 function. What the pre-check refuses is decided by asking Phase 1's
predicate, not by listing the exception types a second time here — V1 is written down once. Any
count from one upwards is accepted (settled decision V5).

#### 2. The exit-code and message contract

**File**: `src/ai_reel_montage/cli.py`

**Intent**: Make the failure behaviour of a reel legible to a person reading the terminal and to a
script reading the exit status, without inventing a third exit code.

**Contract**: A malformed, reversed or out-of-range window exits 2 with its own `error: ...` line
and nothing rendered, however many other windows are fine (settled decision V1). A reel built from
a subset exits 0, with one `error: ...` line on stderr per dropped window naming the window and the
reason, and a stdout line naming the windows the reel holds in order with the reel's frame count and
duration (V2). A run that reaches the per-window stage and loses every window exits 1 and writes
nothing (V3). Run-level failures — missing input, unusable output path, probe failure — keep today's
codes and messages.

Two consequences of V2 are handled here rather than left implicit. First, **exit 0 cannot tell a
complete reel from a subset**, so the stdout success line states the count it holds against the
count asked for — `2 of 3 windows` — and a caller reads one number instead of parsing stderr. The
existing phrases of that line stay contiguous, because `tests/integration/test_cli_e2e.py` asserts
them with `in out`; the new clause goes where it breaks none of them. Second, **`error: ...` lines
now accompany an exit-0 run**, which `cli.py`'s module docstring currently denies ("Engine errors
are returned by `main` as an exit code with one `error: ...` line on stderr"); the docstring is
amended in this phase, in the same breath as Phase 3's claim that `cli.py` is what its docstring
says it is.

#### 3. The summary line per window

**File**: `src/ai_reel_montage/cli.py`

**Intent**: Close the one silent gap research measured: a window the tracking file does not reach
looks exactly like a window in which the ball is simply absent, and the second is intended
behaviour.

**Contract**: The per-window summary — the one carrying the inside/tracked counts, the fallback
count and the width range — gains a statement when the tracking file does not reach the window. The
window is not dropped and the pinned behaviour for a run without a ball is unchanged (settled
decision V4).

### Success Criteria:

#### Automated Verification:

- Unit tests pass: `uv run pytest -m "not integration"`
- Type checking passes: `uv run mypy`
- Linting passes: `uv run ruff check`
- Formatting is clean: `uv run ruff format --check src tests`
- Several `--window` values are accepted and a single one still works unchanged
- Windows typed out of order produce the same reel as windows typed in order
- A malformed window among valid ones exits 2 and renders nothing
- A window outside the recording among valid ones exits 2 and renders nothing
- A reel built from a subset exits 0, names the dropped window on stderr and the kept windows on
  stdout in order, and states the kept count against the asked count (`2 of 3 windows`)
- A run that loses every window exits 1 and writes no file
- The summary says so when the tracking file does not reach a window, and says nothing new when it
  does
- `tests/integration/test_cli_e2e.py:51-60` still passes unchanged: a window inside a run without a
  ball still renders
- `cli.py`'s module docstring describes the exit-0 run that prints `error: ...` lines for dropped
  windows

---

## Phase 5: The reel on real material — three windows, determinism, seam, a dropped window

**Route: `/10x-implement`.** The behaviour exists by Phase 4; this phase measures it against the
real recording and documents it, rather than driving new rules out with failing tests.

### Overview

Everything the automated tiers cannot prove about a file: that three real windows come out as one
reel in match order, that a re-run gives the same bytes, that the seam holds what research measured,
and that a deliberately unreadable window costs its own window and nothing else. Then the README
stops calling the product a clip.

### Changes Required:

#### 1. Integration tests on the recording

**File**: `tests/integration/test_reel.py` (new)

**Intent**: Prove the reel against the real recording, with the three-window case that the user
required — with two windows, dropping one leaves a reel with no seam and the test would not exercise
what it is for.

**Contract**: Marked `integration`, bounded windows only, never ffmpeg over the whole source. Cases:
three short windows typed out of order produce one reel in match order with the summed frame count;
a second run of the same command gives byte-identical output; the seam assertions research showed to
be cheap (frame total, constant frame step, each window's audio starting on the sample of its first
video frame); one window made unreadable while the others survive; and the subset reel's byte
identity (below).

**How a window is made unreadable, under V1.** Research's list of cheap recipes was written before
V1 was settled and two of its three entries no longer do what this case needs, so they are named
exactly here:

- **Primary — a render failure under the third window.** A bounded stream-copy of the recording
  with a stretch zeroed inside the third window's range: ffmpeg exits 0 and writes the full frame
  count, and only `_run(silent=True)` catches it (research finding 10). This is the one clean
  single-window drop, and it is what criterion 5.8 is about.
- **Second — a tracking record removed after the second window's range**, with the expectation
  written into the test that it takes the **tail**, not one window: a read that starts at the top
  and stops early fails every window whose read reaches the defect (research finding 11). Placing
  the defect past the second window is what makes the dropped set a known one.
- **Not here — a window past the end of the recording.** Under V1 that refuses the whole run at the
  pre-check with exit 2 and renders nothing; it is Phase 4's criterion 4.8, not a dropped window.

**The subset reel's byte identity.** It is the slice's one inference rather than a measurement:
research derived it from a part's bytes depending only on its window and the join's bytes depending
only on the list of parts, but never ran the subset case twice. Constraint 6 in `change.md` — the
result must not depend on whether a failed window was ever attempted — is met only if it holds, so
the test compares the two-window reel that falls out of the three-window run against the reel of
those same two windows named alone, byte for byte.

#### 2. The README names the reel

**File**: `README.md`

**Intent**: Document what the command does now: several windows, one reel, and what happens when one
of them cannot be read.

**Contract**: The Usage section shows a multi-window invocation, states that windows are ordered by
match time whatever the order typed, that overlapping and repeated windows are accepted as given,
and spells out the settled exit-code contract: 2 for a bad window before anything renders, 0 with a
message for a reel built from a subset, 1 when nothing could be produced. The "Exactly one window
per run" sentence goes.

### Success Criteria:

#### Automated Verification:

- Full test suite passes with the source required: `REEL_REQUIRE_SOURCE=1 uv run pytest`
- Type checking passes: `uv run mypy`
- Linting passes: `uv run ruff check`
- Formatting is clean: `uv run ruff format --check src tests`
- A three-window reel renders, with the frame count equal to the sum of its windows
- Two runs of the same three-window command give byte-identical output
- The seam holds: constant frame step across the whole reel and each window's audio starting on its
  first video frame
- A three-window run whose third window fails to render writes a two-window reel and names the
  dropped one
- A tracking record removed after the second window drops the tail, not one window, and the reel
  holds what is left
- The two-window reel that falls out of that run is byte-identical to the reel of those same two
  windows named alone
- The short three-window reel renders in under three times its own duration (withdrawn by the
  implementation review, F1 — see Progress 5.11 and Performance Considerations)
- No test reads `transfer-*/` outside the integration tier

#### Manual Verification:

- The three-window reel plays end to end in a normal player, vertical, with no bars
- The windows appear in match order and each is trimmed to its boundaries
- The cuts are hard and the picture does not glitch at a seam
- The reel from the two evaluation windows is what S-06 will be given, and its wall-clock is in
  minutes — timed by hand on this one render, because at 60 s a window it costs about three and a
  half minutes and `CLAUDE.md` runs the automated suite before every commit

**Implementation Note**: After this phase's automated verification passes, pause for the human to
confirm the manual steps before the slice is called done. The verdict on whether the reel is worth
posting is **not** asked here — that is S-06.

---

## Amendment 2026-12-13 — settled decisions for Phases 6, 7 and 8

Decided by the product owner on 2026-12-13 (U1-U6) and, where the owner left it to the plan, by
this plan (P1-P10). None is open; the implementation follows them literally. P2, P3, P6 and P7
were confirmed by the owner on 2026-12-13. The review of the amendment
(`reviews/plan-review-amendment.md`, triaged with the owner the same day) widened P1 to three
phases and narrowed P2 and P9; its finding numbers are cited as "amendment review F1" and so on.

- **U1 — `--output` is a directory.** Files are named by number in match order plus the window's
  time, e.g. `01_06m10s-07m10s.mp4`. The number counts among the windows **asked**: when window 2
  drops, the third clip is still `03_...`.
- **U2 — a JSON manifest beside the clips**: the clips with their windows and lengths in match
  order, and the rejected windows with reasons. Its fields are set here (Phase 6).
- **U3 — clips are trimmed exactly to the window.** No spare frames for transitions; a caller who
  wants them names a wider window (Open Roadmap Question 9, closed).
- **U4 — clips carry the match's sound** (Open Roadmap Question 10, closed).
- **U5 — V1-V4 stand in principle**: a bad window in the input refuses the run (exit 2); a failure
  during the run costs only its own window; every window lost is exit 1.
- **U6 — fixed in place in S-05**, then a short review and the archive. No new slice.
- **P1 — three phases, not one.** The owner asked for one extra phase; it is split at the line
  the project's chain rule draws ("where numbers end and pixels begin") and once more at the one
  piece of code that deletes files (amendment review F6): Phase 6 is pure functions built
  test-first, Phase 7 is the output directory's two file operations — both additive, the engine
  still writes a reel after each — and Phase 8 removes the join and rewires the shell and the
  CLI. Numbered 6, 7 and 8 because the Progress format keys phases by number.
- **P2 — one directory holds one run (confirmed 2026-12-13).** A run that passes the pre-check first removes
  the engine's own files from the output directory — `manifest.json` and every file with a clip's
  name shape, plus their `.partial` leftovers — and nothing else, ever. Only then does it render.
  So the directory never mixes two runs, a dropped window never sits beside a stale clip of the
  same name, and the manifest never contradicts the listing. A second manifest could not live in
  the same directory anyway, which is why accumulating runs in one directory is not offered.
  **A `manifest.json` is the engine's own only when it reads as one** (amendment review F1): a
  file of that name which the engine did not write refuses the run with exit 2 and is never
  removed — the name is too common to own by name alone.
- **P3 — the manifest is written whenever the per-window stage was reached, also when every
  window dropped (exit 1) (confirmed 2026-12-13).** FR-008's "which windows were rejected and why" is most
  needed exactly there; one rule covers every outcome; and the file is the run's completeness
  marker (P4). A run refused at the pre-check (exit 2) writes nothing and removes nothing. This
  replaces V3's "an existing output is left untouched": after an exit-1 run the directory holds a
  manifest with no clips, and the previous run's clips are gone (P2).
- **P4 — the manifest is removed first and written last.** If the process dies in between, the
  directory holds finished clips, perhaps one `.partial`, and no manifest: an absent manifest
  means "not a complete run". The next run cleans it up by P2.
- **P5 — a single `--window` goes to a directory too.** One code path. This breaks the call
  `--output file.mp4`; see P6 and `## Migration Notes`.
- **P6 — an `--output` ending in `.mp4`, or existing as a file, is refused with exit 2
  (confirmed 2026-12-13).** Otherwise the old call would quietly create a directory named `clip.mp4`.
- **P7 — the name's time comes from the frames the clip holds, not from the text typed.**
  `370-430`, `6:10-7:10` and `0:06:10-0:07:10` name the same clip the same way. Minutes are total
  match minutes and do not wrap at an hour (`75m30s`, not `1h15m30s`; confirmed 2026-12-13); a boundary
  that is not on a whole second carries milliseconds as `10m04s780`.
- **P8 — every number in the manifest is an integer**; times are frames plus integer
  milliseconds. No float is ever formatted, so "fixed number formatting" holds by construction.
- **P9 — the manifest never carries tool output or a path.** A render failure is recorded under
  its reason with a fixed sentence; ffmpeg's text (which holds temporary file names) stays on
  stderr. Files are named by base name only. That is what keeps the manifest byte-identical.
  The same goes for any failure whose message wraps a tool's or a library's error — a tracking
  file that cannot be opened or is not JSON carries the path as typed and the parser's text
  (`shell/tracking.py:129`, `:180`, `:209`): the manifest gets that reason's fixed sentence
  (amendment review F4).
- **P10 — exact ties in the order are broken by the typed text.** Today repeated windows keep the
  order typed (`core/reel.py`, `order_windows`); with a manifest recording the typed text, that
  would make the manifest depend on typing order. After this, any permutation of the same
  `--window` values gives a byte-identical directory.

---

## Phase 6: Clip names, engine-owned files and the manifest as pure functions

**Route: `/10x-tdd`.** Numbers and text in, text and plain structures out — no file, no ffmpeg.
Every rule here has small named cases, which is what the project builds test-first.

**This phase is purely additive**, like Phase 2 was: nothing in `shell/reel.py`, `shell/video.py`
or `cli.py` changes, the engine still writes a joined reel when the phase is committed, and the
whole suite stays green. The one behavioural edit is P10's tie-break, which no shipped output can
see yet.

### Overview

Everything Phases 7 and 8 need that can be decided without touching a file: what a clip is called, which
names in a directory belong to the engine, what the manifest says and how it is spelled, and an
order that no longer depends on how the windows were typed.

### Changes Required:

#### 1. The clip's name

**File**: `src/ai_reel_montage/core/manifest.py` (new)

**Intent**: One pure function that names a clip from its number and the frames it holds, so the
name is deterministic, unique within a run, and readable as match time in a directory listing.

**Contract**: `clip_name(number, asked, frames, fps) -> str`, where `number` is the window's
1-based position in match order among the `asked` windows (U1).

- Shape: `<number>_<start>-<end>.mp4`.
- `number` is zero-padded to `max(2, digits of asked)`: `01`..`99` up to 99 windows, `001`.. from
  100, so names sort in match order at any count.
- `<start>` is the time of `start_frame`, `<end>` the time of `start_frame + n_frames` (the
  window's end as typed, when the window sits on the frame grid) — exact `Fraction` arithmetic,
  never `float`.
- A time is `<MM>m<SS>s`: total minutes, at least two digits, not wrapped at 60; seconds two
  digits. When the time is not a whole second, three digits of milliseconds follow, rounded down:
  `<MM>m<SS>s<mmm>`. Each side decides this for itself.
- Uniqueness comes from the number alone: V5's repeated and overlapping windows get the same time
  text and different numbers.
- `asked` below 1, or a `number` outside `1..asked`, raises `ValueError`.

Pinned examples at 50 fps: frames 18 500 + 3 000 as window 1 of 2 -> `01_06m10s-07m10s.mp4`;
55 750 + 3 000 as 2 of 2 -> `02_18m35s-19m35s.mp4`; 30 239 + 500 as 1 of 1 ->
`01_10m04s780-10m14s780.mp4`; 226 500 + 1 500 as 3 of 3 -> `03_75m30s-76m00s.mp4`; window 7 of
120 -> `007_...`.

#### 2. Which files are the engine's

**File**: `src/ai_reel_montage/core/manifest.py`

**Intent**: Give P2 a single, testable definition of "the engine's own files", so that the code
which removes files can never be handed a name the engine would not itself have written.

**Contract**: `MANIFEST_NAME = "manifest.json"` and `is_engine_file(name: str) -> bool`, true for
exactly three kinds of name and nothing else:

- the manifest's name;
- a name that `re.fullmatch` accepts against the clip pattern, with no flags and ASCII digits
  only (`[0-9]`, never `\d`, which also matches other scripts' digits):

  ```
  [0-9]{2,}_[0-9]{2,}m[0-5][0-9]s([0-9]{3})?-[0-9]{2,}m[0-5][0-9]s([0-9]{3})?\.mp4
  ```

- either of the two followed by exactly one `.partial`.

The pattern is deliberately as tight as `clip_name` allows (seconds below 60, the number at least
two digits); it does not check that the end is after the start. Pinned as **rejected**, each one a
way such a pattern is usually too wide: `holiday.mp4`, `01_notes.mp4`, `1_06m10s-07m10s.mp4`,
`01_06m10s-07m10s.mov`, `manifest.json.bak`, a name with a directory separator,
`x01_06m10s-07m10s.mp4` (a prefix), `01_06m10s-07m10s.mp4.bak` (a suffix),
`01_06m10s-07m10s.MP4` and `Manifest.json` (letter case), `01_06m10s-07m10s.mp4` followed by a
newline, a name whose number is written in non-ASCII digits (`٠١_06m10s-07m10s.mp4`),
`01_6m10s-07m10s.mp4` (one-digit minutes), `01_06m75s-07m10s.mp4` (seconds of 75),
`01_06m10s78-07m10s.mp4` (two digits of milliseconds), `01_06m10s_07m10s.mp4` (the wrong
separator), `01_06m10s-07m10s.mp4.partial.partial`, `manifest.json.partial.partial`, and the empty
string. A property test ties the two rules together: every name `clip_name` can produce is an
engine file.

`is_engine_manifest(value: object) -> bool` (P2, amendment review F1): true only for a `dict`
whose `schema_version` is an `int` and not a `bool`, and whose `clips` and `rejected` are both
lists. It is what tells the engine's manifest from somebody else's `manifest.json`; every future
schema version must keep those three keys.

#### 3. The follow summary as data

**File**: `src/ai_reel_montage/core/manifest.py`

**Intent**: The per-window summary is a sentence built in `shell/reel.py` today; the manifest needs
its numbers. Carry the numbers, and derive the sentence from them in one place, so stdout keeps
its pinned wording.

**Contract**: A frozen `FollowSummary` (frames with the ball inside the crop, tracked frames,
fallback frames, crop width in source pixels as minimum, maximum and median) and
`follow_text(summary: FollowSummary | None) -> str` returning exactly today's
`ball inside crop in A/B tracked frames, C frames on fallback, width L-H px (median M)`, or
`centre crop` for `None`.

#### 4. The manifest as a plain structure

**File**: `src/ai_reel_montage/core/manifest.py`

**Intent**: Build what the montage step reads — which clips exist, what each holds, what was
rejected and why — as plain data with a fixed key order and integers only, so that serialising it
cannot introduce anything that varies between runs.

**Contract**: `build_manifest(...)` takes the recording's base name and properties (width, height,
fps, total frames), the tracking file's base name or `None`, and the run's outcomes in match
order — each a number and a `ReelWindow`, with either a `FollowSummary | None` and
`tracking_reached`, or a `FailureReason`, the exception's message and whether that exception
wraps another one. It returns nested `dict` /
`list` / `str` / `int` / `bool` / `None` only (P8), keys in exactly this order:

```json
{
  "schema_version": 1,
  "source": {
    "file": "match.mp4",
    "width": 1920,
    "height": 1080,
    "fps": {"num": 50, "den": 1},
    "total_frames": 297469
  },
  "tracking_file": "full_match_tracks.json",
  "windows_asked": 2,
  "clips": [
    {
      "number": 1,
      "file": "01_06m10s-07m10s.mp4",
      "window": {
        "typed": "6:10-7:10",
        "start_frame": 18500,
        "end_frame": 21500,
        "start_ms": 370000,
        "end_ms": 430000
      },
      "frames": 3000,
      "duration_ms": 60000,
      "fps": {"num": 50, "den": 1},
      "width": 1080,
      "height": 1920,
      "tracking_reached": true,
      "follow": {
        "inside_frames": 2874,
        "tracked_frames": 2874,
        "fallback_frames": 126,
        "crop_width_px": {"min": 486, "max": 607, "median": 540}
      }
    }
  ],
  "rejected": [
    {
      "number": 2,
      "window": {"typed": "18:35-19:35", "start_frame": 55750, "end_frame": 58750,
                 "start_ms": 1115000, "end_ms": 1175000},
      "reason": "render",
      "message": "the render failed or ffmpeg reported problems; the tool's output is on stderr"
    }
  ]
}
```

- `clips` and `rejected` are each in match order; `number` is the same number as in the file name
  and is what links the two lists back to the order asked. `windows_asked` equals
  `len(clips) + len(rejected)`.
- `end_frame` is exclusive. `start_ms` and `end_ms` are integer milliseconds from exact rational
  arithmetic, rounded **down** — the same rounding as the file name's, so the two never disagree
  — and `duration_ms` is `end_ms - start_ms`. At 50 fps they are exact, and the frames are the
  truth at any rate.
- `tracking_file` is `null` without `--tracking`; then `tracking_reached` and `follow` are `null`
  on every clip and the clip is a centre crop. `tracking_reached: false` is V4.
- `width` / `height` of a clip are the engine's output size (`core/framing.py`,
  `OUTPUT_WIDTH` / `OUTPUT_HEIGHT`).
- `reason` is the lower-cased name of the `FailureReason` member. Only the three window-level
  reasons can appear — `tracking_read`, `camera_path`, `render` — because a run-level reason exits
  2 before any manifest exists; `build_manifest` refuses a run-level reason rather than writing it.
- `message` (P9) is decided by one pure function, `manifest_message(reason, message, wrapped)`:
  for `render` always the fixed sentence above, because that exception's text is ffmpeg's and
  holds temporary file names; for `tracking_read` and `camera_path` the exception's own message
  when the engine raised it itself (it is built from frame numbers), and the reason's fixed
  sentence when it wraps another error (`wrapped`, i.e. the exception has a `__cause__`) —
  `the tracking file could not be read; the cause is on stderr` and
  `the camera path could not be built; the cause is on stderr`. stderr always keeps the full
  text.
- Nothing in the structure is a timestamp, a host name, an absolute path or a duration of the run.
  The schema does not state whether a clip has an audio stream: the engine maps the recording's
  first audio stream when there is one and does not probe for it.

#### 5. Order independent of the typing order

**File**: `src/ai_reel_montage/core/reel.py`

**Intent**: Make "any order typed, same output" true for the manifest as well as for the clips
(P10).

**Contract**: `order_windows` sorts by `(start_frame, n_frames, text)`. The module docstring's
"exact ties keep the order they were given in" is rewritten, and
`test_same_start_orders_by_length_and_exact_ties_keep_input_order` (`tests/unit/test_reel.py:47`)
is replaced by a test of the new tie-break. `total_frames` stays — the success line still prints
the frames written across all clips — with its docstring no longer calling the sum "the reel".

#### 6. The manifest's text

**File**: `src/ai_reel_montage/shell/manifest.py` (new)

**Intent**: One function owns the spelling of the manifest, so byte identity is a property of a
text function with a golden test rather than of whatever a writer happens to do.

**Contract**: `manifest_text(manifest) -> str`: JSON with two-space indentation, keys in the order
given (never sorted), non-ASCII characters written as themselves (the recording's file name has
them), `\n` line ends, exactly one trailing newline, NaN and infinity refused. It is the only place
that imports `json` for this; `core/` does not.

### Success Criteria:

#### Automated Verification:

- Unit tests pass: `uv run pytest -m "not integration"`
- Type checking passes: `uv run mypy`
- Linting passes: `uv run ruff check`
- Formatting is clean: `uv run ruff format --check src tests`
- `core/` imports none of `subprocess`, `os`, `pathlib`, `json`, `ijson`, `time`, `random`, `shell`, `cli`
- `clip_name` gives the five pinned examples, among them `01_06m10s-07m10s.mp4` and `01_10m04s780-10m14s780.mp4`
- The number counts among the windows asked and is padded to at least two digits, three from 100 windows; a number outside `1..asked` is a `ValueError`
- Two spellings of one window give the same name, and a repeated window gets two names that differ only in the number
- `is_engine_file` accepts every name `clip_name` produces, the manifest and their `.partial` files, and rejects every name on change 2's rejected list — among them a prefixed and a suffixed clip name, `.MP4`, a trailing newline, non-ASCII digits, seconds of 75 and a doubled `.partial`
- `build_manifest` returns the documented keys in the documented order, clips and rejected windows in match order, no `float` anywhere in the structure, milliseconds rounded down and `duration_ms` equal to `end_ms - start_ms`
- A render failure's manifest message is the fixed sentence even when the exception text holds a path and a pointer address; a tracking failure that wraps another error gets its fixed sentence and one the engine raised keeps its own message; a run-level reason is refused
- `manifest_text` of the same structure is the same text, matches a golden string in which `windows_asked` equals the clips plus the rejected windows, and ends in exactly one newline
- Every permutation of the same windows resolves to the same order, including a window repeated in two spellings
- `follow_text` returns today's summary sentence and `centre crop`
- The phase is additive: `shell/reel.py`, `shell/video.py` and `cli.py` are unchanged and `REEL_REQUIRE_SOURCE=1 uv run pytest` passes
- `is_engine_manifest` accepts a manifest `build_manifest` returns and rejects a list, a `dict` without `clips` or `rejected`, and one whose `schema_version` is a string or a `bool`

---

## Phase 7: The output directory's two file operations

**Route: `/10x-implement`.** Files on disk, so by the chain's rule not a `/10x-tdd` phase. But
nothing here needs ffmpeg or the recording: every rule is asserted in `tmp_path`, and the tests
are written with the functions, not after the flip.

**This phase is additive**, like Phase 6: nothing calls these functions yet, `shell/reel.py`,
`shell/video.py` and `cli.py` do not change, and the engine still writes a joined reel when the
phase is committed. It was cut out of the flip by the review of the amendment (F6), so that the
only code in the engine that deletes files gets a commit and a diff of its own.

### Overview

Two operations on the output directory — removing the engine's own files before a run and writing
the manifest after it — and the one question the first of them has to ask before it removes a
`manifest.json`: is this one ours.

### Changes Required:

#### 1. Removing the engine's own files

**File**: `src/ai_reel_montage/shell/manifest.py`

**Intent**: The only code that deletes anything, in one small place where "the engine's own files
and nothing else" (P2) can be read and tested, and where a removal can never leave an old
manifest beside new clips (P4).

**Contract**: `clear_engine_files(directory, protected)`.

- It looks at the entries of `directory` itself, never below it. A missing directory is nothing
  to do. Every entry is classified with `lstat`: a symbolic link is a link, whatever it points at,
  and nothing here ever follows one.
- The candidates are the entries whose name `is_engine_file` accepts. **Before anything is
  removed** all of them are checked, and each of these raises `VideoError` with the directory
  untouched:
  - a candidate's resolved path equals a resolved `protected` path (the recording, the tracking
    file) — which also catches a link with an engine name that points at one of them;
  - a candidate is neither a regular file nor a symbolic link (a directory or anything else under
    an engine name): the run could not publish under that name, and it is known now rather than
    after the renders;
  - `manifest.json` is a regular file and `foreign_manifest` says it is not the engine's.
- Removal order: `manifest.json`, `manifest.json.partial`, then the rest in sorted name order. A
  symbolic link is unlinked as a link; its target is never removed and never written through
  (ffmpeg's `-y` would otherwise write through a link left under a `.partial` name).
- The first `OSError` — from listing the directory or from a removal — stops the clear and
  becomes a `VideoError`. Nothing is suppressed, unlike the clean-up in `shell/video.py`: a
  manifest that cannot be removed leaves the previous run whole, and a failure later in the list
  leaves a directory without a manifest, which P4 reads as incomplete.

#### 2. Is the manifest ours

**File**: `src/ai_reel_montage/shell/manifest.py`

**Intent**: Read an existing `manifest.json` just far enough to know whether the engine wrote it,
so that somebody else's file of that very common name is refused instead of deleted (P2).

**Contract**: `foreign_manifest(directory) -> bool`. False when `directory / "manifest.json"` does
not exist, when it is a symbolic link (the clear removes the link and never reads it), and when
it is a regular file whose content `is_engine_manifest` accepts. True for a regular file that is
larger than 1 MiB (not read at all — the engine's own manifest is about 600 bytes a window), that
cannot be read, that is not UTF-8 JSON, or that `is_engine_manifest` rejects. It never raises.

#### 3. Writing the manifest

**File**: `src/ai_reel_montage/shell/manifest.py`

**Intent**: The manifest appears whole or not at all, and last (P4).

**Contract**: `write_manifest(directory, text, protected)` creates the directory if needed, writes
`manifest.json.partial` in UTF-8 and renames it over `manifest.json`; it refuses when a protected
path is either of those two files, and removes the partial file on failure. An `OSError` becomes a
`VideoError`.

#### 4. Tests

**File**: `tests/unit/test_shell_manifest.py` (new, or the file Phase 6 made for `manifest_text`)

**Intent**: Every sentence of the three contracts above has a test that goes red when it is
broken; the deleting code is the reason this phase exists.

**Contract**: In `tmp_path`, no ffmpeg, no recording. One test per criterion below. The failing
removal is made by replacing the module's unlink with one that raises for a chosen name, not by
changing permissions (a test run as root would pass by accident). **No test measures wall-clock
time.**

### Success Criteria:

#### Automated Verification:

- Full test suite passes with the source required: `REEL_REQUIRE_SOURCE=1 uv run pytest`
- Type checking passes: `uv run mypy`
- Linting passes: `uv run ruff check`
- Formatting is clean: `uv run ruff format --check src tests`
- `clear_engine_files` removes the manifest, clip-shaped files and their `.partial` files from the directory itself and leaves `notes.txt`, `holiday.mp4` and an engine-named file inside a sub-directory; a missing directory is not an error
- The removal order is the manifest, its partial file, then the rest in sorted name order
- A recording, and a tracking file, under an engine name in the directory — directly or through a link with an engine name — each raise `VideoError` with nothing removed
- A symbolic link named `manifest.json`, and one named as a clip's `.partial`, are removed as links: the target still exists with its bytes unchanged
- A directory named `manifest.json`, and one named as a clip, each raise `VideoError` before anything is removed
- A removal that fails raises `VideoError` at once: when it is the manifest's, every other file is still there
- A `manifest.json` that is not the engine's — not JSON, JSON of another shape, larger than 1 MiB — makes `foreign_manifest` true and `clear_engine_files` raise with nothing removed; the engine's own is false and is removed
- `write_manifest` creates the directory, writes `manifest.json` through `manifest.json.partial`, leaves no partial file after a failed write, turns an `OSError` into a `VideoError`, and refuses a protected path that is either file
- The phase is additive: `shell/reel.py`, `shell/video.py` and `cli.py` are unchanged and nothing in `src` calls the new functions

---

## Phase 8: One clip per window into a directory; the join removed

**Route: `/10x-implement`.** Deleting the join, rewiring the shell and the CLI onto Phase 6's
functions and Phase 7's file operations, and moving existing tests back onto a direct render is
IO work whose proof is a file on disk. The pure rules it relies on were driven out test-first in
Phase 6, and the code that removes files landed with its own tests in Phase 7; this phase adds no
rule of its own to either.

### Overview

The engine stops joining. Each window is rendered straight to its final MP4 with AAC audio, under
the name Phase 6 gives it, into the directory `--output` names; a manifest is written last. The
Matroska/PCM part, the concat list, the join, the temporary parts directory and everything that
only existed for them are deleted, with their tests.

### What is removed, by name

- `src/ai_reel_montage/shell/video.py`: `join_parts`, `_join_command`, `concat_list_text`,
  `_quote_list_path`; the Matroska/PCM profile in `_render_command`; the `Sequence` import if
  nothing else needs it.
- `src/ai_reel_montage/shell/reel.py`: the `tempfile.TemporaryDirectory` of parts,
  `_SAFE_DIRECTORY`, `ReelJoinError`, the `part-NNN.mkv` names, the imports of `re`, `tempfile`,
  `join_parts`.
- `tests/unit/test_reel_parts.py`: the whole file (the four concat-list tests, the join-command
  test, the two `_FakeJoin` tests; its part-command test becomes the clip-command test in
  `tests/unit/test_render_guard.py`).
- `tests/unit/test_shell_reel.py`: `test_parts_are_named_by_position_and_joined_in_order`,
  `test_the_parts_directory_is_gone_after_a_run`,
  `test_the_parts_directory_is_gone_after_a_failed_join`,
  `test_a_parts_directory_with_an_unsafe_path_is_refused_before_any_render`.
- `tests/integration/test_video.py`: `_part`,
  `test_part_is_matroska_with_pcm_audio_and_the_requested_frames`,
  `test_join_of_two_parts_sums_frames_at_a_constant_step`, `test_join_is_byte_identical_twice`,
  `test_join_with_a_wrong_expected_total_leaves_no_output`,
  `test_join_refuses_when_the_recording_is_the_output`.
- `tests/integration/test_reel.py`:
  `test_the_seams_hold_constant_frame_step_and_audio_in_step_with_picture` and its helpers
  `_video_steps`, `_audio`, `_lag`.

### Changes Required:

#### 1. The render writes the finished clip

**File**: `src/ai_reel_montage/shell/video.py`

**Intent**: A window's render is the deliverable again, so it writes MP4 with AAC, as it did until
the join took that profile over.

**Contract**: `render_part` is renamed `render_clip` (its name until Phase 3; "part" would now be
false). `_render_command` ends in `-c:a aac -b:a 128k -bitexact -f mp4` — the profile is recovered
from `git show cf80f01^:src/ai_reel_montage/shell/video.py`, the `part=False` branch of
`_render_command`, with no `part` switch brought back. The video encode, the filter chain, `-ss`,
`-threads 1` and `-bitexact` do not change. `_publishing` and `_count_frames` are untouched: every
clip is rendered to `<name>.partial`, frame-counted once, and renamed into place, and
`_publishing`'s own refusal still fires when the recording is that clip or its partial file. The
module docstring stops mentioning `join_parts`.

#### 2. The run over a directory

**File**: `src/ai_reel_montage/shell/reel.py`

**Intent**: Replace "render parts, join the survivors" with "clear, render each window to its own
file, write the manifest" — keeping the per-window sequence, the failure mapping and the
`check_follow` invariant exactly as they are.

**Contract**: `make_reel` becomes `make_clips(source, info, crop, windows, tracking, directory)`.
Its order is fixed:

1. `clear_engine_files(directory, (source, tracking))` (Phase 7). It is the first thing that
   touches the directory, and nothing before `make_clips` removes anything.
2. For each window in match order, with `number` its 1-based position among **all** the windows
   given: the target is `directory / clip_name(number, len(windows), window.frames, info.fps)`;
   `render_window` renders to it or returns the drop. A dropped window leaves no file and does not
   shift any later number.
3. `build_manifest` from every outcome, `manifest_text`, `write_manifest` — always, also when no
   window survived (P3).

`RenderedPart` becomes `RenderedClip` and carries the number, the window, the path, the
`FollowSummary | None` (no longer a sentence) and `tracking_reached`; `DroppedWindow` gains the
number and `wrapped` — whether the caught exception has a `__cause__`, which `manifest_message`
needs (P9). `_follow` returns the `FollowSummary` instead of formatting it. The result type keeps
`kept`, `dropped` and the total frame count. `ReelJoinError` is replaced one for one by a
`VideoError` subclass for a failed manifest write that carries the windows already dropped, so the
CLI can still report them first (review F8's rule, moved to the step that can now fail last).
`EXCEPTION_REASONS`, `reason_for` and `render_window`'s `try` are unchanged. The module names
`core/reel.py` and `shell/reel.py`, and `ReelWindow`, are kept — historical, like the change id.

#### 3. The CLI's contract

**File**: `src/ai_reel_montage/cli.py`

**Intent**: Say the new contract on the command line, in the messages and in the exit codes,
changing as little of the pinned wording as the new shape allows.

**Contract**:

- `--output PATH` is documented as the directory the clips and `manifest.json` are written into;
  the parser's description stops saying "reel". It is created, parents included, if it does not
  exist — by the first publish, so a run refused at the pre-check creates nothing.
- `_path_problem` gains, after the existing input and tracking checks and before any probe, each
  an exit 2 with one `error: ...` line, checked in this order and worded exactly so:
  - the output's name ends in `.mp4` in any letter case (P6):
    `--output names a directory (one clip per window is written into it), not a file: <path>`;
  - the output exists and is not a directory: `--output exists and is not a directory: <path>`;
  - the recording or the tracking file resolves to a file directly inside the resolved output
    directory under a name `is_engine_file` accepts: `output would overwrite the input` /
    `output would overwrite the tracking file`, the existing wording;
  - the output directory holds a `manifest.json` the engine did not write (`foreign_manifest`,
    P2): `<path>/manifest.json was not written by this tool; move it or choose another --output`.

  The two new looks at the disk go through seams the unit tier replaces, as `_input_exists` is
  today: `_output_is_file` and `foreign_manifest`. The two `partial_path` checks against the
  single output file go.
- **stdout, when at least one clip was written** — one shape for every count, one window included:

  ```
  wrote out/clips: 1000 frames, 20.00 s, 2 of 3 windows
    01_00m10s-00m20s.mp4: 10-20, 500 frames, centre crop
    03_00m50s-01m00s.mp4: 50-60, 500 frames, centre crop
  ```

  The head line is today's multi-window line unchanged (frames and seconds are totals over the
  clips written; `K of N windows` stays, so a caller still reads one number instead of parsing stderr). Each clip line is
  the file name, the window as typed, its frames, then `follow_text` and, for V4,
  `, tracking file does not reach this window` at the very end, as now. The `asked == 1` special
  case of the success line goes; the one for stderr stays.
- **stderr** is unchanged: one `error: window <typed> dropped: <message>` line per dropped window,
  the bare message when only one window was asked. The full exception text goes here, tool output
  included; only the manifest gets the fixed sentence.
- **Exit status**: 2 for anything the pre-check refuses (nothing created, nothing removed); 0 when
  at least one clip and the manifest were written; 1 when every window dropped (stdout empty, the
  manifest written, P3), when the recording cannot be probed, when the directory cannot be
  cleared, or when the manifest cannot be written — in that last case the dropped windows' lines
  come first, then the manifest's line, and the clips already written stay without a manifest,
  which by P4 marks the directory incomplete. After exit 2, and after exit 1 from a failed
  probe, the directory is exactly as it was — a manifest found there belongs to an earlier run.
- The module docstring is rewritten to this contract.

#### 4. Tests

**Files**: `tests/unit/test_render_guard.py`, `tests/unit/test_shell_reel.py`,
`tests/unit/test_cli.py`, `tests/integration/test_video.py`, `tests/integration/test_cli_e2e.py`,
`tests/integration/test_reel.py`

**Intent**: Move every guarantee onto the thing that now carries it, delete what tested the join,
and add the cases the directory and the manifest create.

**Contract**:

- **Unchanged in their assertions** (only `render_part` -> `render_clip` or the fixture's names
  change): all of `tests/unit/test_reel.py` except the tie-break test Phase 6 replaced; all of
  `tests/unit/test_render_guard.py`; in `tests/unit/test_shell_reel.py` the two `check_follow`
  tests, the three exception-mapping tests and `test_each_exception_comes_back_as_its_reason`; in
  `tests/unit/test_cli.py` the usage, probe, missing-file and every exit-2 window test (their
  `shell.joined == []` clauses become "`clear_engine_files` was never called and no manifest was
  written"); in
  `tests/integration/test_video.py` the clip-property tests (9:16 and frame count, audio is AAC
  from 0 and as long as the video, off-grid start, two renders identical, last frames, seek time,
  the scale route, the bar), now calling `render_clip` directly instead of the part-plus-join
  helper `_render`.
- **Back onto the render** (they followed the join in Phase 3; their pre-join form is in
  `git show 3a39255^:tests/integration/test_video.py`):
  `test_failed_render_leaves_existing_output_untouched`,
  `test_source_named_as_the_partial_file_survives`,
  `test_output_under_a_regular_file_raises_video_error`.
- **Assertions change**: the part-command test becomes a clip-command test asserting `aac`,
  `128k`, `mp4` and the video settings as literal values;
  `test_a_rendered_part_carries_its_summary_and_whether_the_track_reaches` (a `FollowSummary`);
  `test_a_dropped_window_is_named_and_the_rest_is_joined` (the survivors keep numbers 01 and 03);
  `test_every_window_dropped_joins_nothing_and_leaves_the_output` (a manifest with no clips, a
  stale engine file gone, a foreign file kept);
  `test_a_failed_join_still_carries_the_windows_already_dropped` and the CLI's two failed-join
  tests (a failed manifest write); `test_valid_invocation_renders_expected_frame_range`,
  `test_several_windows_are_accepted_and_joined_in_match_order`,
  `test_windows_typed_out_of_order_give_the_same_join_as_in_order`,
  `test_a_reel_from_a_subset_exits_0_names_the_dropped_window_and_the_kept_ones` (the exact stdout
  above), `test_a_run_that_loses_every_window_exits_1_and_writes_nothing` (no clip, one manifest);
  the four CLI tests about the output being an input or its partial file (the directory guards);
  every test of `tests/integration/test_cli_e2e.py` and `tests/integration/test_reel.py` (the
  output is a directory; the summary phrases they assert are kept, and an assertion on the start
  of a clip's line, as in `test_a_tracking_file_that_ends_early_keeps_both_windows_and_says_so`,
  changes to the file name). Tests whose names still say "join", "joined" or "reel" are renamed
  with their assertions.
- **Also changed, named here so that none is found by a red run** (amendment review F8):
  `_args`' default `output="out/clip.mp4"` in `tests/unit/test_cli.py` (P6 now refuses it; it
  becomes a directory); `test_success_line_reports_check_and_fallback_counts` (the whole stdout
  of one window is now two lines, the head ending `1 of 1 windows`); the three reach-note tests
  `test_a_window_the_tracking_file_does_not_reach_stays_and_the_summary_says_so`,
  `test_the_summary_says_nothing_about_reach_when_the_track_covers_the_window` and
  `test_the_reach_note_sits_on_the_window_that_lacks_it` (they index stdout lines);
  `test_failed_render_leaves_no_file` in `tests/integration/test_video.py` (back onto
  `render_clip`, assertion unchanged);
  `test_every_window_unreadable_writes_nothing_and_leaves_an_existing_reel` in
  `tests/integration/test_reel.py`, whose meaning inverts under P3 (an earlier run's clip is
  gone, a manifest of rejections is written) and which is renamed to say so.
- **The unit tier keeps off the disk where it did**: `tests/unit/test_cli.py`'s `Shell` fake loses
  `join` and gains the directory seam (`clear_engine_files`, `write_manifest`), recording every
  call to the clear and the manifest text, and replaces `_output_is_file` and `foreign_manifest`; `tests/unit/test_shell_reel.py` already works in `tmp_path` and exercises the two
  real functions there.
- **New, unit**: a dropped middle window leaves `01_` and `03_` and no `02_`; the manifest is
  removed before the first render and written after the last (the order recorded by the fakes); a
  stale engine clip from another run is removed and `notes.txt` and `holiday.mp4` are not; a
  recording, and a tracking file, sitting in the output directory under an engine name are each
  refused before anything is removed and survive, at the CLI (exit 2) and in the shell
  (`VideoError`); an `--output` that is a file, and one ending in `.mp4`, exit 2 without probing,
  each with its message asserted whole; a foreign `manifest.json` exits 2 the same way; **every**
  exit-2 test — the path refusals, the malformed, reversed and out-of-range windows, the unusable
  crop — and the probe-failure test assert that the clear was never called (amendment review
  F3); a tracking failure that wraps another error reaches the manifest as the fixed sentence
  while stderr keeps the full text.
- **New, integration** (2 s windows, `REEL_REQUIRE_SOURCE=1`): three windows typed out of order
  give exactly `01_`, `02_`, `03_` and `manifest.json`; a second run and a shuffled command give a
  byte-identical directory (every clip and the manifest); the middle window's clip is
  byte-identical to the same window rendered alone into another directory, where it is `01_`; on
  the damaged recording the two surviving clips are byte-identical to those of a run that never
  asked for the third, there is no `03_` file and the manifest rejects number 3 as `render`; that
  run twice gives byte-identical manifests holding no absolute path; every window unreadable
  gives exit 1, no clip and a manifest of rejections; the tracking defect rejects the tail (`C`
  and `D`) as `tracking_read`; V4 on the truncated real tracking file keeps both clips, says so on
  stdout and writes `tracking_reached: false` for both; a directory holding a finished run, then
  a run into it with one out-of-range window among good ones, exits 2 and leaves every file's
  hash unchanged; a tracking file that is not JSON rejects every window as `tracking_read`, and
  the manifest holds neither that file's path nor the parser's text.
- **No test measures wall-clock time** (review F1).

#### 5. The README and the package description

**Files**: `README.md`, `pyproject.toml`

**Intent**: Document clips, not a reel.

**Contract**: The opening line and the Usage section describe the output directory, the naming
rule with its examples, `manifest.json` with its fields, that one directory holds one run and the
engine's own files in it are replaced (P2) while other files are never touched, that an absent
manifest means an incomplete run (P4), the exit codes as in change 3, that `--output file.mp4` is
refused, that clips are trimmed exactly to the window (U3) and carry the match's sound (U4), and
that a stream-copy join of the clips leaves a ~30 ms hole in the sound at each seam, so the montage
step should decode them. "joined with hard cuts", "one window is a reel of one" and the join's
part of the exit-1 paragraph go. The "Following the ball" section is unchanged apart from its
example's `--output`. The exit-status section also says that after exit 2, or exit 1 from a
failed probe, the directory is untouched and any manifest in it belongs to an earlier run; that a
`manifest.json` the engine did not write refuses the run; and that one window prints the same
two-line shape as several. `pyproject.toml`'s `description` stops saying "one vertical 9:16
reel".

### Success Criteria:

#### Automated Verification:

- Full test suite passes with the source required: `REEL_REQUIRE_SOURCE=1 uv run pytest`
- Type checking passes: `uv run mypy`
- Linting passes: `uv run ruff check`
- Formatting is clean: `uv run ruff format --check src tests`
- The join is gone: `grep -rnE "_join|join_|joined|concat_list_text|make_reel|ReelResult|ReelJoinError|_SAFE_DIRECTORY|render_part|RenderedPart|matroska|pcm_s16le" src tests` finds nothing and `tests/unit/test_reel_parts.py` does not exist
- A clip is MP4 holding H.264 at 1080x1920 and AAC audio that starts at 0 and is as long as the video, with the frame count its window asks for
- Three windows typed out of order give exactly `01_`, `02_`, `03_` clips in match order plus `manifest.json`
- A second run and a shuffled command give a byte-identical directory: every clip and the manifest
- A clip from a three-window run is byte-identical to the same window rendered alone
- A window that fails to render leaves the other clips' bytes and names unchanged, no file under its own name, its number unused, and a `render` entry in the manifest; exit 0 and `2 of 3 windows`
- The manifest of a run with a rejected window is byte-identical on a second run and holds no absolute path; a tracking file that is not JSON rejects its windows with the fixed sentence, and that manifest holds neither the file's path nor the parser's text
- A run that loses every window exits 1, writes no clip and writes a manifest listing every window as rejected
- A run into a directory holding another run's clips leaves exactly its own clips and manifest plus the files that are not the engine's; the old manifest is removed before the first render and the new one written after the last
- An `--output` that is a file or ends in `.mp4`, a `manifest.json` the engine did not write, and a recording or tracking file under an engine name in the output directory, each exit 2 with its exact message; every exit-2 refusal and a failed probe leave a directory holding a finished run byte for byte as it was, the clear never called
- V4 holds on real records (both clips written, said on stdout, `tracking_reached` false in the manifest) and a tracking defect rejects the tail as `tracking_read`
- The `check_follow` tests and the exception-mapping tests pass with their assertions unchanged
- No test measures wall-clock time: `grep -rnE "perf_counter|monotonic|time\.time" tests` finds nothing
- The README and `cli.py`'s docstring describe the directory, the names, the manifest and the exit codes: `grep -nE "reel\.mp4|joined with|one window is a reel" README.md` and `grep -n "9:16 reel" pyproject.toml` find nothing, and `grep -c "manifest.json" README.md src/ai_reel_montage/cli.py` is above zero for both files

#### Manual Verification:

- The clip of window 06:10-07:10 plays in a normal player: vertical, no bars, cut at the window's boundaries, with the match's sound
- The clip of window 18:35-19:35 plays the same way
- `manifest.json` of that run, read by the user: both clips in match order with their file names, windows and lengths, and it is what the montage step needs
- That run's wall-clock is in minutes, timed by hand (it replaces 5.16; no test carries a time)

**Implementation Note**: The manual run is
`uv run ai-reel-montage --input <recording> --tracking <full_match_tracks.json> --window 18:35-19:35 --window 6:10-7:10 --output out/s05-eval-clips`,
typed out of order on purpose; it should write `01_06m10s-07m10s.mp4`, `02_18m35s-19m35s.mp4` and
`manifest.json`. After the automated verification passes, pause for the user to confirm the manual
rows. Whether the clips are worth posting is **not** asked here — that is S-06.

---

## Testing Strategy

### Unit Tests:

- Ordering: out-of-order input, exact duplicates, overlapping and touching windows, a single window.
- The reel's frame total, including with overlaps.
- The drop decision: every reason classified, none left over.
- The concat list text: one `file` and one `duration` per part, durations from frame counts, exact
  decimals, quoting of part paths.
- The join command: video copied, audio encoded once, `-bitexact`, `-v error`, `-safe 0`.
- The CLI contract: several windows, order independence, the three exit codes, the stdout and stderr
  lines including the kept-against-asked count, the tracking-coverage statement.
- The per-window sequence: a geometry failing `check_follow` never reaches the render; every
  exception the shell catches maps to a failure reason.

### Integration Tests:

- A part renders as Matroska with PCM audio at the right frame count.
- A join of two parts: summed frames, constant step; a join that does not add up leaves no file.
- The three-window reel on the recording: match order, summed frames, byte identity on a re-run,
  seam assertions.
- One unreadable window among three (a render failure under the third): a two-window reel, the
  dropped one named, exit 0 — and that reel byte-identical to the one built from those two windows
  named alone.
- A tracking defect after the second window: the tail drops, not one window.
- Every window unreadable: no file, an existing output untouched, exit 1.

### Manual Testing Steps:

1. Render a three-window reel from the recording with the windows typed out of order.
2. Play it: vertical, no bars, three windows in match time order, hard cuts.
3. Render the two evaluation windows as one reel and keep it for S-06.

### After the amendment (Phases 6, 7 and 8)

Unit: the clip-name rule and its examples; the engine-file predicate against names the engine
writes and names it must never touch; the manifest structure (key order, integers only, match
order, the reason ids, the fixed render message) and its text; order independence including
repeated windows typed in two spellings; the directory transaction with ffmpeg faked (numbers
survive a drop, stale engine files go, foreign files stay, the manifest is removed first and
written last, a recording or tracking file under an engine name is refused); the two file
operations themselves in a temporary directory (links, non-files, a removal that fails, a
`manifest.json` that is not the engine's); the CLI contract for a directory, every refusal
asserting that nothing was cleared. Integration, on bounded windows of the recording: one MP4/AAC clip per window; the
directory byte-identical on a second run and under a shuffled command; a clip from a three-window
run byte-identical to the same window rendered alone; a dropped window changing neither the bytes
nor the names of the others; the manifest byte-identical twice with a rejected window in it; V4 on
real records, now also in the manifest. Gone with the join: the concat list, the join command, the
seam, the parts directory. **No wall-clock assertion anywhere in the suite** (review F1).

## Performance Considerations

Research measured a 150 s five-window reel at about 222 s on the hybrid route — 1.5 times the reel's
own duration, inside the PRD's "minutes, not hours" with a wide margin. The join adds 5.2-5.6 s and
141 MB of intermediate parts for that reel; the process's own peak memory stays at one render's
0.53 GB because the windows run one at a time. The parts are a separate matter: they are written to
the system temporary directory, and where that is memory-backed they count against RAM as well (see
"Measured after implementation" below).

**The render is linear in the reel's duration and the tracking read is not.** Measured at both
lengths, rendering costs the same 1.58 s per second of material for a 10 s window as for a 60 s one,
with a per-window fixed cost that research put within the noise and the implementation review
later measured at well under a second (below) — so how the reel is split between windows barely
changes the render total. Each window, however, costs one tracking read, whose price is the window's
position in the match (about 0.13 s per match minute) and **not** its length: a 15 s moment in the
80th minute reads exactly as slowly as a 60 s one there. The cost model is therefore
`1.6 × reel seconds` + `0.13 × the sum of the moments' match minutes` + a few seconds for the join.

This matters because the windows used in development are not the shape of the product. The research
numbers were taken on 60 s windows, where the reads are about 10% of the run; the product's real
shape is closer to four 15 s moments in a reel of about 90 s. For four moments spread across the
match that is roughly 95 s of rendering against 24 s of reads — about two minutes in total, and the
reads are now **20%** of it rather than 10%, because the rendering shrank and the reads did not.
Five short moments in the last quarter of a match push the reads towards a third of the run. The
guardrail holds comfortably at every one of these shapes, so this changes nothing in the plan; it
changes what the recorded lever is worth. Even then, one pass serving every window (13.1 s against
the sum of the separate reads) saves tens of seconds on a run of minutes — still not work for this
slice, but worth re-reading with these proportions rather than the 10% figure.

Short windows do not weaken what is inside them: the reader already pulls 10 s of track beyond each
side of a window (`context_frames`, sized to the lowest filter cutoff), so a 15 s window is smoothed
with real context at both edges rather than off its own 15 s of signal, and since the S-04 review the
zoom baseline is a constant of the recording — the same action cut at 10 s and at 60 s differs by at
most 3 px in width.

### Measured after implementation (implementation review, 2026-12-13)

Criterion 5.11 (the short three-window reel in under three times its own duration) was not met and
is withdrawn. What the review measured on the real recording, same windows as research:

| Stage | Research | Review session |
| --- | --- | --- |
| Part render, 10 s window at 6:26 | 15-16 s (1.5-1.6 s/s) | 22.2 s (2.2 s/s) |
| Part render at 1 / 2 / 5 / 10 s | — | 2.7 / 5.2 / 11.9 / 22.2 s: slope about 2.15 s/s, intercept about 0.8 s |
| Tracking read at 6.2-6.4 min | 0.89 s | 1.2-1.3 s |
| Tracking read at 50 min | 0.12-0.14 s per match minute | 7.7 s (0.155 s per match minute) |
| Frame count (`ffprobe -count_frames`) of a 5 s part / of a 10 s reel | — | 1.4-1.8 s / 3.06 s |
| Packet count (`ffprobe -count_packets`) of the same 10 s reel | — | 0.07 s |
| The join's own ffmpeg run, 10 s reel | — | 0.5 s |
| Short three-window reel (3 x 2 s) | — | 22-25 s (3.7-4.1x) |
| Evaluation reel (2 x 60 s) | about 210 s predicted | 299 s |

- **The fixed cost of a window is about 0.8 s of render overhead plus its tracking read.** It is
  not a multi-second seek; that explanation did not reproduce and is removed from this plan.
- **Every stage came out slower than in research by the same factor, 1.39-1.46** — the read (pure
  Python), the render and the whole evaluation reel. The review session's machine was on the
  `power-saver` profile (`scaling_governor = powersave`). That the profile is the cause is an
  **inference from the uniform factor, not a measurement**: the profile research ran under was not
  recorded and the profile was not switched to check. One re-run of the short reel on another
  profile would settle it.
- **The cost model above misses one thing that is the model's own fault: the reel is decoded twice
  to count frames.** `_publishing` counts every part and then counts the joined reel again, about
  0.3 s per reel-second per pass at the review's pace. Research's "join 5.2-5.6 s" did not include
  the second pass.

The corrected model, which fits both the short reel and the evaluation reel:
`speed x (1.8 x reel seconds + 0.12 x the sum of the moments' match minutes + 0.6 x windows)`, with
`speed` = 1.0 at research's pace and about 1.4 in the review session. That gives the short reel
2.5x at research's pace (the 3x bound had a margin of about 15%) and 3.5x in the review session;
four 15 s moments spread over the match about 2.2 min and 3.1 min; the two evaluation windows 3.7
and 5 min. **The product guardrail — minutes, not hours — holds at every one of these.** What does
not hold is a wall-clock ratio as an automated assertion: it passes or fails on the power profile
and on whatever else the machine is doing, so the suite carries none, and the guardrail stays with
the hand-timed render of criterion 5.16.

Two levers are recorded here, next to the single-pass tracking read, and not pulled:

- **Count packets, not frames, for the joined reel.** The join copies the video stream from parts
  that were each already decode-counted, so a packet count proves the same thing — that the join
  neither lost nor duplicated a picture — at 0.07 s against 3.06 s for a 10 s reel. The second
  decode pass is about 10% of a run (roughly 35 s of the 299 s evaluation reel). If taken: a count
  strategy on `_publishing`, packets for the join, frames for the parts.
- **Where the parts live.** They go to the system temporary directory, which on the development
  machine is `tmpfs` (memory-backed). Parts measured 10.2 MB per 10 s, so the evaluation reel holds
  about 120 MB of intermediates in RAM and a 150 s reel about 150 MB, on top of the render's own
  0.53 GB; a killed run (`SIGKILL`) leaves `reel-parts-*` there until reboot. Harmless at every
  shape in scope. Moving the parts beside the output (`dir=output.parent`) would subject the user's
  own output path to the concat list's character rule, so it is a design change, not a one-liner.

### After the amendment (2026-12-13): what leaves the cost model

Removing the join removes three costs outright, each measured above: the join's own ffmpeg run
(0.5 s for a 10 s reel), **the second frame-count pass over the whole reel** (about 0.3 s per
reel-second, roughly 35 s of the 299 s evaluation run - the part of F1's gap that was the model's
own fault), and the Matroska/PCM intermediates (about 1 MB per reel-second, in RAM where the
system temporary directory is `tmpfs`, and left behind by a killed run). What stays per window is
exactly what a single clip always cost: one tracking read, one render, one frame count of that
clip. Peak memory is one render's 0.53 GB again, with nothing beside it.

Both levers recorded above are moot and are withdrawn rather than pulled: there is no joined file
to count by packets, and no parts to place. The single-pass tracking read is the one lever left,
unchanged in what it is worth.

The model becomes `speed x (1.5 x clip seconds + 0.12 x the sum of the windows' match minutes +
0.6 x windows)` - the old one less one counting pass. **That is arithmetic on the review's figures,
not a measurement**: the evaluation run should fall from 299 s to about 260 s on the review
session's machine, and Phase 8's hand-timed row (8.22) is where it is checked. Measured in the
planning session, to confirm the route rather than the model: a 2 s centre-crop window rendered
straight to MP4/AAC with the profile Phase 8 restores took 4.2 s, its frame count 0.8 s, and two
renders into different directories were byte-identical
(`sha256 ea019956...`, video 100 frames from 0.000 s, AAC from 0.000 s for 2.000 s).

The README's Usage section describes one joined reel and is rewritten in Phase 8.

## Amendments from the implementation review (2026-12-13)

Contracts that changed in triage, so that this plan stays the description of the code:

- **Every run-level refusal is a `RunRefused` raised in `core/reel.py`, the unusable crop
  included** (F4). `resolve_crop` wraps `FramingError` as `RunRefused(UNUSABLE_CROP, ...)` in the
  pre-check, before the ranges; `make_reel` takes the `CropBox` and no longer raises a run-level
  error. The CLI has one `except RunRefused`; its `refuses_run` check is an assertion, not the
  decision. The exit status for an unusable crop is still 2.
- **A refusal names the window as the user typed it** (F3): `invalid window '<typed>': ...` (a bad
  time now names its window too), `window <typed> is empty or reversed: it must cover at least one
  frame`, `window <typed> is outside the recording (<length> s)`.
- **`_render_command` builds the part and nothing else** (F5); the `part` switch and with it the
  retired MP4/AAC render profile are gone.
- **A failed join still reports the windows already dropped** (F8): `make_reel` raises
  `ReelJoinError` (a `VideoError`) carrying them, and the CLI prints one line per dropped window,
  then the join's line, exit 1.
- **`track_reaches` is pinned at its boundary and on real records** (F9), and the join's
  silent-stderr rule, its list-file clean-up and the parts-directory guard each have a test that
  goes red when broken (F2).

## Migration Notes

The single-window invocation keeps working and keeps its exit codes, but its output bytes change:
it now goes through a part and the join rather than rendering MP4 directly. No test pins a hash and
the stream profile is unchanged, so nothing downstream breaks; clips rendered before this slice are
simply not byte-comparable with clips rendered after it.

**After the amendment (Phase 8) the command line's contract changes, on purpose:**

- `--output` names a **directory**, for every count of windows including one. A call written as
  `--output out/clip.mp4` is refused with exit 2 and a message saying so, rather than quietly
  creating a directory called `clip.mp4`; a path that exists as a file is refused the same way.
- The output is N files named by the engine plus `manifest.json`, not the one file the caller
  named. A script that read the file at `--output` must read the manifest instead.
- A run that gets past the pre-check **replaces the engine's own files in that directory** (those
  with a clip's name shape, and the manifest), including when every window then drops. This
  replaces V3's "an existing output file is left untouched", which described a single file.
- **One window prints the same two-line shape as several**: a head line ending `1 of 1 windows`
  and one line for the clip. A script that parsed the old single line must change.
- An output directory that already holds a `manifest.json` the engine did not write is refused
  with exit 2; the engine never removes or overwrites such a file.
- Clips are MP4 with AAC again, each with its own AAC start-up packet. They are meant to be
  decoded by the montage step; a stream-copy join of them reintroduces the measured ~30 ms hole in
  the sound at every seam (research finding 4), and the README says so.

## References

- Amendment sources: `context/foundation/roadmap.md` (S-05, "Revised 2026-12-13"; Open Roadmap
  Questions 9 and 10), `context/foundation/prd.md` (FR-004, FR-006 withdrawn, FR-007, FR-008, US-01)
- The MP4/AAC render profile to restore: `git show cf80f01^:src/ai_reel_montage/shell/video.py`
  (`_render_command`, the `part=False` branch); the pre-join tests of that render:
  `git show 3a39255^:tests/integration/test_video.py`

- Research: `context/changes/multi-window-reel/research.md`
- Change identity and constraints: `context/changes/multi-window-reel/change.md`
- Roadmap item and evaluation set: `context/foundation/roadmap.md` (S-05, `## Evaluation set`)
- F5 and F4, carried from the S-02 review:
  `context/archive/2026-11-21-ball-following-crop/follow-ups/review-fixes.md`
- The `sendcmd` render route this slice builds on: `context/archive/2026-12-03-adaptive-zoom/plan.md`
- `src/ai_reel_montage/cli.py:94`, `:100-131`, `:155-179` — the single window, `_follow`, the exit codes
- `src/ai_reel_montage/shell/video.py:49-61`, `:135-163`, `:251-276` — silent stderr, publish, render
- `src/ai_reel_montage/core/window.py:41-45`, `:90-101` — `FrameRange`, window validation
- `src/ai_reel_montage/shell/tracking.py:132-172` — the streaming read that stops early
- `tests/integration/test_cli_e2e.py:51-60`, `tests/integration/test_video.py:142` — the pinned behaviours

## Progress

> Convention: `- [ ]` pending, `- [x]` done. Append ` — <commit sha>` when a step lands. Do not rename step titles. See `references/progress-format.md`.

### Phase 1: Core — window order, the reel's frame total, and the drop decision

#### Automated

- [x] 1.1 Unit tests pass: `uv run pytest -m "not integration"` — f3d12a4
- [x] 1.2 Type checking passes: `uv run mypy` — f3d12a4
- [x] 1.3 Linting passes: `uv run ruff check` — f3d12a4
- [x] 1.4 Formatting is clean: `uv run ruff format --check src tests` — f3d12a4
- [x] 1.5 `core/` imports none of `subprocess`, `os`, `pathlib`, `json`, `ijson`, `time`, `random` — f3d12a4
- [x] 1.6 Windows given out of order come back in match order, and a shuffled input gives the same sequence as a sorted one — f3d12a4
- [x] 1.7 Overlapping, touching and repeated windows all survive the ordering unchanged in count — f3d12a4
- [x] 1.8 The reel's frame total equals the sum of its windows' frames, including when windows overlap — f3d12a4
- [x] 1.9 The predicate classifies every member of the enumeration, and the run-level set is exactly V1's: a malformed window, a reversed or empty window, a window outside the recording, an unusable crop — f3d12a4

### Phase 2: Shell — the part format and the concat join

#### Automated

- [x] 2.1 Unit tests pass: `uv run pytest -m "not integration"` — 34226c0
- [x] 2.2 Type checking passes: `uv run mypy` — 34226c0
- [x] 2.3 Linting passes: `uv run ruff check` — 34226c0
- [x] 2.4 Formatting is clean: `uv run ruff format --check src tests` — 34226c0
- [x] 2.5 The concat list text carries one `file` line and one `duration` per part, and the durations come from the frame counts, not from the files — 34226c0
- [x] 2.6 The join command copies the video stream and encodes audio exactly once — 34226c0
- [x] 2.7 Full test suite passes with the source required: `REEL_REQUIRE_SOURCE=1 uv run pytest` — 34226c0
- [x] 2.8 A part renders as Matroska with PCM audio and the frame count the window asks for, counted with `_count_frames` (ffprobe `-count_frames`) and not with `probe_source`, which reads `nb_frames` — a field Matroska does not reliably carry — 34226c0
- [x] 2.9 A join of two parts yields their frame totals summed, at a constant frame step — 34226c0
- [x] 2.10 A join whose parts do not add up to the expected total leaves no output file — 34226c0
- [x] 2.11 The join refuses to run when the recording is the output or its partial file — 34226c0
- [x] 2.12 The phase is additive: `cli.py`, `tests/unit/test_cli.py` and `tests/unit/test_render_guard.py` are unchanged and `render_clip` still works — 34226c0

### Phase 3: F5 — the per-window sequence leaves the CLI, and the reel is orchestrated

#### Automated

- [x] 3.1 Full test suite passes with the source required: `REEL_REQUIRE_SOURCE=1 uv run pytest` — 3a39255
- [x] 3.2 Type checking passes: `uv run mypy` — 3a39255
- [x] 3.3 Linting passes: `uv run ruff check` — 3a39255
- [x] 3.4 Formatting is clean: `uv run ruff format --check src tests` — 3a39255
- [x] 3.5 `cli.py` holds no montage logic: no tracking read, no camera path, no geometry, no render call — 3a39255
- [x] 3.6 `test_render_is_never_reached_when_check_follow_fails` passes: a geometry failing `check_follow` never reaches the render and comes back as a camera-path drop, and in the passing case the render receives the geometry object the check was given — 3a39255
- [x] 3.7 Every exception class caught in `shell/reel.py` maps to a failure reason; one added without a reason fails the test — 3a39255
- [x] 3.8 `render_clip` no longer exists and nothing imports it; its guarantees are pinned against `render_part` and the join — 3a39255
- [x] 3.9 `core/` imports neither `shell` nor `cli` — 3a39255
- [x] 3.10 The temporary parts directory does not exist after a run, whether it succeeded or failed — 3a39255
- [x] 3.11 A run where every window drops writes no file and leaves an existing output untouched — 3a39255

### Phase 4: The CLI contract — several windows, exit codes, messages

#### Automated

- [x] 4.1 Unit tests pass: `uv run pytest -m "not integration"` — f5e958f
- [x] 4.2 Type checking passes: `uv run mypy` — f5e958f
- [x] 4.3 Linting passes: `uv run ruff check` — f5e958f
- [x] 4.4 Formatting is clean: `uv run ruff format --check src tests` — f5e958f
- [x] 4.5 Several `--window` values are accepted and a single one still works unchanged — f5e958f
- [x] 4.6 Windows typed out of order produce the same reel as windows typed in order — f5e958f
- [x] 4.7 A malformed window among valid ones exits 2 and renders nothing — f5e958f
- [x] 4.8 A window outside the recording among valid ones exits 2 and renders nothing — f5e958f
- [x] 4.9 A reel built from a subset exits 0, names the dropped window on stderr and the kept windows on stdout in order, and states the kept count against the asked count (`2 of 3 windows`) — f5e958f
- [x] 4.10 A run that loses every window exits 1 and writes no file — f5e958f
- [x] 4.11 The summary says so when the tracking file does not reach a window, and says nothing new when it does — f5e958f
- [x] 4.12 `tests/integration/test_cli_e2e.py:51-60` still passes unchanged: a window inside a run without a ball still renders — f5e958f
- [x] 4.13 `cli.py`'s module docstring describes the exit-0 run that prints `error: ...` lines for dropped windows — f5e958f

### Phase 5: The reel on real material — three windows, determinism, seam, a dropped window

#### Automated

- [x] 5.1 Full test suite passes with the source required: `REEL_REQUIRE_SOURCE=1 uv run pytest` — 7a4ca81
- [x] 5.2 Type checking passes: `uv run mypy` — 7a4ca81
- [x] 5.3 Linting passes: `uv run ruff check` — 7a4ca81
- [x] 5.4 Formatting is clean: `uv run ruff format --check src tests` — 7a4ca81
- [x] 5.5 A three-window reel renders, with the frame count equal to the sum of its windows — 7a4ca81
- [x] 5.6 Two runs of the same three-window command give byte-identical output — 7a4ca81
- [x] 5.7 The seam holds: constant frame step across the whole reel and each window's audio starting on its first video frame — 7a4ca81
- [x] 5.8 A three-window run whose third window fails to render writes a two-window reel and names the dropped one — 7a4ca81
- [x] 5.9 A tracking record removed after the second window drops the tail, not one window, and the reel holds what is left — 7a4ca81
- [x] 5.10 The two-window reel that falls out of that run is byte-identical to the reel of those same two windows named alone — 7a4ca81
- [x] 5.11 The short three-window reel renders in under three times its own duration — WITHDRAWN (impl-review F1, cf80f01), not met: measured 3.7-4.1x (22-25 s for a 6 s reel). A wall-clock ratio on a 6 s reel measures the machine's power profile, not the code, so the assertion and `RENDER_TIME_FACTOR` are removed from the suite; the guardrail is covered by the hand-timed 5.16. Measurements and the corrected cost model: `## Performance Considerations`, "Measured after implementation"
- [x] 5.12 No test reads `transfer-*/` outside the integration tier — 7a4ca81

#### Manual

- [ ] 5.13 The three-window reel plays end to end in a normal player, vertical, with no bars — SUPERSEDED 2026-12-13 by 8.19-8.22 (the engine no longer writes a reel); never ticked
- [ ] 5.14 The windows appear in match order and each is trimmed to its boundaries — SUPERSEDED 2026-12-13 by 8.19-8.22 (the engine no longer writes a reel); never ticked
- [ ] 5.15 The cuts are hard and the picture does not glitch at a seam — SUPERSEDED 2026-12-13 by 8.19-8.22 (the engine no longer writes a reel); never ticked
- [ ] 5.16 The reel from the two evaluation windows is what S-06 will be given, and its wall-clock is in minutes — timed by hand on this one render, because at 60 s a window it costs about three and a half minutes and `CLAUDE.md` runs the automated suite before every commit. Rendered to `out/s05-eval-reel.mp4`: 299 s wall for 120 s of reel (2.5x), seam at 60.00 s; left unticked for the user — SUPERSEDED 2026-12-13 by 8.19-8.22 (the engine no longer writes a reel); never ticked

### Phase 6: Clip names, engine-owned files and the manifest as pure functions

#### Automated

- [ ] 6.1 Unit tests pass: `uv run pytest -m "not integration"`
- [ ] 6.2 Type checking passes: `uv run mypy`
- [ ] 6.3 Linting passes: `uv run ruff check`
- [ ] 6.4 Formatting is clean: `uv run ruff format --check src tests`
- [ ] 6.5 `core/` imports none of `subprocess`, `os`, `pathlib`, `json`, `ijson`, `time`, `random`, `shell`, `cli`
- [ ] 6.6 `clip_name` gives the five pinned examples, among them `01_06m10s-07m10s.mp4` and `01_10m04s780-10m14s780.mp4`
- [ ] 6.7 The number counts among the windows asked and is padded to at least two digits, three from 100 windows; a number outside `1..asked` is a `ValueError`
- [ ] 6.8 Two spellings of one window give the same name, and a repeated window gets two names that differ only in the number
- [ ] 6.9 `is_engine_file` accepts every name `clip_name` produces, the manifest and their `.partial` files, and rejects every name on change 2's rejected list — among them a prefixed and a suffixed clip name, `.MP4`, a trailing newline, non-ASCII digits, seconds of 75 and a doubled `.partial`
- [ ] 6.10 `build_manifest` returns the documented keys in the documented order, clips and rejected windows in match order, no `float` anywhere in the structure, milliseconds rounded down and `duration_ms` equal to `end_ms - start_ms`
- [ ] 6.11 A render failure's manifest message is the fixed sentence even when the exception text holds a path and a pointer address; a tracking failure that wraps another error gets its fixed sentence and one the engine raised keeps its own message; a run-level reason is refused
- [ ] 6.12 `manifest_text` of the same structure is the same text, matches a golden string in which `windows_asked` equals the clips plus the rejected windows, and ends in exactly one newline
- [ ] 6.13 Every permutation of the same windows resolves to the same order, including a window repeated in two spellings
- [ ] 6.14 `follow_text` returns today's summary sentence and `centre crop`
- [ ] 6.15 The phase is additive: `shell/reel.py`, `shell/video.py` and `cli.py` are unchanged and `REEL_REQUIRE_SOURCE=1 uv run pytest` passes
- [ ] 6.16 `is_engine_manifest` accepts a manifest `build_manifest` returns and rejects a list, a `dict` without `clips` or `rejected`, and one whose `schema_version` is a string or a `bool`

### Phase 7: The output directory's two file operations

#### Automated

- [ ] 7.1 Full test suite passes with the source required: `REEL_REQUIRE_SOURCE=1 uv run pytest`
- [ ] 7.2 Type checking passes: `uv run mypy`
- [ ] 7.3 Linting passes: `uv run ruff check`
- [ ] 7.4 Formatting is clean: `uv run ruff format --check src tests`
- [ ] 7.5 `clear_engine_files` removes the manifest, clip-shaped files and their `.partial` files from the directory itself and leaves `notes.txt`, `holiday.mp4` and an engine-named file inside a sub-directory; a missing directory is not an error
- [ ] 7.6 The removal order is the manifest, its partial file, then the rest in sorted name order
- [ ] 7.7 A recording, and a tracking file, under an engine name in the directory — directly or through a link with an engine name — each raise `VideoError` with nothing removed
- [ ] 7.8 A symbolic link named `manifest.json`, and one named as a clip's `.partial`, are removed as links: the target still exists with its bytes unchanged
- [ ] 7.9 A directory named `manifest.json`, and one named as a clip, each raise `VideoError` before anything is removed
- [ ] 7.10 A removal that fails raises `VideoError` at once: when it is the manifest's, every other file is still there
- [ ] 7.11 A `manifest.json` that is not the engine's — not JSON, JSON of another shape, larger than 1 MiB — makes `foreign_manifest` true and `clear_engine_files` raise with nothing removed; the engine's own is false and is removed
- [ ] 7.12 `write_manifest` creates the directory, writes `manifest.json` through `manifest.json.partial`, leaves no partial file after a failed write, turns an `OSError` into a `VideoError`, and refuses a protected path that is either file
- [ ] 7.13 The phase is additive: `shell/reel.py`, `shell/video.py` and `cli.py` are unchanged and nothing in `src` calls the new functions

### Phase 8: One clip per window into a directory; the join removed

#### Automated

- [ ] 8.1 Full test suite passes with the source required: `REEL_REQUIRE_SOURCE=1 uv run pytest`
- [ ] 8.2 Type checking passes: `uv run mypy`
- [ ] 8.3 Linting passes: `uv run ruff check`
- [ ] 8.4 Formatting is clean: `uv run ruff format --check src tests`
- [ ] 8.5 The join is gone: `grep -rnE "_join|join_|joined|concat_list_text|make_reel|ReelResult|ReelJoinError|_SAFE_DIRECTORY|render_part|RenderedPart|matroska|pcm_s16le" src tests` finds nothing and `tests/unit/test_reel_parts.py` does not exist
- [ ] 8.6 A clip is MP4 holding H.264 at 1080x1920 and AAC audio that starts at 0 and is as long as the video, with the frame count its window asks for
- [ ] 8.7 Three windows typed out of order give exactly `01_`, `02_`, `03_` clips in match order plus `manifest.json`
- [ ] 8.8 A second run and a shuffled command give a byte-identical directory: every clip and the manifest
- [ ] 8.9 A clip from a three-window run is byte-identical to the same window rendered alone
- [ ] 8.10 A window that fails to render leaves the other clips' bytes and names unchanged, no file under its own name, its number unused, and a `render` entry in the manifest; exit 0 and `2 of 3 windows`
- [ ] 8.11 The manifest of a run with a rejected window is byte-identical on a second run and holds no absolute path; a tracking file that is not JSON rejects its windows with the fixed sentence, and that manifest holds neither the file's path nor the parser's text
- [ ] 8.12 A run that loses every window exits 1, writes no clip and writes a manifest listing every window as rejected
- [ ] 8.13 A run into a directory holding another run's clips leaves exactly its own clips and manifest plus the files that are not the engine's; the old manifest is removed before the first render and the new one written after the last
- [ ] 8.14 An `--output` that is a file or ends in `.mp4`, a `manifest.json` the engine did not write, and a recording or tracking file under an engine name in the output directory, each exit 2 with its exact message; every exit-2 refusal and a failed probe leave a directory holding a finished run byte for byte as it was, the clear never called
- [ ] 8.15 V4 holds on real records (both clips written, said on stdout, `tracking_reached` false in the manifest) and a tracking defect rejects the tail as `tracking_read`
- [ ] 8.16 The `check_follow` tests and the exception-mapping tests pass with their assertions unchanged
- [ ] 8.17 No test measures wall-clock time: `grep -rnE "perf_counter|monotonic|time\.time" tests` finds nothing
- [ ] 8.18 The README and `cli.py`'s docstring describe the directory, the names, the manifest and the exit codes: `grep -nE "reel\.mp4|joined with|one window is a reel" README.md` and `grep -n "9:16 reel" pyproject.toml` find nothing, and `grep -c "manifest.json" README.md src/ai_reel_montage/cli.py` is above zero for both files

#### Manual

- [ ] 8.19 The clip of window 06:10-07:10 plays in a normal player: vertical, no bars, cut at the window's boundaries, with the match's sound
- [ ] 8.20 The clip of window 18:35-19:35 plays the same way
- [ ] 8.21 `manifest.json` of that run, read by the user: both clips in match order with their file names, windows and lengths, and it is what the montage step needs
- [ ] 8.22 That run's wall-clock is in minutes, timed by hand (it replaces 5.16; no test carries a time)
