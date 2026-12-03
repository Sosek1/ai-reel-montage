# Implementation review follow-ups (S-03, 2026-12-03)

Source: `reviews/impl-review.md`. Triage completed 2026-12-03: F1, F3, F4 and F5 were fixed in
this slice. F2 is the one that stays, because its fix is S-04's work and S-03's plan forbids it;
it is written up below for the S-04 session, the same way S-02's F4 was carried into S-03.

## F2 — S-04 meets a scalar crop width in five places (owner: S-04, zoom)

Once the crop width is per frame, "ball within `max_offset` of the centre" stops being a
frame-independent constraint. The width is a scalar `int` at: `camera_centre`'s `crop_width` and
the `low, high` it derives (`core/camera.py:206,216`); `_smoothed_grid`'s `bounds: tuple[float,
float]` and the `allowed` array built from them (`:161,178-183`); `params.max_offset` as absolute
px rather than a share of the crop; `crop_path`'s even clamp `2 * ((source_width -
centre.width) // 2)` (`:246`); `check_follow`'s `crop_width` (`:256,261`); and
`tests/metrics.py::acceleration_samples`' `crop_width`. Inside `_smoothed_grid` the limits are
indexed in grid space (`first + i`) while a per-frame width arrives in output-frame space, so
S-04 has to map between them. The seam holds: `bounds` and `allowed` can become arrays without
touching the clamp, the rounding, the fallback flags or the check.

## F3 — FIXED 2026-12-03 — Two test names left from S-02 describe the rule S-03 removed (owner: any session touching `tests/unit/test_camera.py`)

`test_frames_between_samples_are_interpolated_linearly` (`:157-159`) passes only because a
straight line is in the smoother's null space, so a two-sample track comes out exactly linear; it
is not a property of the rule and is false for a real track.
`test_run_without_ball_is_crossed_in_a_straight_line` (`:287-292`) asserts `ball_centre` and the
fallback flags, both still linear, but its name referred to the crop in S-02. Rename to what they
assert.

## F4 — FIXED 2026-12-03 — `step` is bound conditionally in `camera_centre` (owner: S-04, first edit of that function)

`core/camera.py:211-222`: `step` is assigned under `if len(track.frame_idx) >= 2` and read inside
the `positioned.sum() >= 2` branch. Correct today only through the invariant that two positioned
samples imply two samples; mypy strict does not report possibly-unbound names. Move
`step = _sample_step(track)` into the branch that uses it.

## F5 — FIXED 2026-12-03 — The residual tremor has no owner (owner: S-06, watchability verdict)

Phase 4 point 4.9 passed only partly: a small residual tremor remains ("a good phone held by
hand, not a gimbal"). The path is not reversing — 19 and 18 direction changes per minute — so it
is not the smoother chasing samples. The candidate the user named is the 2 px even-pixel
stepping, which on a 608 → 1080 upscale lands as ~3.6 screen px per step and is most visible on
the slow pans where it was seen. The plan put the rounding outside this slice ("belongs to the
render route"); nothing in the roadmap owns it. Raise it as an Open Roadmap Question beside
question 6 (false detections) and the per-clip parameter wish, naming the even-pixel rounding and
the render route as the first suspect.

---

**F3** is fixed: the two tests are now `test_a_two_sample_track_comes_out_as_a_straight_line` and
`test_the_interpolated_ball_crosses_a_run_in_a_straight_line_and_its_frames_are_flagged`.
**F4** is fixed: `camera_centre` no longer binds `step` on one path and reads it on another.
**F5** is fixed: it is Open Roadmap Question 7 in `context/foundation/roadmap.md`.
Only **F2** is still open, and it is S-04's to close.
