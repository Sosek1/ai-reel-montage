# Adaptive Zoom (S-04) Implementation Plan

## Overview

The crop width becomes a function of time: wide while the play builds, tight at the decisive
moment, never losing the ball. The width is driven by the source operator's own zoom (the median
player bounding-box height against a reference height that is data), smoothed first, joined with
a vertical term that keeps the ball inside in y, rate-capped by a log-domain cone dilation, then
fed as per-frame bounds into the existing path smoother. The render
moves to a `sendcmd`-driven `scale` + fixed 1080x1920 `crop`, which was measured during planning
to cut the residual tremor 3–5× at no cost in render time or byte-reproducibility. This is
roadmap slice S-04 (FR-005, US-01).

**The one choice this plan does not make is the width rule** (research Open Question 1). The
user's first verdict was formed on clips carrying a tremor the new route removes, so the plan ends
the way S-03 did: Phase 4 re-renders the pairs through the product code and the user chooses by
watching. Phase 5 makes the verdict the default.

## Current State Analysis

- The crop has one fixed width for the whole clip: 608 px, computed by
  `centre_crop` (`src/ai_reel_montage/core/framing.py:29-39`), the widest 9:16 crop of a
  1080-high source. S-04 can only tighten (research finding 1).
- The path is S-03's order-2 L2 smoother with inclusion by reweighting
  (`src/ai_reel_montage/core/camera.py:157-192`, `_smoothed_grid`). Its `bounds` and `allowed`
  are scalars; the S-03 review checked that the seam holds for arrays (`change.md`).
- `PathParams.max_offset` is 280 px absolute (`core/camera.py:132-142`); below 560 px of width it
  would exceed the half-crop, so it must become a share (finding 2: 0.4605 holds the ball in at
  every width tried).
- `crop_x_expression` (`core/camera.py:272-280`) carries x as a flat-sum expression;
  `crop`'s `w`/`h` are **not** per-frame expressions (knowledge base A1), so the delivery
  mechanism changes to `sendcmd` regardless of anything else in this slice.
- `shell/tracking.py` reads only `ball.x`; the zoom signal needs each record's player `bbox`
  heights and the y-guardrail needs `ball.y`. The reader already materialises whole records
  (`ijson.items(stream, "frames.item")`), so both are new fields read from data already parsed.
- `check_follow` (`core/camera.py:252-269`) is the only guard against the right edge, judges x
  only, and must stay on the route to `render_clip` (S-02 F4, live per-frame from now on).
- `tests/metrics.py` counts reversals of crop x; with a varying width that mixes pan and zoom
  (finding 10: 69/min while the centre is at 391/min) and must be split.
- Evaluation clips from research exist in `out/s04-research/` (git-ignored), rendered on the old
  route; the user's verdict on them: closer, as intended, but shakier than the fixed crop.

## Desired End State

Running

```
uv run ai-reel-montage --input <recording.mp4> --tracking <full_match_tracks.json> \
  --window 18:35-19:35 --output out/s04-B.mp4
```

writes a 1080x1920 clip of 3 000 frames whose crop follows the smoothed path **and whose width
follows the chosen zoom rule**: wide while the play builds, tighter at the decisive moment, the
ball inside the crop in every tracked frame in x **and in y**, two runs byte-identical, render
time in minutes. The residual tremor of a motionless point is ≤ 0.5 px RMS (measured 0.29–0.37),
independent of how tight the crop goes — below today's fixed crop (1.00). The user has chosen
the width rule and the width floor by watching re-rendered pairs, and both are the default.

Verify with `REEL_REQUIRE_SOURCE=1 uv run pytest` and the manual steps in Phase 4.

### Key Discoveries:

- 608 px is the widest 9:16 crop; a per-frame width implies a per-frame height and y, and
  vertical centring is safe down to ~400 px (finding 1). On the scale route the window is exactly
  9:16 and the widest width is 607.5 px (`source_height·9/16`), continuous, not even-rounded.
- In x, containment is not the binding constraint: `max_offset` as a share (0.4605·w) plus the
  existing reweighting holds the ball in at every width tried (findings 2, 7). **In y it is**:
  y is centred and nothing follows the ball vertically, so the width itself must stay wide enough
  for the ball's y. Both evaluation windows keep the ball in y 427–810, which is why research saw
  100.0%; over the match (ball y 5–1074) the plan review measured 33 of 98 one-minute windows
  failing the y check at the operator rule, and 0 of 98 once a vertical term joins the envelope,
  with windows A and B unchanged (review F1).
- The only signal that marks the decisive moment in both windows is the source operator's own
  zoom: median player box height against a reference height (finding 6). The reference is the
  constant `ref_height = 68` px — 68.3 in A, 67.5 in B, 69.1 as the whole match's 10th
  percentile; it is set by where the camera stands. Research's per-clip percentile made the
  zoom depend on where the window is cut (window A's cross as a 10 s window: reference 103 px,
  median width 577; the same frames in the 60 s window: 68 px, 469 — review F5); with the
  constant the two cuts differ by at most 3 px.
- Order matters more than the smoother: smooth the signal (log box height, 0.15 Hz), then build
  the envelope, then cap the rate — 3–5 zoom reversals/min against 173–296 the other way round
  (finding 8).
- The cone dilation `v(t) = max_s env(s)·exp(−r·|t−s|)` is never below the envelope by
  construction, caps the rate at exactly `r`, is symmetric (anticipatory), O(n), deterministic
  (finding 9). No solver, no new dependency.
- The render route was measured in this planning session (see "The render route, measured"): the
  `scale` route wins on every measured axis and the whole F6 tremor-budget apparatus becomes
  moot, exactly as F7 predicted.
- ffmpeg silently clamps x and silently ignores invalid commands while exiting 0 (knowledge base
  A3.2/A3.3); `render_clip`'s frame-count guard sees neither, so the command file is validated
  before the render and stderr is treated as failure.
- `np.interp` carries the rate-capped width from the 16.67 Hz sample grid to 50 fps without
  overshoot (linear interpolation cannot leave the data range), so B3's PCHIP is not needed.

## What We're NOT Doing

- **No answer to Open Question 1 in this plan.** The width rule (fixed / operator-led /
  operator∨travel) and the width floor (426 or 486 px) are chosen by the user in Phase 4 by
  watching; `PathParams.rule` and `PathParams.w_min` are data.
- **No calibration of the reference height**, per clip or per recording: `ref_height` is a
  constant of this recording's camera position (review F5). Another recording needs its own
  value, set by hand until a per-recording calibration is its own change.
- **No dead-time rule** (user decision, 2026-12-05): window A's last 19 s go maximally tight and
  that is accepted. S-05 assembles windows a person named; if dead time matters there, it returns
  as its own change. The `liveness` threshold measured in research is recorded, not built.
- **No tremor budget and no per-clip tightness chooser** (F6/F8): on the scale route the tremor
  stops growing with tightness, so the budget has nothing to choose. The operator-led rule already
  adapts per clip at the level that reads content (median width 480 in A, 580 in B from the same
  constants).
- **No 9:16 lattice** (research "for the plan" point 8): the scale route renders an exactly-9:16
  window at any continuous width, so the lattice solves a problem the route no longer has.
- **No vertical camera motion**: y is centred, `y = (source_height − h)/2` (finding 1 measured it
  safe over the whole range; `change.md` puts it out of scope).
- **No player identity, no team/possession, no learned model, no pitch coordinates** — rejected
  with measurements in research (findings 4, 5; M.4).
- **No CLI flag for zoom parameters or rule** (S-03 precedent: parameters are data).
- **No `zoompan`, no `perspective`, no solver** (`linprog`/`lsq_linear`) — the chain needs none
  (finding 9; knowledge base C6 moot).
- **No `use_float=True` in ijson**: the reader keeps the `Decimal` parse path the ball reader
  depends on; the whole-pass cost with full records is measured at ~2.1 s per two windows and
  does not need beating.
- **No change to S-03's path smoothing** (cut-off 0.25 Hz, reweighting ×1.3, fallback rule) —
  the zoom is a second, slower variable on top of it.
- **No stored output hash; no claim across ffmpeg/scipy upgrades** (same status as S-03).
- **Slow-motion/zoom-punch, multi-window assembly, watchability verdict, implausible-jump
  rejection**: later slices or parked (`change.md`).

## Implementation Approach

The slice splits where numbers end and files begin, as S-01–S-03 did, and the pure part splits
once more so the zoom signal is proven before the camera rule consumes it.

1. **The zoom rule** (`core/zoom.py`, new): signal → envelope → cone → width series. `/10x-tdd`.
2. **The camera rule takes a per-frame width** (`core/camera.py`, `tests/metrics.py`): array
   bounds through the S-03 seam, share-based offset, scale-route geometry, split metrics —
   added next to the old route, which keeps rendering. `/10x-tdd`.
3. **Shell and CLI** (`shell/tracking.py`, `shell/video.py`, `cli.py`): the reader reads players
   and ball y, the render moves to the scale route behind a validated command file, the CLI
   switches and the old route is removed. `/10x-implement`.
4. **Re-rendered pairs and the user's verdict** (Open Question 1). `/10x-implement`.
5. **The verdict becomes the default**, metric assertions, README. `/10x-implement`.

### The render route, measured (decision 1, taken in planning 2026-12-05)

Research F3/F7/F9 left the route decision to this plan, to be settled by measurement, with three
named risks for the `scale` route. All three were measured in this planning session on the real
recording, with a prototype of the full chain (operator-led rule, both windows, the repository's
own render flags):

| Axis | `sendcmd`+`crop` (today) | `sendcmd`+`scale`+fixed `crop` (measured) |
| --- | --- | --- |
| Tremor of a motionless point | 1.00–1.33 px RMS, worst jump 3.5–6.9 px, grows as 1/w, crop edge worse than centre | **0.29–0.37 px RMS, worst jump ≤ 1.2 px**, independent of width, edge ≈ centre |
| Render time (60 s real recording) | 71–107 s | **68–83 s** — no penalty |
| Byte-identical on repeat | confirmed (finding 11) | **confirmed**: window B rendered twice → one sha256 |
| Grass shimmer (mean frame-to-frame \|diff\|, dead stretch A t=50–58) | 3.45 (fixed) / 4.35 (operator) | **3.41 / 4.24** — no added temporal energy; active stretch equal (13.7 vs 13.8) |
| Delivery mechanism | `sendcmd` | the same `sendcmd`: `scale`'s `w`/`h` carry the `T` (command) flag on this build |
| Position quantum | 1080/w ≈ 1.78–2.54 px | 1 output px (`crop … exact=1` at output resolution; odd x honoured, 4 renders clean) |

**Decision: the scale route.** The user's verdict "closer but shakier" was about exactly the
artefact this route removes; F9's three risks did not materialise; the mechanism is the same
`sendcmd` file, so the shell change is the same shape either way; and the core sheds a rule (the
even-x rounding exists only for `crop`). What the metric cannot see — perceptual flicker — is
judged in Phase 4 on the re-rendered pairs, next to the old-route pairs that still exist in
`out/s04-research/pairs/`. Reproducibility across an ffmpeg upgrade is equally unestablished on
both routes. Open Roadmap Question 7 (the S-03 residual tremor) is addressed by this route change
rather than becoming its own slice (the user's decision of 2026-12-05, recorded in `change.md`;
Phase 5 marks the roadmap question resolved); its number at the fixed width (1.00 px RMS, 3.54 px worst
jump) is the baseline Phase 3 asserts against.

Decisions taken in planning:

| Decision | Choice | Why |
| --- | --- | --- |
| Render route (user, after in-session measurement) | `sendcmd` → `scale w/h` + fixed `crop=1080:1920:x:y:exact=1` + `setsar=1` | Measured above; removes both wobble sources F1 names |
| Dead time (user) | accepted; no liveness rule | Raw 60 s windows are not the product; S-05 assembles named windows; a threshold would be fitted to two windows |
| Width floor (user) | `w_min = 426.0` px (2.54× upscale) until the verdict; 486 px (2.22×) is the second candidate watched in Phase 4 | The one published zoom range (0.7–1.0) applied to 608; research F2: how tight the crop goes, not the rule, is what makes the picture nervous, so the floor is judged by eye next to the rule (review F4) |
| Width ceiling | `source_height·9/16` = 607.5 px, continuous | The widest exactly-9:16 window; no even rounding on the scale route |
| Zoom signal | median player bbox height per record, log-smoothed at 0.15 Hz with the project's own `smooth` | Finding 6: the only candidate that marks both decisive moments; finding 8: smooth first |
| Reference height (user, review F5) | `ref_height = 68.0` px, a constant in `PathParams`; no per-clip percentile | Measured 68.3 / 67.5 px on the windows and 69.1 px over the match; makes the width independent of where the window is cut (≤ 3 px against up to 113 px) |
| Envelope → width | `w_req = clip(w_max·(ref_height/h_smooth)^0.5, w_min, w_max)` | The research rule as measured (finding 7's tables were produced with it) |
| Vertical term (user, review F1) | `v_req = clip(abs(ball_y − source_height/2)·(9/8)/(2·max_offset_share), w_min, w_max)`, joined with `np.fmax` before the cone, for every rule except `fixed` | y has no path to pull the crop onto the ball, so the width must cover it; the cone is never below its envelope, so containment in y holds by construction. Measured: 0 of 98 one-minute windows fail, mean share of frames at the floor 0.067 → 0.062 |
| Rate cap | cone dilation in log width, `r = 0.1` e-folds/s, over the track's sample grid (`dt = stride/fps`) | Finding 9: never below the envelope, exact cap, anticipatory, O(n), deterministic |
| operator∨travel variant | elementwise max with the ball-travel envelope: `hi−lo of ball x over ±1.5 s + 2·80 px`, log-smoothed at 0.15 Hz | Finding 7: restores window B's calm; one of the three candidates the user watches |
| Sample grid → 50 fps | `np.interp` of the width | Linear interpolation cannot overshoot; B3's PCHIP unnecessary |
| Offset limit | `max_offset_share = 0.4605` of the width (replaces `max_offset = 280`), guard `share < 0.5` | Finding 2: holds at every width; 280 px absolute exceeds the half-crop below 560 px |
| Inclusion | unchanged reweighting; `low`, `high`, `allowed` become per-sample arrays | Finding 7: 21–35 repeats, 100.0% inside; the S-03 seam holds |
| Guardrail | `check_follow` judges the **integer render geometry** mapped back to source coordinates, in x **and y** | The guard must judge what is rendered; the crop now cuts vertically, so FR-005 covers y |
| Command file | written by the shell to a temporary file with a filtergraph-safe path; validated in the core before the render; stderr non-empty fails the render; one integration test checks rendered pixels on a synthetic source | Knowledge base A3.2/A3.3: ffmpeg clamps and ignores silently while exiting 0. Review F6: a misspelt target, an unknown command name and a late timestamp leave stderr empty too, so one test has to look at the picture |
| Command timestamps | frame `n` at `floor(n·10⁶/fps)` microseconds, written with six decimals | Review F6: a timestamp 0.1 ms after the frame's lands the command one frame late, silently; four decimals are exact at 50 fps only |
| Metrics | reversals split: pan on `np.round(centre)`, zoom on `np.round(width)`; acceleration function unchanged, bounds set per rule in Phase 5 | Finding 10: the mixed count both over- and under-states |
| Default rule until the verdict | `rule = "fixed"` | Keeps every existing behavioural expectation meaningful through Phases 1–3; Phase 5 flips it to the verdict |
| Context | `context_frames` = `ceil(1.5/min(cutoff_hz, signal_cutoff_hz)·fps)` = 10 s = 500 frames | S-03's rule applied to the slower cut-off (research "for the plan" point 6) |
| Degenerate signal | fewer than two records with a player box height → width series all `w_max` | Mirrors the camera's degenerate cases; measured: 0 such records in either window, so this is a guard |

**Pure core / IO shell boundary.** Unchanged: arrays and dataclasses in, arrays, dataclasses and
command text out. The command-file *text* is built in the core (like `crop_x_expression` was);
the file, the path and ffmpeg stay in the shell. The core gains no import.

## Critical Implementation Details

**The zoom rule, stated once.** For a track with per-record median box heights `h` (NaN where a
record has no player), on the track's sample grid:

1. Smooth `log(h)` with `smooth(values, weights, penalty_for_cutoff(0.15 Hz, fps, step))`,
   weights 1 where `h` is finite and 0 elsewhere (values at NaN records set to any finite number;
   they carry no information). Exponentiate back. Fewer than two finite records → the series is
   all `w_max` and steps 2–4 are skipped.
2. Reference scale: the constant `ref_height` (68 px). Nothing is estimated from the clip, so
   the width at a source frame does not depend on where the window was cut.
3. Required width `w_req = clip(w_max·(ref_height/h_smooth)^0.5, w_min, w_max)`. For the
   operator∨travel rule, also `t_req = clip(smoothed ball-travel width, w_min, w_max)` where the
   travel width is `max over ±1.5 s of ball x − min over the same window + 160`, log-smoothed at
   0.15 Hz, and the envelope is `np.fmax(w_req, t_req)`. For both operator rules the envelope is
   then joined, again with `np.fmax`, with the vertical term
   `v_req = clip(abs(ball_y − source_height/2)·(9/8)/(2·max_offset_share), w_min, w_max)` —
   the width whose 9:16 band holds the ball's y with the same share of margin the path keeps in
   x; a NaN `ball_y` contributes nothing, and the term is **not** smoothed (it is a bound, and
   the cone caps its rate). For the fixed rule the envelope is all `w_max`, whose band is the
   whole picture height.
4. Cone-dilate in log width at `r = 0.1` e-folds/s: forward and backward passes of
   `acc = max(u[i], acc − r·dt)`, result `exp(max(forward, backward))`. Skipped for the fixed
   rule.

The result is one width per track sample, in [w_min, w_max], never below the envelope —
therefore never too tight for the ball's y at any sample — and rate-capped.

**The scale-route geometry, stated once.** For an unrounded centre and width per output frame,
with `OUT_W = 1080`, `OUT_H = 1920`:

- `S_h = max(OUT_H, round(source_height·OUT_W/w))` — the scaled full-frame height;
- `S_w = round(S_h·source_width/source_height)` — aspect preserved from the source;
- `x = clip(round(centre·S_w/source_width − OUT_W/2), 0, S_w − OUT_W)`;
- `y = (S_h − OUT_H) // 2` — floor, named because every odd `S_h` is a tie and
  `numpy.round` would go to even and step unevenly.

`round` in the first three is `numpy.round`; all four are plain integers (no even rounding;
`exact=1` honours odd x). The window these imply
in source coordinates is `[x·source_width/S_w, (x + OUT_W)·source_width/S_w)` horizontally and
the analogous band vertically — that mapping is what `check_follow` judges and what the tremor
is measured against. At `w = w_max` the clamp `max(OUT_H, …)` engages and the window is exactly
the widest 9:16 window of the full height.

**The command file, stated once.** One line per output frame at which anything changes,
timestamps in clip-relative seconds — frame `n` at `floor(n·10⁶/fps)` microseconds, written with
six decimals, so a timestamp never runs ahead of its frame at any frame rate (review F6: a
command 0.1 ms late is applied one frame late, with exit 0 and empty stderr) — commands
comma-separated (finding 11: semicolons fail the graph):

```
0.000000 scale w 3413, scale h 1920, crop x 1430, crop y 0;
0.020000 crop x 1434;
0.120000 scale w 3424, scale h 1926, crop x 1437, crop y 3;
```

The first frame's values are also baked into the filter chain
(`sendcmd=f=<file>,scale=<S_w0>:<S_h0>,crop=1080:1920:<x0>:<y0>:exact=1,setsar=1`), so a frame-0
command is belt and braces. `setsar=1` is not optional: `scale` adjusts SAR. Validation before
the render (in the core, on the arrays): every `S_w, S_h, x, y` an integer with
`S_h ≥ 1920`, `0 ≤ x ≤ S_w − 1080`, `0 ≤ y ≤ S_h − 1920`, timestamps strictly increasing,
one value per target per line. The shell additionally fails the render if ffmpeg wrote anything
to stderr, even on exit 0 (A3.3: an invalid command is logged and ignored, and the frame count
comes out right). Neither defence sees a command ffmpeg ignores without logging — a misspelt
target, an unknown command name, a late timestamp (review F6, measured) — so Phase 3 carries one
test that renders a synthetic bar through `render_clip` and checks where it lands.

**Timing & lifecycle.** `sendcmd` fires on the frame timestamp *entering* the interval, and after
`-ss` input seek the PTS are rebased to 0 (knowledge base A2), so the command file is written in
clip-relative time exactly like `crop_x_expression`'s `n` was. `scale`'s own `n` starting at 1
does not matter on this route — no expression uses it.

## Phase 1: Zoom signal → width series in the pure core

### Overview

The zoom rule alone, test-first, on synthetic arrays: log smoothing, envelope against the reference height,
ball-travel envelope, cone dilation, composition into a width series. No camera concepts, no
geometry. Driven by `/10x-tdd`.

### Changes Required:

#### 1. Zoom module

**File**: `src/ai_reel_montage/core/zoom.py` (new)

**Intent**: Turn per-record median box heights (and, for one rule, the ball track) into one
rate-capped width per track sample, by the rule in Critical Implementation Details.

**Contract**:

- `cone_dilate(values: NDArray[np.float64], rate: float, dt: float) -> NDArray[np.float64]` —
  the log-domain dilation of step 4, exact and O(n); non-positive `rate` or `dt` raises
  `ValueError`. Public because its guarantee (never below the input, rate ≤ `rate`) is what the
  tests pin.
- `width_series(box_height: NDArray[np.float64], ball_x: NDArray[np.float64],
  ball_y: NDArray[np.float64], rule, fps, step, source_height, params…) -> NDArray[np.float64]`
  — steps 1–4 composed; one width per input sample. `rule` is
  `"fixed" | "operator" | "operator-travel"`. `ball_x` may contain NaN (interpolated internally
  for the travel envelope, as `ball_centre` does); `ball_y` NaN adds no vertical constraint;
  `box_height` NaN means no player in that record. Signature details (parameter object vs plain floats) are the implementer's; the
  constants and their defaults are the decision table's.
- The module imports only `numpy` and `ai_reel_montage.core.smoothing`. No file, no clock, no
  randomness.

#### 2. Unit tests

**File**: `tests/unit/test_zoom.py` (new)

**Intent**: Pin the properties the camera rule and the verdict rely on, on synthetic arrays.

**Contract**: the tests include at least these named cases.

- `test_cone_output_is_never_below_its_input` — random envelope, all three rates of research
  (0.1, 0.2, 0.4): 0 samples below.
- `test_cone_rate_never_exceeds_the_cap` — `|d log w| ≤ r·dt + ε` everywhere.
- `test_cone_widens_before_the_peak` — a single spike: the output starts rising before it,
  symmetric within 1 sample.
- `test_cone_of_a_constant_is_the_constant`.
- `test_fixed_rule_gives_the_ceiling_everywhere`.
- `test_operator_rule_tightens_where_the_boxes_grow` — a step in box height: the width is lower
  after the step than before, and within bounds.
- `test_operator_rule_reads_the_reference_height` — a series at `ref_height` gives the ceiling;
  the same series scaled ×1.5 gives `w_max·1.5^−0.5`; doubling `ref_height` with it undoes that.
- `test_width_does_not_depend_on_where_the_series_is_cut` — the widths of a long series and of
  a slice of it (with the smoother's context on both sides) agree on the shared samples within a
  pixel.
- `test_vertical_term_widens_for_a_ball_far_from_the_middle` — boxes that ask for the floor and
  a ball near the top: the width at that sample is at least the vertical term, and the widening
  starts before it.
- `test_ball_y_is_inside_the_band_at_every_sample` — random box heights and ball y over the
  whole picture height, both operator rules: `abs(y − H/2) < w·8/9` at every sample.
- `test_nan_ball_y_adds_no_constraint`.
- `test_width_never_leaves_its_bounds` — all rules, noisy inputs.
- `test_smoothing_comes_before_the_envelope` — a noisy box-height series yields a width whose
  reversal count is an order of magnitude below the raw envelope's (finding 8's distinction).
- `test_travel_envelope_widens_for_a_travelling_ball` — operator∨travel on a ball that crosses
  the frame: the width near the crossing is at least the travel width.
- `test_fewer_than_two_box_heights_gives_the_ceiling`.
- `test_nan_records_carry_no_information` — changing a NaN record's value changes nothing.
- `test_same_input_gives_identical_bytes`.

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

**Implementation Note**: This phase has no manual verification. After the automated checks pass,
commit and stop; Phase 2 is a separate session. Phase blocks use plain bullets — the
corresponding `- [ ]` checkboxes live in the `## Progress` section at the bottom of the plan.

---

## Phase 2: Per-frame width through the camera path and the geometry

### Overview

The camera rule takes a width per sample, the S-03 seam becomes arrays, the offset limit becomes
a share, the render geometry becomes a pure function, and the metrics split. Test-first on
synthetic tracks. **The phase is additive** (review F2): the old path types (`CropPath`,
`crop_path`, `crop_x_expression`, `even_round_up`, the old `check_follow`) stay, because
`shell/video.py`, `shell/tracking.py` and `cli.py` import them and are not touched here; Phase 3
switches the shell and the CLI and removes them. The whole suite, integration tier included, is
green at the end of this phase. Driven by `/10x-tdd`.

### Changes Required:

#### 1. Camera path module

**File**: `src/ai_reel_montage/core/camera.py`

**Intent**: Carry a per-sample width series through the existing rule, and make the integer
render geometry (the scale route) a pure, checked product of the path — next to the old route,
not yet instead of it.

**Contract**:

- `BallTrack` gains `y: NDArray[np.float64] | None = None` and
  `box_height: NDArray[np.float64] | None = None`; `None` becomes an all-NaN array of the
  track's length in `__post_init__`, so `BallTrack(frame_idx=…, x=…)` keeps working (the reader
  until Phase 3, every existing test). A positioned sample is still defined by `x`.
- `PathParams` — `max_offset: float = 280.0` becomes `max_offset_share: float = 0.4605`;
  gains `rule: Literal["fixed", "operator", "operator-travel"] = "fixed"`,
  `w_min: float = 426.0`, `ref_height: float = 68.0`, `signal_cutoff_hz: float = 0.15`,
  `zoom_rate: float = 0.1`. `cutoff_hz`, `weight_step`, `max_repeats` unchanged.
  `max_offset_share >= 0.5` raises `CameraPathError` naming the share (replaces the absolute
  guard).
- `_smoothed_grid`: `bounds: tuple[float, float]` and the scalar inside `allowed` become
  per-sample arrays (`low`, `high`, `allowed` aligned with the positioned samples). The seam the
  S-03 review checked; the loop, the weights and the error are unchanged.
- `camera_centre(frames, track, source_width, width_samples, fps, params)` — `crop_width: int`
  becomes `width_samples: NDArray[np.float64]` aligned with `track.frame_idx`; `low`/`high` are
  `w/2` and `source_width − w/2` per sample; `allowed = max_offset_share·w`. The returned centre
  is clamped per output frame against the width interpolated to that frame.
- `crop_path` (old route, kept until Phase 3) calls the new `camera_centre` with a constant
  width series of `centre.width`; its rounding, clamp and `CropPath` are untouched, so the
  product renders exactly as before except for the share (279.98 px against 280 at 608).
- `camera_path(frames, track, source_width, source_height, fps, params) -> CameraPath` — composes
  `zoom.width_series` (over the track's samples) with `camera_centre`, interpolates the width to
  output frames, and returns a frozen `CameraPath`: `centre: NDArray[np.float64]`,
  `width: NDArray[np.float64]` (unrounded, per output frame), `fallback: NDArray[np.bool_]`.
  With no positioned sample, the centre is the picture centre and every frame is fallback, as
  today.
- `scale_geometry(path: CameraPath, source_width, source_height) -> RenderWindows` — the
  geometry in Critical Implementation Details; `RenderWindows` is a frozen dataclass of four
  `NDArray[np.int64]`: `scaled_w`, `scaled_h`, `x`, `y`, validating its own invariants on
  construction (`scaled_h ≥ 1920`, `0 ≤ x ≤ scaled_w − 1080`, `0 ≤ y ≤ scaled_h − 1920`, equal
  lengths).
- `sendcmd_text(windows: RenderWindows, fps) -> str` — the command-file text in Critical
  Implementation Details, timestamps by the floor-microsecond rule; one line per frame at which
  any value changes; raises on an empty path.
- `check_window_follow(windows, path, centres_x, centres_y, source_width, source_height) ->
  FollowCheck` — judges the integer geometry mapped back to source coordinates, in x and y: a
  tracked frame is inside when the interpolated ball x **and y** lie inside the implied source
  window. `FollowCheck` keeps its three counts and `passed`. A NaN ball y in a tracked frame
  counts as inside in y (y is informative, x remains the definition of "positioned"). Phase 3
  removes the old `check_follow` and gives this function its name.
- The module docstring states the new rule and the new geometry next to the old one, and says
  which is which until Phase 3.

#### 2. Metrics

**File**: `tests/metrics.py`

**Intent**: Split "reversals" into pan and zoom so S-04's figures mean one thing each
(finding 10).

**Contract**: `reversals_per_minute(values, fps)` generalised to take a float array and used
twice: pan on `np.round(centre)`, zoom on `np.round(width)`. `acceleration_samples` takes the
per-frame width array for its interior mask; the formula is unchanged; existing callers pass a
constant array. A `tremor(path, windows, source_width)` helper computes the F1 measure (output-px
error of a motionless point against the unrounded centre and width, RMS and worst frame-to-frame
jump, at the centre and at the crop edge). The docstring says the S-03 figures were taken with
the scalar-width version.

#### 3. Tests

**Files**: `tests/unit/test_camera.py`, `tests/unit/test_cli.py` (only where a test builds
`PathParams(max_offset=…)`)

**Intent**: Pin the new rule on synthetic tracks; keep every existing test meaningful.

**Contract**: existing tests change only where they name `max_offset` (now a share). Tests of
`crop_x_expression`, `even_round_up` and `CropPath` stay until Phase 3. New named cases:

- `test_bounds_arrays_pass_through_the_seam` — a per-sample width with a step: the solve
  converges and every positioned sample respects its own `allowed`.
- `test_offset_share_at_or_above_half_is_rejected`.
- `test_tight_width_keeps_the_ball_inside_at_the_touchline` — the S-03 touchline case at
  426 px: terminates, geometry valid, check passes.
- `test_geometry_window_never_leaves_the_source` — random centres and widths: construction-time
  invariants hold after clamping.
- `test_geometry_at_the_ceiling_is_the_full_height_window` — `w = w_max` gives
  `scaled_h = 1920` exactly.
- `test_geometry_y_is_the_floor_of_half_the_margin` — odd `scaled_h` values: `y` steps evenly.
- `test_check_judges_the_rendered_window` — a geometry whose x was clamped differs from the
  ideal centre: the check counts against the clamped window, not the ideal.
- `test_check_fails_when_the_ball_leaves_in_y` — a hand-built tight window and a ball at the top
  edge (the zoom rule itself can no longer produce this; the check must still catch it).
- `test_sendcmd_text_changes_only_what_changed` — a still path emits one line.
- `test_sendcmd_lines_are_comma_separated_and_strictly_increasing`.
- `test_sendcmd_timestamps_never_run_ahead_of_the_frame` — at 30000/1001, 24 and 60 fps every
  line's timestamp is at or before `n/fps` and within one microsecond of it.
- `test_fixed_rule_reproduces_a_constant_width_path` — rule `"fixed"`: width is `w_max`
  everywhere, pan behaviour matches S-03's on the same synthetic track.
- `test_ball_track_without_the_new_fields_has_nan_arrays`.
- `test_same_track_gives_identical_geometry_bytes`.

### Success Criteria:

#### Automated Verification:

- Unit tests pass: `uv run pytest -m "not integration"`
- Type checking passes: `uv run mypy`
- Linting passes: `uv run ruff check`
- Formatting is clean: `uv run ruff format --check src tests`
- `core/` imports none of `subprocess`, `os`, `pathlib`, `json`, `ijson`, `time`, `random`:
  `! grep -rnE "^\s*(import|from) (subprocess|os|pathlib|json|ijson|time|random)\b" src/ai_reel_montage/core`
- `check_follow` is still called on the route to the render:
  `grep -n "check_follow(" src/ai_reel_montage/cli.py`
- Full test suite passes with the source required (the old route still renders):
  `REEL_REQUIRE_SOURCE=1 uv run pytest`

**Implementation Note**: Nothing is expected red at the end of this phase — `CLAUDE.md` requires
the full suite green before every commit. If an existing integration bound moves because the
offset limit is now 279.98 px, stop and report rather than loosening it. Commit and stop after
the checks pass; Phase 3 is a separate session.

---

## Phase 3: Shell and CLI — players in the reader, the scale route in the renderer

### Overview

The reader returns box heights and ball y from the records it already parses, the context grows
to the zoom signal's 10 s, the renderer carries the geometry through a validated `sendcmd` file,
the CLI switches to the new path, the old route is removed, and the real-file assertions move to
per-frame widths. Driven by `/10x-implement`.

### Changes Required:

#### 1. Tracking reader

**File**: `src/ai_reel_montage/shell/tracking.py`

**Intent**: Fill `BallTrack`'s new fields in the same single streaming pass, strictly.

**Contract**: `_sample` also extracts `ball.y` (NaN when the ball is null; a non-finite y is an
error like x) and the median of `bbox[3] − bbox[1]` over the record's `players` array (referees
and goalkeepers included, as research measured it; an empty array gives NaN; a record without a
`players` list, or an element without a 4-number `bbox`, is a `TrackingError`). `read_ball_track`
and `load_ball_track` keep their names and signatures, return the extended `BallTrack`, and the
stopping rule is unchanged. The median is computed with `float` conversion at the boundary, as
the ball is. The module docstring gains the rule.

#### 2. Context

**Files**: `src/ai_reel_montage/core/camera.py`, `src/ai_reel_montage/cli.py`

**Intent**: The width's smoother needs more track than the path's (research "for the plan"
point 6).

**Contract**: `context_frames(fps, params)` returns
`ceil(1.5/min(params.cutoff_hz, params.signal_cutoff_hz)·fps)` — 500 at 50 fps. The CLI keeps
passing it through.

#### 3. Renderer

**File**: `src/ai_reel_montage/shell/video.py`

**Intent**: Replace the expression route by the command-file route; make the silent-failure
modes loud.

**Contract**: `render_clip(source, frames, fps, crop, output, windows: RenderWindows | None)` —
with `windows`, the filter chain is
`sendcmd=f=<cmdfile>,scale=<S_w0>:<S_h0>,crop=1080:1920:<x0>:<y0>:exact=1,setsar=1`; without, the
S-01 fixed centre crop is unchanged. The command file is written from `sendcmd_text` to a
temporary file whose path contains no filtergraph-special characters (`tempfile` in the system
temp dir), and removed after the render, success or failure. `len(windows) != frames.n_frames`
is a `VideoError`. The render fails with the stderr text when ffmpeg wrote anything to stderr,
even on exit 0. `MAX_EXPRESSION_CHARS`, `crop_filter`'s expression branch and the length guard
are removed. The frame-count publish guard is unchanged.

#### 4. CLI

**File**: `src/ai_reel_montage/cli.py`

**Intent**: Wire the new pipeline; say what the zoom did.

**Contract**: `_follow` builds `camera_path` → `scale_geometry` → `check_follow` and returns the
geometry and a summary that gains the width: `…, width 426-607 px (median 480)` (integers, from
the implied source window). `render_clip` receives the geometry only after the check passes; the
read → path → geometry → check → render order is pinned by the existing refusal test.

#### 5. Removal of the old route

**Files**: `src/ai_reel_montage/core/camera.py`, `tests/unit/test_camera.py`,
`tests/unit/test_render_guard.py`, `tests/unit/test_cli.py`

**Intent**: One path type and one check once nothing imports the old ones (review F2).

**Contract**: `CropPath`, `crop_path`, `crop_x_expression`, `even_round_up`, `ball_inside` and
the old `check_follow` are removed with their tests; `check_window_follow` is renamed
`check_follow`. `CropBox` stays for the no-tracking render. The commit message lists the removed
tests by name. The module docstring states one rule.

#### 6. Tests

**Files**: `tests/unit/test_tracking.py`, `tests/unit/test_render_guard.py`,
`tests/unit/test_cli.py`, `tests/integration/test_tracking.py`,
`tests/integration/test_camera_path.py`, `tests/integration/test_video.py`

**Intent**: Cover the reader rule on in-memory documents, the renderer's new failure modes
without video, and the real-file behaviour at per-frame widths.

**Contract**: new named unit cases —
`test_reader_returns_median_box_height_per_record`,
`test_record_without_players_list_is_an_error`, `test_empty_players_array_gives_nan`,
`test_malformed_bbox_is_an_error`, `test_ball_y_is_read_with_the_same_rules_as_x`,
`test_context_is_ten_seconds_at_the_default_cutoffs`,
`test_render_fails_when_ffmpeg_writes_to_stderr`,
`test_command_file_is_removed_after_the_render`.
Integration, real file (both evaluation windows, rule `"operator"` passed explicitly as params):
`test_operator_rule_keeps_the_ball_inside_in_x_and_y` (2 975/2 975 and 3 000/3 000 tracked
inside), `test_operator_rule_width_spans_its_range` (min 426, max 607 on both windows — research
finding 7), `test_geometry_is_identical_in_a_fresh_process` (sha256 of the four arrays),
`test_scale_route_render_is_byte_identical_twice` (a 10 s window, two renders, one sha).

Four more, each closing a review finding:

- `test_operator_rule_is_wide_in_the_build_up_and_tight_at_the_decisive_moment` (F3) — median
  width per named stretch: window A t=0–14 s and t=16–34 s, window B t=0–52 s and t=54–58 s.
  The bounds land with their measurement in this phase; for orientation, the review's prototype
  gave 607 / 466 / 578 / 426 px, so about ≥ 590, ≤ 500, ≥ 550, ≤ 440. This is the one assertion
  the rejected ball-travel rule fails; `…width_spans_its_range` alone it passes.
- `test_operator_rule_keeps_the_ball_inside_over_the_whole_match` (F1) — the match as
  consecutive one-minute windows, rule `"operator"`: every window's check passes in x and y and
  the solve converges in each. The review measured y only (0 of 98 failing with the vertical
  term); x over the match at this rule is measured here for the first time — if a window fails
  or does not converge, stop and report, do not raise `max_repeats`. Wall time noted.
- `test_width_does_not_depend_on_where_the_window_is_cut` (F5) — window A t=24–34 s read as a
  10 s window and as part of the 60 s window: the widths of the shared frames differ by no more
  than about 1.3× the measured maximum (review: 3 px).
- `test_tremor_of_a_motionless_point_is_below_half_a_pixel` (F9) — `tests/metrics.py::tremor` on
  both windows, rules `"fixed"` and `"operator"`: ≤ 0.5 px RMS at the centre and at the crop
  edge (measured 0.29–0.37), against the old route's 1.00 at the fixed width. The route ships in
  this phase, so its bound lands here.

One on pixels, without the recording (F6): `test_rendered_bar_sits_where_the_geometry_says` — a
one-second 1920x1080 clip of a white vertical bar on black, generated with ffmpeg's `lavfi`
source into `tmp_path`, rendered through `render_clip` with a hand-built `RenderWindows` that
moves `x` at one frame and changes the scale at another; the bar's centre in each output frame
(decoded as gray rawvideo) is within 0.5 px of `bar_x·scaled_w/source_width − x − 0.5`, and the
changes land on the commanded frames. It needs ffmpeg and nothing else, so it carries the
`integration` mark and no `transfer-*/` fixture. The review measured 605.98 / 505.98 / 539.52 px
against 606.0 / 506.0 / 539.5 on this build.

`test_ball_is_inside_the_crop_over_the_whole_match` keeps its counts at the fixed rule (283 155
tracked, 283 155 inside, 14 314 fallback) and now runs with the extended reader — its wall time
is noted in the phase report (the records were always fully parsed; only the median is new). It
passes `PathParams(rule="fixed")` explicitly from now on, so Phase 5's default does not change
what it measures.

### Success Criteria:

#### Automated Verification:

- Full test suite passes with the source required: `REEL_REQUIRE_SOURCE=1 uv run pytest`
- Containment at per-frame widths holds on both windows:
  `REEL_REQUIRE_SOURCE=1 uv run pytest tests/integration/test_camera_path.py -q`
- Type checking passes: `uv run mypy`
- Linting passes: `uv run ruff check`
- Formatting is clean: `uv run ruff format --check src tests`
- No whole-file load of the tracking JSON exists:
  `! grep -rnE "json\.load|\.read\(\)" src/ai_reel_montage/shell/tracking.py`
- The expression route is gone:
  `! grep -rn "crop_x_expression\|MAX_EXPRESSION_CHARS" src/ai_reel_montage`
- The rendered picture matches the commanded geometry on a synthetic source:
  `uv run pytest tests/integration/test_video.py -k rendered_bar -q`

**Implementation Note**: This phase has no manual verification. After the checks pass, commit and
stop; Phase 4 is a separate session.

---

## Phase 4: Re-rendered pairs and the user's verdict (Open Question 1)

### Overview

The three rules, and the operator rule at a second floor, are rendered through the product code
on the new route, assembled into side-by-side pairs, and the user chooses the width rule and the
floor by watching — the step research said must
come after the tremor is removed (F5, F7). Driven by `/10x-implement`.

### Changes Required:

#### 1. Candidate clips and pairs

**Files**: `out/s04/` (git-ignored, not committed)

**Intent**: The material for the verdict, produced by the product pipeline, not by scratch
scripts.

**Contract**: ten clips — `{A,B}-{fixed,operator,operator-travel}.mp4` at the 426 px floor, and
`{A,B}-operator-486.mp4` and `{A,B}-operator-travel-486.mp4` at `w_min = 486` (review F4: how
tight, not which rule, is what research F2 found makes the picture nervous, so the floor needs
its own material) — rendered through `load_ball_track` → `camera_path` → `scale_geometry` →
`check_follow` → `render_clip` with explicit `PathParams(rule=…, w_min=…)`, via a short
`uv run python` snippet kept in `follow-ups/phase-4-viewing.md` (no CLI flag, no code change;
windows `6:10-7:10` and `18:35-19:35`). The snippet prints each check's counts and each render's
wall time and exits non-zero if any check fails. Eight pairs in `out/s04/pairs/` built with
ffmpeg `hstack` as a viewing aid: `{A,B}-fixed-vs-operator.mp4`,
`{A,B}-fixed-vs-operator-travel.mp4`, `{A,B}-operator-vs-operator-travel.mp4`,
`{A,B}-operator-426-vs-operator-486.mp4`.

#### 2. Verdict record

**File**: `context/changes/adaptive-zoom/follow-ups/phase-4-viewing.md` (new)

**Intent**: The verdict and its reasons live in the change folder, as S-03's viewing did.

**Contract**: one numbered note per manual point below, the render snippet with its printed
counts and wall times, plus the verdict. The verdict names a **rule** — (a) operator-led,
(b) operator∨travel, (c) keep the width fixed — and, for (a) or (b), a **floor**: 426 or 486 px.
If point 4.7 says the rate is wrong, the verdict says so and the slice returns to `/10x-plan`
for a second candidate rate; no constant that was not watched goes into Phase 5. Option (c) is
legitimate — the route change alone removes the tremor the user reported — but it means the
slice's outcome in `change.md` is **not** delivered: Phase 5 then ships the route and the
mechanism, the roadmap is amended to say S-04 delivered no zoom, and S-06 is told so.

### Success Criteria:

#### Automated Verification:

- Full test suite passes with the source required: `REEL_REQUIRE_SOURCE=1 uv run pytest`
- All ten candidate renders pass their own `check_follow`: the render snippet in
  `follow-ups/phase-4-viewing.md` exits 0

#### Manual Verification:

- The old shake is gone: next to `out/s04-research/pairs/A-fixed-vs-operator.mp4` (old route),
  the new `A-fixed-vs-operator.mp4` reads as steady; the adaptive clips no longer shake more
  than the fixed one. Look at the turf while the width is moving — window A around t=14–18 s and
  t=34–41 s, window B around t=52–56 s — because that is where a rescaled picture would shimmer
  and the planning session's whole-frame figure could not see a local flicker (review F7)
- Verdict on Open Question 1: which width rule — watch `fixed-vs-operator` first (that pair is
  the whole question), then the other pairs; the choice is recorded with reasons, together with
  the floor chosen from `operator-426-vs-operator-486`
- Window B, t≈56 s (the goalmouth shot at 426 px): losing the group of players around the ball
  while the ball stays in frame is acceptable, or tightness should be bounded — noted for the
  verdict; `B-operator-426-vs-operator-486` shows the bounded version
- Window A, t=41–60 s (dead time): maximally tight over the dead ball is as accepted in
  planning, or it changes the verdict — noted
- The zoom rate (r = 0.1) reads as an operator breathing with the game, not as a mechanical
  push — noted (research Open Question 4)
- 426 px detail (2.54× upscale) is acceptable on the tight stretches, or 486 px (2.22×) is the
  floor — noted and carried into the verdict (research Open Question 3)

**Implementation Note**: After the automated checks pass, pause for the human to watch and
answer. The verdict is recorded in the change folder, not applied — Phase 5 applies it. A "no"
on steadiness is a finding against the route decision and goes back to the plan, not into a
constant.

---

## Phase 5: The verdict becomes the default, assertions, README

### Overview

The chosen rule becomes `PathParams`' default, the metric assertions are measured for it and
pinned, and the README says what the camera now does. Driven by `/10x-implement`.

### Changes Required:

#### 1. Default rule

**File**: `src/ai_reel_montage/core/camera.py`

**Intent**: The product renders the verdict without any caller passing params.

**Contract**: `PathParams.rule` and `PathParams.w_min` default to the Phase 4 verdict — both
were watched; nothing else changes. If the verdict is (c), the defaults stay and the zoom-rule
tests keep covering the mechanism. Tests that pin the operator rule's figures at 426 px
(Phase 3) pass `w_min=426.0` explicitly or are re-measured at the chosen floor in the same
commit.

#### 2. Metric assertions on the evaluation windows

**File**: `tests/integration/test_camera_path.py`

**Intent**: Turn the verdict rule's measured figures into regression bounds, as S-03 did.

**Contract**: `test_evaluation_windows_meet_the_motion_bounds` — with the default params, on both
windows: pan reversals, zoom reversals, RMS acceleration and peak pan (in crop-widths/s, the
unit finding 3 says matters) each bounded at about 1.3× the value measured in this phase, the
measurement and the bound landing in the same commit. Research's figures for orientation
(operator-led, r=0.1: pan 18–20/min, zoom 3/min, RMS 714/851 px/s², peak pan 1.74/3.21 w/s).
The tremor bound (≤ 0.5 px RMS) was pinned in Phase 3 with the route; here it is only checked
that it still runs at the default rule and floor.

#### 3. End-to-end and README

**Files**: `tests/integration/test_cli_e2e.py`, `README.md`

**Intent**: Prove the product command end to end on the new route; document the zoom.

**Contract**: the byte-identity e2e case keeps its 10 s window and asserts the success line
carries the width range. README's usage section states: the crop width varies with the source
operator's own framing between the chosen floor and the widest 9:16 window, widening when the
ball is high or low in the picture, the ball stays in frame in x
and y, stretches without a ball are bridged and counted as fallback, output is byte-identical
on re-runs.

#### 4. Roadmap and identity notes

**Files**: `context/foundation/roadmap.md`, `context/changes/adaptive-zoom/change.md`

**Intent**: The route change answered Open Roadmap Question 7 inside this slice (review F8); the
living documents should say so once the user has confirmed it by eye.

**Contract**: if Phase 4's point 4.3 was confirmed, roadmap Question 7 is marked resolved by
S-04 (cause: the `crop` route's even-integer geometry magnified by `1080/w`; fix: the scale
route; 1.00 → ≤ 0.5 px RMS) and removed from S-06's list. If the verdict was (c), the roadmap's
S-04 row says the slice shipped the route and the mechanism without a zoom.

### Success Criteria:

#### Automated Verification:

- Full test suite passes with the source required: `REEL_REQUIRE_SOURCE=1 uv run pytest`
- Motion bounds hold on both evaluation windows:
  `REEL_REQUIRE_SOURCE=1 uv run pytest tests/integration/test_camera_path.py -q`
- Type checking passes: `uv run mypy`
- Linting passes: `uv run ruff check`
- Formatting is clean: `uv run ruff format --check src tests`
- Window B renders and verifies itself with the default rule:
  `uv run ai-reel-montage --input transfer-01a1f923/*.mp4 --tracking transfer-01a1f923/full_match_tracks.json --window 18:35-19:35 --output out/s04-B.mp4 | grep "3000/3000 tracked frames"`
- Window A renders and verifies itself:
  `uv run ai-reel-montage --input transfer-01a1f923/*.mp4 --tracking transfer-01a1f923/full_match_tracks.json --window 6:10-7:10 --output out/s04-A.mp4 | grep "2975/2975 tracked frames"`
- Two runs give the same bytes:
  `REEL_REQUIRE_SOURCE=1 uv run pytest tests/integration/test_cli_e2e.py -k byte_identical -q`
- The README names the zoom: `grep -in "zoom\|width" README.md`

#### Manual Verification:

- The two final clips, rendered with the default rule, still look like the Phase 4 verdict
  (nothing in the default wiring changed the picture)

**Implementation Note**: After the automated checks pass and the user confirms the final clips,
the slice is done; `/10x-impl-review` and `/10x-archive` follow as separate sessions.

---

## Testing Strategy

### Unit Tests:

- The zoom rule on synthetic arrays: cone guarantees, the reference height, independence of the
  cut, the vertical term, bounds, order of smoothing (Phase 1).
- The camera rule on synthetic tracks: array bounds through the seam, share guard, geometry
  invariants, the check against the rendered window in x and y, command text (Phase 2).
- The reader's new fields on in-memory JSON; the renderer's failure modes without video
  (Phase 3). No unit test reads `transfer-*/`.

### Integration Tests:

- The whole match at the fixed default: containment counts unchanged.
- Both evaluation windows at the operator rule: containment in x and y, width range, **width
  per named stretch** (wide in the build-up, tight at the decisive moment), independence of the
  cut, tremor, identical geometry in a fresh process.
- The whole match at the operator rule, minute by minute: containment in x and y.
- The render: byte-identical twice on the real recording; stderr-clean; and on a synthetic bar,
  the picture where the geometry says, on the commanded frames.
- After the verdict (Phase 5): motion bounds and tremor bound for the default rule; CLI e2e
  byte identity.

**What the assertions prove and what they do not.** Containment in x and y is taste-free and has
teeth at every width; in y it is a property of the width rule itself, not only a check. The
per-stretch widths pin *when* the frame is tight on the two evaluation windows and on nothing
else — they separate the chosen signal from the rejected ones, they do not say the timing is
right on other material. The motion and tremor bounds prove the shipped rule is the one that was
watched, not a near miss. They do not prove the zoom reads as editorial judgement — that is the
Phase 4 verdict, and the verdict's clips are the acceptance evidence, exactly as in S-03.

### Manual Testing Steps:

1. Render the ten candidates and eight pairs (Phase 4 snippet), checks printed and passing.
2. Watch `A-fixed-vs-operator.mp4` and `B-fixed-vs-operator.mp4` first, then the rest, next to
   the old-route pairs in `out/s04-research/pairs/`; `operator-426-vs-operator-486` last.
3. Record the verdict (rule and floor) and the five noted points in
   `follow-ups/phase-4-viewing.md`.
4. After Phase 5, watch the two final default-rule clips once.

## Performance Considerations

The zoom chain is 0.01–0.02 s per window on top of S-03's solve (finding 7); the cone is O(n)
(finding 9). The reader already materialises every record; the median adds numpy work per record
— research's full pass over both windows with whole records was 2.1 s, and the whole-match test's
wall time is noted in Phase 3. Renders measured in planning: 68–83 s per 60 s window on the scale
route, against 71–107 s today; command files 44–98 kB, no argument-length limit (the file route).
The whole-match solve is unchanged in size; the per-sample bounds add O(n) arrays.

## Migration Notes

Every clip rendered with `--tracking` changes bytes twice over (route and, after Phase 5, zoom);
no stored hash exists. A run without `--tracking` keeps the S-01 fixed centre crop and the old
filter chain, so two render chains exist from here on. `BallTrack` gains two optional fields
(all-NaN when absent). `CameraPath`/`camera_path` + `scale_geometry` are added next to
`CropPath`/`crop_path` in Phase 2 and replace them in Phase 3, when the shell and the CLI switch;
nothing outside this repository consumes these types. `PathParams.max_offset` changes name
and unit (`max_offset_share`); the S-03 value 280/608 is preserved as 0.4605.

## References

- Research synthesis and follow-up: `context/changes/adaptive-zoom/research.md` (findings 1–14,
  F1–F9, Open Questions)
- Supporting stages: `context/changes/adaptive-zoom/research/web-findings.md`,
  `research/knowledge-base.md` (Part A: the `sendcmd` route and its three sharp edges)
- Identity and constraints: `context/changes/adaptive-zoom/change.md`
- Plan shape and S-03 rule: `context/archive/2026-11-25-smooth-camera-path/plan.md`
- Carried review items: S-03 F2 (the five scalar seams), S-02 F4 (right edge; now per frame)
- The seam: `src/ai_reel_montage/core/camera.py:157-192`; limits: `:197-230`; params: `:132-142`
- Renderer: `src/ai_reel_montage/shell/video.py:154-232`; reader:
  `src/ai_reel_montage/shell/tracking.py:96-135`
- Route measurement scripts and results: side-session notes, `s04-plan-measurements/`
  (outside the repository; the clips themselves were in a scratchpad that no longer exists);
  old-route clips: `out/s04-research/` (git-ignored)
- Plan review and its measurements: `context/changes/adaptive-zoom/reviews/plan-review.md`;
  scripts in the side-session notes, `s04-plan-review-measurements/`

## Progress

> Convention: `- [ ]` pending, `- [x]` done. Append ` — <commit sha>` when a step lands. Do not rename step titles. See `references/progress-format.md`.

### Phase 1: Zoom signal → width series in the pure core

#### Automated

- [x] 1.1 Unit tests pass: `uv run pytest -m "not integration"` — be4faa7
- [x] 1.2 Type checking passes: `uv run mypy` — be4faa7
- [x] 1.3 Linting passes: `uv run ruff check` — be4faa7
- [x] 1.4 Formatting is clean: `uv run ruff format --check src tests` — be4faa7
- [x] 1.5 `core/` imports none of `subprocess`, `os`, `pathlib`, `json`, `ijson`, `time`, `random` — be4faa7
- [x] 1.6 `core/` does not import `shell` or `cli` — be4faa7

### Phase 2: Per-frame width through the camera path and the geometry

#### Automated

- [x] 2.1 Unit tests pass: `uv run pytest -m "not integration"` — 9ac32fb
- [x] 2.2 Type checking passes: `uv run mypy` — 9ac32fb
- [x] 2.3 Linting passes: `uv run ruff check` — 9ac32fb
- [x] 2.4 Formatting is clean: `uv run ruff format --check src tests` — 9ac32fb
- [x] 2.5 `core/` imports none of `subprocess`, `os`, `pathlib`, `json`, `ijson`, `time`, `random` — 9ac32fb
- [x] 2.6 `check_follow` is still called on the route to the render — 9ac32fb
- [x] 2.7 Full test suite passes with the source required: `REEL_REQUIRE_SOURCE=1 uv run pytest` — 9ac32fb

### Phase 3: Shell and CLI — players in the reader, the scale route in the renderer

#### Automated

- [x] 3.1 Full test suite passes with the source required: `REEL_REQUIRE_SOURCE=1 uv run pytest` — f287a95
- [x] 3.2 Containment at per-frame widths holds on both windows — f287a95
- [x] 3.3 Type checking passes: `uv run mypy` — f287a95
- [x] 3.4 Linting passes: `uv run ruff check` — f287a95
- [x] 3.5 Formatting is clean: `uv run ruff format --check src tests` — f287a95
- [x] 3.6 No whole-file load of the tracking JSON exists — f287a95
- [x] 3.7 The expression route is gone
- [x] 3.8 The rendered picture matches the commanded geometry on a synthetic source

### Phase 4: Re-rendered pairs and the user's verdict (Open Question 1)

#### Automated

- [x] 4.1 Full test suite passes with the source required: `REEL_REQUIRE_SOURCE=1 uv run pytest` — 58ca866
- [x] 4.2 All ten candidate renders pass their own `check_follow` — 58ca866

#### Manual

- [x] 4.3 The old shake is gone next to the old-route pairs
- [x] 4.4 Verdict on Open Question 1 recorded with reasons
- [x] 4.5 Window B goalmouth tightness at 426 px: acceptable or bounded — noted
- [x] 4.6 Window A dead time: as accepted in planning or changes the verdict — noted
- [x] 4.7 Zoom rate r = 0.1 reads as breathing, not mechanical — noted
- [x] 4.8 426 px detail acceptable on tight stretches — noted

### Phase 5: The verdict becomes the default, assertions, README

#### Automated

- [x] 5.1 Full test suite passes with the source required: `REEL_REQUIRE_SOURCE=1 uv run pytest` — d9ea16b
- [x] 5.2 Motion bounds hold on both evaluation windows — d9ea16b
- [x] 5.3 Type checking passes: `uv run mypy` — d9ea16b
- [x] 5.4 Linting passes: `uv run ruff check` — d9ea16b
- [x] 5.5 Formatting is clean: `uv run ruff format --check src tests` — d9ea16b
- [x] 5.6 Window B renders and verifies itself with the default rule — d9ea16b
- [x] 5.7 Window A renders and verifies itself — d9ea16b
- [x] 5.8 Two runs give the same bytes — d9ea16b
- [x] 5.9 The README names the zoom — d9ea16b

#### Manual

- [ ] 5.10 The two final default-rule clips still look like the Phase 4 verdict
