---
change_id: adaptive-zoom
title: Adaptive zoom
status: preparing
created: 2026-12-03
updated: 2026-12-03
archived_at: null
---

## Notes

- **Outcome:** the user can get a clip whose zoom is wide while the play builds and tight at the decisive moment, always keeping the action in frame.
- **Roadmap ref:** S-04 (`context/foundation/roadmap.md`), milestone `first-watchable-reel` (M-1).
- **PRD refs:** FR-005, US-01 (FR-001 for what the tracking data may supply: ball position required, player positions and identities available and allowed to inform the framing).
- **Prerequisites:** S-03 (`smooth-camera-path`, done and archived in `context/archive/2026-11-25-smooth-camera-path/`). **Roadmap slice status:** `ready`.
- **Parallel with:** S-05 (`multi-window-reel`).
- **Problem this solves:** after S-03 the camera moves like deliberate camera work, but the crop has one fixed width for the whole clip (608 px of the 1080 source height, 9:16). The PRD's core rule has two variables, the path (where the frame sits) and the zoom (how wide it is); the zoom is the part that imitates an editor's judgement about when to breathe and when to tighten, and it is what separates this product from a mechanical crop-follow. Today nothing varies the width. This slice makes the crop width a function of time.
- **Where it lands:** the same pure computation as S-03, `core/camera.py` and `core/smoothing.py`; it is not parallel with S-03's code. The shell (`shell/video.py`, `crop_x_expression`) has to carry a per-frame width to the render. This change names the problem and its limits, not the technique or the architecture; that is for research and plan.
- **Carried from the S-03 implementation review** (full text: `context/archive/2026-11-25-smooth-camera-path/follow-ups/review-fixes.md`, F2; also `reviews/impl-review.md`, F2). Once the crop width is per frame, "ball within `max_offset` of the centre" stops being a frame-independent constraint. The crop width is a scalar `int` in five places that this slice will meet:
  - `camera_centre`'s `crop_width` and the `low, high` it derives (`core/camera.py`, about lines 206 and 216);
  - `_smoothed_grid`'s `bounds: tuple[float, float]` and the `allowed` array built from it (about 161 and 178-183). Inside it the limits are indexed in *grid* space (`first + i`), while a per-frame width arrives in *output-frame* space, so the two have to be mapped;
  - `params.max_offset`, which is absolute px rather than a share of the crop (S-03 deliberately left a per-crop-share limit to S-04);
  - `crop_path`'s even clamp `2 * ((source_width - centre.width) // 2)` (about 246);
  - `check_follow`'s `crop_width` (about 256 and 261) and `tests/metrics.py::acceleration_samples`' `crop_width`.
  
  The review's reading: the seam holds. `bounds` and `allowed` can become arrays without touching the clamp, the rounding, the fallback flags or the check. Line numbers are as of the S-03 review; re-read the code, do not trust them.
- **Carried from the S-02 review, still live** (`context/archive/2026-11-21-ball-following-crop/follow-ups/review-fixes.md`, F4): the right-edge bound is enforced by `check_follow` only, and S-04 turns it into a per-frame bound. A narrower crop moves the bound per frame, so `check_follow` must stay on the route to `render_clip`, and `test_ball_is_inside_the_crop_over_the_whole_match` is the assertion that can really fail once width varies.
- **Evidence from viewing S-03** (`context/archive/2026-11-25-smooth-camera-path/follow-ups/phase-4-viewing.md`):
  - 4.15: in window A a cross at the frame edge was not visible once, the ball sitting on the 280 px limit. Flagged as a possible note for S-04 and the limit discussion; zoom changes how close to the edge the ball can be.
  - 4.14: window B read as "a zoom-like move onto the ball" even without any zoom, so the viewer already perceives apparent scale change from fast pans; zoom will be judged on top of that.
  - 4.9 / Open Roadmap Question 7: a small residual tremor remains (suspect: the 2 px even-pixel stepping on the 608 to 1080 upscale, a render-route matter). A tighter crop is upscaled more, which makes pixel stepping more visible; whether it grows with zoom is unmeasured.
  - The user's standing wish, repeated in 4.16, is that parameters be adapted per clip to what happens in it. `PathParams` is data, so it was left out of S-03 and is not required here, but the zoom signal is the first place a per-clip adaptation could appear.
- **Open unknown (owner: `/10x-research`, does not block):** what signal tells "the play is building" from "the decisive moment", using only ball and player positions already in the tracking data? The roadmap lists the user as owner; this session's brief hands it to research, so it is written down here as a question and not answered. The constraints on it, not the answer: player positions may inform the zoom (FR-001); picking players by identity is not needed and is out of scope (Open Roadmap Question 2); no video analysis (part one is done); the signal must be computable in the pure core from arrays, and the result must be byte-identical on re-runs. Measured facts to start from, from S-03's research: the ball track has 99 157 samples every third source frame (16.67 fps over a 50 fps source), 73.9% detected, 21.3% predicted (practically a straight line between detections), 4.8% missing in 45 runs of 2.82 s to 25.74 s; the evaluation windows have the ball in the track from frame 18 525 (window A, first 25 frames in a no-ball run) and throughout (window B); how many players the tracking file carries per frame, how fragmented their identities are, and whether they are present in the two evaluation windows has not been checked by this change. Per `CLAUDE.md` rule 6 this slice asks "which technique", so it goes through the three-stage research (web search, documentation knowledge base, synthesis), with measurements on the real windows where the question is a number.
- **Guardrail that does not move:** the play never leaves frame (PRD guardrail, FR-005). Zoom may tighten on the decisive moment only while the ball, and the action around it, stay inside the crop. Output must stay byte-identical on re-runs, and render time must stay in minutes.
- **Evaluation set:** the two windows named in the roadmap's `## Evaluation set`, 06:10-07:10 (source frames 18 500-21 500) and 18:35-19:35 (55 750-58 750). "Wide while building, tight at the decisive moment" can only be judged by watching rendered clips, so the user's viewing of those two is the acceptance judgement, as in S-03; the always-in-frame part is verified automatically. A window crossing a no-ball run may be added later; it is left out on purpose so zoom is not confounded with the fallback rule.
- **Out of scope (belongs to later slices or is parked):** multi-window assembly (S-05), the watchability verdict (S-06), slow-motion / zoom-punch (parked, v2 candidate, Open Roadmap Question 3), rejecting implausible ball jumps (Open Roadmap Question 6), the cause of the residual tremor (Question 7), choosing players by identity (Question 2), vertical camera motion. No technique or architecture is proposed here.
- **Next step:** `/10x-research adaptive-zoom` (Fable).
