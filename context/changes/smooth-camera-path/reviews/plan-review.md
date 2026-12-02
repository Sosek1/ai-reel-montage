<!-- PLAN-REVIEW-REPORT -->
# Plan Review: Smooth Camera Path (S-03) Implementation Plan

- **Plan**: `context/changes/smooth-camera-path/plan.md` (with `plan-brief.md`, checked against `research.md`, its "Follow-up 2026-12-02" and `change.md`)
- **Mode**: Deep
- **Date**: 2026-12-02
- **Verdict**: REVISE
- **Findings**: 1 critical, 4 warnings, 2 observations
- **Triage**: complete on 2026-12-02 — 7 fixed, 0 skipped, 0 accepted, 0 dismissed
- **Verdict after fixes**: SOUND

The plan implements the technique the user chose and nothing else: order-2 L2, 0.25 Hz, H = 280,
weight step 1.3, predicted samples at full weight, clamp the path and not the target, judge the
clamped centre. Every one of those traces to a research finding or to the verdict, and the rule
itself held when it was prototyped from the plan text and run on the delivered track (below).
Nothing has to be rethought. One success criterion cannot pass as written (F1) and the smoothness
bounds do not protect the user's choice (F2); both are edits to numbers and one definition. The
other findings are a sentence or a named assertion each.

## Verdicts

| Dimension | Verdict |
|-----------|---------|
| End-State Alignment | WARNING (F2) |
| Lean Execution | PASS |
| Architectural Fitness | PASS (F7 is an observation) |
| Blind Spots | FAIL (F1; also F3, F5) |
| Plan Completeness | WARNING (F4, F6) |

## Grounding

Grounding: 8/8 paths ✓ (`core/camera.py`, `cli.py`, `shell/tracking.py`,
`tests/unit/test_camera.py`, `tests/unit/test_tracking.py`, `tests/integration/test_tracking.py`,
`tests/integration/test_cli_e2e.py`, `README.md`; `core/smoothing.py`, `tests/unit/test_smoothing.py`,
`tests/integration/test_camera_path.py` and `tests/metrics.py` are new and absent, as stated),
8/8 symbols and line ranges ✓ (`crop_path` 119-128, `ball_centre` 86-94, `_fallback_flags` 97-112,
`check_follow` 136-148 with the right-edge refusal at 142-143, `CropPath` 62-63, `_follow`
94-110, `read_ball_track` 90-107, `scipy>=1.14` at `pyproject.toml:9`), brief↔plan ✓ (the brief
repeats the bounds F1 and F2 change). Progress↔Phase ✓: one `## Progress`, four phases,
7 + 8 + 6 + 16 rows matching the Success Criteria bullets one to one, no checkboxes inside phase
blocks. The roadmap carries the corrected coverage of window A and Open Roadmap Question 6, as
the plan says. `context/foundation/lessons.md` and `docs/reference/contract-surfaces.md` do not
exist; both checks skipped.

## What was verified by measurement

Run in this session on the whole-match ball track extracted from
`transfer-01a1f923/full_match_tracks.json` (99 157 samples, the research counts). No ffmpeg run.
The rule was prototyped from the plan's "Critical Implementation Details" alone — grid, penalty
formula, banded system, inclusion test, hold, clamp, rounding, and the Phase 3 reader rule — not
from the research scripts. The deep-mode verification was done inline rather than by a
sub-agent, as in the S-02 review, because every risky claim was a number one script could
measure. Scripts: session notes folder, `s03-plan-review-measurements/`.

| Claim in the plan | Measured | |
| --- | --- | --- |
| Per-frame containment over the whole match ("first measured by this test", Phase 2) | 283 155 of 283 155 tracked frames inside, 14 314 fallback frames; 25 repeats, 2 188 samples re-weighted, largest weight 247; 0.75 s | ✓ |
| "The 24 px margin is what covers frames between samples" | Smallest margin where the crop is not at a picture edge: 16.8 px (below 24 px in 14 frames). Smallest overall: 2.95 px, the ball at x = 3.5 against the left picture edge, as in S-02 | ✓ |
| Penalty 342 706 and 12 692.8 | Reproduced by the formula of step 3 | ✓ |
| Research figures for path 2 (18 / 17 reversals, RMS 340 / 208, peak 2 711 / 1 216) | Reproduced exactly on the **unclamped** solve with today's reader. With the product context: 19 / 18, 340 / 213, 2 711 / 1 214 | ✓ |
| The same figures hold for the centre `camera_centre` returns (clamped) | **No.** RMS 563 / 561, peak 16 311 / 19 963 px/s² | ✗ F1 |
| Bounds 30 / 1 000 / 10 000 separate the chosen path from others | From the raw path and from 1 Hz, yes. Not from 0.5 Hz or from a wrong grid factor | ✗ F2 |
| Window path independent of the cut within 2 px, with inclusion (Phase 3, "first measurement") | 0.015 px (A) and 0.108 px (B) against 30 s of context, crop x equal in every frame; at most 0.35 px over 20 further 60 s windows across the match. With no context: 36 px (A), 250 px (B) | ✓ |
| 25 / 2 975 and 0 / 3 000 frames (Phase 4 grep lines), 500/500 for 18:40–18:50 | Reproduced | ✓ |
| Existing integration tests survive Phase 2 | `test_moving_crop_pixels_match_numpy_slicing` needs ≥ 40 distinct crop x in 50 frames: 50 with the new path; the two e2e windows keep their counts | ✓ |
| Clamp keeps the right edge (F4 of the S-02 review) | Unclamped solve outside 304..1616 in 7.9% of the match's frames; crop x maximum 1 312 after the clamp | ✓ |

## Answers to the review brief

- **Ball-keeping rule.** Unambiguous: grid, what is judged (clamped, unrounded centre at
  positioned samples), the strict `>`, the touchline term, the hold outside the grid, the cap
  that raises. The right-edge bound stays in `check_follow`, the call stays on the route, and
  both carried tests are named (`test_smoothed_path_at_the_right_touchline_stays_inside_the_picture`,
  `test_cli_refuses_a_path_beyond_the_right_edge`). Two gaps: F3 and F5.
- **Thresholds.** F1 and F2.
- **Whole-match test.** Not weakened in intent — the sample block stays verbatim and the
  per-frame check compares with the ball, which the old between-samples block never did — but
  `.passed` alone can pass with nothing checked (F3).
- **Determinism and the core/shell boundary.** Sound. One banded Cholesky, no tolerance, a loop
  whose only branch is a float comparison; byte identity asserted in the unit tier, in a fresh
  process and end to end. The core gains one scipy import and a number (`context_frames`) the
  shell is handed; no file or stream enters the core.
- **Phases.** The order works and each phase leaves a green suite. `/10x-tdd` for Phases 1–2
  (numbers in, numbers out) and `/10x-implement` for 3–4 (reader, files, render, viewing) follow
  the `10x-chain` rule. Criteria are commands, except F4.
- **Scope.** No zoom, no several windows, `_follow` stays in `cli.py`, no verdict. The runner-up:
  F7.

## Findings

### F1 — The acceleration bounds fail on the chosen path as the plan defines the measure

- **Severity**: ❌ CRITICAL
- **Impact**: 🏃 LOW — quick decision; fix is obvious and narrowly scoped
- **Dimension**: Blind Spots
- **Location**: Phase 3, change 4 (`tests/metrics.py`, `test_evaluation_windows_meet_the_smoothness_bounds`); "Decisions taken in planning", row "Smoothness assertions"; Phase 2 contract of `camera_centre`
- **Detail**: The plan measures acceleration as the second difference of "the unrounded centre", and the only centre it exposes is `camera_centre`, "the clamped, unrounded crop centre". The research figures the bounds were derived from (finding 10: RMS 340 / 208, peak 2 711 / 1 216 px/s²) were computed on the solve **before** the clamp (`cand.py::l2_reweighted` returns the unclamped path; reproduced here to the digit). The clamp puts a corner into the centre where the path reaches a touchline: the crop arrives at 330–400 px/s and stops within one frame. On the clamped centre, with the product context, the chosen path measures RMS 563 / 561 and peak **16 311** (window A, 4.90 s, centre 304.6) / **19 963** (window B, 55.80 s, centre 304.5) px/s². The peak bound of 10 000 fails on both windows, so criterion 3.2 cannot go green as written, and the session that hits it has no instruction except to change a threshold.
- **Fix**: In `tests/metrics.py`, take acceleration over frames where neither the frame nor its two neighbours is a fallback frame **and** all three centres lie strictly inside `crop_width/2 … source_width − crop_width/2`. This needs no new public function. Measured with the product context: A 341 / 2 711 px/s² over 2 691 frames, B 176 / 1 114 over 2 936. State in the plan that the stop at the touchline is deliberately outside the measure and is judged by manual point 4.14. Correct the sentence "1.6–8 times the measured values and 6–17 times below the raw path": the measured values are those above, and the reversal bound is 2.1–2.6 times below the raw path, not 6–17.
- **Decision**: FIXED — `tests/metrics.py` measures acceleration only where the frame and its neighbours are tracked and strictly inside the clamp range; the touchline stop is named as outside the measure and left to manual point 4.14; the decision row is corrected.

### F2 — The bounds pass the path the user eliminated and a wrong grid factor

- **Severity**: ⚠️ WARNING
- **Impact**: 🔎 MEDIUM — real tradeoff; pause to reason through it
- **Dimension**: End-State Alignment
- **Location**: "Decisions taken in planning", row "Smoothness assertions"; Phase 3, change 4; Testing Strategy, "What the assertions prove"
- **Detail**: With the measure repaired as in F1, the bounds 30 / 1 000 / 10 000 were run against paths that are not the chosen one (product context, window A / window B):

  | Path | Reversals/min | RMS px/s² | Peak px/s² | Plan's bounds | Bounds of Fix A |
  | --- | --- | --- | --- | --- | --- |
  | Chosen: 0.25 Hz, H 280, step 1.3 | 19 / 18 | 341 / 176 | 2 711 / 1 114 | pass | pass |
  | 0.5 Hz — path 1, eliminated by the user in round 1 | 26 / 28 | 466 / 343 | 2 277 / 1 353 | **pass** | fail |
  | Penalty without the grid factor (12 692.8 on the 50 fps grid) | 26 / 30 | 547 / 377 | 2 485 / 1 637 | **pass** | fail |
  | Weight step 2.0 | 19 / 18 | 456 / 174 | 4 170 / 1 041 | **pass** | fail |
  | H = 200 | 21 / 22 | 716 / 294 | 5 638 / 2 401 | **pass** | fail |
  | Penalty × 9 instead of × 27 | 20 / 20 | 376 / 226 | 2 707 / 980 | **pass** | pass |
  | 1 Hz | 38 / 34 | 1 169 / 620 | 5 855 / 3 952 | fail | fail |
  | Raw S-02 | 79 / 64 | 11 062 / 6 413 | 173 758 / 144 117 | fail | fail |

  So the bounds tell the chosen path from the raw one and from 1 Hz, and from nothing nearer. The plan says they are "regression guards for the chosen path"; as set they would stay green if the strength doubled or the inclusion constants changed — a regression to exactly the clip the user rejected. The computation is deterministic on a fixed file, so headroom buys nothing here except blindness. The × 9 case passes either way and is caught where it should be, by Phase 1's `test_penalty_for_the_product_grid_matches_research`.
- **Fix A ⭐ Recommended**: Set the bounds about 1.3 times above window A's measured values: reversals ≤ 24 per minute, RMS acceleration ≤ 450 px/s², peak ≤ 3 500 px/s², on both windows, in the plan table, Phase 3 and the brief.
  - Strength: Every near miss in the table fails on at least one window; the user's round-1 choice between 0.25 and 0.5 Hz becomes an assertion.
  - Tradeoff: A deliberate later change of H, the weight step or the context length must re-measure and move the bounds in the same commit.
  - Confidence: HIGH — all sixteen rows measured in this session with a prototype of the plan's own rule.
  - Blind spot: Two windows of one match; the bounds say nothing about other material, which is what S-06 is for.
- **Fix B**: Keep 30 / 1 000 / 10 000 and say in "What the assertions prove" that they separate the path only from the raw rule and from cut-offs of 1 Hz and above, and that the strength is guarded by the Phase 1 penalty test alone.
  - Strength: No bound has to move when a constant is tuned.
  - Tradeoff: A change of H, of the weight step, or a doubled cut-off passed in `PathParams` goes through every automated check; only the Phase 4 viewing would catch it.
  - Confidence: HIGH — same measurements.
  - Blind spot: None significant.
- **Decision**: FIXED via Fix A (user decision) — bounds 24 / 450 / 3 500 in the decision table, Phase 3, Desired End State, Testing Strategy and the brief, with the note that a deliberate change of a path constant moves them.

### F3 — The replaced block of the whole-match test can pass with nothing checked

- **Severity**: ⚠️ WARNING
- **Impact**: 🏃 LOW — quick decision; fix is obvious and narrowly scoped
- **Dimension**: Blind Spots
- **Location**: "The whole-match test"; Phase 2, change 3
- **Detail**: The between-samples block is replaced by `check_follow(...).passed`. `FollowCheck.passed` is `inside == tracked` and is true with zero tracked frames (`core/camera.py:79-81`). A fault that flags frames as fallback — and Phase 2 rewrites the function that builds the flags' companion array — shrinks what is checked without failing anything. The sample block that stays does not use the flags, so it would not notice either. This is the assertion the S-02 review called the one that can really fail; it should not be able to pass by counting less.
- **Fix**: Assert the counts, not only `.passed`: `tracked == 283_155`, `inside == 283_155`, `fallback == 14_314` (measured in this session; the first is the number of frames between neighbouring positioned samples and does not depend on the path). Keep the sample block verbatim as planned.
- **Decision**: FIXED — the whole-match test asserts `tracked == 283_155`, `inside == 283_155`, `fallback == 14_314` next to `passed`; stated in "The whole-match test" and in Phase 2.

### F4 — Phase 2 changes the path under four integration tests and does not run them

- **Severity**: ⚠️ WARNING
- **Impact**: 🏃 LOW — quick decision; fix is obvious and narrowly scoped
- **Dimension**: Plan Completeness
- **Location**: Phase 2, Success Criteria; Phase 3, Changes Required
- **Detail**: Two gaps of the same kind. (a) Phase 2 replaces `crop_path` for `tests/integration/test_video.py:187,227` and both tracking cases of `tests/integration/test_cli_e2e.py`, but its criteria run the unit tier and one integration test. `CLAUDE.md` requires `REEL_REQUIRE_SOURCE=1 uv run pytest` before every commit; the plan's own list is what `/10x-tdd` ticks. Measured: those tests still pass with the new path. (b) Phase 3 makes `context_frames` a required argument of `load_ball_track` and `read_ball_track`, and its file list names `tests/unit/test_tracking.py` only. Also affected: the fake `load` in `tests/unit/test_cli.py:59-63` (three parameters), `tests/integration/test_video.py:187,227`, `tests/integration/test_tracking.py:30,52,68` and the call inside the child-process string at `:83`, which mypy does not see. The plan does not say which context those tests pass; `test_load_ball_track_returns_the_window_track` pins 168 samples, which is the track without context.
- **Fix**: Add "Full test suite passes with the source required: `REEL_REQUIRE_SOURCE=1 uv run pytest`" to Phase 2's Automated Verification and as row 2.9 in Progress. In Phase 3, list the four files above and state that existing integration cases pass `context_frames=0` except where a test is about the product path.
- **Decision**: FIXED — full suite added to Phase 2 as criterion and Progress row 2.9; Phase 3 change 3 lists the four files and says existing cases pass `context_frames=0`; the CLI fake records the argument.

### F5 — Nothing says what happens when the offset limit does not fit the crop

- **Severity**: ⚠️ WARNING
- **Impact**: 🏃 LOW — quick decision; fix is obvious and narrowly scoped
- **Dimension**: Blind Spots
- **Location**: "The rule, stated once", step 4; Phase 2, contract of `PathParams` and `camera_centre`
- **Detail**: `max_offset` is 280 px absolute; the crop width comes from the source (`centre_crop`). The rule keeps the ball in the crop only while `max_offset < crop_width / 2`. For a 1280x720 source the crop is 406 px wide: the inclusion loop is satisfied with the ball 280 px from the centre, 77 px outside the crop, and the command then refuses the clip with "ball outside the crop in N of M tracked frames" — a message that blames the data for a parameter that cannot work. S-02 renders such a source correctly, so this is a regression for anything but the delivered 1080p recording. The plan passes the parameters as data precisely so that they can be changed later, and S-04 changes the crop width per frame.
- **Fix**: `camera_centre` raises `CameraPathError` naming both numbers when `max_offset >= crop_width / 2`; add `test_offset_limit_wider_than_half_the_crop_is_rejected` to Phase 2 and one sentence to step 4. Leave a limit expressed as a share of the crop to S-04.
- **Decision**: FIXED — `max_offset >= crop_width / 2` raises `CameraPathError`; sentence in step 4, contract line and `test_offset_limit_wider_than_half_the_crop_is_rejected` in Phase 2.

### F6 — One named test asserts a step size the rule does not promise

- **Severity**: ℹ️ OBSERVATION
- **Impact**: 🏃 LOW — quick decision; fix is obvious and narrowly scoped
- **Dimension**: Plan Completeness
- **Location**: Phase 2, change 2, `test_window_starting_inside_a_run_without_ball`
- **Detail**: "The crop x steps by at most one even step per frame across the junction" is 100 px/s. The chosen path moves at up to 1 055 px/s (research, finding 10), about 21 px per frame, and nothing in the rule slows it at the first tracked frame; the statement is true only for a synthetic track built to make it true. A test-first session can read it as a property to implement. What the rule does promise is that the junction is not special: the bridge over the run and the tracked stretch are one solve.
- **Fix**: Reword to: the step of the unrounded centre across the junction is no larger than the largest step in the second that follows, and the first frames are flagged as fallback.
- **Decision**: FIXED — the junction test compares the step of the unrounded centre with the largest step in the following second.

### F7 — The runner-up is within reach in words; two details would make it so in fact

- **Severity**: ℹ️ OBSERVATION
- **Impact**: 🏃 LOW — quick decision; fix is obvious and narrowly scoped
- **Dimension**: Architectural Fitness
- **Location**: "The runner-up"; Phase 2, contract of `camera_centre`
- **Detail**: The plan says the solve is "one function behind the camera rule" and that the inclusion limit does not depend on it. As specified, though, inclusion is a loop around the L2 solve inside step 4, and the L1 path got its inclusion as a box inside the LP (research, finding 10) — so the seam that keeps path 3 cheap is around solve-plus-inclusion, not around the solve. Second, what was rendered as path 3 is recorded in `research.md` as a formula, H = 250 and `highs-ds`; that it ran on the sample grid with linear upsampling to 50 fps is recorded only in `cand.py::l1_lp`, in a session notes folder outside the repository. Third, the smoothness bounds fail path 3 by construction (peak 32 320–47 204 px/s²), which the plan already says.
- **Fix**: In Phase 2, make steps 2–4 one private function — positioned samples and limits in, unclamped centre on the grid out — and say in "The runner-up" that this is the function a straight-pan path would replace, that it ran on the sample grid with linear upsampling, and that the smoothness bounds belong to the L2 path and would be replaced with it.
- **Decision**: FIXED — steps 2–4 are one private function named as the seam; "The runner-up" records the sample grid, the linear upsampling and that the bounds belong to the L2 path.
