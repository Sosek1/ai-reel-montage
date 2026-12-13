# Multi-window Reel (S-05) Implementation Plan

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

## References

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
- [x] 5.11 The short three-window reel renders in under three times its own duration — WITHDRAWN (impl-review F1, TRIAGE_SHA), not met: measured 3.7-4.1x (22-25 s for a 6 s reel). A wall-clock ratio on a 6 s reel measures the machine's power profile, not the code, so the assertion and `RENDER_TIME_FACTOR` are removed from the suite; the guardrail is covered by the hand-timed 5.16. Measurements and the corrected cost model: `## Performance Considerations`, "Measured after implementation"
- [x] 5.12 No test reads `transfer-*/` outside the integration tier — 7a4ca81

#### Manual

- [ ] 5.13 The three-window reel plays end to end in a normal player, vertical, with no bars
- [ ] 5.14 The windows appear in match order and each is trimmed to its boundaries
- [ ] 5.15 The cuts are hard and the picture does not glitch at a seam
- [ ] 5.16 The reel from the two evaluation windows is what S-06 will be given, and its wall-clock is in minutes — timed by hand on this one render, because at 60 s a window it costs about three and a half minutes and `CLAUDE.md` runs the automated suite before every commit. Rendered to `out/s05-eval-reel.mp4`: 299 s wall for 120 s of reel (2.5x), seam at 60.00 s; left unticked for the user
