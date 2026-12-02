# Smooth Camera Path (S-03) — Plan Brief

> Full plan: `context/changes/smooth-camera-path/plan.md`
> Research: `context/changes/smooth-camera-path/research.md`

## What & Why

S-02's crop goes straight to the ball at every sample, so the ball is always in frame and the
picture jitters. S-03 replaces that one function with a smoothed path that moves like a camera
and still keeps the ball in the crop. This is where the product's value is made or lost.

## Starting Point

`core/camera.py::crop_path` centres the 608 px crop on the linearly interpolated ball; the check,
the types, the tracking reader and the render route around it exist and stay. Research is closed
and the user picked the technique on 2026-12-02 by watching pairwise clips of both evaluation
windows.

## Desired End State

The same command as in S-02 writes a clip whose crop glides: at most 24 direction reversals per
minute instead of 64–79, the ball inside the crop in every tracked frame, byte-identical on a
second run. The user has watched both evaluation windows and answered a fixed list of points.

## Key Decisions Made

| Decision | Choice | Why (1 sentence) | Source |
| --- | --- | --- | --- |
| Technique | order-2 L2 smoother, cut-off 0.25 Hz, with a ball-keeping rule | Won three elimination rounds on both windows | Research (user verdict) |
| Runner-up | straight pans (L1) not built, kept within reach | Lost narrowly; may return if the real clips show what the comparison clips did not | Research / Plan |
| Offset limit | ball at most 280 px from the crop centre | The value of the clips that were watched | Plan (user) |
| Parameters | one pair of constants, passed as data | The user expects per-clip tuning later, e.g. by ball speed; not built now | Plan (user) |
| Window A | stays 06:10–07:10 although its first 25 frames have no ball | The verdict was made on it; the case becomes a named test | Plan (user) |
| False detections | followed, not filtered, in v1 | Detecting them was never measured; recorded as Open Roadmap Question 6 | Plan (user) |
| Predicted samples | same weight as detected | Closest to the complete-data path and keeps the check passable | Research |
| Solver | `scipy.linalg.solveh_banded`, strength stored in Hz | Deterministic, no tolerance, identical across four scipy releases | Research |
| Ball-keeping rule | repeat the solve with weights ×1.3 where the ball escapes; judge the clamped centre | Milliseconds, converges; the unclamped form does not | Research |
| Context | 6 s of track beyond the nearest positioned sample each side | The window's edges otherwise depend on where it was cut (up to 120 px) | Plan |
| Assertions | ball in crop over the whole match, counts pinned; reversals ≤ 24/min, RMS acceleration ≤ 450, peak ≤ 3 500 px/s² where the centre is not clamped | About 1.3 times the measured values, so the 0.5 Hz path the user eliminated fails them | Plan review |
| Whole-match test | sample assertions kept, between-samples block replaced by the per-frame check | The old block is a property of linear interpolation only | Plan |

## Scope

**In scope:**

- `core/smoothing.py` (new): penalty from Hz, weighted banded solve
- `crop_path` replaced by the smoothed, ball-keeping path; `PathParams`
- Named test of the smoothed path at the right touchline (carried item F4)
- Reader context in `shell/tracking.py`; CLI wiring
- Assertions on the delivered file; README; two rendered evaluation clips

**Out of scope:**

- Filtering false detections; straight-pan (L1) path; per-clip parameters; CLI flags for them
- Zoom (S-04), several windows (S-05), the watchability verdict (S-06)
- Any change to the even-pixel rounding or the render route

## Architecture / Approach

Ball track → one weighted solve on the 50 fps grid (weight 1 at positioned samples, 0 elsewhere)
→ raise weights where the ball is more than 280 px from the clamped centre and solve again →
clamp → even round → `check_follow` → render. Pure core in, pure core out; the shell only reads
more track. `check_follow` stays the single guard of the right picture edge.

## Phases at a Glance

| Phase | What it delivers | Key risk |
| --- | --- | --- |
| 1. L2 smoother in the pure core (`/10x-tdd`) | Penalty from Hz and the banded solve, unit-tested | The grid factor (×27) wrong by a power of three |
| 2. Smoothed path replaces `crop_path` (`/10x-tdd`) | The camera rule, the right-edge test, the whole match in crop | Per-frame containment over the match is measured here for the first time |
| 3. Reader context and real-file assertions (`/10x-implement`) | 6 s of context; smoothness bounds on both windows | Independence of the cut was measured without the ball-keeping rule |
| 4. Rendered clips and judgement (`/10x-implement`) | Two clips, byte identity end to end, README, the user's answers | "Reads as camera work" is a human call |

**Prerequisites:** S-02 archived; research and verdict committed; `transfer-01a1f923/` on disk.
**Estimated effort:** four sessions, one per phase, plus plan review and implementation review.

## Open Risks & Assumptions

- The 24 px between the limit and the crop edge covers frames between samples and the rounding:
  measured per frame in plan review on a prototype (smallest margin 16.8 px away from the picture
  edges); Phase 2's whole-match test asserts it on the product code.
- The smoothness bounds are tight on purpose; a deliberate change of a path constant moves them.
- Window A will still swing to a false detection for about 4 s; S-06 will partly judge the tracker.
- The verdict was "very even"; Phase 4 asks explicitly whether the straight-pan path should return.
- Bit-identical solves are measured on one machine and scipy 1.15–1.18, not guaranteed beyond.
- 2 px stepping on slow pans may be visible; it would be a render-route question for a later slice.

## Success Criteria (Summary)

- The evaluation clips no longer jitter and the ball never leaves the frame.
- The command verifies its own clip and a second run gives the same bytes.
- The user has answered the eight viewing points, including the one about the runner-up.
