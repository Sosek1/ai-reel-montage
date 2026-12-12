<!-- IMPL-REVIEW-REPORT -->
# Implementation Review: Adaptive Zoom (S-04)

- **Plan**: `context/changes/adaptive-zoom/plan.md`
- **Scope**: Full plan (phases 1–5)
- **Reviewed phases**: 1, 2, 3, 4, 5
- **Date**: 2026-12-12
- **Verdict**: NEEDS ATTENTION (triaged 2026-12-12: 6 fixed, 1 closed by the user, F3 held for a user decision, F6 pending with it)
- **Findings**: 0 critical, 6 warnings, 3 observations

## What was checked, and how

The central question of this review was not "do the tests pass" but **whether the tests prove the
slice's thesis or only the code's consistency with itself**. Test bodies were read, not names.
Beyond reading, four things were measured on the real tracking file in this session:

| Probe | Result |
| --- | --- |
| `REEL_REQUIRE_SOURCE=1 uv run pytest` | 262 passed in 218 s; mypy, ruff check, ruff format all clean |
| Per-stretch median width, every rule, both windows | see F2 |
| Tremor in x **and in y**, scale steps per window | see F3 |
| Deliberate break: revert `PathParams.rule` to `"fixed"`; separately revert `w_min` to 426.0 | **both leave the suite green** — see F1 |

What holds up well, and is worth saying before the findings:

- **The pure core is clean and the seam survived.** `core/` imports nothing forbidden, `zoom.py`
  takes only `numpy` and `core.smoothing`, `_smoothed_grid` still carries its seam docstring and
  the S-03 bounds became per-sample arrays without disturbing the clamp, the rounding, the
  fallback flags or the check — exactly what the S-03 review predicted. Determinism is pinned at
  the array level (`test_same_track_gives_identical_geometry_bytes`, a fresh-process sha256) and
  end to end through the CLI (`test_cli_smoothed_clip_is_byte_identical_on_a_second_run`).
- **The zoom unit suite is real.** `tests/unit/test_zoom.py` pins the cone's guarantees as
  properties (never below its input, exact rate cap, symmetry, tightest such envelope), proves
  the ordering claim (`test_smoothing_comes_before_the_envelope`), proves independence of where
  the series is cut, and — importantly — `test_ball_y_is_inside_the_band_at_every_sample` has
  teeth: delete the `np.fmax(envelope, vertical)` join and it fails. The vertical guardrail is an
  asserted property of the rule, not only a downstream check.
- **Containment compares file positions to rendered geometry, in both axes.**
  `check_follow` maps the integer window back to source coordinates; `test_check_judges_the_rendered_window`
  proves it judges the clamped window rather than the ideal one, and
  `test_ball_is_inside_the_crop_over_the_whole_match` (283 155 / 283 155, fixed rule) and
  `test_operator_rule_keeps_the_ball_inside_over_the_whole_match` (97 one-minute windows) apply it
  to the whole match. This part of the thesis is proved, not asserted.
- **The silent-failure defences are the right three, and they are tested.** x can no longer be
  clamped by ffmpeg because `scale_geometry` clips it and `RenderWindows` validates it on
  construction; a logged-but-ignored command fails the render via the stderr rule
  (`test_render_fails_when_ffmpeg_writes_to_stderr`); and the failures that leave stderr empty —
  a misspelt target, a late timestamp — are caught by `test_rendered_bar_sits_where_the_geometry_says`,
  which decodes pixels and checks the bar's centroid **and the frame on which each change lands**.
  That last test is the one the research findings actually demanded, and it does the job.
- **Phase 3's removal was complete.** No `CropPath`, `crop_path`, `crop_x_expression`,
  `even_round_up`, `ball_inside` or `MAX_EXPRESSION_CHARS` remains in `src` or `tests`; no
  orphaned helpers; every public name added by this slice has a caller.
- **No scope creep into S-05 or S-06.** No assembly, no concat, no verdict machinery, no CLI flag
  for zoom parameters.

## Verdicts

| Dimension | Verdict |
|-----------|---------|
| Plan Adherence | WARNING |
| Scope Discipline | PASS |
| Safety & Quality | WARNING |
| Architecture | PASS |
| Pattern Consistency | PASS |
| Success Criteria | FAIL |

► **Overall: NEEDS ATTENTION.** Nothing is broken and nothing is unsafe. What is missing is
evidence: the suite is green with the slice's own deliverable reverted, and the outcome the
roadmap claims is not what the shipped default produces on one of the two evaluation windows.

## Findings

### F1 — Neither half of the user's verdict is pinned by any test

- **Severity**: ⚠️ WARNING
- **Impact**: 🔬 HIGH — architectural stakes; think carefully before deciding
- **Dimension**: Success Criteria
- **Location**: `src/ai_reel_montage/core/camera.py:204-205`, `tests/integration/test_camera_path.py:215-249`
- **Detail**:
  Phase 5's whole purpose was "the verdict becomes the default". Measured in this review, by
  editing the default and running the suite:

  | Deliberate break | Result |
  | --- | --- |
  | `rule: Rule = "operator-travel"` → `"fixed"` | **262 passed** (full suite, `REEL_REQUIRE_SOURCE=1`) |
  | `w_min: float = 486.0` → `426.0` (the candidate the user rejected) | **241 passed** (unit + both integration files that touch the default) |

  The reason is that every assertion made at the default is an *upper* bound that the fixed rule
  satisfies more easily: pan/zoom reversals, RMS and peak acceleration, peak pan and tremor all
  improve when the width stops moving. The one assertion that looks like a floor check,
  `assert float(path.width.min()) >= PathParams().w_min - 1e-9`
  (`test_camera_path.py:248`), reads the default on both sides of the comparison, so it is true
  for any floor whatsoever.

  The plan's Testing Strategy states the opposite: *"The motion and tremor bounds prove the
  shipped rule is the one that was watched, not a near miss."* As implemented they do not. The
  plan shares the blame here — it never asked for a lower-bound assertion — but the consequence
  is live: a future edit can silently undo the user's verdict and every gate stays green.

  Related gap of the same kind: the whole-match containment sweep
  (`test_operator_rule_keeps_the_ball_inside_over_the_whole_match`) runs `operator` at 426 px, so
  the shipped `operator-travel` at 486 px has never been checked over the match. The default's
  widths are pointwise ≥ the operator rule's, so y containment follows, but x containment does
  not follow mechanically — the offset limit is a *share*, so the margin ratio, not the margin, is
  what is preserved.
- **Fix A ⭐ Recommended**: Add one default-rule test that fails if the verdict is reverted:
  assert the per-stretch width signature measured at `PathParams()` (window A 608 → 537, window B
  580 → 608), that `path.width.max() - path.width.min()` exceeds a measured lower bound on both
  windows, and that `path.width.min()` is within a pixel of 486 on window A — then parametrize the
  whole-match sweep over `OPERATOR` and `PathParams()`.
  - Strength: Turns the verdict into a regression bound in the same style the repository already
    uses for motion and tremor, and the figures exist (measured above and in `phase-4-viewing.md`).
  - Tradeoff: One more real-recording test; the whole-match sweep roughly doubles in wall time.
  - Confidence: HIGH — the numbers were measured in this review on this build.
  - Blind spot: Bounds measured once; the margin to pick (1.3× is the house rule) is a judgement.
- **Fix B**: Record the gap in `change.md` as a known limit and leave the tests as they are.
  - Strength: Costs nothing; the user has already accepted the clips by eye.
  - Tradeoff: The gate stays blind to a reverted verdict for the rest of the project's life, and
    S-05/S-06 inherit it.
  - Confidence: MEDIUM — acceptable only if S-04's constants are never touched again.
  - Blind spot: S-05 will render many windows with these defaults; a silent revert would be
    attributed to S-05.
- **Decision**: FIXED via Fix A (2026-12-12) — `test_the_default_rule_is_the_verdict_that_was_watched` added with the measured default-rule figures; the whole-match sweep is parametrized over `OPERATOR` and `PathParams()` (both pass, 283 155 tracked frames each); the self-referential floor assertion now reads the literal 486.0. Re-ran both deliberate breaks: reverting the rule to `"fixed"` and lowering the floor to 426 px each fail the new test.

### F2 — At the shipped default the thesis is inverted on window B, and no test or artefact says so

- **Severity**: ⚠️ WARNING
- **Impact**: 🔬 HIGH — architectural stakes; think carefully before deciding
- **Dimension**: Plan Adherence
- **Location**: `tests/integration/test_camera_path.py:169-179`
- **Detail**:
  `test_operator_rule_is_wide_in_the_build_up_and_tight_at_the_decisive_moment` is the one test
  that carries the slice's thesis. It runs `OPERATOR = PathParams(rule="operator", w_min=426.0)` —
  a configuration that was watched in phase 4 and **not chosen**. Median width per named stretch,
  measured in this review:

  | Rule | A build-up (0–14 s) | A decisive (16–34 s) | B build-up (0–52 s) | B decisive (54–58 s) |
  | --- | --- | --- | --- | --- |
  | `operator`, 426 (what the test asserts) | 606 | 465 | 580 | **426** |
  | **`operator-travel`, 486 (shipped default)** | 608 | 537 | 580 | **608** |

  On window B the shipped rule is at its **widest** at the decisive moment — wider than during the
  build-up. The thesis "wide while the play builds, tight at the decisive moment" is delivered on
  window A (608 → 537) and inverted on window B. This is not a bug: the travel envelope is doing
  exactly what research finding 7 designed it to do ("restores window B's calm"), and the user
  chose it after watching. But the test's bound of ≤ 440 px at B's decisive moment is below the
  shipped floor of 486 px, so the shipped rule *cannot* pass its own thesis assertion there, and
  nothing in the repository records that.

  Meanwhile `roadmap.md:47` and `:115` still state the outcome as "wide while play builds and
  tight at the decisive moment", and `:124` records it as delivered. S-06 is specified to judge
  reels against exactly that sentence, and will start from a claim that holds on half the
  evaluation set.
- **Fix A ⭐ Recommended**: Record the trade honestly where the next slice will read it — amend
  the roadmap's S-04 "Delivered" line and `change.md` to say that the chosen rule tightens on the
  build-up/decisive contrast in window A and deliberately stays wide at window B's decisive moment
  because the ball travels there, with the measured figures; and add the shipped rule's own
  per-stretch figures as a test (see F1 Fix A).
  - Strength: Keeps the user's verdict intact and stops S-06 from measuring the product against a
    sentence it was not built to satisfy.
  - Tradeoff: The roadmap's outcome line becomes longer and less quotable.
  - Confidence: HIGH — the numbers are measured; the design intent is written down in research
    finding 7 and the phase-4 notes.
  - Blind spot: Whether the user reads the window B behaviour as a shortfall at all has not been
    asked; they called operator∨travel "the most balanced of the three".
- **Fix B**: Treat it as a product question and put it to the user before archiving: is a rule
  that stays wide when the ball travels fast the intended reading of "tight at the decisive
  moment", or should the travel envelope be capped so window B can still tighten?
  - Strength: Settles the outcome claim at its source rather than re-wording it.
  - Tradeoff: Reopens a verdict the user has already given; possibly a new candidate rate/cap and
    another viewing round.
  - Confidence: MEDIUM — depends entirely on the user's intent, which the phase-4 notes do not
    separate from the overall "most balanced" judgement.
- **Decision**: FIXED via Fix A (2026-12-12, user) — recorded as a **change of understanding**, not a shortfall: S-04's Outcome line in `roadmap.md` is revised ('the zoom follows how close the action is, not how important the moment is'), with the reason (tightening on a fast-travelling ball would lose the action) and the measured figures; the slice table row, the backlog row and `change.md` carry it; S-06's entry now says to judge against the revised sentence and names 4.5/4.6 as still open.

### F3 — The tremor measure is x-only; the adaptive rules add a vertical tremor the fixed route does not have

- **Severity**: ⚠️ WARNING
- **Impact**: 🔎 MEDIUM — real tradeoff; pause to reason through it
- **Dimension**: Safety & Quality
- **Location**: `tests/metrics.py:92-109`, `tests/integration/test_camera_path.py:191-212`
- **Detail**:
  This is the finding the "feeling vs measurement" discrepancy at row 5.10 points at. `tremor()`
  measures one thing: the horizontal rounding error of the integer geometry against the unrounded
  path. It does not look at y, and it does not look at pixels. Measured in this review on both
  evaluation windows:

  | Window / rule | x RMS | x worst jump | **y RMS** | **y worst jump** | scale-factor changes per 3 000 frames | integer y steps |
  | --- | --- | --- | --- | --- | --- | --- |
  | A fixed | 0.280 | 0.99 | **0.000** | **0.000** | 0 | 0 |
  | A default (op-travel, 486) | 0.273 | 0.98 | **0.212** | **0.500** | 801 | 623 |
  | B fixed | 0.280 | 0.99 | **0.000** | **0.000** | 0 | 0 |
  | B default (op-travel, 486) | 0.289 | 0.97 | **0.297** | **0.500** | 901 | 522 |

  Three things follow. First, the adaptive route genuinely carries motion the fixed route does
  not — a vertical rounding tremor of the same order as the horizontal one, which is exactly zero
  when the width never moves. Second, the whole picture is resampled at a different scale factor
  roughly every third or fourth frame; scaler aliasing on grass is the classic way that reads as
  crawl, and no metric in this repository can see it (the planning session's grass-shimmer figure
  was a whole-frame mean, and phase 4's point 4.3 was a human check on the *pairs*). Third,
  `roadmap.md:194` marks Open Question 7 resolved on the strength of the x-only figure.

  So the honest answer to "does the metric measure what the eye sees" is: **no, not entirely**.
  The claim the suite actually supports is "the horizontal rounding tremor is ≤ 0.5 px RMS and no
  longer grows as the crop tightens". The user's 5.10 remark is not contradicted by the
  byte-identity argument — byte identity only establishes that phase 4 and phase 5 showed the same
  pixels, not that the measure covers what was seen (see also F6 on how those pixels were shown).
- **Fix**: Extend `tremor()` to the vertical axis (the same ideal-vs-actual difference with
  `scaled_h`/`y`), assert both axes on both windows at the default, and amend the Question 7
  resolution in `roadmap.md` and the README's "steady to under half an output pixel" sentence to
  say which axis and which artefact the figure covers — leaving scaler aliasing named as
  unmeasured and judged by eye.
  - Strength: Cheap (the geometry is already in `RenderWindows`), closes the axis gap, and stops a
    measured claim from standing in for an unmeasured one.
  - Tradeoff: The vertical figure will need its own measured bound, and the Question 7 entry
    becomes qualified rather than clean.
  - Confidence: HIGH — measured above; the fixed-rule zeros make the contrast unambiguous.
  - Blind spot: Whether vertical tremor or scaler aliasing is what the user actually saw is still
    untested; only a viewing designed for it (F6) would tell.
- **Decision**: FIXED by measurement, not by tuning (2026-12-12, user). `tremor()` now covers the vertical axis by the same method, and both axes are asserted on both windows at the default rule. Measured: y 0.21-0.32 px RMS, jumps to 0.99 px, against **0.000 in y at a fixed width** — the vertical tremor is entirely the zoom's. Per axis the ≤ 0.5 px claim survives; the corner total is 0.37 px (A) / 0.44 px (B) against 0.28 px fixed, so the plan's "independent of width" does not hold in the corner and the headroom behind the claim is 0.06 px, not 0.22 px — stated plainly in the roadmap, the README and `change.md` rather than absorbed by a looser bound. Bounds: 0.5 px RMS per axis and at the corner (the plan's own claim, kept instead of 1.3x the measurement), 1.6 px horizontal and 1.3 px vertical jumps. **Not optimised**: no rule change, no tuning. The residue is roadmap Open Question 8, the successor to Question 7. A forced-constant-width CLI option was declined as a deliberate decision (zoom flags are out of scope; it would hand the user a diagnosis about an unmeasured problem). Found while measuring, and worth knowing: the RMS also contains a static placement offset (0.09-0.18 px in y, ~0 in x) that no eye can see, so the jump is the motion figure — documented in `Tremor` itself.

### F4 — The worst-jump figures are computed and never asserted on real material

- **Severity**: ⚠️ WARNING
- **Impact**: 🏃 LOW — quick decision; fix is obvious and narrowly scoped
- **Dimension**: Success Criteria
- **Location**: `tests/integration/test_camera_path.py:200-201`, `:211-212`
- **Detail**: `Tremor` carries `centre_jump` and `edge_jump`, the plan's own route table claims
  "worst jump ≤ 1.2 px" against the old route's 3.5–6.9 px, and the integration tests assert only
  `centre_rms` and `edge_rms`. Measured now: 0.97–0.99 px at the centre, 1.19–1.21 px at the edge —
  at the plan's stated limit. A regression that leaves RMS low while tripling the worst jump would
  pass, and a single-frame jump is precisely what reads as a flick to the eye. (The only jump
  assertion in the suite is `result.edge_jump < 3.0` on a synthetic path in
  `tests/unit/test_metrics.py:53`.)
- **Fix**: Assert `centre_jump` and `edge_jump` against a measured bound (≈1.3× of 1.21 px) in the
  two integration tremor tests, in the same commit as the measurement.
- **Decision**: FIXED (2026-12-12) — `_assert_tremor` now bounds `centre_jump` and `edge_jump` at 1.6 px (measured 0.96-0.99 and 1.19-1.21) alongside the RMS, in both integration tremor tests.

### F5 — `test_the_fixed_rule_reproduces_a_constant_width_path` no longer tests the fixed rule

- **Severity**: ⚠️ WARNING
- **Impact**: 🏃 LOW — quick decision; fix is obvious and narrowly scoped
- **Dimension**: Success Criteria
- **Location**: `tests/unit/test_camera.py:406-416`
- **Detail**: The test calls `_camera(track, frames)` with no params, which since phase 5 means
  `rule="operator-travel"`, and its track (`_sampled`) carries no `box_height`. It therefore
  passes through the degenerate branch ("fewer than two finite box heights → the ceiling") and
  asserts the ceiling. The name promises coverage of the fixed rule that the body no longer
  provides — a test whose meaning the phase-5 default flip quietly removed. The same applies more
  broadly: every `DEFAULT_PARAMS` test in `tests/unit/test_camera.py` runs through that degenerate
  branch, which is fine for the path assertions but means the unit tier exercises no varying width
  at the default.
- **Fix**: Pass `PathParams(rule="fixed")` explicitly in that test (restoring what the name says),
  and add one unit case that gives a `DEFAULT_PARAMS` track real `box_height` values so the
  default rule's wiring is covered at the unit tier too.
- **Decision**: FIXED (2026-12-12) — `test_the_fixed_rule_reproduces_a_constant_width_path` passes `PathParams(rule="fixed")` explicitly again, and `test_the_default_rule_varies_the_width_on_a_track_that_has_box_heights` covers the shipped default at the unit tier with real box heights.

### F6 — The acceptance evidence was watched at half width; the one full-frame viewing is the one that read as shakier, and it left no note

- **Severity**: ⚠️ WARNING
- **Impact**: 🔎 MEDIUM — real tradeoff; pause to reason through it
- **Dimension**: Success Criteria
- **Location**: `context/changes/adaptive-zoom/follow-ups/phase-4-viewing.md`, `change.md:39`
- **Detail**: Phase 4's verdict — including points 4.1–4.3, on which Open Question 7's resolution
  rests — was formed on eight `hstack` pairs, 2160x1920 for two 1080-wide clips side by side. On
  any screen each clip is shown at roughly half its delivered size, which is the single most
  effective way to hide sub-pixel tremor and scaler crawl. Row 5.10 was the first and only
  viewing of a clip on its own, and it is the viewing at which the user raised a feeling of more
  shake. That is a coherent story, not a contradiction, and the byte-identity check — correct in
  itself — answers a question nobody asked (whether the files changed) rather than the one raised
  (whether the artefact is steady when watched as delivered).

  The record makes this hard for the next slice to pick up: `phase-4-viewing.md` ends at the
  phase-4 verdict, there is no phase-5 viewing note, and the only trace of 5.10 and of the shake
  remark is one sentence inside `change.md`'s epilogue. S-06's whole job is to read these notes.
- **Fix**: Write a short `follow-ups/phase-5-viewing.md` recording 5.10 as it happened — what was
  watched, how (single clip, full frame, against what), the shake remark, the byte-identity check
  and what it does and does not settle — and ask the user for one targeted re-watch of
  `out/s04-A.mp4` and `out/s04-B.mp4` full-frame next to `out/s04/{A,B}-fixed.mp4` at the same
  size, so the question "is it the zoom or the viewing" is answered before S-06 depends on it.
  - Strength: Costs one viewing; converts an unexplained impression into either a closed point or
    a measured finding, and gives S-06 a record it can act on.
  - Tradeoff: Reopens a point the user has already waved through ("załóżmy że jest okej").
  - Confidence: HIGH — the pair geometry is recorded in the viewing file; the asymmetry is factual.
  - Blind spot: The user's viewing conditions in each session are unknown; the half-width
    explanation is the most likely one, not an established one.
- **Decision**: ACCEPTED as the recommendation, and written down as a return point (2026-12-12, user: the recommendation is sound, but record the conclusions in case S-06 brings him back to the vertical tremor). The missing phase-5 viewing note now exists — `context/changes/adaptive-zoom/follow-ups/phase-5-viewing.md` — and holds four things: what was watched at 5.10 and what the user actually said, unembellished; the asymmetry of the evidence stated as the reason this is open (phase 4 judged steadiness on half-width pairs, the single full-size viewing read as shakier and was never repeated); the state of knowledge, including that the vertical tremor is entirely the zoom's and that scaler aliasing is unmeasured and the first thing to measure; and the condition for coming back — one ten-second full-size comparison against the fixed-width render during S-06's viewing, what would make it real work, and what would close it. Roadmap Open Question 8 and the S-06 slice entry both route there, and `change.md` names it in the hand-off. The finding stays open on purpose: it is a question for S-06's viewing, not unfinished work in S-04.

### F7 — Verdict points 4.5, 4.6 and 4.7 were never discussed, and 4.7 was a gate

- **Severity**: 📋 OBSERVATION
- **Impact**: 🏃 LOW — quick decision; fix is obvious and narrowly scoped
- **Dimension**: Plan Adherence
- **Location**: `context/changes/adaptive-zoom/follow-ups/phase-4-viewing.md:62-66`, `change.md:39`
- **Detail**: The viewing record and the epilogue are commendably honest that 4.5 (goalmouth
  tightness at 426 px), 4.6 (dead time in window A) and 4.7 (the zoom rate) were not discussed and
  carry no user judgement. Worth separating one of them out: 4.7 was not a note, it was a gate —
  the plan said a "mechanical" answer returns the slice to `/10x-plan` for a second candidate
  rate. `zoom_rate = 0.1` now ships as the product default having never been examined on its own.
  4.5 and 4.6 are genuinely bounded by the chosen floor and by the S-05 scope note respectively.
- **Fix**: Either ask the user the single question 4.7 asks, as part of the F6 re-watch, or record
  in `change.md` that the rate ships unexamined and name it as the first constant to revisit if
  S-06's verdict mentions the zoom.
- **Decision**: CLOSED (2026-12-12, user) — the zoom rate reads as intended and stays at r = 0.1; recorded in `phase-4-viewing.md`, `change.md` and the roadmap's Delivered line. 4.5 and 4.6 remain unresolved, with no agreement recorded, and S-06 is pointed at them.

### F8 — The thesis test's discriminating power is asserted in a comment, not by a test

- **Severity**: 📋 OBSERVATION
- **Impact**: 🏃 LOW — quick decision; fix is obvious and narrowly scoped
- **Dimension**: Success Criteria
- **Location**: `tests/integration/test_camera_path.py:172-173`
- **Detail**: The comment reads "This is the assertion the rejected ball-travel rule fails". A
  ball-travel-only rule is not implemented (`Rule` is `fixed | operator | operator-travel`), so the
  claim cannot be checked from the repository — it comes from the research prototype. A reader a
  year from now has no way to confirm that the test separates the chosen signal from the rejected
  one. Also worth noting that window B's half of the assertion (≤ 440 px) sits one pixel group
  above the 426 px floor it is run at, so on that window the test effectively asserts "the width
  reaches its floor here" rather than a graded tightness.
- **Fix**: Cite the research finding and table by number in the comment instead of asserting an
  untestable counterfactual, or state the measured figure the rejected rule gave on that stretch.
- **Decision**: FIXED (2026-12-12) — the comment now cites research findings 6 and 7 instead of the untestable counterfactual, and says plainly that on window B the bound asserts 'the width reaches its floor on this stretch'.

### F9 — Nothing here blocks S-05, but `cli._follow` grew while still carrying the S-02 review's F5

- **Severity**: 📋 OBSERVATION
- **Impact**: 🏃 LOW — quick decision; fix is obvious and narrowly scoped
- **Dimension**: Architecture
- **Location**: `src/ai_reel_montage/cli.py:100-131`
- **Detail**: Checked specifically for S-05 friction, and the news is mostly good: every window
  renders in its own `render_clip` call with its own `sendcmd` file and lands at 1080x1920, so
  concatenation is unaffected; `ref_height` is a constant of the recording rather than of the clip,
  so two windows cut from the same match get comparable widths and a cut between them will not
  jump for an arithmetic reason; the cone caps the rate within a window, which is the right scope
  for hard cuts. Two things to carry forward. (1) The S-02 review's F5 — move read → path →
  geometry → check out of `cli.py` into a shell-level function called once per window — is still
  open, and this slice made `_follow` larger (it now owns the geometry and the width summary).
  S-05 needs exactly that function per window, so it is the natural place to do it. (2) Clip-relative
  `sendcmd` timestamps plus the baked-in frame-0 values mean a single ffmpeg run spanning several
  windows is not possible without reworking both; per-window renders plus concat is the only route
  this design supports, which matches the roadmap's intent but should be a conscious choice in
  S-05's plan rather than a discovery.
- **Fix**: Note both points in `change.md`'s hand-off so S-05's research starts from them; no code
  change in this slice.
- **Decision**: FIXED (2026-12-12) — both points written into `change.md` as an explicit hand-off to S-05 (S-02 F5 still open and `cli._follow` grown; clip-relative `sendcmd` timestamps mean per-window renders plus concat).
