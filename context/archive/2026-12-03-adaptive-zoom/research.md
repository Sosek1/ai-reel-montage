---
date: 2026-12-03
researcher: Claude Opus 5 (session run for Bartosz Sosin)
git_commit: 0c6d72983a8e702c83e579a5f0e348804640f87e
branch: main
repository: ai-reel-montage
topic: "S-04 adaptive-zoom, research stage 3 of 3: synthesis of the web findings and the knowledge base, closed by measurement on the two evaluation windows — which signal says 'tighten now', how a width becomes a crop without jitter, and what only watching can decide"
tags: [research, adaptive-zoom, camera-path, zoom, envelope, sendcmd, evaluation-windows]
status: complete
last_updated: 2026-12-05
last_updated_by: Claude Opus 5
last_updated_note: "Follow-up 2026-12-05: the user's viewing verdict, their question about choosing the zoom per clip, and F9 on how big a render-route change really is — including the case for shipping S-04 on the route that already works and leaving the tremor to its own slice. Research does not pick between them."
---

# Research: S-04 adaptive-zoom — synthesis and measurements on the evaluation windows

**Date**: 2026-12-03
**Researcher**: Claude Opus 5 (session run for Bartosz Sosin)
**Git Commit**: 0c6d72983a8e702c83e579a5f0e348804640f87e
**Branch**: main
**Repository**: ai-reel-montage

## Research Question

Stage 3 of the three-stage technique research `CLAUDE.md` rule 6 prescribes for a "which
technique" slice. Inputs: `research/web-findings.md` (stage 1, eight candidate signals S1–S8,
eight candidate techniques T1–T8, ten open points) and `research/knowledge-base.md` (stage 2,
the `sendcmd` render route with three sharp edges, and eight points documentation cannot settle).
This document treats those lists as a measurement plan on the two evaluation windows and says,
for each, what came out or why measuring does not decide it.

The question `change.md` records as the open unknown: **what signal tells "the play is building"
from "the decisive moment", using only ball and player positions already in the tracking data?**

**Method and its limits.** Every number below comes from a command run in this session against
`transfer-01a1f923/full_match_tracks.json` or the match recording, unless it is labelled
**arithmetic** or **read** (taken from stage 1 or 2 without re-checking). Both windows plus 300
frames of context on each side were streamed out of the tracking file once (2 400 records,
**2.1 s** wall clock) and every experiment ran on that extract. Scratch scripts, not product
code; they are kept outside the repository in the session notes folder
(`.../side-session-notes/local_5cea3b08-…/s04-synthesis-measurements/`). Timings were taken while
one single-threaded ffmpeg render occupied one of 16 cores, so they are upper bounds.

**What this document cannot do.** "Wide while the play builds, tight at the decisive moment" is a
judgement about what a clip looks like. Six source frames and one rendered comparison frame were
looked at here; nobody watched the clips. The verdict is the user's, as it was for S-03. Section "Open Questions" states the choice
as a question with variants and does not answer it.

**Conventions.** "Window A" is 06:10–07:10 (source frames 18 500–21 500), "window B" is
18:35–19:35 (55 750–58 750); `t` is seconds from the window's start. "Width" always means the
crop's width in source pixels; 608 px is today's fixed value and also the widest a 9:16 crop of a
1080-high source can be (finding 1), so **lower is tighter**. Zoom rate is quoted in e-folds per
second of width (`|d log w / dt|`), because stage 1's 2.4 (Van Wijk and Nuij) says perceived zoom
speed is relative to the current width. Pan speed is quoted in crop-widths per second for the
same reason.

## Summary

1. **The crop can only get tighter, and a tighter crop must also get shorter.** 608x1080 is the
   widest 9:16 crop of this source; "wide while the play builds" is already today's width. So
   S-04 adds tightness, never width — and because the crop stays 9:16, a per-frame width implies
   a per-frame **height** and a per-frame **y**. Stage 2's `sendcmd` test varied `w` alone with
   `h` fixed at 1080, which is not a 9:16 crop; `scale=1080:1920` would have stretched it
   (finding 1, finding 11).
2. **Containment is not the binding constraint, and the guardrail is cheap.** With
   `max_offset` turned into a share of the width (S-03's 280/608 = 0.4605), the existing
   reweighting smoother keeps the ball inside the crop at every fixed width down to **304 px** on
   both windows — `inside == tracked`, 2 975/2 975 in A (25 fallback) and 3 000/3 000 in B — in
   0.017–0.032 s. The same holds for every per-frame-width candidate measured: 100.0% in x and
   100.0% in y (finding 2, finding 7).
3. **What tightening costs is camera motion, monotonically.** From 608 px to 304 px the peak pan
   rises from 1.73 to 6.21 crop-widths/s in A and 1.23 to 6.34 in B, and RMS acceleration from
   577 to 1 186 px/s² in A. Tightening buys closeness with pan violence, and that is the whole
   trade of this slice (finding 3).
4. **Every signal built from players near the ball collapses in window A's last 19 s** — the
   stretch the brief asked about. People within ±304 px of the ball: median **3** in A's first
   41 s, **6** in B, **1** in A's tail. The width needed to hold the ball and those people:
   median **336 / 412 / 41 px**. Normalising by the source camera's own scale does not rescue it
   (3.32 / 4.89 / **0.16** player-heights). A width target built from them drives the crop to its
   minimum exactly when nothing is happening (finding 4).
5. **Ball speed alone inverts the editorial intent.** Peak ball speed is 9–103 px/s in A's dead
   tail, peaks of 1 857–2 327 px/s during ordinary build-up at A t=4, 8 and 12 s, and 1 509–2 308 px/s
   at window B's goalmouth shot. So "slow ball → tight" (stage 1's only published ball-only zoom rule)
   tightens on dead time and widens on the decisive moment. **Stage 1's open point 3 is answered
   on our material: ball speed is not the signal; it belongs on the safety side** (finding 5).
6. **The only measured signal that marks the decisive moment in both windows is the source
   operator's own zoom.** The median player bounding-box height rises from ~68 px to 121–126 px
   at window A's cross into the box (t=16–34 s) and from 65–92 px to 173–178 px at window B's
   goalmouth shot (t=54–58 s). It self-calibrates: the 10th percentile of that series is 68 px in
   A and 65 px in B — the operator's widest framing is the same in both — so the reference scale
   can be taken from the clip itself rather than hard-coded, which is the per-clip adaptation
   `change.md` records as the user's standing wish. Its one failure is A's dead tail, where it
   also rises, to 184–288 px (finding 6).
7. **Smooth the signal, then build the envelope — not the other way round.** This reverses the
   obvious reading of stage 1's T4. Zoom direction changes per minute for the operator-led width:
   **173–296** when the envelope is built from the raw box-height series and then rate-capped,
   **3–5** when the box-height series is smoothed first with the project's own L2 smoother at
   0.15 Hz. A running maximum or a dilation preserves the local maxima of a noisy envelope, which
   is exactly the chatter (finding 8).
8. **A log-domain cone dilation makes "never below the envelope" a guarantee.** `v(t) =
   max_s env(s)·exp(−r·|t−s|)`, two linear passes of `max()`; never below the envelope (0 samples
   below, every case), rate capped at exactly `r` e-folds/s, symmetric so the widening starts
   **before** the peak at no cost offline, **0.000 s**, one sha256 over 5 runs. Knowledge-base B2
   left "a smoother that cannot dip below an envelope" unproven for low-pass filters; this is the
   construction that does not need the proof (finding 9).
9. **A per-frame width re-opens the jitter S-03 closed, and S-03's own metric stops meaning what
   it meant.** The crop's left edge moves when the width changes even if the centre is still, so
   "reversals of crop x" now mixes pan and zoom and must be split. Built the way finding 8 says,
   pan reversals stay at **18–20/min** (S-03's level) and zoom reversals are **3–7/min**. Built
   the obvious way they were 132–391 centre reversals/min; quantising the width to a coarse grid
   made it **worse**, not better (310/min at an 8 px grid), because the width dithers across the
   quantisation boundary (finding 10).
10. **The render route works, with one syntax trap stage 2 did not meet.** `sendcmd` carrying
    `crop w`, `crop h`, `crop x` and `crop y` per frame renders correctly on the real recording;
    several commands in one interval are separated by **commas**, not semicolons — a semicolon
    gives `Invalid start time specification 'crop' in interval #1` and the render fails to start
    (finding 11).
11. **Tightening makes the residual tremor worse, by arithmetic.** The renderer maps
    `output_x = (source_x − crop_x)·1080/w`, so one even-pixel step of crop x is 1080/w output
    px: **1.78 px today, 2.53 px at 426 px wide**. The width's own even rounding adds a second
    shift of the same magnitude, largest at the frame edges. Open Roadmap Question 7's "whether
    it grows with zoom is unmeasured" is now measured: it grows as 1/w (finding 12).
12. **Detail falls off smoothly, with no cliff.** Same source frame, same centre: mean horizontal
    gradient 5.219 at 608 px, 3.764 at 426 px (0.72×), 3.361 at 380 px (0.64×). Stage 1's one
    published zoom range (0.7–1.0 of the widest window) maps to **426–608 px** here, and that is
    the range used throughout this document (finding 13).
13. **Everything measured is bit-reproducible on this build, render included.** Five runs of each
    candidate's full chain on each window gave one sha256 each; the cone likewise; and a 60-second
    render with a width, height, x and y changing throughout gave the same sha256 twice on the
    real recording (findings 11 and 14).

### What the ten stage-1 open points and the eight stage-2 points came to

| Point | Verdict |
| --- | --- |
| 1 (which signal moves at decisive moments) | Measured, finding 6: only the operator's own zoom, in both windows. Four candidates rejected with reasons. |
| 2 (the source camera's own zoom) | Measured, finding 4 and 6: it is in every pixel measure, it cannot be normalised away, and it is itself the best signal. Stage 1's reading of M.3 is corrected. |
| 3 (which way ball speed pushes) | Measured, finding 5: neither as a tightening signal; wide for a fast ball, on the safety side. |
| 4 (hold-and-move or continuous breathing) | **Not settled by measurement.** Open Question 1. |
| 5 (joint or sequential) | Measured, finding 7: sequential (T3/T4) carries the guarantee and costs 0.01–0.02 s; no solver needed. |
| 6 (what "the action around the ball" must contain) | Measured, finding 4: not the people — they vanish when the play stops. The ball plus its own travel. |
| 7 (limits in pixels or in shares of the crop) | Measured, finding 2: shares. `max_offset` as 0.4605·w holds the ball in at every width tried. |
| 8 (the usable range) | Measured, finding 13: no cliff; 426–608 px recommended, 2.54×–1.78× upscale. |
| 9 (per-frame width to ffmpeg) | Closed by stage 2 and extended here, finding 11: `w`, `h`, `x`, `y` together, comma-separated. |
| 10 (sources not read in full) | Not pursued; the measurements made them unnecessary. |
| Stage 2, C1 (`sendcmd` reproducibility) | Confirmed on the real recording here, finding 11. Across an ffmpeg upgrade: still unestablished. |
| Stage 2, C2 (`exact=1` on 4:2:0) | **Not needed.** Every width and height produced here is even, so `exact=0`'s rounding never fires (finding 11). |
| Stage 2, C3 (stepping) | Measured, finding 12. |
| Stage 2, C4 (softness) | Measured, finding 13. |
| Stage 2, C5 (a smoother that cannot dip below an envelope) | Settled by construction, finding 9, not by choosing a smoother. |
| Stage 2, C6 (`highs` vs `highs-ds` vs `highs-ipm`) | **Moot.** No linear or quadratic programme is needed (finding 7). |
| Stage 2, C7 (which `nanpercentile` method) | **Moot** for the recommendation: `nanmedian` of box heights is what the signal uses. Still live if the user picks a player-derived variant. |
| Stage 2, C8 (no documentation describes such a signal) | Confirmed; finding 6 is ours, measured on two windows, and that is all it is. |

## Environment

[read] ffmpeg 8.0.1-3ubuntu2; scipy 1.18.1, numpy 2.5.5, ijson 3.6.0 (backend `yajl2_c`),
Python 3.13. Source recording 1920x1080, 50 fps. Tracking file 398 443 992 bytes, stride 3
(16.67 Hz). 16 cores. `uv.lock` unchanged by this session; no production code was written or
changed.

## Detailed Findings

### 1. The geometry: 608 px is the widest crop there is, and width implies height

The output is 1080x1920. The crop is 9:16 of a 1080-high source, so its width is at most
`1080·9/16 = 607.5`, rounded to the even 608 that `core/framing.py::centre_crop` already
computes. **There is no "wider".** Everything S-04 can do is below today's width, between
1.78× upscale (608) and more.

Therefore a per-frame width is also a per-frame height (`h ≈ w·16/9`) and a per-frame `y`.
`change.md` puts vertical camera motion out of scope, which fixes `y = (1080 − h)/2`: the crop
shrinks about the picture's vertical centre. Measured, is that safe?

| crop w x h | upscale | ball outside, A | ball outside, B | feet of people near the ball outside, A | …B |
| --- | --- | --- | --- | --- | --- |
| 608 x 1080 | 1.78x | 0.0% | 0.0% | 0.0% | 0.0% |
| 547 x 972 | 1.97x | 0.0% | 0.0% | 0.0% | 0.0% |
| 486 x 864 | 2.22x | 0.0% | 0.0% | 0.0% | 0.2% |
| 428 x 760 | 2.52x | 0.0% | 0.0% | 0.3% | 0.2% |
| 365 x 648 | 2.96x | 0.0% | 0.0% | 5.5% | 0.2% |
| 304 x 540 | 3.55x | 0.1% | 0.0% | 15.1% | 0.2% |

The ball's y stays in 427–810 (A) and 439–753 (B), well inside a centred crop. **Vertical
centring is safe over the whole range this slice would use**, and the vertical question closes
rather than opening. It would reopen below about 400 px wide, where window A starts losing the
feet of people standing near the ball.

[arithmetic] Exactly-9:16 pairs with both sides even exist only on the lattice (18k, 32k), the
widest being 594x1056. With `h` = the even integer nearest `w·16/9` the aspect is off by at most
0.09%, i.e. a horizontal stretch of under 1 px at 1080 output, varying slowly with the width.
Today's 608x1080 is already 0.082% off, so this is not a new kind of error — but it does become a
slowly varying one. The plan may prefer the lattice (10 levels between 426 and 594, 3% of width
apart) at the cost of stepping; nothing measured here needs it.

### 2. Containment is not what limits how tight the crop may go

S-03 fixed `max_offset = 280` px, 92% of the 304 px half-crop. Turned into a share
(280/608 = 0.4605) and applied at a range of fixed widths, with everything else as the product
runs it today (`core/camera.py::camera_centre`, cut-off 0.25 Hz, reweighting at ×1.3):

| window | w | `max_offset` | tracked | inside | fallback | 95th pct. \|centre − ball\| | solve |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A | 608 | 280.0 | 2 975 | 2 975 | 25 | 200 px | 0.018 s |
| A | 486 | 223.8 | 2 975 | 2 975 | 25 | 167 px | 0.018 s |
| A | 428 | 197.1 | 2 975 | 2 975 | 25 | 168 px | 0.020 s |
| A | 365 | 168.1 | 2 975 | 2 975 | 25 | 150 px | 0.024 s |
| A | 304 | 140.0 | 2 975 | 2 975 | 25 | 129 px | 0.026 s |
| B | 608 | 280.0 | 3 000 | 3 000 | 0 | 181 px | 0.017 s |
| B | 486 | 223.8 | 3 000 | 3 000 | 0 | 151 px | 0.023 s |
| B | 428 | 197.1 | 3 000 | 3 000 | 0 | 152 px | 0.029 s |
| B | 365 | 168.1 | 3 000 | 3 000 | 0 | 130 px | 0.031 s |
| B | 304 | 140.0 | 3 000 | 3 000 | 0 | 115 px | 0.032 s |

`inside == tracked` everywhere: **the guardrail holds at every width tried, with no new
mechanism**, because the reweighting rule simply pulls harder. This answers stage 1's open
point 7 (limits in pixels or in shares): a share works, and it is the only one that can, since an
absolute 280 px exceeds the half-crop below 560 px wide.

### 3. What tightening actually costs

Same runs, S-03's own motion metrics, on the unrounded centre and the even crop x:

| window | w | peak pan, crop-widths/s | RMS acceleration, px/s² | peak pan, px/s | crop still, share of frames |
| --- | --- | --- | --- | --- | --- |
| A | 608 | 1.73 | 577 | 1 055 | 43.4% |
| A | 486 | 2.68 | 870 | 1 302 | 41.0% |
| A | 428 | 3.57 | 1 103 | 1 530 | 40.8% |
| A | 365 | 4.63 | 1 295 | 1 689 | 39.7% |
| A | 304 | 6.21 | 1 186 | 1 888 | 32.8% |
| B | 608 | 1.23 | 561 | 745 | 34.0% |
| B | 486 | 2.52 | 770 | 1 223 | 34.9% |
| B | 428 | 3.18 | 873 | 1 362 | 34.4% |
| B | 304 | 6.34 | 745 | 1 926 | 34.2% |

Monotone in every column that matters. The same ball, followed at half the width, is followed
with roughly 3.6× the pan speed relative to the frame and about twice the RMS acceleration. This
is the slice's real trade, and it is why the question in "Open Questions" is a trade and not a
preference.

### 4. Window A's last 19 s: the players vanish, and not for the reason stage 1 inferred

The brief asked specifically about this stretch. Stage 1's M.3 found it has 2–5 people per record
and median box heights ~60% larger, and read it as "the source recording is itself zoomed by its
operator, by a factor of more than three within one window". Measured here, with the frames
looked at:

| | A, t=0–41 s | A, t=41–60 s | B, whole |
| --- | --- | --- | --- |
| median player box height | 111.8 px | 156.4 px | 76.0 px |
| players in the record | 17 | 4 | 15 |
| people within ±304 px of the ball | 3 | **1** | 6 |
| width to hold the ball and those people | 336 px | **41 px** | 412 px |
| …the same in player heights | 3.32 | **0.16** | 4.89 |
| median ball speed | 147 px/s | 39 px/s | 136 px/s |

**Normalising by the source camera's own scale does not rescue the player signals** — 3.32 → 0.16
player-heights is a bigger collapse than 336 → 41 px, because the few people still detected are
also the biggest.

Four source frames settle what the stretch is. At frame 20700 the operator is genuinely zoomed
right in behind the goal, on two players, with the ball out of play. At 21200 and 21450 the shot
is wide again and the large box heights come from touchline people close to the camera (a coach
at the left picture edge). At 19300, by contrast, the ball is in the air in front of goal with
fourteen people in frame — a decisive moment, and the operator has zoomed in there too (box
heights 68 → 121 px).

So the stretch is **dead time plus a near-camera detection bias**, not one continuous operator
zoom, and stage 1's reading of M.3 is corrected: the >3× variation is partly the operator and
partly who happens to be detected.

**The consequence for the slice:** any width target built from the people around the ball drives
the crop to its minimum exactly when nothing is happening. Stage 1's S2, S3 and S4 are rejected
as width targets on that evidence.

**A caveat the user should weigh (Open Question 2).** Window A's tail is dead time because the
evaluation window is a raw 60-second slice, not a curated clip. S-05 assembles *named* windows,
which a person chose because something happens in them. Whether S-04 must behave well over dead
time at all is a product question, not a measurement.

### 5. Ball speed, and stage 1's open point 3

Stage 1 recorded a contradiction: kick detection reads a speed peak as the strike (tighten),
while the only published ball-only zoom rule reads it as a reason to widen. On our material it is
not close.

Peak ball speed per 2-second block, from a Savitzky–Golay derivative of the interpolated track
(order 2, 7 samples, `delta = 0.06` s — the filter stage 1's 1.1 cites):

- window A, t=50–58 s (dead, the ball lying still): **9–103 px/s**
- window A, t=4, 8 and 12 s (ordinary build-up, nothing decisive): **1 857–2 327 px/s**
  (and 21 px/s at t=10 s, between those peaks — the ball is not uniformly fast there)
- window A, t=14–20 s (the corner, a decisive moment): **688–2 322 px/s**
- window B, t=54–58 s (the goalmouth shot, the decisive moment): **1 509–2 308 px/s**

"Slow → tight" would tighten on dead time and widen on both decisive moments. "Fast → tight"
would tighten on ordinary build-up. **Ball speed does not separate build-up from the decisive
moment here at all.** What it does separate is *live from dead* and *about to travel from local*,
which is a safety property, and that is where finding 7 puts it.

### 6. The signal that does work, and why it is the operator's

The median player bounding-box height per record is a proxy for how tight the human operator has
already framed. Measured per 2-second block:

| | A, t=0–14 s | A, t=16–34 s | A, t=40–48 s | B, t=0–52 s | B, t=54–58 s |
| --- | --- | --- | --- | --- | --- |
| what it is | build-up | **the ball arrives in the box, and the phase around it** | dead, ball out | midfield build-up | **the goalmouth shot** |
| median box height | 67–70 px | 106–126 px | 184–288 px | 64–92 px | 173–178 px |

It rises at **both** decisive moments, in both windows, and it is the only candidate measured
that does. It also rises in A's dead tail, which is its failure case (finding 4).

One nuance the per-2-second series makes plain and the summary row flattens: in window A the
operator does **not** zoom on the instant the ball flies. The ball's fastest stretch is t=4–14 s
(peaks 1 168–2 327 px/s) and the box heights are still 67–69 px there; they jump to 121 px at
t=16 s, as the ball arrives, and the eighteen seconds that follow are the **calmer** phase around
the penalty area (mostly 210–1 047 px/s, one spike of 2 020 at t=32 s). Window B is the opposite:
there the operator zooms straight onto the shot, where the ball is fastest. That difference is
the whole of why the operator-led rule costs 1.74 crop-widths/s in A and 3.21 in B (finding 7).

This is not a signal any source in stage 1 proposes. Its logic is that the recording already
contains a human editor's judgement about when to come close, and the box heights are the cheapest
readout of it. Stage 1's 1.6 records the one-way version (Beetz et al. scale a player template
*from* known camera parameters); nothing found goes the other way, and stage 1 listed it as S6
with "no source uses it this way".

**It self-calibrates per clip.** The 10th percentile of the box-height series is **68 px in
window A and 65 px in window B** — the operator's widest framing is the same in both, because it
is set by where the camera stands. So the reference scale can be the clip's own low percentile
rather than a constant, which is exactly the per-clip adaptation `change.md` records as the user's
standing wish (4.16). Tried both ways, the resulting width at each window's median box height is
474 px (A) / 584 px (B) with a hard-coded 70 px, and 467 px / 563 px with the clip's own 10th
percentile — close enough that the self-calibrating form costs nothing and removes a constant.

**Its limit, stated plainly:** a clip in which the operator never goes wide would calibrate its
own "wide" to a tight shot and would then never tighten. Neither evaluation window is that clip,
and nothing here measures how common one is.

### 7. The chain, end to end

Built the way findings 4–6 and 8–9 say, with the only new product concept being a per-frame
width:

1. read the ball track **and** per-record player box heights from the tracking file (one
   streaming pass; 2.1 s for both windows with context);
2. smooth the driving signal (log box height) with the project's own L2 smoother at a low cut-off
   — **0.15 Hz**, well below the path's 0.25 Hz, because zoom is slower than pan;
3. turn it into a **required-width envelope**, clamped to [426, 608];
4. **cone-dilate** it in log width at `r` e-folds/s (finding 9), which caps the zoom rate and
   makes the widening anticipatory;
5. feed the per-sample width into `_smoothed_grid` as **arrays** for `low`, `high` and `allowed`
   instead of the three scalars it takes today — the seam `change.md` records the S-03 review as
   having checked;
6. carry the width to every output frame, round width and height to even, derive x and y.

Measured over both windows (`r = 0.1`, range 426–608, `max_offset` = 0.4605·w, path cut-off
0.25 Hz unchanged):

| window | envelope | w p10/median/min | upscale at p10 | ball inside x | ball inside y | reweight repeats | peak pan, w/s | RMS acc | pan rev/min | zoom rev/min | compute |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A | fixed (today) | 608/608/608 | 1.78x | 100.0% | 100.0% | 21 | 1.73 | 577 | 18.0 | 0.0 | 0.01 s |
| A | ball travel | 426/532/426 | 2.54x | 100.0% | 100.0% | 21 | 2.15 | 720 | 18.0 | 5.0 | 0.01 s |
| A | action extent | 426/558/426 | 2.54x | 100.0% | 100.0% | 22 | 2.12 | 723 | 18.0 | 7.0 | 0.01 s |
| A | **operator-led** | 426/480/426 | 2.54x | 100.0% | 100.0% | 25 | 1.74 | 714 | 18.0 | 3.0 | 0.01 s |
| A | operator ∨ travel | 484/550/434 | 2.23x | 100.0% | 100.0% | 23 | 1.74 | 680 | 18.0 | 5.0 | 0.01 s |
| B | fixed (today) | 608/608/608 | 1.78x | 100.0% | 100.0% | 21 | 1.23 | 561 | 18.0 | 0.0 | 0.01 s |
| B | ball travel | 440/502/426 | 2.45x | 100.0% | 100.0% | 22 | 1.27 | 612 | 18.0 | 7.0 | 0.01 s |
| B | action extent | 516/576/502 | 2.09x | 100.0% | 100.0% | 23 | 1.27 | 606 | 18.0 | 6.0 | 0.02 s |
| B | **operator-led** | 466/580/426 | 2.32x | 100.0% | 100.0% | 35 | **3.21** | **851** | 20.0 | 3.0 | 0.01 s |
| B | operator ∨ travel | 544/588/512 | 1.99x | 100.0% | 100.0% | 22 | 1.27 | 611 | 18.0 | 5.0 | 0.01 s |

Three things to read out of it.

- **The guardrail never fails.** 100.0% in x and y for every candidate, including the ones that
  go to 426 px. The reweighting takes 21–35 repeats, against 21 for the fixed width.
- **Window B's row for operator-led is the price of the effect.** Peak pan 3.21 crop-widths/s
  against 1.23, RMS acceleration 851 against 561, 35 repeats against 21 — all of it concentrated
  at t=54–58 s, where it tightens to 426 px *because the operator did* and the ball is doing
  2 308 px/s *at the same moment*. Tightening at the decisive moment and following a ball that
  flies at the decisive moment are the same conflict seen twice.
- **Taking the safe maximum removes most of the effect.** `operator ∨ travel` restores window B's
  calm exactly (1.27 w/s, 611 RMS, 22 repeats) but its median width is 588 of 608 — in window B
  it barely zooms at all.

Where each candidate puts its tightness (median width per 2 s, `r = 0.2` so the differences are
visible):

| | A build-up (0–14 s) | A the cross (16–34 s) | A dead (40–48 s) | B build-up (0–52 s) | B the shot (54–58 s) |
| --- | --- | --- | --- | --- | --- |
| ball travel | 426–608 | 459–608 | 426–608 | 426–608 | **608** |
| action extent | 430–608 | 543–608 | 426–608 | 459–608 | **608** |
| operator-led | 607–608 | **454–496** | 426 | 532–608 | **426** |

Only the operator-led row reads as "wide while it builds, tight at the decisive moment" — and
only it goes maximally tight over dead time.

One rendered frame, looked at (window A, t=25 s, fixed 608 against operator-led at about 460):
the tighter crop does read as closer to the play, and it also drops a player who is still in the
fixed crop at the left edge. The guardrail is about the **ball**, not about the people around it
(finding 4 is why), so this is expected rather than a failure — but it is what the user is
judging in Open Question 1, and no metric here measures it.

### 8. Smooth the signal, then build the envelope

Stage 1's T4 is "required-width envelope, smoothed from above", and stage 2's B2 checked whether
a smoother can dip below a running maximum. Measured here, the order matters far more than the
smoother:

| window | envelope built from | smoother | never below envelope | median w | **zoom direction changes/min** | max zoom rate |
| --- | --- | --- | --- | --- | --- | --- |
| A | raw box heights | none | — | 474 | 311.0 | 2.50/s |
| A | raw box heights | cone r=0.1 | yes | 489 | 173.0 | 0.10/s |
| A | raw box heights | L2 on log w, 0.05 Hz, then max | yes | 489 | 179.0 | 1.61/s |
| A | **box heights smoothed at 0.15 Hz** | none needed | — | 480 | **5.0** | 0.07/s |
| B | raw box heights | none | — | 584 | 338.0 | 0.83/s |
| B | raw box heights | cone r=0.1 | yes | 589 | 244.0 | 0.10/s |
| B | raw box heights | L2 on log w, 0.05 Hz, then max | yes | 593 | 167.0 | 0.66/s |
| B | **box heights smoothed at 0.15 Hz** | none needed | — | 581 | **3.0** | 0.07/s |

A running maximum or a dilation caps the *rate* but preserves the envelope's local maxima, so a
noisy envelope stays a sequence of V shapes at the cap rate — 3 to 5 zoom reversals per second.
Smoothing the driving signal first gives 3–5 per **minute**, which is the order of "an operator
breathing with the game", and the result already satisfies any sensible rate cap (0.07/s against
a cap of 0.1), so the cone becomes a safety net rather than the mechanism.

The ball-travel envelope is milder (21–33 reversals/min raw) and the action-extent envelope worse
(57–93), consistent with finding 4: the thing that makes an envelope noisy is detections
appearing and disappearing.

### 9. The cone dilation

`v(t) = max_s env(s)·exp(−r·|t−s|)`, computed in log width by a forward and a backward pass of
`acc = max(u[i], acc − r·Δt)`. Properties, all measured on both windows and all three envelopes
at `r ∈ {0.1, 0.2, 0.4}`:

- **never below the envelope**: 0 of 1 000 samples below, in all 18 cases;
- **rate capped exactly at `r`**: the measured `max |d log w/dt|` equals `r` to three decimals in
  every case where the envelope is rougher than the cap;
- **anticipatory**: it is symmetric, so the width starts widening `(1/r)·log(w_peak/w_now)`
  seconds before the peak — at `r = 0.1` and a 608/426 excursion that is 3.6 s. Stage 1's 2.5
  records AeroCapture starting a ramp 0.7 s early and "Watch to Edit" *delaying* by 10 frames;
  offline, the lead costs nothing but has to be chosen;
- **cost 0.000 s** at 1 000 samples, **one sha256 over 5 runs**;
- **no solver**. Stage 1's T1 and T2 (linear and quadratic programmes with inclusion constraints)
  and stage 2's whole B1 section — `linprog`, `lsq_linear`, the `highs`/`highs-ds`/`highs-ipm`
  divergence — are not needed. Stage 2's C6 is moot.

This is the piece that makes stage 1's T4 ("by construction if smoothing never goes below the
envelope") a guarantee rather than a hope, which is what stage 2's B2 explicitly could not
establish for a low-pass filter.

### 10. The per-frame width re-opens the jitter S-03 closed

A first attempt built the width the obvious way — envelope from the raw signals, running maximum,
box filter, elementwise max — and measured S-03's metric on it:

| window | width series | crop-x reversals/min | centre reversals/min | width reversals/min |
| --- | --- | --- | --- | --- |
| A | fixed | 18.0 | 18.0 | 0.0 |
| A | ball travel, r=0.2 | 22.0 | 182.0 | 19.0 |
| A | operator-led, r=0.2 | 69.0 | 391.0 | 215.0 |
| B | fixed | 18.0 | 18.0 | 0.0 |
| B | operator-led, r=0.2 | 94.0 | 230.0 | 264.0 |

Two lessons.

**S-03's metric has to be split.** The crop's left edge is `centre − w/2`; when `w` changes, x
moves even if the centre does not. That is a zoom, not a pan, and counting it as a crop-x
reversal both over- and under-states the problem (it is 69/min while the centre is at 391/min).
From S-04 on, "reversals" means **pan reversals of the centre** and **zoom reversals of the
width**, counted separately. `tests/metrics.py` carries S-03's version.

**Quantising the width makes it worse, not better.** Snapping the width to a coarse grid was
tried as a fix:

| grid | width steps in 3 000 frames | crop-x reversals/min (A, ball travel) |
| --- | --- | --- |
| 2 px | 927 | 22.0 |
| 8 px | 252 | **310.0** |
| 16 px | 126 | 240.0 |
| 32 px | 62 | 168.0 |
| 64 px | 38 | 136.0 |

A continuously varying width dithers across each quantisation boundary, and every crossing jumps
x by half the grid against the drift. Stage 1's 2.2(7) says quantised levels need **hysteresis**;
plain rounding is not it. Built the way finding 8 says instead, pan reversals come back to
18–20/min and zoom reversals to 3–7/min (finding 7's table).

### 11. The render route, on the real recording

Stage 2 established that `crop`'s `w` is a runtime command and that `sendcmd=f=<file>` delivers
one per frame. Two things it did not cover:

**It must carry four commands, not one.** Stage 2's test kept `h` at 1080 while varying `w`,
which is not a 9:16 crop; `scale=1080:1920` after it would stretch the picture horizontally by
the ratio of the two aspects. The real route sends `crop w`, `crop h`, `crop x` and `crop y`.

**Several commands in one interval are separated by commas.** Writing them with semicolons —
`0.0200 crop w 566; crop h 1006;` — fails the graph before any frame is read:

```
[Parsed_sendcmd_0] Invalid start time specification 'crop' in interval #1
[AVFilterGraph] Error initializing filters
```

The working form, one line per frame at which anything changes:

```
0.0000 crop w 566, crop h 1006, crop x 892, crop y 38;
0.0200 crop x 894;
0.1200 crop w 568, crop h 1010, crop y 36;
```

Measured on the real recording, 3 000 frames (60 s) each, with the repository's own render flags
(`-threads 1 -bitexact`, libx264 veryfast, crf 20):

| clip | width range (median) | command file | render |
| --- | --- | --- | --- |
| `B-fixed.mp4` | 608 (608) | 1 980 lines, 39 343 B | 107.4 s |
| `B-operator.mp4` | 426–608 (580) | 2 029 lines, 45 925 B | 88.7 s |
| `A-operator+travel.mp4` | 434–608 (550) | 1 865 lines, 45 105 B | 87.1 s |
| `B-operator+travel.mp4` | 512–608 (588) | 2 048 lines, 46 562 B | 71.3 s |

(`A-operator.mp4`: 426–608, median 480, 1 878 lines/43 243 B, 85.0 s. `A-fixed.mp4` was rendered
before the timings were being recorded.)

Stage 2 measured +14% render time for a per-frame width on synthetic material. On the real
recording the clips above span 71–107 s against S-03's 86–101 s for a fixed width, so the
overhead does not stand out against the variation between clips: **the per-frame width is not a
render-time problem at this scale.** `MAX_EXPRESSION_CHARS` does not apply, as stage 2 found.

**Byte-identical on repeat, on the real recording.** `B-operator.mp4` was rendered twice from the
same command file, 3 000 frames with a width, height, x and y changing throughout: both runs gave
sha256 `ebc48ae8c2d27f367fc887d10b186ac8ace67cee108a3cca6cdf335c42e3247a`. Stage 2 had this only
on synthetic material; the guardrail `change.md` names ("output must stay byte-identical on
re-runs") holds for the route this slice would use. Across an ffmpeg upgrade it remains
unestablished.

**Stage 2's three sharp edges, revisited.** (A3.1) Every width and height this chain produces is
even, so `exact=0`'s silent rounding never fires and `exact=1` is not needed — stage 2's open
point C2 can stay unanswered. (A3.2) ffmpeg silently clamps x when `x + w` passes the right edge;
`crop_path`'s clamp is `2·((source_width − w)//2)` and becomes per-frame, and `check_follow`
stays the only guard, exactly as `change.md` carries from the S-02 F4 follow-up. (A3.3) an
invalid width command is logged and ignored while the run still exits 0 and produces the right
frame count — unchanged, and now with four commands per line there are four ways to write one.

### 12. Stepping grows as 1/w (Open Roadmap Question 7)

[arithmetic] The renderer maps `output_x = (source_x − crop_x)·1080/w`. One even-pixel step of
crop x is therefore `1080/w` output pixels, and the width's own even rounding shifts a point at
the frame edge by the same `1080/w`:

| w | one x step, in output px | one w step, at the frame edge | both |
| --- | --- | --- | --- |
| 608 | 1.78 | 1.78 | 3.55 |
| 486 | 2.22 | 2.22 | 4.44 |
| 426 | 2.54 | 2.54 | 5.07 |

Measured on the candidate paths, the worst x-rounding residual in output pixels: **1.78 px**
fixed-width, **2.53 px** operator-led (A and B alike). Open Roadmap Question 7 asked whether the
residual tremor grows with zoom; it does, as 1/w, and a per-frame width adds a second source of
the same size. Stage 1's 2.6 names `perspective` with `eval=frame` as the route that interpolates
sub-pixel (0.011–0.1 px wobble against `zoompan`'s 0.27 px in two vendors' tests on stills);
nothing here tested it, and the whole question is still a render-route matter, not a core one.

### 13. How soft it gets

Same source frame (20100, window A, ordinary play), same centre, cropped at each width and scaled
to 1080x1920 exactly as the renderer does, measured over the whole output frame:

| w | upscale | mean \|horizontal gradient\| | relative to 608 | spectral energy above ¼ Nyquist |
| --- | --- | --- | --- | --- |
| 608 | 1.78x | 5.219 | 1.00x | 15.0% |
| 560 | 1.93x | 4.852 | 0.93x | 13.0% |
| 520 | 2.08x | 4.558 | 0.87x | 11.4% |
| 486 | 2.22x | 4.281 | 0.82x | 10.7% |
| 450 | 2.40x | 3.975 | 0.76x | 9.1% |
| 426 | 2.54x | 3.764 | 0.72x | 9.1% |
| 380 | 2.84x | 3.361 | 0.64x | 7.2% |

No cliff: detail falls roughly as 1/upscale. Stage 1's open point 8 asked where 1080p "looks
soft"; the measurement says there is no such point, only a price, and the user reads it off the
rendered clips. The 426 px floor used throughout is stage 1's one published zoom range (0.7–1.0
of the widest window, "Watch to Edit") applied to 608.

### 14. Determinism

Five runs of the full chain — signal smoothing, envelope, cone, reweighted banded solve, rounding
— on each window and each envelope: **one sha256 each** (`A travel eb8c5d69f6c04bdf`, `A operator
eafab4f7fffc77f0`, `A operator+travel 5f900efa6a180e16`, `B travel b683c788e02edd9b`, `B operator
0ab4fca60aa0aaa5`, `B operator+travel 7bfb990df6eae13d`). The cone alone: one sha256 over 5 runs.
Nothing in the chain iterates to a tolerance except the reweighting loop S-03 already ships, and
no solver with a method choice is involved (finding 9).

Reproducibility across a scipy or ffmpeg upgrade is as unestablished as S-03 left it.

## Code References

- `src/ai_reel_montage/core/camera.py:157-192` — `_smoothed_grid`; `bounds` and `allowed` become
  arrays. The seam `change.md` records the S-03 review as having checked; it holds.
- `src/ai_reel_montage/core/camera.py:197-230` — `camera_centre`; `crop_width: int` and the
  `low, high` it derives become per-sample, and the guard `max_offset >= crop_width / 2` becomes
  a guard on the share.
- `src/ai_reel_montage/core/camera.py:132-142` — `PathParams`; gains the width range, the signal
  cut-off and the zoom rate, and `max_offset` changes units from px to a share.
- `src/ai_reel_montage/core/camera.py:233-249` — `crop_path`; the even clamp
  `2 * ((source_width - centre.width) // 2)` becomes per-frame, and a height and y join x.
- `src/ai_reel_montage/core/camera.py:252-269` — `ball_inside` / `check_follow`; `crop_width`
  becomes an array. Load-bearing, per finding 11.
- `src/ai_reel_montage/core/camera.py:272-280` — `crop_x_expression`; superseded for this route
  by a `sendcmd` command file.
- `src/ai_reel_montage/core/smoothing.py:41-81` — `smooth`; reused unchanged for the zoom signal
  at a different cut-off.
- `src/ai_reel_montage/core/framing.py:29-39` — `centre_crop`; the source of the 608 px and of
  the rule that gives a height its width.
- `src/ai_reel_montage/shell/video.py:154-160` — `crop_filter`; gains a command file.
- `src/ai_reel_montage/shell/video.py:162-203` — `_render_command`; gains `sendcmd=f=…`.
- `src/ai_reel_montage/shell/tracking.py:1-21` — the streaming reader; must also return per-record
  player box heights, which it does not read today.

## Architecture Insights

- **The zoom is a second, slower camera variable, not a second kind of thing.** It smooths with
  the same `smooth()` at a lower cut-off, lives in the same pure core, and reaches the renderer
  by the same per-frame mechanism. Nothing in the slice needs a solver, a new dependency or a
  new concept beyond "the crop width is an array".
- **The order is: smooth the signal, build the envelope, cap the rate, then bound the path.**
  Reversing the first two gives zoom chatter (finding 8); skipping the last gives no guarantee.
- **Containment belongs to the path, not the width.** The width never has to be large enough to
  contain anything; the path's reweighting does that at whatever width it is given (finding 2).
  That is what lets the width be chosen on editorial grounds alone.
- **The units of the limits change with this slice.** `max_offset` becomes a share, "reversals"
  splits into pan and zoom, and the acceleration metrics are worth restating per crop width
  rather than in absolute pixels (stage 1's 2.4).

## Historical Context (from prior changes)

- `context/archive/2026-11-25-smooth-camera-path/research.md` — S-03's stage 3; the same
  three-stage shape, the same two windows, and the five-path comparison the user settled by
  watching. Its finding 7 (check or constrain) is why finding 2 above could be measured at all.
- `context/archive/2026-11-25-smooth-camera-path/follow-ups/phase-4-viewing.md` — 4.14 (a fast pan
  already read as a zoom), 4.15 (a cross at the frame edge not visible, the ball on the 280 px
  limit), 4.9 (the residual tremor), 4.16 (parameters per clip). Finding 12 measures 4.9's zoom
  question; finding 6 gives 4.16 its first concrete form.
- `context/archive/2026-11-21-ball-following-crop/follow-ups/review-fixes.md` F4 — the right-edge
  bound enforced by `check_follow` alone. Still live, and now per-frame (finding 11).

## Related Research

- `context/changes/adaptive-zoom/research/web-findings.md` — stage 1, the literature and the
  player-payload measurement.
- `context/changes/adaptive-zoom/research/knowledge-base.md` — stage 2, library and ffmpeg
  documentation, and the `sendcmd` route.
- `context/archive/2026-11-25-smooth-camera-path/research.md` — S-03's synthesis.

## Open Questions

### For the user — before `/10x-plan`

**1. Which width rule, given what it costs?** This is the slice's one real choice and it cannot
be settled by numbers: all of them keep the ball in frame, all of them are deterministic, and
they differ in what they look like. Clips are rendered in `out/s04-research/` (git-ignored, 1080x1920,
60 s each, both windows).

| | what it does | measured price |
| --- | --- | --- |
| **(a) operator-led** | follows the source operator's own zoom; wide while the play builds, tight at the cross (A, t=16–34 s) and at the goalmouth shot (B, t=54–58 s) — the only candidate that marks both | window B's decisive moment costs **2.6× the peak pan** (3.21 against 1.23 crop-widths/s) and **1.5× the RMS acceleration**; goes maximally tight over window A's dead tail |
| **(b) operator ∨ ball travel** | the same, but never tighter than the ball's own travel allows | calm restored exactly (1.27 w/s, 611 RMS) — and in window B the median width is 588 of 608, so **it barely zooms at all** |
| **(c) ball travel alone** | tight when the ball stays local, wide when it is about to travel | goes **wide** at both decisive moments and tight over dead time — the opposite of the stated intent, but the calmest camera |
| **(d) keep 608 fixed** | S-04 builds the mechanism and ships it at a constant width | no zoom |

Side-by-side clips are in `out/s04-research/pairs/` as `<window>-<left>-vs-<right>.mp4`, two
1080x1920 renders of the same source frames next to each other, labelled (2160x1920, 60 s; a
viewing aid built from the finished renders, not a render route). Three pairs per window:

- `A-fixed-vs-operator.mp4` and `B-fixed-vs-operator.mp4` — **(d) against (a)**; this pair is the
  whole question, watch it first;
- `A-fixed-vs-operator+travel.mp4` and `B-fixed-vs-operator+travel.mp4` — (d) against (b);
- `A-operator-vs-operator+travel.mp4` and `B-operator-vs-operator+travel.mp4` — (a) against (b),
  i.e. how much of the effect the safe maximum gives away.

Option (c) is not rendered; its behaviour is the "ball travel" row of finding 7's tables.

One thing a single frame of `B-fixed-vs-operator.mp4` at t=56 s already shows and no metric here
measures: at the goalmouth shot the operator-led crop is tight enough that the group of players
the fixed crop holds no longer fits. The ball stays in frame — that is the guardrail — but the
people around it do not.

**2. Must S-04 behave over dead time?** Window A's last 19 s are a dead ball and a near-empty
frame, and every candidate's weakest behaviour is there (finding 4). The windows are raw 60-second
slices; S-05 assembles *named* windows a person chose. Either (i) accept whatever happens over
dead time because no reel will contain it, or (ii) add an explicit "the play is not live" rule —
measured, the count of people within ±304 px of the ball is median 1 there against 3–6 elsewhere,
so the rule exists, but it is a threshold fitted to two windows.

**3. How tight is tight enough?** 426 px (2.54× upscale, 0.72× the detail of today) is stage 1's
one published range applied to 608; 486 px (2.22×, 0.82×) is a conservative alternative that
halves the motion cost of finding 3. The clips are rendered at 426.

**4. How fast may the zoom move?** `r = 0.1` e-folds/s is used above and is barely binding — the
smoothed signal moves at 0.07/s on its own. Whether a zoom should be allowed to run faster than
the game, or whether it should be slower still, is a taste question the clips answer.

### For the plan

5. **The streaming reader must read players.** `shell/tracking.py` reads `ball.x` only; the
   signal needs each record's player `bbox` heights. Stage 2's B7 warns that reading ~15 players
   per record multiplies the `Decimal` objects built per record by about thirty, and that
   `use_float=True` would skip them at the cost of changing the parse path the ball reader
   depends on. Measured here: a full pass over both windows with whole records materialised takes
   **2.1 s**, so there is room, but the number to beat is recorded.
6. **How much context the width needs beyond the window.** S-03 settled 1.5/cut-off for the
   path (5 s at 0.25 Hz). The zoom signal smooths at 0.15 Hz, which by the same rule is **10 s** —
   twice as much track as `context_frames` keeps today, and `read_ball_track`'s rule has to cover
   it.
7. **Which metric assertions to adopt**, given that "reversals" splits in two (finding 10) and the
   acceleration limits are arguably per crop width now (finding 3). `tests/metrics.py` carries
   S-03's version.
8. **Whether the width lives on the 9:16 lattice** (finding 1): 10 levels 18 px apart, exactly
   9:16 and no aspect wobble, against a continuous width with under 1 px of horizontal stretch
   variation. Nothing measured needs the lattice.
9. **A validation of the command file before the render.** Stage 2's A3.3 — an invalid command is
   logged and ignored while ffmpeg exits 0 with the right frame count — now has four commands per
   line to get wrong, and `render_clip`'s frame-count guard cannot see any of them.

## Follow-up 2026-12-05: the user watched the pairs, and what the shake turned out to be

**What the user said.** Watching `out/s04-research/pairs/`: operator-led and operator+travel do
come closer than the fixed crop, as intended — **but the fixed crop is steadier, it shakes less.**
Both adaptive rules, not one of them. No choice was made between (a)–(d).

That report separates into two measurable causes, and neither is the signal.

### F1. A motionless point of the pitch already wobbles, and tightening magnifies it

`crop` works in integers, and `core/camera.py` rounds crop x to **even**, so a point the ideal
(unrounded) crop would hold perfectly still still jumps in the output. Measured as the
output-pixel error of such a point against the same mapping computed from the unrounded centre
and width the core actually produced (no video involved):

| window | rule | median w | centre: RMS / worst frame-to-frame jump | crop edge: RMS / worst jump |
| --- | --- | --- | --- | --- |
| A | fixed (today) | 608 | 1.00 / **3.54 px** | 1.00 / **3.54 px** |
| A | constant 480, no zoom | 480 | 1.25 / 4.49 px | 1.25 / 4.49 px |
| A | operator-led | 480 | 1.24 / 4.90 px | 1.33 / **6.90 px** |
| A | operator ∨ travel | 550 | 1.15 / 4.30 px | 1.28 / 6.28 px |
| B | fixed (today) | 608 | 1.01 / 3.52 px | 1.01 / 3.52 px |
| B | constant 480, no zoom | 480 | 1.30 / 4.45 px | 1.30 / 4.45 px |
| B | operator-led | 580 | 1.11 / 4.57 px | 1.22 / 5.59 px |
| B | operator ∨ travel | 588 | 1.07 / 3.78 px | 1.18 / 4.97 px |

**This is the first number anyone has put on `change.md`'s evidence 4.9** (the residual tremor
seen after S-03, suspected to be the even-pixel stepping): at today's fixed width it is 1.00 px
RMS with jumps to 3.54 px.

Two readings.

- **Tightening alone raises it 25–30%**, with no zoom involved — the constant-480 rows. One even
  step of crop x is `1080/w` output pixels (finding 12), 1.78 px at 608 and 2.25 px at 480.
- **A varying width adds a second, distinct wobble, and its signature is that the crop edge is
  worse than the centre.** At a fixed width the two columns are identical to two decimals
  (1.00/1.00, 3.54/3.54), because nothing rescales the picture. Once the width moves, every 2 px
  step of `w` rescales the whole frame, which displaces a point at the edge by up to `1080/w`
  again — worst jump 6.90 px against 4.90 at the centre, window A.

So the user is seeing both, and `operator ∨ travel` — whose **peak pan** is within 3% of the
fixed crop's, though its RMS acceleration is 9–18% above it (finding 7) — shakes mostly for the
second reason.

### F2. The adaptive rule is not the nervous one; a tight crop is

A constant 480 px crop, no zoom at all, was measured through the same chain:

| window | rule | peak pan, crop-widths/s | RMS acceleration | reweight repeats |
| --- | --- | --- | --- | --- |
| A | fixed 608 | 1.73 | 577 | 21 |
| A | **constant 480** | **2.84** | **1 004** | 23 |
| A | operator-led | 1.74 | 714 | 25 |
| B | fixed 608 | 1.23 | 561 | 21 |
| B | **constant 480** | **2.57** | **776** | 28 |
| B | operator-led | 3.21 | 851 | 35 |

In window A a constant tight crop is **worse than the adaptive one on both motion metrics**,
because operator-led is tight only around the cross and sits at 607–608 through the fast
build-up at t=4–14 s. Window B is the other way round, for the reason finding 7 already gives:
there the tightening lands on the one moment the ball is fastest.

**The consequence for the slice:** "wide while it builds, tight at the decisive moment" is, on
window A, *cheaper* in camera motion than any constant tightening. The zoom is not what makes the
picture nervous. How tight it goes is.

### F3. The fix is in the render route, and it is independent of which width rule wins

Both causes in F1 come from the same place: `crop`'s integer, even-rounded geometry, magnified by
`1080/w` on the way to the output. Nothing in the core can remove it.

[arithmetic, untested] Stage 2's A4 records a second route — `scale` with `eval=frame` to a
per-frame size, then a **fixed** `crop` of 1080x1920 — and measured that `scale` does *not* round
to even (a constant `w=601` came out as 601). On that route the position quantum is **1 output
pixel** rather than `1080/w` ≈ 1.8–2.5, and the width is continuous rather than stepping by 2
source pixels. By the arithmetic of F1 that would put the adaptive rules **below today's fixed
crop** on tremor. Stage 2 also names its two edges: `scale`'s `n` starts at 1 where `crop`'s
starts at 0, and `scale` adjusts SAR, so `setsar=1` is not optional. Stage 1's 2.6 names
`perspective` with `eval=frame` as a third route, measured by two vendors at 0.011–0.1 px wobble
against `zoompan`'s 0.27 px on stills.

**None of this was rendered here**, and F9 lists what could go wrong with it. It is the first
thing `/10x-plan` should settle — but "settle" includes deciding *not* to change the route, which
F9 argues is a legitimate outcome. What is certain either way is that every row of F1 moves if
the route changes, and that the choice in Open Question 1 was made against clips carrying the
worse tremor.

### F4. Two clips added for the user

`out/s04-research/` gains `A-const480.mp4` and `B-const480.mp4` — the crop held at a constant
480 px, no zoom — and `pairs/` gains `A-fixed-vs-const480.mp4`, `B-fixed-vs-const480.mp4`,
`A-const480-vs-operator.mp4` and `B-const480-vs-operator.mp4`.

`<window>-fixed-vs-const480.mp4` is the test of F1: a constant tighter crop with no zoom at all.
If it shakes about as much as operator-led does, the shake is the render route and not the width
rule, and Open Question 1 should be re-watched after F3 is settled. If it is visibly steadier
than operator-led, the width's own stepping dominates and F3 matters more still.

### F5. What this does to the open questions

- **Open Question 1 is not answered and should not be answered yet.** The verdict "they come
  closer but shake more" was formed against clips that carry a tremor F3 says is removable. The
  honest order is: settle the render route, re-render, then choose.
- **Open Question 3 (how tight) gains weight.** F1 and F2 both scale with how tight the crop
  goes, and nothing else in the slice does. 486 px (2.22×) rather than 426 px (2.54×) would cost
  about a sixth of the tremor increase and halve the motion cost of finding 3.
- **Open Roadmap Question 7 is no longer only a note.** It has a number at the fixed width
  (1.00 px RMS, 3.54 px worst jump), a cause, and a candidate fix. It stops being a curiosity
  about S-03 and becomes a prerequisite of S-04.

### F6. Could the engine choose the tightness per clip, by measuring first? (user's question, 2026-12-05)

The user's reading — "the further out, the steadier; the closer in, the shakier" — is exactly
right, and it is geometry, not an artefact. One even-pixel step of crop x is `1080/w` output
pixels, so the step grows as the crop narrows. Measured at constant widths, with no zoom:

| w | 1080/w | A: tremor RMS / p99 / worst jump | B: the same | A peak pan | B peak pan |
| --- | --- | --- | --- | --- | --- |
| 608 | 1.78 | 1.00 / 3.22 / 3.54 | 1.01 / 3.25 / 3.52 | 1.73 | 1.23 |
| 560 | 1.93 | 1.08 / 3.45 / 3.84 | 1.10 / 3.53 / 3.82 | 2.06 | 1.51 |
| 520 | 2.08 | 1.16 / 3.73 / 4.14 | 1.18 / 3.83 / 4.11 | 2.39 | 1.93 |
| 480 | 2.25 | 1.25 / 3.98 / 4.49 | 1.30 / 4.14 / 4.45 | 2.84 | 2.57 |
| 450 | 2.40 | 1.32 / 4.38 / 4.74 | 1.36 / 4.34 / 4.66 | 3.09 | 2.97 |
| 426 | 2.54 | 1.38 / 4.50 / 5.01 | 1.44 / 4.60 / 4.93 | 3.59 | 3.21 |
| 400 | 2.70 | 1.38 / 4.57 / 5.01 | 1.47 / 4.63 / 4.95 | 3.89 | 3.78 |
| 380 | 2.84 | 1.41 / 4.56 / 5.01 | 1.46 / 4.64 / 5.02 | 4.43 | 4.19 |

**The tremor at a given width is a property of the width, not of the clip.** Window B's figures
sit 1.2–6.0% above window A's at every width on the grid. The peak pan does differ between the
clips (−29% at 608) but the gap closes as the crop tightens (−3% to −10% below 450 px), because
at a tight width both windows are dominated by having to chase the ball.

**So "measure the clip and pick the version that shakes least" is degenerate.** Measured on the
grid, that criterion picks **608 px in both windows** — the widest candidate offered — because
tremor is monotone in tightness and barely reads the material. It would pick the widest in every
clip, which is to say it would turn the zoom off.

**The same idea in a well-posed shape does work: pick the tightest width whose tremor stays
within a budget set once.** Measured:

| budget on the worst frame-to-frame jump | window A chooses | window B chooses |
| --- | --- | --- |
| 3.6 px | 608 px, pan 1.73 w/s | 608 px, pan 1.23 w/s |
| 4.0 px | 560 px, pan 2.06 w/s | 560 px, pan 1.51 w/s |
| 4.5 px | 480 px, pan 2.84 w/s | 480 px, pan 2.57 w/s |
| 5.0 px | 450 px, pan 3.09 w/s | **400 px**, pan 3.78 w/s |

Only the loosest budget separates the two windows, and that is the row where the tremor has
saturated (the worst jump stops growing past 426 px), so it is the least trustworthy row of the
table.

**It is cheap enough to do.** The whole sweep — 8 widths × 2 windows, each a full solve — took
**0.22 s, 0.014 s per candidate**, and no video was touched: the tremor is arithmetic on the
arrays the core already produces. A chooser is a loop over a fixed grid with a fixed comparison,
so it stays deterministic and the byte-identical guarantee is untouched.

**And the per-clip adaptation the user asked for in `change.md` 4.16 is already happening, one
level up.** The operator-led rule produces a median width of **480 px in window A and 580 px in
window B** from the same constants, because the two clips genuinely want different tightness
(finding 6). That adaptation reads the *content*. A tremor budget would adapt to a property of
the **render route**, which is a different kind of thing and belongs in a different place.

### F7. Why none of this should be built yet

Every number in F1 and F6 is measured on the `crop` route, whose position quantum is `1080/w`.
F3 says that quantum is probably removable: `scale` with `eval=frame` into a fixed 1080x1920
crop has a quantum of **1 output pixel**, independent of w, and a continuous width.

If that holds, the whole F6 table collapses — the tremor stops growing as the crop tightens, the
budget stops binding anywhere in the usable range, and a per-clip chooser would have nothing left
to choose. **A parameter tuned against F6 today would be tuned against an artefact.**

The order that follows: (1) settle the render route and re-measure F1; (2) re-render the pairs;
(3) answer Open Question 1 on clips that carry the real tremor; (4) only then ask whether a
tightness budget is still worth having. Steps 1 and 2 belong to `/10x-plan`; steps 3 and 4 are
the user's. If step 1 ends in "keep the `crop` route" (F9), steps 2 and 3 still happen — on the
clips already rendered — and step 4 becomes live rather than premature.

### F8. What F6 adds to the open questions

- **A new question for the plan:** should `PathParams` carry a tremor budget at all, or a plain
  width range? F6 says a budget only earns its place if the render route keeps a width-dependent
  quantum. Decide after F3, not before.
- **Open Question 3 (how tight) is the same question as the budget**, read from the other end.
  The grid in F6 is the material for it.
- **"Different videos may want different parameters" (4.16) is confirmed for the signal and not
  for the tremor.** The operator-led envelope adapts per clip by construction and needs no
  measurement loop; the tremor is the same curve in both windows and needs no per-clip choice,
  only a threshold.

### F9. How big a change this really is, and the case for not making it

Written because F3 and F7 read as though changing the render route were settled. It is not, and
the slice's scope turns on it.

**What a route change does and does not touch.**

- **Untouched:** the camera rule itself. S-02's following crop and S-03's smoother, the inclusion
  reweighting, the cut-off, the fallback flags. The core computes a **centre and a width**; that
  is route-agnostic, and finding 7 already measures the whole chain without naming a route.
- **Touched anyway, whatever is decided:** `shell/video.py`. Stage 2 established that `crop`'s
  `w` is not a per-frame expression, so `crop_x_expression`'s flat-sum trick cannot carry the
  width and the delivery mechanism had to change to `sendcmd` **regardless of tremor**. The shell
  was never going to survive this slice unchanged.
- **The one earlier assumption that genuinely reopens:** `core/camera.py`'s rule that crop x is
  rounded to an **even** integer. Its module docstring gives the reason explicitly — "ffmpeg
  silently rounds an odd x down" — so it is a rule that exists for `crop` and for nothing else.
  On a scale-first route it moves or disappears, and it has a named test.

So the change is narrower than "rewriting the render": it is the shell, which was already in
scope, plus one rounding rule with one test.

**Three ways the new route could still be the wrong choice**, none of them measured here:

1. **It trades a quantisation for a resampling.** The `crop` route resamples once, from a fixed
   window size; a scale-first route resamples the **whole 1920x1080 picture at a continuously
   varying factor, every frame**. That can shimmer on fine texture, and the frame is mostly
   grass. Stage 1's 2.6 vendor numbers favouring `perspective` and `scale` were measured **on
   stills**, not on a panning camera over turf.
2. **Cost is unmeasured.** Stage 2's A4 says it plainly: scaling the full picture every frame
   rather than a ~608 px strip "is the obvious cost; it was not measured". Today's route costs
   nothing extra (finding 11, 71–107 s against S-03's 86–101 s).
3. **Byte-identity is unestablished there.** On the `crop` + `sendcmd` route it is measured on
   the real recording, two runs, one sha256 (finding 11). On a scale-first route nobody has
   checked, and `change.md` names byte-identical output as a guardrail that does not move.

**The case for shipping on the route that works.** `sendcmd` + `crop` is measured, byte-identical,
free in render time, and carries `w`, `h`, `x` and `y` per frame. S-04's own outcome — a crop that
is wide while the play builds and tight at the decisive moment — is deliverable on it today, at
the tremor F1 quantifies. The tremor is **Open Roadmap Question 7**, raised against S-03 and
parked there as a render-route matter; this document gives it its first numbers and its first
candidate fix, which is a good reason to make it a slice of its own rather than to absorb it here.

**The risk of the other choice** is that S-04 stops being "the crop width becomes a function of
time" and becomes "the render route is rebuilt and the crop width becomes a function of time",
with an unmeasured cost, an unverified guarantee and a new artefact class — in a slice whose
acceptance test is the user watching two clips.

**This is the plan's first decision and research does not make it.** Both paths are defensible on
what is measured here. What research can say is that the two questions are separable: the width
rule is chosen on content (findings 4–7) and the tremor is a property of the route (F1, F6), so
neither answer forces the other.
