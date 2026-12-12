# Adaptive Zoom (S-04) — Plan Brief

> Full plan: `context/changes/adaptive-zoom/plan.md`
> Research: `context/changes/adaptive-zoom/research.md` (read the `## Follow-up 2026-12-05` too)

## What & Why

The crop width becomes a function of time: wide while the play builds, tight at the decisive
moment, the ball never leaving the frame. This is the half of the PRD's core rule that imitates
an editor's judgement — today nothing varies the width, so the camera follows but never breathes.

## Starting Point

S-03 ships a smoothed, ball-keeping camera path at one fixed width (608 px, the widest 9:16 crop
of this source). Research measured the signal (the source operator's own zoom, read from player
box heights), the chain (smooth → envelope → cone → per-frame bounds into the existing smoother),
and the delivery (`sendcmd`); the user watched the candidate clips and said: closer, as intended,
**but shakier than the fixed crop** — a tremor the follow-up traced to the render route's integer
geometry, not to any width rule.

## Desired End State

The product command renders clips whose crop tightens where the source operator tightened, at a
tremor *below* today's fixed crop, byte-identical on re-runs, in minutes. The user has chosen the
width rule by watching re-rendered pairs, and that rule is the default.

## Key Decisions Made

| Decision | Choice | Why (1 sentence) | Source |
| --- | --- | --- | --- |
| Render route | `sendcmd` → `scale w/h` + fixed `crop 1080x1920 exact=1` + `setsar=1` | Measured in planning on the real recording: tremor 0.29–0.37 px RMS vs 1.00–1.33 (width-independent), no render-time penalty (68–83 s vs 71–107 s), byte-identical twice, no added grass shimmer | Plan (measured) |
| Zoom signal | median player bbox height, log-smoothed at 0.15 Hz, against a constant reference `ref_height = 68` px | The only signal that marks both decisive moments; a per-clip reference made the zoom depend on where the window is cut (577 vs 469 px for the same frames) | Research; plan review F5 (user) |
| Vertical term | the envelope also covers the ball's y: `abs(y − H/2)·(9/8)/(2·share)` | y has no path; without it 33 of 98 one-minute windows of the match refuse to render, with it 0 | Plan review F1 (user) |
| Rate cap | cone dilation in log width, r = 0.1 e-folds/s | Never below the envelope by construction, anticipatory, deterministic, no solver | Research |
| Order | smooth the signal, then envelope, then cap | 3–5 zoom reversals/min vs 173–296 the other way | Research |
| Offset limit | share of the width, 0.4605 (was 280 px absolute) | Holds the ball in at every width tried; 280 px exceeds the half-crop below 560 px | Research |
| Width floor | 426 px (2.54× upscale) until the verdict; 486 px is watched next to it in Phase 4 | The published zoom range applied to 608; how tight, not which rule, is what makes the picture nervous | Plan (user); plan review F4 |
| Dead time | accepted — no liveness rule | S-05 assembles human-named windows; a threshold would be fitted to two windows | Plan (user) |
| Open Question 1 (which width rule) | **deliberately not decided** — Phase 4 re-renders pairs on the new route and the user chooses the rule and the floor | The first verdict was formed on clips carrying a removable tremor | Research (user) |
| Guardrail | `check_follow` judges the integer render geometry, in x and y | The crop now cuts vertically; the guard must judge what is rendered | Plan |
| Silent ffmpeg failures | command file validated in core before the render; any stderr fails the render; timestamps floored to the microsecond; one test checks rendered pixels on a synthetic bar | ffmpeg clamps x and ignores bad commands while exiting 0 — some of them with empty stderr | Research; plan review F6 |
| Default until the verdict | `rule = "fixed"` | Keeps every existing behavioural expectation meaningful through Phases 1–3 | Plan |
| Metrics | reversals split into pan (centre) and zoom (width) | A moving width makes crop-x reversals mean two things at once | Research |

## Scope

**In scope:** per-frame width through the existing path smoother; `core/zoom.py` with the
vertical term; scale-route geometry + command file + validation; reader returns box heights and
ball y; context 10 s; split metrics; re-rendered pairs and the user's verdict (rule and floor);
verdict as default + assertions + README; roadmap Question 7 marked resolved.

**Out of scope:** dead-time rule, calibration of the reference height per clip or recording, tremor budget / per-clip tightness chooser, 9:16 lattice,
vertical camera motion, player identity/teams/learned models, CLI flags for zoom, `zoompan` /
`perspective` / solvers, multi-window assembly (S-05), watchability verdict (S-06).

## Architecture / Approach

The zoom is a second, slower camera variable, not a second kind of thing: the same `smooth()` at
a lower cut-off, the same pure core, the same `sendcmd` delivery. Order: smooth the signal →
build the envelope → cap the rate (cone) → feed per-sample bounds into `_smoothed_grid` (the seam
the S-03 review checked) → integer scale-route geometry → validated command file → ffmpeg.
In x, containment belongs to the path (reweighting); in y there is no path, so the width's
envelope carries a vertical term and the cone makes it a guarantee.

## Phases at a Glance

| Phase | What it delivers | Key risk |
| --- | --- | --- |
| 1. Zoom core (`/10x-tdd`) | signal → envelope (with the vertical term) → cone → width series, pure and pinned | the reference height is one recording's constant |
| 2. Camera + geometry (`/10x-tdd`) | per-frame width through the seam; integer geometry; split metrics — added next to the old route, suite fully green | the seam holds for arrays per review — but the clamp/interp interplay is the subtle part |
| 3. Shell + CLI (`/10x-implement`) | players in the reader, scale route behind a validated command file, CLI switched, old route removed; real-file assertions incl. width per named stretch, whole match at the operator rule, pixels on a synthetic bar | x over the whole match at the operator rule is measured here for the first time |
| 4. Pairs + verdict (`/10x-implement`) | ten clips, eight pairs; the user's choice of rule and floor recorded | the metric missed a perceptual artefact of the new route — then the route decision reopens |
| 5. Default + assertions (`/10x-implement`) | verdict as default, motion/tremor bounds, README, e2e | none beyond re-measurement landing with its bound |

**Prerequisites:** S-03 archived (done); `transfer-01a1f923/` present; ffmpeg 8.0.1 as installed.
**Estimated effort:** ~5 sessions, one per phase (phase 4 is mostly the user watching).

## Open Risks & Assumptions

- The shimmer metric may miss what an eye catches on the scale route; Phase 4 watches new pairs
  next to the old-route ones, and a "no" on steadiness reopens the route decision in the plan.
- Byte-identity across an ffmpeg upgrade remains unestablished on either route (same as S-03).
- `ref_height = 68` px belongs to this recording's camera position; another recording needs its
  own value, set by hand.
- The operator rule's containment in x has been measured on the two windows only; Phase 3 runs
  it over the whole match and stops if a window fails.

## Success Criteria (Summary)

- Both evaluation windows render through the product command with the chosen rule: ball inside
  in x and y in every tracked frame, two runs byte-identical, minutes per window.
- The tremor of a motionless point ≤ 0.5 px RMS on both windows — below today's fixed crop.
- The width is wide in the build-up and tight at the decisive moment on both windows, asserted
  per named stretch; the same frames get the same width wherever the window is cut.
- The user's verdict on the width rule and floor is recorded in the change folder and is the default.
