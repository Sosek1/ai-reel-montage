<!-- IMPL-REVIEW-REPORT -->
# Implementation Review: Smooth Camera Path (S-03) Implementation Plan

- **Plan**: `context/changes/smooth-camera-path/plan.md` (with `plan-brief.md`, `reviews/plan-review.md`, `research.md` and `follow-ups/phase-4-viewing.md`)
- **Scope**: Full plan — commits `745e74d`, `b832e4a`, `c4a11ef`, `ab1ab3e` (plus the Progress write-backs `21fc7ca`, `21730bd`, `1b7577c`, `6076d61`, `72fc0b0`)
- **Reviewed phases**: 1, 2, 3, 4
- **Date**: 2026-12-03
- **Verdict**: APPROVED
- **Findings**: 0 critical, 1 warning, 4 observations
- **Triage**: complete on 2026-12-03 — F1, F3, F4, F5 fixed; F2 recorded (its fix is S-04's work, see `follow-ups/review-fixes.md`)

## Verdicts

| Dimension | Verdict |
|-----------|---------|
| Plan Adherence | PASS |
| Scope Discipline | PASS |
| Safety & Quality | PASS after the F1 fix |
| Architecture | PASS |
| Pattern Consistency | WARNING (F3) |
| Success Criteria | PASS |

## What was verified by running it

All gates run in this session on `main` at `72fc0b0`:

| Check | Result |
| --- | --- |
| `uv run ruff check` | All checks passed |
| `uv run ruff format --check src tests` | 26 files already formatted |
| `uv run mypy` (strict, `src` + `tests`) | Success, no issues in 26 source files |
| `REEL_REQUIRE_SOURCE=1 uv run pytest` | **189 passed** in 124 s — the integration tier really ran |
| Criteria 1.5–1.7, 2.7, 3.6, 4.8 (the grep criteria) | all hold |

Measured on the delivered tracking file with the product code (not a prototype), windows A
`FrameRange(18500, 3000)` and B `FrameRange(55750, 3000)`:

| Path | Reversals/min | RMS px/s² | Peak px/s² | Bounds 24 / 450 / 3 500 |
| --- | --- | --- | --- | --- |
| Chosen (0.25 Hz, H 280, step 1.3) | 19 / 18 | 341 / 176 | 2 711 / 1 114 | pass |
| 0.5 Hz — the path the user eliminated in round 1 | 26 / 28 | 466 / 343 | 2 277 / 1 353 | **fail** |
| Weight step 2.0 | 19 / 18 | 456 / 174 | 4 170 / 1 041 | **fail** |
| H = 200 | 21 / 22 | 716 / 294 | 5 638 / 2 401 | **fail** |

The chosen path reproduces the plan-review figures to the digit, and the bounds still separate it
from the nearest variants when run against the shipped code. The thresholds in
`tests/integration/test_camera_path.py:35-38` are exactly the plan's 24 / 450 / 3 500 and
`CUT_INDEPENDENCE_PX = 2.0`; nothing was loosened.

Acceleration-measure exclusions, measured here: window A 2 691 of 2 998 frames usable
(276 clamped at a touchline, 25 fallback — 10.2% dropped), window B 2 936 of 2 998 (60 clamped,
0 fallback — 2.1% dropped). The exclusion is exactly "fallback, or the centre sitting on a clamp
bound", stated in the docstring of `tests/metrics.py:30-37`; it is narrow and described, not
conveniently broad. Its one gap is F1.

## Do the tests prove the slice's thesis?

Read as code, not as names:

- **Gain at the cut-off** (`tests/unit/test_smoothing.py:22-30`) really measures smoothing
  strength: it pushes a unit-amplitude sine at exactly 0.25 Hz through `smooth` and asserts the
  output amplitude is 0.5 within 2%. That is the filter's gain, not an identity.
- **Ball-keeping rule** (`tests/unit/test_camera.py:119-128`) carries its own negative control:
  it first asserts `_unconstrained(track)` — the bare smoother on the same grid — lets the ball
  escape by more than half the crop (`lag.max() > CENTRE.width / 2`), then asserts the rule keeps
  every positioned sample within 280 px. The test cannot pass with the reweighting removed.
- **Right edge** (`:143-154`) reproduces the overshoot before it checks the cure: it asserts
  `_unconstrained(track).max() > SOURCE_WIDTH - CENTRE.width / 2`, i.e. that the unclamped solve
  really leaves the picture, then that `path.x.max() <= 1312` and `check_follow` neither raises
  nor fails. This is the S-02 review's F4 case, with teeth.
- **Whole match** (`tests/integration/test_tracking.py:99-126`) compares positions read from the
  file against the crop the rule produced: `check_follow(path, ball_centre(frames, track), ...)`
  over all 297 469 frames, plus the verbatim per-sample block. It asserts the counts
  (`tracked == 283_155`, `inside == 283_155`, `fallback == 14_314`) next to `passed`, so it
  cannot pass by checking less. It does not compare the path with a second computation of itself.
- **Inclusion convergence** has an explicit limit and a loud failure:
  `core/camera.py:181-192` loops `max_repeats + 1` times and raises `CameraPathError` naming the
  limit; it never returns a worse result silently. `test_inclusion_that_does_not_converge_is_an_error`
  pins it with `max_repeats=1`.
- **Determinism** is checked through the whole program, not only in the core: the unit tier
  compares `tobytes()`, `test_path_is_identical_in_a_fresh_process` hashes the crop x computed in
  two child processes, and `test_cli_smoothed_clip_is_byte_identical_on_a_second_run` renders a
  10 s clip twice through `main()` and compares the SHA-256 of the two mp4 files. Nothing in the
  new path reads a clock, uses unseeded randomness, or depends on dict/set order; the solve is one
  `solveh_banded` call with no tolerance and no iteration count.
- **Reader** (`shell/tracking.py:96-133`) is still one streaming pass: it appends, trims the head
  against the context threshold, sets `end_target` at the first position at or after the window's
  last frame and `break`s once reached. `test_reading_stops_once_the_context_is_complete` proves
  the stop by making the file invalid JSON after the expected end;
  `test_late_window_is_read_in_bounded_memory` keeps its 200 MB limit with context 300; and
  `test_zero_context_is_the_position_before_to_the_position_after` plus every existing case
  passing `context_frames=0` show zero context is exactly the old behaviour.

## Plan review's seven fixes — all landed

| Plan-review finding | Where it is in the code |
| --- | --- |
| F1 acceleration measured only on unclamped, tracked frames | `tests/metrics.py:38-43`, with the touchline stop named as outside the measure |
| F2 bounds 24 / 450 / 3 500 | `tests/integration/test_camera_path.py:35-37`, with the "re-measure in the same commit" note at `:31-34` |
| F3 whole-match asserts the counts | `tests/integration/test_tracking.py:122-126` |
| F4 full suite in Phase 2; context argument at every call site | Progress row 2.9; `tests/unit/test_cli.py:59-63` records the argument and `:192` asserts 300 |
| F5 `max_offset >= crop_width / 2` is an error | `core/camera.py:206-210` + `test_offset_limit_wider_than_half_the_crop_is_rejected` |
| F6 junction test compares against the following second | `tests/unit/test_camera.py:203-205` |
| F7 steps 2–4 in one private function, named as the seam | `core/camera.py:157-192`, docstring `:164-170` |

## Scope and boundary

- **Pure core / IO shell**: `core/` imports none of `subprocess`, `os`, `pathlib`, `json`,
  `ijson`, `time`, `random`, and nothing from `shell` or `cli` (criteria 1.5/1.6 re-run here).
  The only scipy use in the whole package is `from scipy.linalg import solveh_banded`, called
  from the single private, fully typed `_solve` (`core/smoothing.py:61-81`); no `Any` escapes.
  `cli._follow` (`cli.py:95-112`) is still read → path → check → verdict with no arithmetic of
  its own.
- **Nothing from S-04, S-05 or S-06 crept in**: no zoom, no vertical motion, no crop height, no
  multi-window assembly, no watchability verdict; `_follow` stayed in `cli.py`; the right-edge
  bound stayed in `check_follow` rather than moving into `CropPath`.
- **The runner-up's seam is real, not rhetorical**: `_smoothed_grid` takes positioned samples and
  limits and returns the unclamped centre on the grid; the clamp, the even rounding, the fallback
  flags and the check all live outside it and do not look at how the centre was made. Inclusion
  is inside it, as the plan required, because an L1 path gets it as a box in the LP.

## Findings

### F1 — The acceleration bounds can be met on fewer and fewer frames without anything failing

- **Severity**: ⚠️ WARNING
- **Impact**: 🏃 LOW — quick decision; fix is obvious and narrowly scoped
- **Dimension**: Safety & Quality
- **Location**: `tests/integration/test_camera_path.py:46-60`, `tests/metrics.py:23-43`
- **Detail**: `acceleration_samples` drops every frame that is a fallback frame or whose centre
  (or either neighbour's) sits on a clamp bound. The exclusion itself is right and narrowly
  stated — it is what plan-review F1 asked for. But
  `test_evaluation_windows_meet_the_smoothness_bounds` never asserts how many frames survived it.
  Measured here: 2 691 of 2 998 on window A, 2 936 of 2 998 on window B. A later change that
  makes the path sit at a touchline more often — a larger `max_offset`, a different clamp, or
  S-04's per-frame crop width — shrinks the measured set and can bring RMS and peak under the
  bound by measuring less, with every automated check still green. This is exactly the defect
  plan review fixed for `FollowCheck.passed` (its F3), left in the sibling measure. `peak` on an
  empty array would raise, so total collapse fails loudly; partial collapse does not.
- **Fix**: Assert the size of the measured set in the same test, next to the three bounds —
  e.g. `len(acceleration) >= 2_600` for window A and `>= 2_900` for window B (today 2 691 and
  2 936), parametrised beside the windows. Same commit rule as the bounds: a deliberate change of
  a path constant re-measures and moves them.
  - Strength: One line per window; it closes the only way the smoothness criterion can pass
    without being applied, and keeps the measure's narrow exclusion honest for S-04.
  - Tradeoff: One more number that moves when a constant is tuned deliberately.
  - Confidence: HIGH — the counts were measured in this session with the shipped code.
  - Blind spot: None significant; it does not change what the measure means, only that it was applied.
- **Decision**: FIXED — `test_evaluation_windows_meet_the_smoothness_bounds` is parametrised over
  `(frames, min_samples)` and asserts `len(acceleration) >= min_samples` before the three bounds;
  the floors are `MIN_ACCELERATION_SAMPLES_A = 2_600` and `MIN_ACCELERATION_SAMPLES_B = 2_900`
  against today's 2 691 and 2 936, with the exclusion counts and the move-with-the-bounds rule in
  the comment above them. Deliberate-break check: raising the window A floor to 2 700 fails with
  `assert 2691 >= 2700`. Full suite green afterwards (189 passed, `REEL_REQUIRE_SOURCE=1`).

### F2 — S-04 will meet a scalar crop width in five places

- **Severity**: ℹ️ OBSERVATION
- **Impact**: 🔎 MEDIUM — real tradeoff; pause to reason through it
- **Dimension**: Architecture
- **Location**: `core/camera.py:197-228`, `:157-192`, `:250-267`; `tests/metrics.py:23-43`
- **Detail**: Asked for explicitly in the review brief. Once zoom makes the crop width per frame,
  "ball within `max_offset` of the centre" stops being a frame-independent constraint, and the
  width is a scalar `int` at every point it is used: `camera_centre(..., crop_width: int, ...)`
  and the `low, high = crop_width / 2, source_width - crop_width / 2` it derives
  (`:206`, `:216`); `_smoothed_grid(..., bounds: tuple[float, float], ...)` and the `allowed`
  array it builds from those scalars (`:161`, `:178-183`); `params.max_offset` as absolute px
  rather than a share of the crop; `crop_path`'s even clamp
  `2 * ((source_width - centre.width) // 2)` (`:246`); `check_follow(..., crop_width: int)`
  (`:256`, `:261`); and `acceleration_samples`' `crop_width: int`. One further detail: inside
  `_smoothed_grid` the limits are indexed in *grid* space (`first + i`), while a per-frame width
  arrives in output-frame space, so S-04 has to map between them. None of this is wrong for S-03
  — the plan deliberately left a per-crop-share limit to S-04 — but it is the shape of the work,
  and the seam that keeps it cheap (`_smoothed_grid` taking `bounds` and `params`) is the right
  place to widen: both can become arrays without touching the clamp, the rounding, the flags or
  the check.
- **Fix**: Nothing to change now. Record it as the S-04 entry point: `bounds` and `allowed`
  become per-grid-point arrays, `max_offset` becomes a share of the per-frame crop width, and
  `check_follow` / `acceleration_samples` take an array width.
- **Decision**: RECORDED — no code change here by design; its own fix is "nothing to change now".
  Making the crop width per frame is S-04's work and S-03's plan forbids it ("No zoom and no
  vertical motion — S-04"). The five call sites, the grid-space vs frame-space mapping and the
  widening route through `_smoothed_grid`'s `bounds`/`allowed` are written up in
  `follow-ups/review-fixes.md` for the S-04 session, the same way S-02's F4 was carried here.

### F3 — Two test names left from S-02 now describe the rule S-03 removed

- **Severity**: ℹ️ OBSERVATION
- **Impact**: 🏃 LOW — quick decision; fix is obvious and narrowly scoped
- **Dimension**: Pattern Consistency
- **Location**: `tests/unit/test_camera.py:157-159`, `:287-292`
- **Detail**: `test_frames_between_samples_are_interpolated_linearly` asserts
  `[696, 706, 716, 726]` on a two-sample track. That holds only because a straight line is in the
  smoother's null space, so the degenerate two-sample case comes out exactly linear — it is not a
  property of the rule, and for a real track it is false (a path that turns between samples is
  precisely what the plan says the old between-samples assertion could no longer claim). A reader
  takes the name as a promise of the S-02 behaviour. `test_run_without_ball_is_crossed_in_a_straight_line`
  has the same problem in milder form: its assertions are about `ball_centre` and the fallback
  flags, both still linear by design, but "crossed in a straight line" named the crop in S-02 and
  the crop is no longer crossed in a straight line.
- **Fix**: Rename to what they assert — e.g. `test_a_two_sample_track_comes_out_as_a_straight_line`
  and `test_the_interpolated_ball_crosses_a_run_in_a_straight_line_and_the_frames_are_flagged`.
- **Decision**: FIXED — renamed to `test_a_two_sample_track_comes_out_as_a_straight_line` and
  `test_the_interpolated_ball_crosses_a_run_in_a_straight_line_and_its_frames_are_flagged`, each
  with a comment saying what it does and does not promise (the first that a longer track turns
  between samples, the second that it is about `ball_centre` and the flags, not the crop).

### F4 — `step` is bound conditionally in `camera_centre`

- **Severity**: ℹ️ OBSERVATION
- **Impact**: 🏃 LOW — quick decision; fix is obvious and narrowly scoped
- **Dimension**: Safety & Quality
- **Location**: `core/camera.py:211-222`
- **Detail**: `step` is assigned under `if len(track.frame_idx) >= 2` and read 10 lines later
  inside the `positioned.sum() >= 2` branch. It is correct today only through the invariant that
  two positioned samples imply two samples, and mypy strict does not report possibly-unbound
  names. Any later edit that reorders those guards — S-04 is going to touch this function —
  turns it into an `UnboundLocalError` on a path no test reaches. The placement also means a
  track that is entirely without a ball but non-uniformly spaced raises `CameraPathError` instead
  of giving the centre crop; that is defensible but undocumented.
- **Fix**: Move `step = _sample_step(track)` into the branch that uses it (just above the
  `penalty_for_cutoff` call), leaving the non-uniform rejection where the rule needs it.
- **Decision**: FIXED — the conditional binding is gone: `_sample_step(track)` is called for its
  rejection where the guard is (with a comment saying so) and read again inline at the
  `penalty_for_cutoff` call that uses it. No name is now bound on one path and read on another.
  Behaviour is unchanged — the function is pure and deterministic, and the full suite is green.

### F5 — The residual tremor is the one open quality point and has no owner yet

- **Severity**: ℹ️ OBSERVATION
- **Impact**: 🏃 LOW — quick decision; fix is obvious and narrowly scoped
- **Dimension**: Plan Adherence
- **Location**: `context/changes/smooth-camera-path/follow-ups/phase-4-viewing.md` (point 4.9)
- **Detail**: The user passed 4.9 only partly: "a small residual tremor remains… like a good
  phone held by hand, not a gimbal". That is recorded correctly and no constant was changed in
  Phase 4, as the plan required. The measured path is not reversing — 19 and 18 direction changes
  per minute — so the tremor is not the smoother chasing samples; the remaining candidate the
  user named is the 2 px even-pixel stepping, which on a 608 → 1080 upscale lands as ~3.6 screen
  px per step and is at its most visible on exactly the slow pans where the user saw it. The plan
  put that explicitly outside this slice ("belongs to the render route, not to this slice"), so
  nothing is owed here, but nothing in the roadmap owns it either.
- **Fix**: Raise it as an Open Roadmap Question alongside question 6 (false detections) and
  question on per-clip parameters, naming the even-pixel rounding and the render route as the
  first suspect, so S-06's watchability verdict has it on the list rather than rediscovering it.
- **Decision**: FIXED — added as Open Roadmap Question 7 in `context/foundation/roadmap.md`,
  owned by the user, not blocking S-04 and on S-06's list before the watchability verdict is read
  as a verdict on the camera. It names both suspects (the even-pixel rounding on the render
  route, then the cut-off), the reversal figures that rule out the smoother chasing samples, and
  that nothing has been measured either way.
