<!-- PLAN-REVIEW-REPORT -->
# Plan Review: Adaptive Zoom (S-04) Implementation Plan

- **Plan**: `context/changes/adaptive-zoom/plan.md` (with `plan-brief.md`, checked against `research.md`, its `## Follow-up 2026-12-05` and `change.md`)
- **Mode**: Deep
- **Date**: 2026-12-06
- **Verdict**: REVISE
- **Findings**: 2 critical, 4 warnings, 3 observations
- **Triage**: complete on 2026-12-06 — 9 fixed, 0 skipped, 0 accepted, 0 dismissed (F1, F4, F5: the user chose Fix A)
- **Verdict after fixes**: SOUND

The chain the plan builds is the one research measured, and it holds up when prototyped from the
plan's own text on the product's smoother: on both evaluation windows the width is wide through
the build-up and tight at the decisive moment (F3 has the numbers), and the scale route does what
the plan says at pixel level (F6). Nothing has to be rethought. Two things cannot stand as
written: outside the two evaluation windows the vertical half of the guardrail turns into a
refusal to render on a third of the match (F1), and Phase 2 cannot reach its own green (F2).

**The central question — does the plan deliver the promise or only the mechanism?** On the two
windows it delivers the promise, but nothing in Phases 1–3 would notice if it did not: every
automated assertion there is one the rejected ball-travel rule also passes (F3). And Phase 4 puts
a one-dimensional choice (which rule) in front of the user while the differences they will see
are mostly in two other dimensions the plan fixes at one value each (F4) — so a "no" in Phase 4
cannot be told apart from "yes, but less tight". Both are closed by a few named assertions and
two more clips, not by a different design.

Two FAIL dimensions would read as RETHINK by the letter of the scale. The verdict is REVISE
because neither failure touches the approach: F1 is one more term in an envelope the plan already
builds, F2 is a phase boundary moved by one step.

Measurements behind this review were run on the real tracking file and on ffmpeg 8.0.1, per
`CLAUDE.md` rule 6. Scripts and raw results: side-session notes,
`s04-plan-review-measurements/` (outside the repository).

## Verdicts

| Dimension | Verdict |
|-----------|---------|
| End-State Alignment | FAIL (F1; also F3, F4) |
| Lean Execution | PASS |
| Architectural Fitness | WARNING (F5; F8 is an observation) |
| Blind Spots | WARNING (F6; F7 is an observation) |
| Plan Completeness | FAIL (F2; F9 is an observation) |

## Grounding

Grounding: 9/9 paths ✓ (`core/camera.py`, `core/smoothing.py`, `core/framing.py`,
`shell/tracking.py`, `shell/video.py`, `cli.py`, `tests/metrics.py`,
`tests/integration/test_camera_path.py`, `tests/integration/test_cli_e2e.py`; `core/zoom.py` and
`tests/unit/test_zoom.py` are new and absent, as stated), 8/8 symbols and line ranges ✓
(`_smoothed_grid` 157-192, `PathParams` 132-142, `camera_centre` 197-230, `check_follow` 257-269,
`crop_x_expression` 272-280, `_render_command`/`render_clip` 162-232, `read_ball_track` 96-133,
`scale`'s `w`/`h` carry the `T` flag on this build), brief↔plan ✓ except the tremor bound (F9).
Progress↔Phase ✓: one `## Progress`, five phases, 6 + 6 + 7 + 8 + 10 rows matching the Success
Criteria bullets one to one, no checkboxes inside phase blocks.

Claims of the plan confirmed by measurement in this review (no finding):

- The reader's strict rule is safe on the delivered file: 99 157 records, 0 without a `players`
  list, 0 malformed `bbox`, 0 non-positive box heights, 79 empty `players` arrays, 0 balls
  without `y`; a raw pass with whole records takes 9.4 s.
- "Any stderr fails the render" does not misfire on the recording: the scale-route chain at 26
  seek points spread over the match wrote nothing to stderr.
- `sendcmd` commands to `scale` and `crop` land on the intended frame, and the picture sits where
  the plan's mapping says (F6 has the figures).
- The stretch the planning session used for the shimmer figure (window A, t=50–58 s) is not a
  constant-width stretch: the width moves 426–526 px there, so that figure did see a changing
  scale factor (F7).

## Findings

### F1 — In y the guardrail is a refusal, and it fires on a third of the match

- **Severity**: ❌ CRITICAL
- **Impact**: 🔎 MEDIUM — real tradeoff; pause to reason through it
- **Dimension**: End-State Alignment
- **Location**: Key Discoveries ("Containment is not the binding constraint"), decision table (Guardrail), Phase 2 `check_follow`, Phase 5 default rule
- **Detail**: The plan's claim that the width "can be chosen on editorial grounds alone" rests on
  finding 2, which is about x: there the path's reweighting pulls the crop onto the ball at any
  width. In y there is no path — `y = (S_h − 1920)/2`, centred, by decision — so nothing reacts
  when the ball is high or low in the picture; `check_follow` only counts it, and the CLI then
  exits 1 without a clip. Both evaluation windows keep the ball in y 427–810, which is why
  research measured 100.0%. Measured here with the plan's rule (operator, r = 0.1, floor 426,
  10 s context) over 98 consecutive one-minute windows of the match: **33 windows fail the y
  check**, 651 of 93 687 ball samples outside the rendered band; ball y over the match spans
  5–1074. The nearest failures sit 5.8 s after window A's end (frames 21 789–21 852, ball at
  y≈18 while the width is 567) and 5 s before window B's start (55 452–55 488). Once Phase 5
  makes the rule the default, the product refuses those windows; S-05 and S-06 would meet it
  first. Phase 5 also does not say what happens to
  `test_ball_is_inside_the_crop_over_the_whole_match` when the default flips — it is the test
  that would go red. The same gap exists in x in a weaker form: the operator rule's reweighting
  has only ever been run on the two windows, never over the match.
- **Fix A ⭐ Recommended**: Add a vertical term to the envelope: `v_req = |ball_y − source_height/2| · (9/8) / (2·max_offset_share)`, clipped to `[w_min, w_max]`, joined with `np.fmax` before the cone (NaN y contributes nothing), for every rule except `fixed`.
  - Strength: The cone is never below its envelope, so containment in y becomes a guarantee by construction and the widening is anticipatory, like the rest of the zoom. Measured: 0 of 98 windows fail; windows A and B are unchanged (min/median 426/474 and 426/569 either way); the mean share of frames at the floor moves 0.067 → 0.062.
  - Tradeoff: The width is no longer chosen on editorial grounds alone; a high ball widens the frame. Phase 1 gains one named test, Phase 3 a whole-match containment test at the operator rule (windowed), Phase 5 a sentence on the whole-match test.
  - Confidence: HIGH — measured on the whole match with the plan's own constants.
  - Blind spot: Linear interpolation between samples keeps the ball inside between two satisfied samples, but the integer geometry's rounding margin in y was not measured; x over the whole match at the operator rule is still unmeasured and lands with the Phase 3 test.
- **Fix B**: Keep y check-only and say so: the Desired End State reads "or the command refuses", and Phase 5 measures and records how many one-minute windows refuse.
  - Strength: No change to the rule the user is about to judge.
  - Tradeoff: A third of arbitrary windows produce no clip; S-05 inherits it.
  - Confidence: LOW — it contradicts `change.md`'s guardrail ("zoom may tighten only while the ball stays inside").
  - Blind spot: How many of the windows a person would actually name are among the 33.
- **Decision**: FIXED via Fix A (user's choice) — vertical term in the envelope; Phase 1 tests, Phase 3 whole-match test at the operator rule, whole-match fixed test pinned to `rule="fixed"`

### F2 — Phase 2 cannot reach its own green: it removes what the untouched shell imports

- **Severity**: ❌ CRITICAL
- **Impact**: 🏃 LOW — quick decision; fix is obvious and narrowly scoped
- **Dimension**: Plan Completeness
- **Location**: Phase 2 (Changes 1 and 3, Success Criteria 2.1–2.2, Implementation Note)
- **Detail**: Phase 2 removes `CropPath`, `crop_path`, `crop_x_expression` and `even_round_up`
  and gives `BallTrack` two required fields, while stating "the reader and the renderer are
  untouched until Phase 3". But `shell/video.py:18` imports `CropPath` and `crop_x_expression`,
  `shell/tracking.py:130` constructs `BallTrack(frame_idx=…, x=…)`, and `cli.py` imports both
  shell modules. So after Phase 2 `uv run mypy` fails on `src`, and `tests/unit/test_cli.py` and
  `tests/unit/test_render_guard.py` (which imports `crop_x_expression` and `crop_filter`, and is
  not in the phase's file list) fail at import — criteria 2.1 and 2.2 cannot pass. The CLI would
  also have a `RenderWindows` to hand to a `render_clip` that still takes a `CropPath`. The
  Implementation Note expects the integration tier red between Phases 2 and 3; `CLAUDE.md`
  requires `REEL_REQUIRE_SOURCE=1 uv run pytest` green before every commit, and each phase ends
  in a commit on `main`. S-03's "reader untouched until Phase 3" worked because no shared type
  changed; here they do.
- **Fix**: Make Phase 2 additive and move the switch to Phase 3. Phase 2 adds `CameraPath`, `camera_path`, `scale_geometry`, `RenderWindows`, `sendcmd_text`, the array seam, the share limit, the new check and `context_frames` (a core rule with a unit test, so it belongs under `/10x-tdd` anyway), with `BallTrack`'s new fields defaulting to all-NaN; the old `CropPath`/`crop_path`/`crop_x_expression`/`even_round_up` and the CLI stay until Phase 3 removes them together with the renderer switch (criterion 3.7 already expects that). Drop the "expected red" note; name the new check so it does not collide with the old `check_follow` until Phase 3, and re-point criterion 2.6 accordingly.
- **Decision**: FIXED — Phase 2 is additive, Phase 3 switches the shell and CLI and removes the old route; criterion 2.7 added (full suite green). One departure from the fix as written: `context_frames` stays in Phase 3, because moving it would change the old route's bytes a phase early

### F3 — Nothing in Phases 1–3 would fail if the zoom tightened at the wrong moment

- **Severity**: ⚠️ WARNING
- **Impact**: 🔎 MEDIUM — real tradeoff; pause to reason through it
- **Dimension**: End-State Alignment
- **Location**: Phase 3 tests (`test_operator_rule_width_spans_its_range`), Phase 5 motion bounds, Testing Strategy
- **Detail**: The slice's promise is about *when* the frame is tight. The automated assertions
  pin range (426–607), containment, reversal counts, rate and determinism — properties of the
  mechanism. Research's own finding 7 shows the rejected ball-travel rule also reaches 426 and
  608 on both windows while going **wide at both decisive moments**: it would pass
  `test_operator_rule_width_spans_its_range` unchanged. In window A that test is satisfied by
  the dead tail alone (the cross never goes below 451). So through Phase 3 the zoom is measured
  only against itself, and the first check of the promise is the user's eye in Phase 4. The
  promise is assertable on the evaluation windows without any taste: measured here with the
  plan's rule (r = 0.1, 10 s context), median width per named stretch is **607 px** in A's
  build-up (t=0–14 s), **466** at A's cross (t=16–34 s), **578** in B's build-up (t=0–52 s) and
  **426** at B's shot (t=54–58 s).
- **Fix**: Add `test_operator_rule_is_wide_in_the_build_up_and_tight_at_the_decisive_moment` to Phase 3's real-file tests: per-stretch medians on both windows with bounds that land with their measurement (for orientation: A build-up ≥ 590, A cross ≤ 500, B build-up ≥ 550, B shot ≤ 440). State in Testing Strategy that this pins the timing on two windows and nothing more.
  - Strength: The one assertion that separates the chosen signal from the rejected ones; uses stretches research already named.
  - Tradeoff: Bounds fitted to two windows; a deliberate change of signal has to re-measure them.
  - Confidence: HIGH — margins are wide (607 against 466; 578 against 426).
  - Blind spot: The stretch boundaries are research's reading of the footage, not data.
- **Decision**: FIXED — `test_operator_rule_is_wide_in_the_build_up_and_tight_at_the_decisive_moment` added to Phase 3; Testing Strategy says what it does and does not prove

### F4 — Phase 4 asks which rule, but what the user will see differs in tightness and rate, and those have no candidates and no way into Phase 5

- **Severity**: ⚠️ WARNING
- **Impact**: 🔎 MEDIUM — real tradeoff; pause to reason through it
- **Dimension**: End-State Alignment
- **Location**: Phase 4 (candidates, verdict record, manual points 4.5–4.8), Phase 5 Change 1
- **Detail**: The verdict has three values: operator, operator∨travel, fixed. Research F2 says
  what makes the picture nervous is how tight the crop goes, not the rule, and finding 7 says
  the operator rule's whole price sits at window B's shot, where 426 px meets the fastest ball
  (peak pan 3.21 against 1.23 crop-widths/s) — motion, which the new route does not remove. The
  only alternative on offer there is operator∨travel, which "barely zooms at all" in B (median
  588 of 608). So the likely honest answer — "operator, but not that tight" or "not that fast" —
  has no clip to confirm it: all candidates are rendered at one floor (426) and one rate (0.1).
  Points 4.5, 4.7 and 4.8 ask exactly these questions and end in "noted"; Phase 5 applies
  `PathParams.rule` only, so a note has nowhere to go. Research F5 said Open Question 3 (how
  tight) "gains weight"; the plan closes it by decision before the clips that could answer it
  exist. Separately, verdict (c) "keep the width fixed" is called legitimate, but then the
  slice's outcome in `change.md` is not delivered and the plan does not say what S-04's status
  is or what S-06 waits for.
- **Fix A ⭐ Recommended**: Add two candidates, `{A,B}-operator-486.mp4`, and the pairs `{A,B}-operator-426-vs-operator-486.mp4` (research's own conservative floor; about 80 s of render each). The verdict record carries `rule` **and** `w_min` (and `zoom_rate` if 4.7 says so); Phase 5 applies every recorded constant that was watched, and anything outside the rendered candidates goes back to the plan. Say what verdict (c) means for the slice: outcome not delivered, roadmap amended, not "done".
  - Strength: Turns three "noted" points into choices with material; keeps the rule and the tightness separable, which is the distinction F2 measured.
  - Tradeoff: Ten clips and eight pairs to watch instead of six and six.
  - Confidence: HIGH — the floor is data in `PathParams` already, so the candidates cost no code.
  - Blind spot: 486 is one alternative; the user may want a third value, which is a second round.
- **Fix B**: Keep six clips; state that Phase 4 decides the rule only and that a "too tight" or "too fast" note stops the slice and returns to `/10x-plan`.
  - Strength: Smallest viewing session.
  - Tradeoff: The most probable objection costs a full extra plan → render → view loop.
  - Confidence: MEDIUM — depends on the user's eye agreeing with 426 on first viewing.
  - Blind spot: None significant.
- **Decision**: FIXED via Fix A (user's choice) — four clips at 486 px, two more pairs, verdict carries rule and floor, Phase 5 applies both; verdict (c) spelled out

### F5 — The self-calibrated reference makes the zoom depend on where the window is cut

- **Severity**: ⚠️ WARNING
- **Impact**: 🔎 MEDIUM — real tradeoff; pause to reason through it
- **Dimension**: Architectural Fitness
- **Location**: decision table (Self-calibration), Critical Implementation Details step 2, Open Risks in the brief
- **Detail**: The reference is the 10th percentile of the smoothed box height over the samples
  the reader kept for this window. The brief lists the failure ("a clip whose operator never
  goes wide") as unmeasurable for lack of reel material. It is measurable on the evaluation
  windows by cutting them shorter, which is the shape S-05 will feed in (the CLI's own help
  example is a 10 s window). Measured: window A's cross, t=24–34 s, cut as a 10 s window with
  10 s of context calibrates to **103 px** and renders at a median **577 px**; the same source
  frames inside the 60 s window calibrate to 68 px and render at **469 px** (difference up to
  113 px on one frame). Over 590 ten-second windows of the match the reference spans
  62 / 80 / 145 px (p5 / p50 / p95), a factor of 2.3. S-03 fixed, with a named test, that "the
  camera path does not depend on where the window was cut" (`shell/tracking.py` docstring); the
  width now breaks that for the same frames, and it does so precisely on short windows around a
  decisive moment. Research's reason for self-calibration was that it "costs nothing and removes
  a constant"; its other benefit — per-clip adaptation — does not depend on it: F6 notes the
  480 / 580 px medians come "from the same constants".
- **Fix A ⭐ Recommended**: Make the reference data: `PathParams.ref_height = 68.0` (measured: 68.3 in A, 67.5 in B, 69.1 as the whole match's 10th percentile — research's "set by where the camera stands"), and drop the per-clip percentile.
  - Strength: Measured cut-independent — the same three stretches differ by at most 3 px between the 10 s and the 60 s cut; restores S-03's property; removes the percentile-method decision and the degenerate-reference case.
  - Tradeoff: The constant belongs to this recording's camera position; another recording needs its own value, set by hand until a per-recording calibration is its own change.
  - Confidence: MEDIUM — two windows and one match; the user chose self-calibration knowingly in research.
  - Blind spot: Whether the Phase 4 verdict changes between 68 and the per-clip value on the 60 s windows (medians measured within ~10 px).
- **Fix B**: Keep the per-clip percentile; add to Phase 4 one 10 s cut of A's cross rendered next to the same seconds of the 60 s clip, and record the cut-dependence as an accepted risk handed to S-05.
  - Strength: The user sees the effect and decides; no change to the rule.
  - Tradeoff: The defect ships if accepted, and S-05 assembles exactly such windows.
  - Confidence: MEDIUM.
  - Blind spot: How often named windows fall in the affected 5–10%.
- **Decision**: FIXED via Fix A (user's choice) — `ref_height = 68.0` in `PathParams`, per-clip percentile dropped; unit and real-file tests on independence of the cut

### F6 — Three silent ffmpeg failures leave stderr empty, and no assertion looks at pixels

- **Severity**: ⚠️ WARNING
- **Impact**: 🏃 LOW — quick decision; fix is obvious and narrowly scoped
- **Dimension**: Blind Spots
- **Location**: Critical Implementation Details ("The command file, stated once"), Phase 2 `sendcmd_text`, Phase 3 Renderer and tests, Phase 5 tremor assertion
- **Detail**: The two defences are sound for what research measured: `RenderWindows`' invariants
  cover the silent clamps (measured again here: x past the edge, `scale w 0` and a scaled frame
  smaller than the crop all exit 0 with empty stderr and a wrong picture — all three are
  excluded by the invariants), and an invalid `scale` expression does write to stderr. But three
  further modes, measured on a synthetic clip, exit 0 with **empty stderr** and the right frame
  count: a misspelt target (`scal w …` — ignored), an unknown command name (`crop z 5` —
  ignored), and a timestamp 0.1 ms after the frame's (`0.2001` — the command lands **one frame
  late**). The last one is not hypothetical: the example writes timestamps with four decimals,
  which is exact at 50 fps and rounds up on roughly half the frames at 30000/1001, 24 or 60 fps;
  "strictly increasing" does not catch it, and the plan leaves the format to the implementer.
  More generally, every guarantee about the rendered picture — `check_follow` "judging what is
  rendered", the ≤ 0.5 px tremor — is arithmetic on the arrays the commands are built from; it
  holds only if ffmpeg applies each command on its frame with the mapping the plan assumes. That
  is true on this build (measured: geometry changes at frames 10 and 20 exactly as commanded;
  the bar's centre at 605.98 / 505.98 / 539.52 px against 606.0 / 506.0 / 539.5 from the plan's
  mapping), but no test in the plan would notice if it stopped being true.
- **Fix**: (1) Fix the timestamp rule in the plan: `floor(n·10⁶/fps)` microseconds written with six decimals, with a named unit test at 30000/1001 fps. (2) Add one integration test on a synthetic source generated with ffmpeg's `lavfi` (a vertical bar on black; no `transfer-*/`, about a second): render through `render_clip` with a hand-built `RenderWindows` that pans at one frame and zooms at another, and assert the bar's position per output frame against the plan's mapping. It closes all three modes at once and is the only assertion that looks at what is rendered.
- **Decision**: FIXED — floor-microsecond timestamps with a unit test at three frame rates; `test_rendered_bar_sits_where_the_geometry_says` and criterion 3.8

### F7 — Of F9's three risks, two are closed by measurement and the third by a coarse figure plus the eye

- **Severity**: ℹ️ OBSERVATION
- **Impact**: 🏃 LOW — quick decision; fix is obvious and narrowly scoped
- **Dimension**: Blind Spots
- **Location**: "The render route, measured"; Phase 4 manual point 4.3; Performance Considerations
- **Detail**: Cost (68–83 s against 71–107 s, operator rule on both windows) and byte identity
  (window B twice, one sha256, re-pinned by `test_scale_route_render_is_byte_identical_twice`)
  are measured on the real recording — closed. Shimmer is measured as the whole-frame mean
  |frame difference|: it did cover a changing scale factor (the width moves 426–526 px in the
  stretch used, checked here), and it shows no added energy, but a whole-frame mean cannot see a
  local flicker on turf, and the plan rightly hands the rest to Phase 4. Two gaps remain. The
  evidence is not reproducible: the planning session's clips and the `final.py` its scripts
  import lived in a scratchpad that no longer exists, so the table is all that is left of the
  comparison. And "render time in minutes" is in the Desired End State with no criterion
  anywhere that records a render's seconds.
- **Fix**: Make 4.3 say where to look — the turf during the width ramps (window A around t=14–18 s and t=34–41 s, window B around t=52–56 s), new clip against the fixed one — and have the Phase 4 render snippet print each render's wall time into the phase notes.
- **Decision**: FIXED — 4.3 names where to look; the Phase 4 snippet prints wall times and lives in `follow-ups/phase-4-viewing.md`

### F8 — The route change answers Open Roadmap Question 7 inside a slice whose `change.md` lists it as out of scope

- **Severity**: ℹ️ OBSERVATION
- **Impact**: 🏃 LOW — quick decision; fix is obvious and narrowly scoped
- **Dimension**: Architectural Fitness
- **Location**: "The render route, measured" (last paragraph); `change.md` Out of scope; roadmap Open Question 7
- **Detail**: No scope of S-05 or S-06 enters the plan, and none of the plan's own "not doing"
  items reappears in a phase. The one widening is deliberate and the user's: the `scale` route
  is adopted here, which changes every `--tracking` render from Phase 3 on, whatever the Phase 4
  verdict, and settles Question 7. But `change.md` still lists "the cause of the residual tremor
  (Question 7)" as out of scope and the roadmap still routes it to S-06's list, and no phase
  updates either — the next session reading the identity file gets the opposite of the plan. A
  run without `--tracking` also keeps the old chain, so two render chains are maintained from
  here on; the plan says so only in Migration Notes.
- **Fix**: Add a line to `change.md` now (route change in scope by the user's decision of 2026-12-05, Question 7 absorbed) and a step to Phase 5 or to the archive notes: mark roadmap Question 7 resolved by S-04 once 4.3 is confirmed.
- **Decision**: FIXED — line added to `change.md`; Phase 5 Change 4 marks roadmap Question 7 resolved

### F9 — Small inconsistencies an implementer would trip over

- **Severity**: ℹ️ OBSERVATION
- **Impact**: 🏃 LOW — quick decision; fix is obvious and narrowly scoped
- **Dimension**: Plan Completeness
- **Location**: Critical Implementation Details (command-file example, geometry); Desired End State; Implementation Approach; Phase 4 criterion 4.2
- **Detail**: (a) The command-file example's third line, `scale h 1913 … crop y 4`, violates the
  invariants stated two paragraphs below it (`S_h ≥ 1920`, `y ≤ S_h − 1920`); copied into a
  fixture it is a rejected file. (b) `y = round((S_h − 1920)/2)` is a tie on every odd `S_h`
  and the plan does not name the rounding; `numpy.round` goes to even and gives uneven steps
  (0, 1, 2, 2, 2, 3, 4 for `S_h` = 1921…1927) — S-03 named its tie rule for exactly this
  reason. (c) The tremor bound is "≤ 0.4 px RMS" in the Desired End State and "≤ 0.5" in Phase 5
  and the brief. (d) The Implementation Approach says the fixed-width baseline (1.00 px RMS) "is
  the baseline Phase 3 asserts against", but Phase 3 has no tremor assertion; the route ships in
  Phase 3, so its bound belongs there rather than in Phase 5. (e) Criterion 4.2 is "asserted by
  the render snippet printing each check's counts" — not a command, and the snippet lives only
  in phase notes.
- **Fix**: Correct the example to a valid line (for instance `scale w 3424, scale h 1926, crop x 1437, crop y 3`); state `y = (S_h − 1920) // 2`; use one tremor bound and move its assertion to Phase 3 (it is computed from geometry arrays at the fixed rule); have the Phase 4 snippet exit non-zero when a check fails and keep it in `follow-ups/phase-4-viewing.md`.
- **Decision**: FIXED — valid example line, `y = (S_h − 1920) // 2`, one tremor bound (0.5) asserted in Phase 3, snippet exits non-zero
