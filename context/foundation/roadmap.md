---
project: "AI Reel Montage"
version: 5
status: draft
created: 2026-11-21
updated: 2026-12-12
prd_version: 1
main_goal: speed
top_blocker: decisions
milestone_id: first-watchable-reel
milestone_seq: 1
milestone_status: open
---

# Roadmap: AI Reel Montage

> Derived from `context/foundation/prd.md` (v1), `tech-stack.md`, the `## Source materials` and `## Open Questions` of `shape-notes.md`, and the repository baseline.
> Edit-in-place; archive when superseded.
> Slices below are listed in dependency order. The "At a glance" table is the index.

## Milestone

**M-1: First watchable reel** — Status: open

- **Intent:** Produce one finished vertical reel from the real 99-minute match and the user's named timestamp windows, good enough for a human to judge "would I post this?". The milestone proves the camera path, not feature breadth.
- **Source materials:** `context/foundation/prd.md` (v1)
- **Done when:** every F-NN and S-NN below is `done`.
- **Scope anchors:** FR-001, FR-001a, FR-002, FR-004, FR-005, FR-006, FR-007, US-01 (all PRD must-haves; the PRD has exactly one user story).

## Vision recap

Lower-league footballers need reels for their own profiles, especially around transfer windows, and today pay a human editor several dozen euros per reel. This repository is the montage engine: given a match recording, its tracking data and 3–5 named timestamp windows, it trims, reframes 16:9 to 9:16 following the play, joins with hard cuts and writes one vertical file. Almost all of the value sits in one numeric rule — from the ball's position over time, compute a continuous camera path and a time-varying zoom so the action always fits the frame — and everything else in the pipeline is plumbing.

## North star

**S-02: Ball-following crop** — the first slice where a reel is reframed by the real tracking data instead of a fixed crop, so it is the earliest point at which the core hypothesis (a data-driven crop keeps the play in frame) can be seen on real footage.

> "North star" here means the smallest end-to-end slice whose delivery would prove the core product hypothesis — placed as early as its prerequisites allow, because the rest only matters if this works. S-01 comes first only because it is the cheapest proof that video can be cut and rendered at all, and it carries the decode-cost risk.

## At a glance

| ID   | Change ID                  | Outcome (user can …)                                                              | Prerequisites                                  | PRD refs                   | Status   |
| ---- | -------------------------- | --------------------------------------------------------------------------------- | ---------------------------------------------- | -------------------------- | -------- |
| S-01 | first-playable-clip        | name one timestamp window and get a playable 9:16 clip trimmed from the match     | —                                              | FR-001a, US-01             | done     |
| S-02 | ball-following-crop        | get a clip whose crop follows the ball from the tracking data                     | S-01                                           | FR-001, FR-002, FR-005, US-01 | done     |
| S-03 | smooth-camera-path         | get a clip whose frame moves like deliberate camera work, not a jittery follow    | S-02, evaluation windows (named, see `## Evaluation set`)     | FR-002, FR-005, US-01      | done |
| S-04 | adaptive-zoom              | get a clip whose zoom breathes with the play: tighter where the camera operator tightens, wide where the ball travels (outcome revised 2026-12-12, see the slice) | S-03                                           | FR-005, US-01              | done |
| S-05 | multi-window-reel          | name 3–5 windows and get one chronological, hard-cut reel, identical on re-runs   | S-02, evaluation windows (named, see `## Evaluation set`)     | FR-004, FR-006, FR-007, US-01 | proposed |
| S-06 | evaluation-set-verdict     | watch reels from the named evaluation windows and record a yes/no "would I post"  | S-04, S-05, evaluation windows (named, see `## Evaluation set`) | US-01                    | proposed |

## Baseline

What's already in place in the repository as of 2026-11-21 (per `tech-stack.md` and the bootstrap verification).
There are no Foundations below; nothing in this baseline needs a cross-cutting enabler ahead of S-01.

- **Frontend:** absent by design — product is a CLI, no UI.
- **Backend / API:** partial — a command-line entry point and its unit test exist; no engine logic behind it. The package is already split into a pure `core` and an IO `shell`, both empty.
- **Data:** absent by design — no database. Inputs are the match recording and a large tracking file in a git-ignored delivery folder.
- **Auth:** absent by design — local tool, no access control (PRD `## Access Control`).
- **Deploy / infra:** absent — no CI workflows yet; self-host, run locally.
- **Observability:** absent — not required for v1.

Verified tooling: video tool installed with the H.264, AAC and crop/scale/concat support the pipeline needs. The source recording is AV1, 1920x1080, 50 fps, 99 minutes; only roughly 30 seconds of it is ever needed.

## Foundations

None. Every technical element is introduced inside the first slice that needs it (progressive disclosure): video trimming and encoding in S-01, tracking-file reading in S-02, camera maths in S-02–S-04, assembly in S-05.

## Slices

### S-01: First playable clip

- **Outcome:** user can name one timestamp window of the match and get a playable 9:16 clip trimmed from it, framed by a fixed centre crop.
- **Change ID:** first-playable-clip
- **PRD refs:** FR-001a, US-01
- **Prerequisites:** —
- **Parallel with:** —
- **Blockers:** —
- **Unknowns:**
  - How long does trimming a ~10 s window take on the AV1 source when the cut is made before decoding rather than after? The reel must come out in minutes, so the trim has to bound decode work to the window — measure it here, on a bounded window, never over the whole recording. — Owner: TBD (answered by this slice's own timing). Block: no.
- **Risk:** Sequenced first because the whole pipeline rides on video being cut cheaply; software AV1 decoding is slow, and discovering that after the camera maths is built would invalidate the render-time guardrail. Any timestamp works as a test window — no evaluation set is needed because nothing here is judged for watchability.
- **Status:** done

### S-02: Ball-following crop

- **Outcome:** user can get a clip whose 9:16 crop follows the ball using the supplied tracking data.
- **Change ID:** ball-following-crop
- **PRD refs:** FR-001, FR-002, FR-005, US-01
- **Prerequisites:** S-01
- **Parallel with:** —
- **Blockers:** —
- **Unknowns:**
  - Which documented fallback keeps the crop stable where the ball position is missing or predicted rather than detected (about 26% of positions)? — Owner: user. Block: no. (Starts as hold-last-known; refined by S-03 and by Open Roadmap Question 1.)
- **Risk:** The first contact between the tracking file and real footage: the tracking is sampled at 16.67 fps over a 50 fps source, so times have to be mapped between the two, and the file is 398 MB so only the needed window may be read. This is the earliest slice that can show whether the play stays in frame; it is verified automatically (ball inside the crop for every output frame), not by eye.
- **Status:** done

### S-03: Smooth camera path

- **Outcome:** user can get a clip whose frame moves like deliberate camera work — continuous, damped, free of jitter from noisy or predicted ball samples.
- **Change ID:** smooth-camera-path
- **PRD refs:** FR-002, FR-005, US-01
- **Prerequisites:** S-02, evaluation windows (named, see `## Evaluation set`)
- **Parallel with:** S-05
- **Blockers:** —
- **Unknowns:**
  - How much does the predicted share of the ball track hurt the path, and does the smoothing need to treat predicted samples differently from detected ones? — Owner: `/10x-research`. Block: no. (Open Roadmap Question 1; run it before `/10x-plan` on this slice because it may change the smoothing approach.)
- **Carried from the S-02 implementation review** (full text: `context/archive/2026-11-21-ball-following-crop/follow-ups/review-fixes.md`, F4):
  - Every crop path must go through `check_follow` before `render_clip`. The right-edge bound (`x <= source_width - crop_width`) is enforced by `check_follow` only; ffmpeg clamps an out-of-range x silently, and a smoothed path can overshoot at the touchline. The plan must keep that call on the route to the render and add a named test of the smoothed path at the right edge. If a second production caller of `render_clip` appears, consider making the bound part of `CropPath` (S-04 turns it into a per-frame bound).
  - Keep `test_ball_is_inside_the_crop_over_the_whole_match` as it is and run it against the smoothed function: once the crop is no longer centred by construction it is the assertion that can really fail.
- **Risk:** This is where the product's value is made or lost, and it is the heaviest slice by design. It is built test-first as a pure computation (ball track in, path out, no files), but "reads as deliberate" can only be judged by watching rendered clips, hence the dependency on the user's named windows.
- **Status:** done

### S-04: Adaptive zoom

- **Outcome (revised 2026-12-12 — this is the sentence S-06 judges against):** user can get a clip whose zoom breathes with the play — tighter while the source camera operator is tight on the players, wide while the ball is travelling — always keeping the action in frame.
- **Why the outcome changed (user decision, 2026-12-12, after watching the rendered candidates):** the slice opened with "wide while the play builds, tight at the decisive moment". Built and watched, that turned out to be the wrong goal at one of the two decisive moments. In window B the ball travels fast through the shot: tightening there would crop in on a moving ball and lose the action around it, and the rule the user picked (operator∨travel) deliberately stays at the full 608 px instead — wider there than during the build-up (580 px). Window A, where the play is static, does tighten as originally imagined (608 → 537 px). The user's reading: what the product should do is follow how close the action is, not how important the moment is, and where the ball is travelling that means staying wide. This is a change of understanding arrived at by building and watching, not a deviation from the plan and not a shortfall against it; the original sentence is kept here only as the thing that was revised. Pinned by `tests/integration/test_camera_path.py::test_the_default_rule_is_the_verdict_that_was_watched`.
- **Change ID:** adaptive-zoom
- **PRD refs:** FR-005, US-01
- **Prerequisites:** S-03
- **Parallel with:** S-05
- **Blockers:** —
- **Unknowns:**
  - What signal tells "the play is building" from "the decisive moment" using only ball and player positions already in the tracking data? — Owner: user. Block: no. (Player positions may inform the zoom per FR-001; picking players by identity is not needed and is out of scope — Open Roadmap Question 2.)
- **Risk:** The second half of the core rule and the part that separates this from a mechanical crop-follow. Sequenced after the path so zoom changes are judged on an already-stable camera; it moves the same pure computation, so it stays in the same area of the code and is not parallel with S-03.
- **Delivered (2026-12-12, archived 2026-12-12):** operator∨travel zoom rule, 486 px floor, chosen by the user by watching re-rendered pairs; measured width per stretch — window A 608 → 537 px (build-up → decisive), window B 580 → 608 px (wide at the decisive moment, by design, see the revised outcome above); the ball stays inside in x and y over the whole match at both zoom rules; the render route was replaced inside this slice (Open Roadmap Question 7). Zoom rate r = 0.1 e-folds/s confirmed by the user 2026-12-12.
- **Status:** done

### S-05: Multi-window reel

- **Outcome:** user can name 3–5 windows and get one chronological, hard-cut vertical reel that is byte-identical on re-runs and survives one unreadable window.
- **Change ID:** multi-window-reel
- **PRD refs:** FR-004, FR-006, FR-007, US-01
- **Prerequisites:** S-02, evaluation windows (named, see `## Evaluation set`)
- **Parallel with:** S-03, S-04
- **Blockers:** —
- **Unknowns:** —
- **Carried from the S-02 implementation review** (full text: `context/archive/2026-11-21-ball-following-crop/follow-ups/review-fixes.md`, F5 and F6) — for the research and the plan:
  - F5: move the read → path → check → verdict sequence out of `cli.py` (`cli._follow`) into a shell-level function run once per window; `cli.py` only formats the result. `FollowCheck.passed` already holds the pass rule.
  - F6: the crop expression and `sendcmd`. The flat-sum expression costs about 9.6 characters per output frame, is refused above 100 000 characters and is evaluated term by term per frame. One ffmpeg run per window keeps it at window size with no change. If one run must carry several windows, the cheapest option is the same expression read from a file (`-/filter:v`); `sendcmd` is helped by `CropPath` crossing the boundary as data and `crop_filter` building the text in one place, and hindered by `crop_filter` returning one self-contained string that three tests pin, the script being a second temporary file while `_publishing` cleans up one, the size guard being in characters, `_raw_frames` in the pixel test taking filter text only, and change times needing exact frame times that nothing formats yet.
- **Risk:** Mostly plumbing, so deliberately small; sequenced against S-02 rather than the finished camera so the assembly, determinism and render-time guardrails are proven early on whatever path the engine currently has, and S-03/S-04 improve the clips inside it without touching assembly. A window that fails yields a reel from the remaining windows plus a message naming it, never an empty result.
- **Status:** proposed

### S-06: Evaluation-set verdict

- **Outcome:** user can watch the reels generated from the named evaluation windows and record a yes/no "would I post this?" for each.
- **Read before judging the camera:** S-04's outcome was revised on 2026-12-12 after the clips were watched — the zoom follows how close the action is, not how important the moment is, so window B stays wide at its decisive moment on purpose. Judge against S-04's revised Outcome line, not the original one. Two points of S-04's own viewing were never discussed and are still open: window B's goalmouth tightness and window A's dead time (`context/archive/2026-12-03-adaptive-zoom/follow-ups/phase-4-viewing.md`, 4.5 and 4.6).
- **One viewing to add to this slice's own, and why:** `context/archive/2026-12-03-adaptive-zoom/follow-ups/phase-5-viewing.md` — S-04's steadiness was accepted on side-by-side pairs, where every clip is shown at half width; the single full-size viewing is the one that read as shakier, and it was never repeated. The note carries what was said, what is measured (the vertical tremor is entirely the zoom's; corner 0.37/0.44 px against 0.28 px at a fixed width; scaler aliasing **unmeasured**), the ten-second comparison to run here at equal size, and what would make it real work rather than an impression. Run it during this slice's viewing; if it reads clean, say so there and Open Question 8 closes.
- **Change ID:** evaluation-set-verdict
- **PRD refs:** US-01
- **Prerequisites:** S-04, S-05, evaluation windows (named, see `## Evaluation set`)
- **Parallel with:** —
- **Blockers:** The user has not yet named the 3–5 timestamp windows from the match.
- **Unknowns:**
  - ~~Which 3–5 windows of the 99-minute match form the evaluation set?~~ — Resolved 2026-11-25: 06:10–07:10 and 18:35–19:35, see `## Evaluation set`. Block: no.
- **Risk:** This is the product's only success measure and it is a human judgement, so it needs a fixed set named in advance or the verdict is not comparable between engine changes. It closes the milestone; if the majority of reels are judged "no", the finding goes back into the roadmap as an amendment, not into this slice.
- **Status:** blocked

## Backlog Handoff

| Roadmap ID | Change ID              | Suggested issue title                                   | Ready for `/10x-plan` | Notes                                                           |
| ---------- | ---------------------- | ------------------------------------------------------- | --------------------- | --------------------------------------------------------------- |
| S-01       | first-playable-clip    | Trim a named window into a playable 9:16 clip           | yes                   | Run `/10x-new first-playable-clip`                              |
| S-02       | ball-following-crop    | Crop follows the ball from tracking data                | no                    | Run `/10x-research ball-following-crop`                |
| S-03       | smooth-camera-path     | Smooth, damped camera path from the ball track          | no                    | Run `/10x-research smooth-camera-path`; research OQ 1 first    |
| S-04       | adaptive-zoom          | Time-varying zoom following the operator's framing and the ball's travel | no           | Done and archived 2026-12-12; outcome revised, see the slice    |
| S-05       | multi-window-reel      | Chronological hard-cut reel from 3–5 windows            | no                    | Waits for S-02; the windows are named                           |
| S-06       | evaluation-set-verdict | Human verdict on reels from the evaluation windows      | no                    | Waits for S-05 (S-04 is done); the windows are named            |

## Evaluation set

Named by the user on 2026-11-25, resolving Open Roadmap Question 5. These are the windows every
rendered judgement from S-03 on is made against; both are reported by
`transfer-01a1f923/match_tracking_report.md` as having full ball coverage, so what is judged is
the camera work and not the handling of missing data.

| Window | Source frames | Why |
| --- | --- | --- |
| 06:10–07:10 | 18 500–21 500 | Ball coverage from frame 18 525 on; the first 25 frames lie in a run without a ball (corrected 2026-12-02) |
| 18:35–19:35 | 55 750–58 750 | 100% ball coverage |

A third window crossing one of the 45 stretches without a ball (for example 6:02–6:12, already
exercised in S-02) may be added later; it was deliberately left out so that the first judgement of
smoothing is not confounded with the fallback rule.

Correction, 2026-12-02 (S-03 research, finding 1): the report's full coverage of 06:10–07:10
describes a separately tracked clip. In `full_match_tracks.json` the window's first 25 frames
(18 500–18 524) end a run without a ball. The user kept the window as named.

## Open Roadmap Questions

1. **How much does the 26% of predicted (rather than detected) ball positions hurt the camera path?** — Owner: `/10x-research`. Block: none; informs S-03's smoothing approach. Research, not a slice.
2. **How is "our player" resolved across fragmented identities?** — Owner: `/10x-research`, or part one's owner. Block: none for v1; it is the gate on ever automating moment-finding. Research, not a slice.
3. **Is slow-motion / zoom-punch a deferred feature or a non-goal?** — Owner: user. Block: none; first candidate for v2.
4. **How does the camera-path rule survive a 100x scale increase?** — Owner: user. Block: none; constrains the shape of the rule, not v1.
5. ~~**Which 3–5 timestamp windows form the evaluation set?**~~ — **Resolved 2026-11-25:** 06:10–07:10 and 18:35–19:35, see `## Evaluation set`. No longer blocks S-03, S-05 or S-06.
6. **Should the engine reject implausible ball jumps (false detections, tracker identity switches)?** — Owner: user. Block: none for v1; accepted as-is in S-03 (user decision 2026-12-02). In window 06:10–07:10 the track follows a false detection 780–1 120 px from the ball for 4.3 s and the camera swings with it (`context/changes/smooth-camera-path/research.md`, finding 2). Nothing has been measured about detecting such jumps; it would need its own research before S-06's verdict is read as a verdict on the camera.
7. ~~**Where does the residual tremor in the smoothed path come from, and is the 2 px even-pixel stepping the cause?**~~ — **Resolved 2026-12-12 by S-04 (`adaptive-zoom`).** Cause: the `crop` route's even-integer geometry, magnified by 1080/w on the upscale (measured 1.00–1.33 px RMS of a motionless point, worst jump 3.5–6.9 px, growing as 1/w). Fix: the render moved to `sendcmd` + `scale` + a fixed 1080x1920 `crop` (0.29–0.37 px RMS, independent of width, bounded by a test at ≤ 0.5 px). The user confirmed by eye on 2026-12-12 that the tremor is practically not visible and the turf does not flicker (`context/archive/2026-12-03-adaptive-zoom/follow-ups/phase-4-viewing.md`, points 4.1–4.3). Removed from S-06's list; the original text is kept in `context/archive/2026-11-25-smooth-camera-path/`. **Qualified 2026-12-12 by the implementation review:** that figure was horizontal only. Measured in both axes afterwards, the adaptive rules also round the *vertical* geometry (`scaled_h` and the crop's `y` step as the scale changes), which a constant width never does: 0.21-0.32 px RMS in y with jumps to 0.99 px, against 0.000 at a fixed width. Per axis the ≤ 0.5 px claim still holds and is now asserted in both; the honest total — the displacement of a point at the crop's corner — is **0.37 px (window A) and 0.44 px (window B) at the default rule, against 0.28 px at a fixed width**. So the question is answered (the old 1.00-1.33 px artefact is gone and the route change was the fix), but the plan's "independent of width" does not hold in the corner, and the headroom behind the 0.5 px claim is 0.06 px rather than the 0.22 px the horizontal figure suggested. Deliberately not optimised in S-04 (user decision, 2026-12-12) — see the follow-up candidate below.

8. **Is the corner tremor of the adaptive route worth reducing?** — Owner: user. Block: none. Opened 2026-12-12 by the S-04 implementation review, as the successor to Question 7. Measured facts: at the default rule a point at the crop's corner sits 0.44 px RMS from where the unrounded path puts it (0.28 px at a fixed width), the vertical half of that comes from `scaled_h` and `y` stepping as the scale changes, and the whole picture is resampled at a new scale factor 801-901 times per 3 000-frame window — scaler aliasing on grass is unmeasured by anything here and is a second, independent candidate for what the eye sees. Not touched in S-04 on purpose: S-04's job was the zoom rule, the bound is met, and tuning the geometry under an unmeasured perceptual complaint would be fitting to a guess. Worth its own slice only if S-06's viewing mentions steadiness. **The reasoning, the figures, the comparison to run and the condition for coming back are written down once, in `context/archive/2026-12-03-adaptive-zoom/follow-ups/phase-5-viewing.md`** — read that before reopening this, and record the outcome of S-06's viewing there.

## Parked

- **Video analysis (detection, tracking, player identification)** — Why parked: PRD §Non-Goals; belongs to part one and is done.
- **Automatic moment-finding** — Why parked: PRD §Non-Goals; needs identity resolution across fragmented tracking IDs, a second module.
- **Soundtrack and beat-synced cutting** — Why parked: PRD §Non-Goals; inverts control over clip lengths.
- **On-screen text and graphics** — Why parked: PRD §Non-Goals; overlays deferred beyond v1.
- **Slow-motion / zoom-punch** — Why parked: cut from v1; v2 candidate (Open Roadmap Question 3).
- **Dramaturgical reordering of clips** — Why parked: FR-004 keeps chronological order; reordering pays off only alongside a soundtrack.

## Milestone History

## Done

- **S-01: First playable clip** — Archived 2026-11-21 → `context/archive/2026-11-21-first-playable-clip/`. Lesson: —.
- **S-02: Ball-following crop** — Archived 2026-11-25 → `context/archive/2026-11-21-ball-following-crop/`. Lesson: —.
- **S-03: Smooth camera path** — Archived 2026-12-03 → `context/archive/2026-11-25-smooth-camera-path/`. Lesson: —.
- **S-04: Adaptive zoom** — Archived 2026-12-12 → `context/archive/2026-12-03-adaptive-zoom/`. Lesson: —.
