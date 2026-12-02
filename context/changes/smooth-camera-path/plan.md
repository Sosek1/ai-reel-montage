# Smooth Camera Path (S-03) Implementation Plan

## Overview

The crop stops chasing every ball sample and moves like a camera: `crop_path` is replaced by an
order-2 L2 smoother at a 0.25 Hz half-gain cut-off, with a rule that keeps the ball within 280 px
of the crop centre. This is roadmap slice S-03 (FR-002, FR-005, US-01). The technique was chosen
by the user on 2026-12-02 by watching pairwise clips of both evaluation windows
(`research.md`, "Follow-up 2026-12-02") and is not reopened here. Zoom, several windows and the
watchability verdict are later slices.

## Current State Analysis

- `crop_path` centres the crop on the linearly interpolated ball and clamps it
  (`src/ai_reel_montage/core/camera.py:119-128`). The ball is inside the crop by construction; the
  picture jitters: 79 and 64 direction reversals per minute on the two evaluation windows
  (`research.md`, finding 1).
- `ball_centre` (`core/camera.py:86-94`) and `_fallback_flags` (`:97-112`) define what
  `check_follow` (`:136-148`) judges: the ball's linearly interpolated position in every frame
  that lies between neighbouring positioned samples. Predicted samples count as positions.
- `check_follow` is the only place that refuses an x beyond the right picture edge (`:142-143`);
  `CropPath` refuses odd and negative x on construction (`:62-63`).
- `cli._follow` composes read → path → check → verdict (`src/ai_reel_montage/cli.py:94-110`) and
  is the only production route to `render_clip` with a path.
- `read_ball_track` keeps the track from the last positioned sample at or before the window to the
  first at or after it (`src/ai_reel_montage/shell/tracking.py:90-107`) — one sample of context.
- `BallTrack` carries frame numbers and x only; no detected/predicted flag and no sample step.
- scipy is a declared dependency (`pyproject.toml:9`, `scipy>=1.14`) and not yet imported anywhere.
- Research is complete (`research.md`); the user answered the three product questions on
  2026-12-02 during planning (see "Decisions taken in planning").

## Desired End State

Running

```
uv run ai-reel-montage --input <recording.mp4> --tracking <full_match_tracks.json> \
  --window 18:35-19:35 --output out/s03-B.mp4
```

writes a 1080x1920 clip of 3 000 frames whose crop follows the ball along a smoothed path: the
ball is inside the crop in every tracked frame (the command still verifies this itself and writes
nothing otherwise), the crop reverses direction at most 24 times per minute instead of 64, and
two runs give byte-identical files. The same holds for `6:10-7:10`, whose first 25 frames are
framed by the fallback. The success line keeps its S-02 form.

Verify with `REEL_REQUIRE_SOURCE=1 uv run pytest` and the manual steps in Phase 4.

### Key Discoveries:

- One weighted banded solve covers four needs: weight 0 is a frame between samples, a sample
  without a ball, or context beyond the window; a raised weight is the inclusion rule
  (`research.md`, Architecture Insights).
- `scipy.linalg.solveh_banded` reproduces `whittaker_henderson` to 8·10⁻¹² px, so nothing needs
  scipy 1.18 (`research.md`, finding 5). The float paths were byte-identical across scipy
  1.15.3–1.18.1 on this machine (finding 8).
- The smoothing constant means three different strengths depending on the grid; it is kept in Hz
  and the penalty derived (finding 5). On the 50 fps grid with data at every third frame the
  penalty is 27 times the sample-grid value; 9 and 81 are wrong by 50–69 px.
- Unconstrained, 0.25 Hz loses the ball in 1 325 samples of the match (finding 7). Repeating the
  solve with weights raised by 1.3 where the ball escapes held every sample in, in at most 41
  repeats and 17 ms per window.
- The first version of that loop did not converge: it judged the unclamped centre against a box
  that collapses at the touchline. Judging the clamped centre fixed it (finding 7).
- Clamp the path, not the target: clamping the target first overshoots the range by 10–73 px and
  loses more samples (finding 7).
- A zero weight next to a NaN value gives NaN output without an error (finding 4).
- A window's first and last second depend on track outside it: up to 120 px at 0.25 Hz with
  today's reader, 0.18 px with 5 s of context (finding 9).
- Window A (06:10–07:10) starts inside a run without a ball: source frames 18 500–18 524 are
  fallback frames; the run is frames 18 201–18 522 (finding 1).
- Between 5.4 s and 9.7 s of window A the track follows a false detection 780–1 120 px away from
  the ball; no smoother removes that (finding 2).
- `tests/integration/test_tracking.py:119-126` asserts that frames between two samples have a crop
  x between those samples' crops. That is a property of linear interpolation, not of a path that
  can turn between samples.

## What We're NOT Doing

- No rejection of implausible jumps or false detections. The swing in window A at 5–10 s stays
  (user decision, 2026-12-02); it is recorded as Open Roadmap Question 6.
- No L1 route, no `linprog`, no straight-pan path. See "The runner-up" below for why it is kept
  within reach.
- No per-clip or per-stretch choice of parameters. The cut-off and the offset limit are one pair
  of constants for every window. The user expects that they are not optimal for every kind of clip
  and that a later version may derive them from the clip, for example from ball speed; they are
  therefore passed as data (`PathParams`), but nothing here measures or chooses them per clip.
- No CLI flag for the smoothing parameters.
- No different weight for predicted samples (Open Roadmap Question 1, closed by research finding
  3), and no use of detector `confidence`.
- No data-driven smoothing strength (REML, GCV), no `whittaker_henderson`, no `lsq_linear`, no
  convolution filter, no Kalman smoother (findings 4, 5, 7).
- No change to the even-pixel rounding or to the render route. If 2 px stepping shows on slow
  pans it is noted in Phase 4 and belongs to the render route, not to this slice.
- No zoom and no vertical motion — S-04. No several windows and no move of `_follow` out of
  `cli.py` — S-05 (F5).
- No making the right-edge bound part of `CropPath`: there is still one production caller of
  `render_clip`.
- No move of window A's start; the window stays 06:10–07:10 (user decision).
- No stored output hash; byte identity is asserted between two runs on one machine.
- No raise of the `scipy>=1.14` floor.

## Implementation Approach

The slice splits where numbers end and files begin, as S-01 and S-02 did, and the pure part is
split once more so the solver is proven before the camera rule uses it.

1. **The smoother** (`core/smoothing.py`, new). Penalty from a cut-off in Hz; one weighted
   order-2 banded solve. `/10x-tdd`.
2. **The camera rule** (`core/camera.py`). `crop_path` becomes the smoothed path: solve, keep the
   ball within the limit, clamp, round, flag. `/10x-tdd`.
3. **Context and real data** (`shell/tracking.py`, `cli.py`, integration tests). The reader keeps
   6 s of track each side; the whole-match containment and the smoothness figures are asserted on
   the delivered file. `/10x-implement`.
4. **Rendered clips** (README, end-to-end determinism, viewing). `/10x-implement`.

Decisions taken in planning:

| Decision | Choice | Why |
| --- | --- | --- |
| Technique (user, research follow-up) | order-2 L2 smoother, half-gain cut-off 0.25 Hz, inclusion by reweighting | Chosen by elimination over three rounds on both windows |
| Offset limit H (user) | 280 px from the crop centre | The value of the clips that were watched; 200 costs about twice the acceleration and was not watched |
| Parameters as data (user remark) | `PathParams` with defaults; no per-clip logic | Keeps a later per-clip choice a change of data, without building it now |
| Window A (user) | stays 06:10–07:10; the roadmap's coverage claim is corrected | The verdict was made on this window; a start inside a run becomes a named test |
| False detections (user) | accepted for v1; Open Roadmap Question 6 | Nothing was measured about detecting them; S-03 stays a smoothing slice |
| Solver | `scipy.linalg.solveh_banded` on the system (W + λ DᵀD) z = W y | A fixed-sequence factorisation, no tolerance, no iteration limit that changes the answer |
| Grid | every source frame from the first to the last positioned sample of the track; weight 1 at positioned samples, 0 elsewhere | Needs no interpolator; equals sample-grid + cubic to 0.12–1.27 px (finding 6) |
| Penalty | derived from Hz, fps and the sample step | The same number means different strengths on different grids |
| Inclusion | repeat the solve, multiplying by 1.3 the weight of each violating sample; at most 200 repeats, then an error | Measured: at most 41 repeats; a cap that raises is deterministic, a cap that returns is not safe |
| What inclusion judges | the clamped, unrounded centre at positioned samples | The unclamped form does not converge at the touchline |
| Order of operations | smooth → inclusion → clamp centre → even round → `check_follow` → render | Measured; clamping the target first is worse |
| Outside the positioned track | hold the nearest end value | The S-02 rule; a free end would extrapolate a trend into frames with no data |
| Sample step | taken from the track; a non-uniform track is rejected | The reader already guarantees it; `BallTrack` stays as it is |
| Context (plan) | 1.5 / cut-off = 6 s beyond the nearest positioned sample on each side | 5 s measured at 0.18 px; counting from the positioned sample covers a window that starts inside a run |
| Name | `crop_path` keeps its name and gains `fps` and `params`; the S-02 rule is removed | One production path; the raw baseline lives in research figures, not in code |
| Smoothness assertions (plan, bounds set in plan review) | reversals ≤ 24/min, RMS acceleration ≤ 450 px/s², peak ≤ 3 500 px/s², on both windows; acceleration measured where the centre is not clamped | About 1.3 times window A's measured values (19 / 341 / 2 711; window B 18 / 176 / 1 114); the 0.5 Hz path, a penalty without the grid factor, a weight step of 2.0 and H = 200 each fail at least one bound on at least one window |
| Whole-match test | name and sample assertions kept; the between-samples block replaced by `check_follow` over every frame | See "The whole-match test" below |

**The runner-up.** Path 3 of the research (L1 trend filter, straight pans with sharp corrections)
lost the final round narrowly; the user called it "very even" and expects some shots to look
better in one and some in the other. It is a real candidate to return if Phase 4 shows something
the comparison clips did not — for example that the always-turning L2 path reads as drift on long
passes. Nothing is built for it, but the boundary keeps it cheap: steps 2–4 of the rule (grid,
solve, inclusion) are one private function behind the camera rule, and that function is what a
straight-pan path would replace; the clamp, the rounding, the fallback flags and the check do
not depend on what produced the centre. Inclusion is inside the seam on purpose: the L2 path
gets it by reweighting, the L1 path as a box in the LP. If it returns, it needs
`method="highs-ds"` named explicitly (finding 8). What was rendered as path 3 ran on the sample
grid with linear upsampling to 50 fps, box H = 250 (finding 10; the grid and the upsampling are
recorded only in the research scratch script `cand.py::l1_lp`, outside the repository). The
smoothness bounds of Phase 3 belong to the L2 path and would be replaced with it.

**The whole-match test.** The S-02 review said to keep
`test_ball_is_inside_the_crop_over_the_whole_match` as it is. Its first block (every positioned
sample inside its crop) is kept verbatim and is the assertion that can now fail. Its second block
cannot be kept: it requires the crop between two samples to lie between those samples' crops,
which a path turning between samples breaks by one even step without the ball going anywhere. It
is replaced by a stronger statement of the same intent: `check_follow` over all 297 469 frames
passes, so the interpolated ball is inside the crop in every tracked frame. `passed` alone is
true with nothing tracked, so the counts are asserted too: `tracked == 283_155`,
`inside == 283_155`, `fallback == 14_314`. Research measured the whole match at samples only;
per-frame containment was measured in plan review with a prototype of this rule (all 283 155
tracked frames inside, 25 repeats, smallest margin 16.8 px away from the picture edges and
2.95 px with the ball at x = 3.5). If the test fails, that is a finding to report, not a
threshold to loosen.

**Pure core / IO shell boundary.** Unchanged: `BallTrack` in, `CropPath` out. The core gains one
scipy import (`scipy.linalg`), wrapped in a typed function. The context length is a number the
core computes and the shell passes to the reader; the core still receives no file or stream.

## Critical Implementation Details

**The rule, stated once.** For a track and a window:

1. Take the positioned samples. With none, every frame gets the centre crop's x. With exactly
   one, the centre is that position in every frame.
2. The grid is every source frame from the first to the last positioned sample. Values are the
   ball x at positioned samples and 0.0 elsewhere; weights are 1 at positioned samples and 0
   elsewhere. Values must be finite everywhere: a NaN at weight 0 still poisons the solve.
3. The penalty is `step³ / (2 − 2·cos(2π · cutoff_hz · step / fps))²`, where `step` is the
   track's sample step in frames. For 0.25 Hz, 50 fps and step 3 this is about 342 706.
4. Solve. Clamp the result to `crop_width/2 … source_width − crop_width/2` (304 to 1616). A
   positioned sample violates when `|clamped centre − ball| > max(H, |clamp(ball) − ball|)`. The
   second term is the distance a centred, clamped crop would have; without it a ball within
   `304 − H` px of the picture edge could never be satisfied. Multiply the weight of every
   violating sample by 1.3 and solve again, until no sample violates. Exceeding 200 repeats is a
   `CameraPathError`. The rule keeps the ball in the crop only while H is below half the crop
   width, so `H >= crop_width / 2` is a `CameraPathError` naming both numbers, raised before any
   solve (a 1280x720 source has a 406 px crop; a limit as a share of the crop is S-04's).
5. Frames of the window before the grid take its first value, frames after it its last.
6. Crop x is the clamped centre minus `crop_width / 2`, rounded to even with ties upward and
   clamped to `0 … 2·((source_width − crop_width)//2)`, exactly as in S-02.

Fallback flags are computed as today. Inclusion is enforced over the whole track, context
included, so that a path does not depend on where its window was cut.

**The banded system.** DᵀD for the second difference has the diagonals `1, 5, 6, …, 6, 5, 1`,
`−2, −4, …, −4, −2` and `1, …, 1`; the system matrix adds the weights to the main diagonal. It is
positive definite once two samples have positive weight, which steps 1 and 2 guarantee.

**The 24 px margin is what covers frames between samples.** Inclusion is judged at samples;
`check_follow` judges every tracked frame against the linearly interpolated ball, after even
rounding. With H = 280 the crop edge is 24 px beyond the limit. That margin is an expectation
from window measurements, verified per frame by the whole-match test in Phase 3.

## Phase 1: L2 smoother in the pure core

### Overview

The solver alone, test-first: a penalty from a cut-off and one weighted order-2 solve. No camera
concepts. Driven by `/10x-tdd`.

### Changes Required:

#### 1. Smoothing module

**File**: `src/ai_reel_montage/core/smoothing.py` (new)

**Intent**: Give the camera rule a smoother whose strength is stated in Hz and whose every input
can be weighted, so that gaps, in-between frames and the inclusion rule are all the same call.

**Contract**:

- `penalty_for_cutoff(cutoff_hz: float, fps: Fraction, step: int) -> float` — the formula of
  step 3 above. `step = 1` gives the penalty for data at every grid point. Non-positive
  arguments, or a cut-off at or above half the sample rate `fps / (2·step)`, raise `ValueError`.
- `smooth(values: NDArray[np.float64], weights: NDArray[np.float64], penalty: float) ->
  NDArray[np.float64]` — the minimiser of `Σ wᵢ(zᵢ − yᵢ)² + penalty · Σ (Δ²z)ᵢ²`, by one
  `scipy.linalg.solveh_banded` call. Raises `ValueError` for arrays of unequal length, a
  non-finite value or weight, a negative weight, or fewer than two positive weights. Lengths 1
  and 2 are therefore never smoothed; the caller handles them.
- The scipy call sits in one private, fully typed function; no `Any` leaves the module.
- No module state, no randomness, no threading option.

#### 2. Unit tests

**File**: `tests/unit/test_smoothing.py` (new)

**Intent**: Pin the properties the camera rule relies on, on synthetic arrays.

**Contract**: the tests include at least these named cases.

- `test_a_straight_line_is_returned_unchanged` — within 1e-6 px, for any penalty.
- `test_gain_is_one_half_at_the_cutoff` — a unit-weight sine at the cut-off frequency comes out
  with half its amplitude, within 2%, away from the ends.
- `test_penalty_for_the_product_grid_matches_research` — 0.25 Hz, 50 fps, step 3 gives 342 706
  within 0.1%; step 1 at 50/3 fps gives 12 692.8 within 0.1%.
- `test_data_at_every_third_point_matches_the_sample_grid_solve` — the 50 fps solve with zero
  weights off the samples agrees with the sample-grid solve at the samples within 0.5 px.
- `test_points_with_zero_weight_do_not_pull_the_result` — changing a zero-weight value changes
  nothing.
- `test_a_run_of_zero_weights_is_bridged_without_a_corner`.
- `test_a_raised_weight_pulls_the_result_towards_its_point`.
- `test_nan_at_zero_weight_is_rejected`.
- `test_fewer_than_two_weighted_points_is_rejected`.
- `test_same_input_gives_identical_bytes`.
- `test_cutoff_at_or_above_the_nyquist_frequency_is_rejected`.

### Success Criteria:

#### Automated Verification:

- Unit tests pass: `uv run pytest -m "not integration"`
- Type checking passes: `uv run mypy`
- Linting passes: `uv run ruff check`
- Formatting is clean: `uv run ruff format --check src tests`
- `core/` imports none of `subprocess`, `os`, `pathlib`, `json`, `ijson`, `time`, `random`:
  `! grep -rnE "^\s*(import|from) (subprocess|os|pathlib|json|ijson|time|random)\b" src/ai_reel_montage/core`
- `core/` does not import `shell` or `cli`:
  `! grep -rnE --include='*.py' "^\s*(import|from) .*\b(shell|cli)\b" src/ai_reel_montage/core`
- The smoother uses the banded solve and nothing else from scipy:
  `! grep -rnE "^\s*(import|from) scipy" src/ai_reel_montage | grep -v "from scipy.linalg import solveh_banded$"`

**Implementation Note**: This phase has no manual verification. After the automated checks pass,
commit and stop; Phase 2 is a separate session. Phase blocks use plain bullets — the corresponding
`- [ ]` checkboxes live in the `## Progress` section at the bottom of the plan.

---

## Phase 2: Smoothed path replaces `crop_path`

### Overview

The camera rule, test-first on synthetic tracks: `crop_path` becomes the smoothed, ball-keeping
path, and the right-edge case from the S-02 review gets its named test. The CLI call site is
adapted so the suite stays green; the reader is untouched until Phase 3. Driven by `/10x-tdd`.

### Changes Required:

#### 1. Camera path module

**File**: `src/ai_reel_montage/core/camera.py`

**Intent**: Replace the piecewise-linear follow by the rule in Critical Implementation Details,
leaving the types, the fallback flags, the check and the expression as they are.

**Contract**:

- `PathParams` — frozen dataclass: `cutoff_hz: float = 0.25`, `max_offset: float = 280.0`,
  `weight_step: float = 1.3`, `max_repeats: int = 200`.
- `camera_centre(frames: FrameRange, track: BallTrack, source_width: int, crop_width: int,
  fps: Fraction, params: PathParams = PathParams()) -> NDArray[np.float64]` — the clamped,
  unrounded crop centre per output frame (steps 1–5); all NaN when the track has no position.
  Public because the smoothness figures are measured on it.
- `crop_path(frames, track, source_width, centre, fps, params=PathParams()) -> CropPath` — step 6
  and the fallback flags. Same name and return type as in S-02; `fps` is new and required.
- `context_frames(fps: Fraction, params: PathParams = PathParams()) -> int` —
  `ceil(1.5 / cutoff_hz · fps)`; 300 at 50 fps. Used by the shell in Phase 3.
- A track whose `frame_idx` differences are not all equal raises `CameraPathError`; a track with
  fewer than two samples needs no step.
- `max_offset >= crop_width / 2` raises `CameraPathError` naming both numbers.
- Steps 2–4 are one private function — positioned samples and limits in, the unclamped centre on
  the grid out. It is the seam of "The runner-up": inclusion belongs inside it, because a
  straight-pan path gets its inclusion as a box in the LP and not by reweighting.
- `ball_centre`, `_fallback_flags`, `ball_inside`, `check_follow`, `crop_x_expression`,
  `BallTrack`, `CropPath` and `FollowCheck` are unchanged. The right-edge refusal stays in
  `check_follow`.
- The even rounding becomes directly testable (its tie behaviour can no longer be reached through
  `crop_path`, whose centre is a solve result).
- The module docstring states the new rule and drops the S-02 one.

#### 2. Unit tests

**File**: `tests/unit/test_camera.py`

**Intent**: Pin the new rule's boundaries by name. Tests of `ball_centre`, the check, the types
and the expression stay; tests that assert a crop centred on the ball are replaced by the cases
below, and the commit message lists every removed test name.

**Contract**: the tests include at least these named cases, with source width 1920, the 608 px
crop, 50 fps and samples every third frame.

- `test_a_still_ball_gives_a_still_centred_crop`.
- `test_a_straight_run_is_followed_without_lag` — the centre equals the ball within 0.01 px.
- `test_jitter_around_a_slow_run_is_removed` — a ramp with ±5 px alternation gives a crop x with
  no direction reversal.
- `test_ball_is_never_farther_than_the_limit_from_the_crop_centre` — an 800 px jump in 0.3 s:
  every positioned sample within 280 px, `check_follow` passes; the unconstrained `smooth` of the
  same track exceeds 304 px, so the test fails without the rule.
- `test_inclusion_converges_with_the_ball_at_the_touchline` — a fast run to x = 5 and a stay
  there, and the mirror case at x = 1915: terminates, crop x reaches 0 and 1312.
- `test_smoothed_path_at_the_right_touchline_stays_inside_the_picture` — the F4 case: the
  unclamped solve exceeds 1616, `path.x.max() <= 1312`, and `check_follow` neither raises nor
  fails.
- `test_right_clamp_stays_even_when_the_margin_is_odd` — kept, source width 1921.
- `test_even_rounding_takes_ties_upward` — on the rounding function itself.
- `test_run_without_ball_is_bridged_without_a_jump_and_flagged_as_fallback`.
- `test_window_starting_inside_a_run_without_ball` — window A's shape: the first frames are
  fallback frames, and the step of the unrounded centre across the junction is no larger than
  the largest step in the second that follows. The junction is not special — the bridge over the
  run and the tracked stretch are one solve — and nothing slows the path there.
- `test_frames_before_the_first_position_hold_it` and `test_frames_after_the_last_position_hold_it`.
- `test_track_without_any_position_gives_the_centre_crop` — kept.
- `test_single_positioned_sample_gives_a_constant_crop`.
- `test_track_with_a_non_uniform_sample_step_is_rejected`.
- `test_offset_limit_wider_than_half_the_crop_is_rejected` — `max_offset=304` on the 608 px crop.
- `test_inclusion_that_does_not_converge_is_an_error` — `max_repeats=1` on the jump.
- `test_track_beyond_the_window_shapes_its_edge` — the same window with and without 6 s of extra
  track differs in its first second and agrees to 1 px in its middle.
- `test_same_track_gives_identical_bytes`.
- `test_context_is_six_seconds_at_the_default_cutoff` — 300 frames at 50 fps.

#### 3. Call sites

**Files**: `src/ai_reel_montage/cli.py`, `tests/unit/test_cli.py`,
`tests/integration/test_tracking.py`, `tests/integration/test_video.py`

**Intent**: Pass `fps` where `crop_path` is called so every existing test runs against the new
function; no behaviour of the CLI changes besides the path itself.

**Contract**: `_follow` passes its `fps` to `crop_path`; the route `load_ball_track` →
`crop_path` → `check_follow` → `render_clip` is unchanged. A new unit test,
`test_cli_refuses_a_path_beyond_the_right_edge`, replaces `crop_path` by one returning x = 1400
and asserts exit code 1 and that `render_clip` was not called. In the whole-match test the
between-samples block is replaced by `check_follow(...)` over all frames with `passed` and the
three counts asserted (283 155 tracked, 283 155 inside, 14 314 fallback), as described in
"The whole-match test"; its name and its sample assertions stay.

### Success Criteria:

#### Automated Verification:

- Unit tests pass: `uv run pytest -m "not integration"`
- The named right-edge test exists and passes:
  `uv run pytest tests/unit/test_camera.py -k test_smoothed_path_at_the_right_touchline_stays_inside_the_picture -q`
- Type checking passes: `uv run mypy`
- Linting passes: `uv run ruff check`
- Formatting is clean: `uv run ruff format --check src tests`
- `core/` imports none of `subprocess`, `os`, `pathlib`, `json`, `ijson`, `time`, `random`:
  `! grep -rnE "^\s*(import|from) (subprocess|os|pathlib|json|ijson|time|random)\b" src/ai_reel_montage/core`
- `check_follow` is still called on the route to the render:
  `grep -n "check_follow(" src/ai_reel_montage/cli.py`
- The ball is inside the crop over the whole match:
  `REEL_REQUIRE_SOURCE=1 uv run pytest tests/integration/test_tracking.py -k test_ball_is_inside_the_crop_over_the_whole_match -q`
- Full test suite passes with the source required: `REEL_REQUIRE_SOURCE=1 uv run pytest`

**Implementation Note**: This phase has no manual verification. The last two criteria need the
delivered materials: the path changes under `tests/integration/test_video.py` and the tracking
cases of `tests/integration/test_cli_e2e.py`, which is why the full suite is a criterion here. A
failure of the whole-match test is reported to the user, not tuned away. After the checks pass, commit and stop.

---

## Phase 3: Reader context and assertions on the delivered file

### Overview

The reader keeps enough track for the path not to depend on where the window was cut, and the
figures research measured become assertions on the real file. Driven by `/10x-implement`.

### Changes Required:

#### 1. Tracking reader

**File**: `src/ai_reel_montage/shell/tracking.py`

**Intent**: Extend the kept track by a context length on both sides, counted from the nearest
positioned sample, so a window that starts or ends inside a run without a ball still gets real
motion beyond the run.

**Contract**:

- `read_ball_track(stream, frames, stride, context_frames: int)` and
  `load_ball_track(path, frames, fps, context_frames: int)`; the argument is required.
- Let `before` be the last positioned sample at or before the window's first frame (the file's
  first sample when there is none). The track starts at the last positioned sample at or before
  `before − context_frames`, or at the file's first sample. Symmetrically it ends at the first
  positioned sample at or after `after + context_frames`, or at the file's last sample.
- `context_frames = 0` gives exactly today's track.
- Still one streaming pass that stops once the track is complete; memory stays bounded by the
  kept track. The module docstring states the new rule.

#### 2. CLI wiring

**File**: `src/ai_reel_montage/cli.py`

**Intent**: Hand the reader the context length the camera rule asks for.

**Contract**: `_follow` passes `context_frames(fps)` to `load_ball_track`. Nothing else changes;
the success line keeps its form.

#### 3. Reader unit tests and call sites

**Files**: `tests/unit/test_tracking.py`, `tests/unit/test_cli.py`,
`tests/integration/test_tracking.py`, `tests/integration/test_video.py`

**Intent**: Cover the context rule on small in-memory documents, and give every existing caller
the new required argument.

**Contract**: existing cases pass `context_frames=0` unchanged, including the integration cases
(`tests/integration/test_tracking.py:30,52,68`, the call inside the child-process string at `:83`,
which mypy does not see, and `tests/integration/test_video.py:187,227`); only tests about the
product path pass `context_frames(fps)`. The fake `load` in `tests/unit/test_cli.py:59-63` takes
the fourth parameter and records it, and one case asserts that the CLI passed 300. New named
cases:
`test_context_extends_the_track_on_both_sides`,
`test_context_is_counted_from_the_position_before_a_run_without_ball`,
`test_context_stops_at_the_ends_of_the_file`,
`test_reading_stops_once_the_context_is_complete`.

#### 4. Assertions on the delivered file

**Files**: `tests/integration/test_camera_path.py` (new), `tests/integration/test_tracking.py`,
`tests/metrics.py` (new)

**Intent**: Turn the research figures for the chosen path into assertions, with the measures
defined once.

**Contract**:

- `tests/metrics.py` defines: reversals per minute — sign changes among the non-zero steps of the
  even crop x, scaled to 60 s; RMS and peak acceleration — second difference of the unrounded
  centre times fps², over frames where neither the frame nor its two neighbours is a fallback
  frame and all three centres lie strictly inside `crop_width/2 … source_width − crop_width/2`.
  The clamp puts a corner into the centre where the path reaches a touchline (the crop arrives at
  330–400 px/s and stops within one frame: 16 311 and 19 963 px/s² on the two windows). That stop
  is deliberately outside the measure — the research figures were taken before the clamp — and is
  judged by eye in Phase 4 (window B, 53–57 s).
- `test_evaluation_windows_meet_the_smoothness_bounds` — windows `FrameRange(18500, 3000)` and
  `FrameRange(55750, 3000)`, track from `load_ball_track` with the product context: reversals
  ≤ 24 per minute, RMS acceleration ≤ 450 px/s², peak acceleration ≤ 3 500 px/s²,
  `check_follow` passes. Measured in plan review with a prototype of this rule and the product
  context: 19 / 341 / 2 711 on window A, 18 / 176 / 1 114 on window B. The bounds are tight on
  purpose: a deliberate later change of the cut-off, the offset limit, the weight step or the
  context length re-measures and moves them in the same commit.
- `test_window_a_starts_on_the_fallback` — 25 fallback frames, 2 975 tracked, all inside.
- `test_window_b_is_fully_tracked` — 0 fallback frames, 3 000 inside.
- `test_window_path_does_not_depend_on_where_the_track_was_cut` — for both windows the centre
  from the product context and the centre from a track with 30 s of context differ by less than
  2 px. Research measured 0.18 px for the unconstrained solve at 5 s; with inclusion this is its
  first measurement, and a failure is reported, not loosened.
- `test_path_is_identical_in_a_fresh_process` — the crop x of window B computed in two child
  processes has the same SHA-256.
- `test_late_window_is_read_in_bounded_memory` keeps its limit with the context.
- `test_ball_is_inside_the_crop_over_the_whole_match` stays as Phase 2 left it.

### Success Criteria:

#### Automated Verification:

- Full test suite passes with the source required: `REEL_REQUIRE_SOURCE=1 uv run pytest`
- Smoothness bounds hold on both evaluation windows:
  `REEL_REQUIRE_SOURCE=1 uv run pytest tests/integration/test_camera_path.py -q`
- Type checking passes: `uv run mypy`
- Linting passes: `uv run ruff check`
- Formatting is clean: `uv run ruff format --check src tests`
- No whole-file load of the tracking JSON exists:
  `! grep -rnE "json\.load|ijson\.items\([^)]*\)\)\s*$|\.read\(\)" src/ai_reel_montage/shell/tracking.py`

**Implementation Note**: This phase has no manual verification. After the checks pass, commit and
stop; Phase 4 is a separate session.

---

## Phase 4: Rendered evaluation clips and the human judgement

### Overview

The two evaluation windows are rendered through the product command, byte identity is checked end
to end, the README says what the camera now does, and the user watches. Driven by
`/10x-implement`.

### Changes Required:

#### 1. End-to-end test

**File**: `tests/integration/test_cli_e2e.py`

**Intent**: Prove through the real entry point that the smoothed clip is verified and
reproducible.

**Contract**: `test_cli_smoothed_clip_is_byte_identical_on_a_second_run` — a 10 s window inside
window B (`18:40-18:50`) rendered twice gives equal SHA-256 and a success line reporting
`ball inside crop in 500/500 tracked frames`. The two existing tracking cases keep passing.

#### 2. Usage note

**File**: `README.md`

**Intent**: Tell a user of the command what the crop does now, where FR-002's fallback is
documented.

**Contract**: the "Usage" section states that the crop follows a smoothed path, that the ball may
sit up to 280 px from the centre of the 608 px crop, that stretches without a ball are bridged by
the same smooth path and counted as fallback frames, and that false detections in the tracking
file are followed, not filtered.

#### 3. Evaluation clips

**Files**: `out/s03-A.mp4`, `out/s03-B.mp4` (git-ignored, not committed)

**Intent**: The material for the manual checks.

**Contract**: rendered with the product command for `6:10-7:10` and `18:35-19:35`, one at a
time, each run in the background.

### Success Criteria:

#### Automated Verification:

- Full test suite passes with the source required: `REEL_REQUIRE_SOURCE=1 uv run pytest`
- Type checking passes: `uv run mypy`
- Linting passes: `uv run ruff check`
- Formatting is clean: `uv run ruff format --check src tests`
- Window B renders and verifies itself:
  `uv run ai-reel-montage --input transfer-01a1f923/*.mp4 --tracking transfer-01a1f923/full_match_tracks.json --window 18:35-19:35 --output out/s03-B.mp4 | grep "3000/3000 tracked frames, 0 frames on fallback"`
- Window A renders and verifies itself:
  `uv run ai-reel-montage --input transfer-01a1f923/*.mp4 --tracking transfer-01a1f923/full_match_tracks.json --window 6:10-7:10 --output out/s03-A.mp4 | grep "2975/2975 tracked frames, 25 frames on fallback"`
- Two runs give the same bytes:
  `REEL_REQUIRE_SOURCE=1 uv run pytest tests/integration/test_cli_e2e.py -k byte_identical -q`
- The README names the smoothed path: `grep -n "smooth" README.md`

#### Manual Verification:

- Both clips read as deliberate camera work next to `out/s03-research/A-0-raw-s02.mp4` and
  `B-0-raw-s02.mp4`: the jitter is gone
- The clips have the character of the chosen comparison clips (`A-2-L2-smooth-0.25Hz.mp4`,
  `B-2-L2-smooth-0.25Hz.mp4`); only the first and last seconds may differ, because of the context
- Window A, first half second: the crop does not lurch while the ball is not yet tracked
- Window A, 5–10 s: the swing to the penalty area and back is there and is the accepted false
  detection, not a new fault
- Window A, 49–60 s: on the calm stretch, note whether the 2 px stepping is visible as judder
- Window B, 53–57 s: on the fastest stretch the ball stays in the picture and the stop at the left
  edge does not read as a snap
- With the ball up to 280 px off-centre, no moment reads as the camera losing the ball
- Verdict on the runner-up: nothing in these clips that the comparison clips did not show speaks
  for the straight-pan path — or what does is written down for `/10x-impl-review`

**Implementation Note**: After the automated checks pass, pause for the human to watch the two
clips and answer the manual points. A "no" on the last three points is recorded in the change
folder, not fixed by changing a constant in this phase.

---

## Testing Strategy

### Unit Tests:

- The solver on synthetic arrays: null space, gain at the cut-off, zero and raised weights,
  refusals (Phase 1).
- The camera rule on synthetic tracks: calm on jitter, the limit on a jump, both touchlines, runs
  without a ball, degenerate tracks, non-convergence as an error (Phase 2).
- The reader's context rule on in-memory JSON (Phase 3). No unit test reads `transfer-*/`.

### Integration Tests:

- The whole match: every positioned sample inside its crop and `check_follow` over every frame.
- Both evaluation windows: smoothness bounds, fallback counts, independence of the cut, identical
  path in a fresh process.
- The command end to end: verified clip, byte-identical second run.

**What the assertions prove and what they do not.** Ball-in-crop is the one assertion independent
of taste, and it now has teeth. The three smoothness bounds prove the path is the chosen one and
not a near miss: the raw path, 1 Hz, the 0.5 Hz path the user eliminated, a penalty without the
grid factor, a weight step of 2.0 and H = 200 all fail them. They do not prove it looks good,
and they would rank a straight-pan path lower by construction. A penalty wrong by a factor of
three (× 9 instead of × 27) passes them and is caught by Phase 1's penalty test instead. They
are regression guards for the chosen path, not a quality score.

### Manual Testing Steps:

1. Render `out/s03-A.mp4` and `out/s03-B.mp4` with the commands in Phase 4.
2. Watch each next to its raw S-02 clip and its chosen comparison clip in `out/s03-research/`.
3. Go through the timestamps listed in Phase 4's manual points.
4. Say whether anything argues for bringing the straight-pan path back.

## Performance Considerations

One banded solve of a 60 s window with context is under 1 ms and the inclusion loop at most tens
of repeats (`research.md`, findings 5 and 7). The whole-match test solves about 297 000 unknowns
per repeat; research ran the sample-grid equivalent (99 157 unknowns, 14 solves) in 0.2 s. The
reader streams at most a run without a ball plus 6 s more on each side. Rendering is unchanged:
the crop expression for 60 s is 23–27 kB against a limit of 100 000 characters.

## Migration Notes

Every clip rendered with `--tracking` changes; no stored hash exists to update. `crop_path` and
the two reader functions gain a required argument, so all call sites are edited in the phase that
adds it. A run without `--tracking` is untouched.

## References

- Research and verdict: `context/changes/smooth-camera-path/research.md` (findings 3–11,
  "Follow-up 2026-12-02")
- Supporting stages: `context/changes/smooth-camera-path/research/web-findings.md`,
  `research/knowledge-base.md`
- Carried review item F4: `context/archive/2026-11-21-ball-following-crop/follow-ups/review-fixes.md`
- Plan shape and S-02 rule: `context/archive/2026-11-21-ball-following-crop/plan.md`
- Function replaced: `src/ai_reel_montage/core/camera.py:119-128`
- Route to the render: `src/ai_reel_montage/cli.py:94-110`
- Reader: `src/ai_reel_montage/shell/tracking.py:90-107`
- Whole-match test: `tests/integration/test_tracking.py:99-126`
- Comparison clips: `out/s03-research/` (git-ignored)

## Progress

> Convention: `- [ ]` pending, `- [x]` done. Append ` — <commit sha>` when a step lands. Do not rename step titles. See `references/progress-format.md`.

### Phase 1: L2 smoother in the pure core

#### Automated

- [x] 1.1 Unit tests pass: `uv run pytest -m "not integration"` — 745e74d
- [x] 1.2 Type checking passes: `uv run mypy` — 745e74d
- [x] 1.3 Linting passes: `uv run ruff check` — 745e74d
- [x] 1.4 Formatting is clean: `uv run ruff format --check src tests` — 745e74d
- [x] 1.5 `core/` imports none of `subprocess`, `os`, `pathlib`, `json`, `ijson`, `time`, `random` — 745e74d
- [x] 1.6 `core/` does not import `shell` or `cli` — 745e74d
- [x] 1.7 The smoother uses the banded solve and nothing else from scipy — 745e74d

### Phase 2: Smoothed path replaces `crop_path`

#### Automated

- [x] 2.1 Unit tests pass: `uv run pytest -m "not integration"` — b832e4a
- [x] 2.2 The named right-edge test exists and passes — b832e4a
- [x] 2.3 Type checking passes: `uv run mypy` — b832e4a
- [x] 2.4 Linting passes: `uv run ruff check` — b832e4a
- [x] 2.5 Formatting is clean: `uv run ruff format --check src tests` — b832e4a
- [x] 2.6 `core/` imports none of `subprocess`, `os`, `pathlib`, `json`, `ijson`, `time`, `random` — b832e4a
- [x] 2.7 `check_follow` is still called on the route to the render — b832e4a
- [x] 2.8 The ball is inside the crop over the whole match — b832e4a
- [x] 2.9 Full test suite passes with the source required: `REEL_REQUIRE_SOURCE=1 uv run pytest` — b832e4a

### Phase 3: Reader context and assertions on the delivered file

#### Automated

- [x] 3.1 Full test suite passes with the source required: `REEL_REQUIRE_SOURCE=1 uv run pytest` — c4a11ef
- [x] 3.2 Smoothness bounds hold on both evaluation windows — c4a11ef
- [x] 3.3 Type checking passes: `uv run mypy` — c4a11ef
- [x] 3.4 Linting passes: `uv run ruff check` — c4a11ef
- [x] 3.5 Formatting is clean: `uv run ruff format --check src tests` — c4a11ef
- [x] 3.6 No whole-file load of the tracking JSON exists — c4a11ef

### Phase 4: Rendered evaluation clips and the human judgement

#### Automated

- [x] 4.1 Full test suite passes with the source required: `REEL_REQUIRE_SOURCE=1 uv run pytest` — ab1ab3e
- [x] 4.2 Type checking passes: `uv run mypy` — ab1ab3e
- [x] 4.3 Linting passes: `uv run ruff check` — ab1ab3e
- [x] 4.4 Formatting is clean: `uv run ruff format --check src tests` — ab1ab3e
- [x] 4.5 Window B renders and verifies itself — ab1ab3e
- [x] 4.6 Window A renders and verifies itself — ab1ab3e
- [x] 4.7 Two runs give the same bytes — ab1ab3e
- [x] 4.8 The README names the smoothed path — ab1ab3e

#### Manual

- [x] 4.9 Both clips read as deliberate camera work next to the raw S-02 clips: the jitter is gone — ab1ab3e
- [x] 4.10 The clips have the character of the chosen comparison clips — ab1ab3e
- [x] 4.11 Window A, first half second: the crop does not lurch while the ball is not yet tracked — ab1ab3e
- [x] 4.12 Window A, 5–10 s: the swing is the accepted false detection, not a new fault — ab1ab3e
- [x] 4.13 Window A, 49–60 s: note whether the 2 px stepping is visible as judder — ab1ab3e
- [x] 4.14 Window B, 53–57 s: the ball stays in the picture and the stop at the left edge does not read as a snap — ab1ab3e
- [x] 4.15 With the ball up to 280 px off-centre, no moment reads as the camera losing the ball — ab1ab3e
- [x] 4.16 Verdict on the runner-up straight-pan path is recorded — ab1ab3e
