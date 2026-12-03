---
date: 2026-12-03
stage: "1 of 3 — web research (Exa), preceded by one measurement on the real tracking file"
change_id: adaptive-zoom
slice: S-04
researcher: Claude (session run for Bartosz Sosin)
git_commit: d7c7ab4
status: complete
next_stage: "2 of 3 — documentation knowledge base (Context7), separate session, Fable"
---

# Web findings: S-04 adaptive-zoom (research stage 1 of 3)

## What this document is

Stage 1 of the three-stage technique research that `CLAUDE.md` rule 6 prescribes for a slice that
asks "which technique". It answers two things and stops:

1. **A measurement** (section M): what the tracking file actually carries about players in the
   two evaluation windows. It was done first because it decides what is worth searching for.
2. **What the web says** about (Q1) which signal computed from ball and player positions tells
   "the play is building" from "the decisive moment", and (Q2) how such a signal is turned into
   a crop width that varies over time without twitching and without losing the action.

It **does not choose a signal or a technique, design an API, or read library documentation**.
It ends with a list of candidates and a list of library modules for stage 2.

**Method, web part.** 17 Exa searches (`web_search_exa`); one further search was cancelled and
re-run in shorter form. Findings come from the result extracts (abstracts and quoted body
passages). No source was read in full, and where an extract was visibly garbled (formulas lost
in PDF extraction) that is said at the finding. Nothing in sections Q1–Q3 was verified by
running code.

**Evidence labels.**

- **[E] Established** — peer-reviewed paper, survey, or official reference documentation.
- **[P] Practice** — what a shipped system, patent, thesis prototype or open-source project
  does (shows it is done, not that it is right).
- **[O] Opinion** — a single blog post, forum answer or vendor guide. A lead, not proof.
- **[M] Measured here** — a number from section M.

**Constraint labels.** **[needs: pitch coords]** (metres on the pitch; we have image pixels and
no calibration), **[needs: identity]** (a player followed through time), **[needs: team/possession]**,
**[needs: learned model]**, **[needs: extra solver]** (beyond numpy/scipy). Untagged findings are
deterministic array maths on what the file already has.

**Our case, for reference.** 1920x1080 source at 50 fps; 9:16 crop, today a fixed 608 px wide,
moved horizontally; tracking every third frame (16.67 Hz); processing is offline, so the whole
window is known before anything is computed. Ball track facts are in `change.md`.

---

## M. Measurement: the player payload of the tracking file

### M.1 How it was measured

- File: `transfer-01a1f923/full_match_tracks.json` (398 443 992 bytes).
- Read with `ijson.items(stream, "frames.item")`, one record at a time, exactly as
  `shell/tracking.py` does; the loop breaks at the first record past frame 58 750, so about a fifth of the
  file is touched and nothing is held but per-window counters. ijson 3.6.0, backend `yajl2_c`.
  One pass takes **1.5–1.6 s** wall clock (`time uv run python -I …`, three scripts, each run once).
- Windows are source frames **18 500–21 500** (A) and **55 750–58 750** (B), inclusive. With
  stride 3 each holds exactly **1 000 records** (A: frames 18 501…21 500).
- Scripts are outside the repository. They were written in the session scratchpad and copied to
  the shared notes folder, `…/side-session-notes/local_5cea3b08-…/s04-web-measurements/`:
  `peek_record.py` (record shape), `measure_players.py` (counts, identities),
  `measure_jitter.py` (frame-to-frame variation), `measure_lowcount.py` (where the thin stretch
  is, bbox heights).
- "Players" below means every element of a record's `players` array, **referees included**
  (`role` separates them). Positions are `center_xy` of the bounding box, in source pixels.

### M.2 What a record carries

`frames.item` has `frame_idx`, `timestamp_sec`, `ball` and `players`. Each player element has
`player_id`, `raw_track_id`, `role` (`player` / `referee` / `goalkeeper`), `team`
(`team_0` / `team_1` / null), `jersey_number` (often null), `bbox` (x1, y1, x2, y2),
`center_xy`, `foot_xy` (bottom centre of the box), `confidence`, and name/label strings.
**All coordinates are image pixels. There is no pitch coordinate, no homography and no camera
parameter anywhere in the record.** The file header reports 9 645 raw tracklets linked into 186
"persistent players", 60 of them with a jersey number, for a match with 22 players and 3
officials on the pitch.

### M.3 How many players per frame

| | Window A | Window B |
| --- | --- | --- |
| Records | 1 000 | 1 000 |
| Records with a ball position | 992 | 1 000 |
| Players per record: min / p10 / median / mean / p90 / max | 2 / 3 / 15 / 12.16 / 19 / 23 | 8 / 11 / 15 / 15.36 / 20 / 23 |
| Records with no player | 0 | 0 |
| Records with 5 or fewer players | 284, in 3 runs | 0 |
| Role counts (player / referee / goalkeeper) | 11 010 / 1 146 / 0 | 13 534 / 1 759 / 63 |
| Team counts (team_0 / team_1) | 4 724 / 6 286 | 6 070 / 7 464 |
| Elements with a jersey number | 56.6% | 55.9% |

Players **are present in both windows, in every record**. Typically about 15 of the 25 people on
the pitch are in the file at once, which is what a panning camera that shows part of the pitch
would give.

**Window A is not uniform.** Its three thin runs are frames 20 544–21 075 (178 records,
**10.68 s**), 21 141–21 192 (18 records) and 21 237–21 498 (88 records): the last 19 s of the
window are almost entirely a stretch with 2–5 people in the file. In those records the median
bounding-box height is **175 px**, against **110 px** in the rest of window A. Over window A the
per-record median box height runs from 68 px (p10) through 115 px (median) to 252 px (p90); over
window B from 65 through 76 to 161 px. So **the source recording is itself zoomed by its
operator, by a factor of more than three within one window**, and the thin stretch is the source
camera being tight, not the detector failing. This was read off box heights; the frames were not
looked at.

### M.4 How stable the identities are

| | Window A | Window B |
| --- | --- | --- |
| Distinct `player_id` values in the window | 73 | 85 |
| Records an id appears in: median / mean / p90 / max | 122 / 166.5 / 338 / 569 | 108 / 180.7 / 458 / 883 |
| …the same in seconds (median / max) | 7.3 s / 34.1 s | 6.5 s / 53.0 s |
| Ids present in at least 90% of records | **0** | **0** |
| Ids present in 10% of records or fewer | 31 | 41 |
| Contiguous blocks per id: median / max | 3 / 15 | 4 / 26 |
| Ids seen in a single unbroken block | 18 | 13 |
| Longest unbroken run per id: median / max | 69 rec (4.1 s) / 417 rec (25.0 s) | 71 rec (4.3 s) / 628 rec (37.7 s) |
| Change of id set between consecutive records: mean / max | 0.63 / 6 | 0.89 / 6 |
| Consecutive record pairs with an unchanged id set | 571 of 999 | 415 of 999 |
| Records where one id appears twice | 3 | 0 |

A 60-second window that can hold about 25 people shows 73–85 identities; **no identity lasts the
window**, the typical one is unbroken for about 4 s and comes back in 3–4 pieces. From one
record to the next the *set* changes by less than one member on average. So: **following a
person through the window is not available; counting and measuring whoever is there in each
record is.** (Open Roadmap Question 2 already puts picking players by identity out of scope;
this is the measured reason it could not have worked anyway.) Any signal built from per-player
velocity needs an identity to last across the differencing interval — the median unbroken run of
~4 s allows short differences for most players but not for all of them at any instant.

### M.5 How noisy simple aggregates are from record to record

Three aggregates that need no identity were computed per record, to see whether a raw
player-derived number could drive a width directly.

| Step between consecutive records (absolute) | Window A | Window B |
| --- | --- | --- |
| Player count: mean / p90 / max | 0.45 / 1 / 3 | 0.59 / 1 / 3 |
| Players with centre x within ±304 px of ball x: mean / p90 / max | 0.25 / 1 / 5 | 0.38 / 1 / 3 |
| Spread of centre x (p90 − p10), px: median / p90 / max | 8.0 / 116.8 / 998.0 | 4.3 / 121.8 / 503.6 |
| Ball x, px: median / p90 / max | 0.65 / 7.4 / 185.4 | 0.70 / 6.85 / 172.9 |

Levels: players within ±304 px of the ball (half of today's 608 px crop) — median **3** in A
(range 0–11), median **6** in B (range 1–12). Spread of centre x — median **1 158 px** in A
(66–1 897), **1 024 px** in B (632–1 519); for scale, the crop is 608 px and the source 1 920.

Counts move in whole steps; the spread is calm in the median and jumps by hundreds of pixels in
the tail, which is what a quantile does when a detection at the edge appears or disappears.
**None of the three could be used as a width without smoothing.**

### M.6 Not measured

Anything outside the two windows; vertical positions; how `team` labels hold up; whether box
height tracks the source camera's zoom well enough to normalise by; how any aggregate lines up
in time with what happens in the play (that needs the clips watched alongside the numbers).

---

## Q1. What signal separates build-up from the decisive moment?

A caveat that applies to the whole section, stated once: **the sports-analytics literature works
in pitch metres from a fixed, calibrated, full-pitch view; we have image pixels from a camera
that pans and zooms (M.3), showing part of the teams.** 1.6 collects what the sources say about
that gap.

### 1.1 Ball kinematics: speed, acceleration, change of direction

- **[E]** Rule-based event detection from tracking data treats a kick as an abrupt change in the
  ball's motion near a player. Vidal-Codina et al. (Sports Engineering 2022) infer a touch from
  a change in ball direction or speed while the ball is inside a player's "possession zone"; a
  shot is a possession loss followed by a goal, corner, goal kick or save. They smooth noisy
  ball coordinates with a Savitzky–Golay filter, second order, seven frames at 25 Hz, before
  differencing. Detection rates above 90% are reported for most event types.
  <https://doi.org/10.1007/s12283-022-00381-6>
- **[E]** Bischofberger, Baca and Schikuta (PLOS ONE 2024) define a "hit" as ball acceleration
  above a threshold while some player is within a vicinity threshold, and a "play" as two
  successive hits by different players. Shots are separated from passes with features that
  include initial ball speed, distance to goal and distance to the nearest opponent.
  <https://doi.org/10.1371/journal.pone.0298107> **[needs: pitch coords]** for the goal-related
  features; the hit rule itself needs only ball acceleration and one nearest-player distance.
- **[E]** Link and Hoernig (PLOS ONE 2017) add kick detection to a distance rule by requiring a
  local maximum of smoothed ball acceleration of at least 4 m/s². They note the ball has no
  height coordinate, so a ball flying over a player can be mistaken for possession.
  <https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0179953>
- **[E]** ELASTIC (Kim et al., arXiv 2508.09238) restricts candidate event frames to **peaks of
  the norm of the velocity vector's derivative**, not of scalar speed, so that changes of
  direction count; it reports that positional noise produces false peaks and applies
  Savitzky–Golay smoothing to velocity and acceleration first. <https://arxiv.org/html/2508.09238v1>
- **[P]** The only soccer-specific zoom rule found that uses ball motion alone (Lavigne, Chen,
  Desurmont, SciTePress 2010) goes the *other way* from "tight when the ball flies": slow ball →
  zoom in, fast ball → zoom out, no ball → zoom out, because a wide frame follows a fast ball
  more easily. Its authors name the failure: a slow ball followed by a sudden hard shot leaves
  the frame behind for several frames. <https://www.scitepress.org/papers/2010/28301/28301.pdf>
- Relevance to our data **[M]**: our ball track is 16.67 Hz, 21.3% of it straight-line
  interpolation (zero acceleration inside a run, a spike at each end), and x-only is what the
  core reads today; `ball.y` is in the file. The sources above work at 10–25 Hz on measured
  positions.

### 1.2 Where the ball is: zone and distance to goal

- **[E]** "Dangerousity" (Link, Lang, Seidenschwarz, PLOS ONE 2016) gives, for every instant a
  player has the ball, a number built from four parts: **Zone** (danger of the ball position, on
  a 2 m grid starting 34 m from the goal line, rising toward goal and jumping at the penalty
  area), **Control** (ball dynamics), **Pressure** and **Density** (defenders able to interfere;
  defenders in the blocking zone between ball and goal). Zone is multiplied by a term in the
  other three that can at most halve it — position dominates. Computable frame by frame.
  <https://pmc.ncbi.nlm.nih.gov/articles/PMC5201291/> **[needs: pitch coords, team/possession]**
- **[E]** Decroos et al. (AAAI 2017, "POGBA") predict highlights from a per-second time series of
  goal probability computed over a sliding window from features such as distance to goal, shot
  angle, average ball speed and number of passes; the series is **exponentially smoothed** and
  highlights are its **peaks** (local maximum, above the series mean, largest within ±w).
  <https://doi.org/10.1609/aaai.v31i1.10754> **[needs: learned model, pitch coords]** for the
  probability; the smooth-then-pick-peaks shape is generic.
- **[P]** Gaddam et al. (ACM TOMM 2015) drive the virtual camera's zoom from **position alone**:
  a quadratic in the pan and tilt angle so the focal length grows as the view approaches either
  goal, or a "toggle" variant with the panorama cut into zones, one focal length per zone. Both
  were built to compare against viewer preference.
  <http://home.simula.no/~paalh/publications/files/tomm2015-cameraman.pdf>
- **[P]** Broadcast practice says the same in words (1.7): tighter as play moves toward goal.
- Relevance: in our pixels the goal is not at a fixed x; it enters the picture when the source
  camera pans to it. Nothing found derives "near goal" from an uncalibrated panning view.

### 1.3 How many people are around the ball: local density, pressure, duels

- **[E]** Vidal-Codina et al. define a "duel zone", a circle around the ball: two opponents
  inside it make a duel (1.1 source). Their Fig. 2 plots distance from ball to the nearest player
  of each team over a minute and notes events happen when at least one player is close.
- **[E]** In the Bayesian ball-control classifier of Link and Hoernig, features include the
  number of opponents within 0.5 m … 5 m of the ball carrier.
- **[E]** In Australian football, Alexander et al. (PLOS ONE 2022) measure "congestion" with
  density-based clustering (OPTICS, at least three other players within 7.5 m) and by counting
  players near the ball carrier; they cite an older measure of "five players within 5 m of the
  ball". <https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0272657> The same
  group (PLOS ONE 2021) finds that **more total players** in the forward-50 zone goes with a
  **lower** probability of scoring from an entry, whatever the numerical advantage.
  <https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0254591> — density near the
  ball is not a monotone measure of how decisive the moment is. **[needs: pitch coords]** for the
  radii as stated; a count inside a pixel radius or inside the crop needs none.
- **[E]** Narizuka et al. (arXiv 2606.09452) quantify pressure on the ball carrier as the
  opponent's minimum arrival time under a motion model.
  <https://arxiv.org/pdf/2606.09452> **[needs: pitch coords, team/possession, identity]** (velocities)
- **[P]** Camera systems use the same quantity for framing rather than for "importance": a PTZ
  camera pointed at the area of maximum player density (Hanzra and Rossi, ICIIP 2013,
  <https://doi.org/10.1109/iciip.2013.6707571>); a Pixellot patent lists "a predetermined number
  of players is present in the frame" as one condition that sets frame width (EP 3 127 321 B1).
- Relevance **[M]**: a count of people within ±304 px of the ball exists in every record with a
  ball in both windows (median 3 and 6) and changes by ≤1 between records 90% of the time; it is
  confounded by the source camera's zoom (a tight source shot holds fewer people at any pixel
  radius).

### 1.4 How spread out the teams are: dispersion measures

- **[E]** The standard set (systematic review, Rico-González et al. 2021,
  <https://pmc.ncbi.nlm.nih.gov/articles/PMC8008301/>): team centroid; **stretch index** (mean
  distance of players to the centroid, also split into lateral and longitudinal); team length
  and width; **surface area** (convex hull of outfield players); **team spread** (Frobenius norm
  of the inter-player distance matrix, Moura et al.); length-per-width ratio.
- **[E]** What they distinguish is **possession, not decisiveness**: teams are wider and larger
  in possession than out of it (Zhang et al. 2025: surface area 1 418 vs 911 m², width 52.0 vs
  38.7 m, lateral stretch index 13.5 vs 10.1 m, effect sizes d ≈ 1.9–2.0; one team, one match,
  <https://journals.sagepub.com/doi/full/10.1177/17543371251392456>). Welch et al. (PLOS ONE 2021)
  and Clemente et al. report the same direction.
- **[E]** The one result at the moment of a shot points to *contraction*: Moura et al. (2012,
  Brazilian first division, 8 matches) find attacking teams had **smaller** area and spread when
  they shot than when they were tackled, and defending teams **larger** area and spread when they
  conceded a shot than when they won a tackle. <https://doi.org/10.1080/14763141.2011.637123>
- **[E]** Reliability: Corsie and Swinton (2022) simulate positional error and find these metrics
  reliable at ≤0.5 m error and possibly unreliable at ≥2 m, "particularly" over short discrete
  events such as attacks. <https://www.tandfonline.com/doi/full/10.1080/24733938.2022.2100460>
- **[E]** With a broadcast view, less than half of player activity is visible (Bassek et al.
  2025); formation recognition degraded only slightly, physical metrics more.
  <https://doi.org/10.1080/24733938.2025.2533808>
- All of 1.4 is **[needs: pitch coords, team/possession]** as published. In pixels **[M]** a
  one-axis analogue (p90 − p10 of centre x) sits around 1 000–1 150 px — wider than any 9:16 crop
  of a 1080-high source can be — and is not the same quantity: it mixes how spread the players
  are with how far the source camera is zoomed.

### 1.5 Learned value models

- **[E]** Expected possession value (Fernández, Bornn, Cervone, Sloan 2019/2021): a deep model
  of the expected outcome of a possession at every instant from all 22 players and the ball.
  Dick, Tavakol and Brefeld (Frontiers 2021): a graph recurrent network over tracking data that
  predicts the outcome of a possession phase. Both are per-frame "how much is at stake" numbers,
  and both are **[needs: learned model, pitch coords, team/possession]** — out of bounds for a
  pure numpy core with no training data; recorded so they are not rediscovered.

### 1.6 Working in image pixels from a camera that moves

- **[E]** Pipelines that take tactical measures from broadcast video first compensate camera
  motion and then map pixels to the pitch by homography, because in pixel space "distances and
  spatial relationships depend on camera angle, zoom level, and distance from the pitch"
  (formation-detection pipeline, AUA 2026, <https://cse.aua.am/wp-content/uploads/2026/08/Football-formation_detection.pdf>;
  Theiner et al., WACV 2022; Beetz et al., IJCAI 2007, which estimates pan, tilt and zoom
  continuously from field lines). The same sources report that the mapping degrades when few
  pitch markings are visible, as in midfield or in zoomed-in views. **[needs: video analysis]** —
  out of scope here (part one is done; `change.md`).
- **[E]** The player's ground point is taken as the bottom centre of the bounding box
  (Theiner et al.; Broadcast2Pitch, WACV 2026). Our file has it as `foot_xy`.
- **[E]** Beetz et al. scale a player template to the expected size at an image position *given*
  the camera parameters — player size in the image is a function of camera zoom and position.
  Nothing found goes the other way and uses box height as a zoom estimate, though M.3 suggests
  the relation is strong in our file.
- **Not found:** any published signal for "decisive moment" defined directly on uncalibrated
  image coordinates of a human-operated camera. The closest practice is 1.3's counts and the
  framing rules in 2.1.

### 1.7 What human operators use as the trigger

- **[P]** ESPN's soccer camera assignments for the main game camera: frame leads the play; wide
  enough to see the far wing; exclude stragglers and empty space; "**tighter as the play moves
  toward the goal**"; tighter in the far corners; show the ball/goal relationship near the box;
  zoom out to reset. For the high end-zone camera: show the play develop and zoom in as it
  approaches a shot; tighter in the box but include outside forwards.
  <https://www.kstatesports.com/documents/download/2022/1/27/ESPN_SOCCER_CAMERA_ASSIGNMENTS.pdf>
  (the same list at <https://sempro.cci.fsu.edu/training/soccer/>)
- **[O]** A working operator's description of camera 1: zoom "breathes" with the game — slowly
  in when play is in tight areas, back out when the ball is switched or cleared, to
  re-establish the shape of play. <https://www.youtube.com/watch?v=yCIgIceLy-Y> (transcript extract)
- **[O]** Single-camera guides for American football state the rate rule: all zooms and pans
  smooth and gradual; do not zoom so tight that a long pass forces a whip pan or runs out of
  frame. <https://www.mhsaa.com/sites/default/files/Media/SBP/Best%20Practices%20Single%20Camera-Football.pdf>
- **[P]** The operators' two triggers are therefore *where on the pitch* (1.2) and *how compact
  the action is* (1.3/1.4), plus one anticipatory rule: stay wide enough for the next long ball.
  **[M]** Our source recording was already shot this way (M.3: the operator's own zoom varies
  more than threefold in window A) — the crop width will be composed on top of an existing zoom.

---

## Q2. From a signal to a width that does not twitch

### 2.1 How systems map a signal to a zoom level

- **[P]** **Fit a box, add a margin.** Zsíros (master's thesis, Brno 2023, an open virtual PTZ
  for soccer from a static wide recording) computes the zoom as the **maximum of two fields of
  view**: one a linear map of ball-estimate *uncertainty* (the particle filter's variance —
  confident ball → tight, lost ball → wide), the other the width of the bounding box of all
  detected players except the outermost two, plus margins. The camera centre is a tunable blend
  between ball and players' centroid. He rejects per-player motion vectors because trackers did
  not hold identities on his data. <https://www.itspy.cz/wp-content/uploads/2024/09/it_spy_2024_diplomova_prace_12.pdf>
- **[P]** **Target size as a share of the frame.** A Roboflow tutorial expands the detection box
  by a margin (1.3), sets `scale = target_fraction * output_height / box_height`, smooths it
  exponentially and clamps the change per frame.
  <https://roboflow.com/blog/keep-objects-centered-with-object-detection-based-camera-framing>
- **[E]** **A spread statistic, linearly mapped into a narrow range.** Rachavarapu et al.
  ("Watch to Edit", Computer Graphics Forum 2018) set the wanted zoom from the standard
  deviation σ of viewers' gaze fixations: ρ = 1 − 0.3·(1 − σ/σ_max), so the crop is between 70%
  and 100% of the largest feasible window; the optimiser then tracks ρ (2.3). The range is
  deliberately small. <https://arxiv.org/html/1807.03125>
- **[P]** **An increment per frame chosen by rule** (Lavigne et al. 2010, 1.1): the zoom factor
  gains or loses a fixed step per second depending on ball detected / ball slow / ball fast, with
  a momentum term α on the previous change, and is clamped to [Z_min, Z_max]. Published
  settings: α = 0.3, steps ±0.03, at 25 fps. Parameters were hard-coded after "a few visual tests".
- **[P]** **A discrete set of sizes.** Gaddam et al.'s toggle zoom (one focal length per pitch
  zone); Pixellot's patent describes several virtual cameras at once ("camera 1" about a third
  of the pitch, "camera 2" tighter around the ball) and *switching* between them on detected
  events, not continuous change. AutoFlip chooses one crop size per scene (2.2).
- **[P]** **Situation → framing** (Ariki, Kubota, Kumano, ISM 2006 / ICME 2008): recognise the
  situation (penalty, free kick…) from player and ball tracking and choose the digital zoom for
  it. Lavigne et al. criticise the result as a viewpoint that jumps rather than moving like a
  PTZ camera. Abstracts only; the rules themselves were not in the extracts.

### 2.2 How the zoom is kept from oscillating

Seven mechanisms recur. They are not exclusive.

1. **Low-pass the target, clamp the rate.** Exponential smoothing of the scale plus a cap on
   change per frame (Roboflow, **[O]**); a PI controller per axis, one of them for focal length,
   with the derivative term dropped because it amplifies noise (Zsíros, **[P]**); "dampening as
   provided by real cameras" on pitch, yaw and zoom (Veo's patent WO2019141813A1, **[P]**, no
   detail).
2. **Increment by the smallest step only when outside a band.** A PTZ auto-tracker zooms in when
   target height falls below T_l, out when above T_h, and otherwise leaves zoom alone — a dead
   band on size, with the smallest available zoom step per control tick (UCLouvain, **[E]**,
   <https://research.dial.uclouvain.be/server/api/core/bitstreams/8440d4ca-f0bd-4209-9905-b3b32ca29805/content>).
3. **Hysteresis / Schmitt trigger.** Carr, Mistry and Matthews (ACM MM 2013) fit constant-velocity
   segments with L1 trend filtering, then pass the result through a Schmitt trigger so the camera
   moves when the error is large and stops when it is small, easing between states with a
   fourth-order polynomial; their statement of the principle is that holding the current
   trajectory beats a small gain in composition.
   <https://la.disneyresearch.com/wp-content/uploads/Hybrid-Robotic-Virtual-Pan-Tilt-Zoom-Cameras-for-Autonomous-Event-Recording-Paper.pdf>
   An engineering write-up gives numbers for the release side: dead zone 0.06 of frame width,
   released at a quarter of it "so it does not chatter at the boundary", time constant 0.6 s,
   speed cap 0.35 widths/s (**[O]**, <https://weaveward.com/blog/active-speaker-reframing-vertical-video>).
4. **Sparsity instead of smoothness: L1 penalties on the derivatives of the size.** Gandhi,
   Ronfard and Gleicher (CVMP 2014) and Kumar et al. (Eurographics 2017) optimise crop centre
   *and size* together with L1 norms on first, second and third differences of x, y **and s**.
   The first-difference term makes long stretches of exactly constant size; the third makes
   changes ease in and out. Their stated reason for L1 over L2: L2 spreads the movement over
   many frames and gives continual drift instead of distinct periods of no movement.
   <https://cvit.iiit.ac.in/images/ConferencePapers/2014/vineeth_multi_clip.pdf>,
   <https://cvit.iiit.ac.in/images/JournalPublications/2017/vineethi_zooming.pdf>. Rooted in
   Grundmann, Kwatra, Essa (CVPR 2011), whose path model is static / constant-velocity /
   constant-acceleration segments. <https://faculty.cc.gatech.edu/~irfan/p/2011-Grundmann-AVSWROCP.pdf>
   **[needs: extra solver]** in the papers (convex programme); as linear programmes they are
   within `scipy.optimize.linprog`, which S-03's stage 1 already listed.
5. **One size per shot.** AutoFlip (Google, **[P]**) buffers a whole scene, decides per scene
   between stationary, panning and tracking, and fits a low-degree polynomial path; the crop
   *size* is a per-scene decision (`target_size_type`), and when required regions cannot all
   fit it pads rather than resizing mid-scene. A maintained Python re-implementation chooses
   "narrow or wide" once per scene from the spread of saliency.
   <https://research.google/blog/autoflip-an-open-source-framework-for-intelligent-video-reframing/>,
   <https://github.com/AhmedHisham1/pyautoflip>. Our windows have no cuts, so "per scene" would
   mean per window or per self-made segment.
6. **Asymmetric ramps, hold, and return to rest.** A screen-recording zoom engine (**[P]**,
   AeroCapture) uses a 1.5 s time constant zooming in and 1.0 s zooming out, a 1.5 s hold at
   depth after the last trigger, a hard cap on zoom (2.5×, default depth 1.8×), and merges
   triggers closer than a set gap so the view does not bounce out and back.
   <https://github.com/aerocaptureapp/AeroCapture/blob/main/src/AeroCapture.Core/Effects/CameraSettings.cs>
7. **Quantise to levels with hysteresis bands** — a level is kept while the smoothed value stays
   inside its band (**[P]**, a small open-source level-of-detail engine,
   <https://github.com/jepeh/zoom-lod-engine>; extract only a few lines).

A general caution from a game-camera reference **[E]** (Unity Cinemachine manual): look-ahead
prediction "can amplify the noise" of a jittery target and needs its own smoothing — the same
holds for any zoom driven by a derivative of a noisy track.
<https://docs.unity3d.com/Packages/com.unity.cinemachine%402.9/manual/CinemachineBodyFramingTransposer.html>

### 2.3 Keeping the action inside while the width changes

- **[E]** **Inclusion as a hard constraint of the optimisation.** Gandhi et al. write it for a
  variable-size window with half-width `A_r·s_t`: `0 < x_t − A_r·s_t ≤ xl_t` and
  `xr_t ≤ x_t + A_r·s_t ≤ W`, where `[xl_t, xr_t]` is the "inclusion region" spanned by the
  subjects. These are linear in (x, s), so position and size are solved together and the
  guarantee holds by construction. A "shot size penalty" pulls the window toward the inclusion
  region so it does not sit wider than needed. Grundmann et al. separate **hard** inclusion (the
  crop must lie in the frame) from **soft** saliency constraints, arguing that forcing salient
  points to be tracked exactly makes everything else move unsmoothly.
- **[E]** "Watch to Edit" keeps hard only the frame bounds, a pan-speed cap (an object should
  take at least 5 s to cross the screen, from a cinematography text; 6 px/frame at their
  resolution) and `0.7 ≤ z_t ≤ 1`; staying on the subject is a penalty.
- **[P]** **Containment overrides the comfort rules.** The reframing write-up in 2.2(3) applies
  dead zone, smoothing and speed limit first and then moves the window as far as needed to keep
  the subject's box inside with a margin — "a slightly fast move beats a cropped forehead" — and
  reports the trade it measured on one clip: with the comfort rules, subject fully in frame
  95.8% of samples and the camera moving on 6 of 96; without them 100% and 58 of 96.
- **[P]** Zsíros checks that the new region fits the source frame before updating the
  controller and skips the update otherwise; keeping the ball in view is reported as an outcome,
  not enforced.
- **[E]** **Smoothing under pointwise bounds** as a numerical problem: least squares with a
  difference penalty and linear inequality constraints is a quadratic programme
  (Aravkin, Burke, Pillonetto, "Optimization viewpoint on Kalman smoothing", box and affine
  state constraints via interior point, <https://arxiv.org/html/1303.1993>); with only bounds on
  the unknowns it is bounded-variable least squares (Stark–Parker BVLS, as in
  `scipy.optimize.lsq_linear`); constrained smoothing splines with pointwise `g(x) ≥ y`
  conditions exist as linear programmes (COBS, He and Ng) and as splines under inequality
  constraints (Schwetlick and Kunert 1993). An answer on Computational Science SE restates the
  L1 version as an LP with slack variables. None of these extracts discusses the *coupled* case
  (bounds on x that depend on the unknown width); Gandhi et al. is the source for that.
- **Not found:** a source that first computes the minimum width needed per frame (an envelope),
  then smooths from above. It is the obvious two-step alternative to joint optimisation and is
  listed as a candidate without a citation.

### 2.4 Pan and zoom are not independent to the eye

- **[E]** Van Wijk and Nuij ("Smooth and efficient zooming and panning", InfoVis 2003) derive
  the average speed of image points on screen when panning by `u̇` and changing the shown width
  `w` by `ẇ`: `V² ∝ u̇²/w² + ẇ²/(6w²)`. Two consequences: both rates matter **relative to the
  current width**, so zoom that feels uniform is **exponential in time** (`w = w0·e^{ρs}`, i.e.
  linear in log w); and a pan of the same pixel speed looks faster in a narrower window. They
  generalise the weighting with a parameter ρ; a user study gave ρ ≈ 1.42 (s.d. 0.47), with wide
  variation between people. <https://vanwijk.win.tue.nl/zoompan.pdf> The model is used in map
  libraries (MapLibre cites the 1.42).
- **[O]** A lecture summary of the same work: panning is linear, zooming logarithmic, and
  computing them separately and running them together makes the target "run away" while zooming in.
  <https://courses.ischool.berkeley.edu/i247/s10/lectures/multi.pdf>
- Relevance: S-03's limits (`max_offset` 280 px; the acceleration metrics) are in absolute source
  pixels. A fixed pixel speed is a larger share of a narrower crop. Evidence 4.14 in `change.md`
  — a fast pan read as a zoom — is the same coupling seen from the other side.

### 2.5 Offline means the move can arrive on time

- **[E]** Carr et al. show a non-causal filter improves with look-ahead and saturates: a 2 s
  window already approximates their hand-made reference path, and distant future events should
  not matter. Hysteresis costs latency online and none when the future is known.
- **[P]** AeroCapture starts each zoom's ramp 0.7 s **before** the moment it is for, "so the
  camera is settled on the target by … the moment of interest", and warns that too large a lead
  starts zooming before there is a reason.
- **[E]** Against over-anticipation: "Watch to Edit" *delays* its optimal path by 10 frames
  because a real operator reacts a moment after the actor moves; an instantaneous start looked
  wrong to them.
- **[P]** A Disney patent application (US 2018/0262660) says hand-coded systems cannot
  anticipate and frame with too little lead room, which is why their output looks robotic.

### 2.6 Rendering a changing crop: stepping and softness

Recorded because `change.md` links zoom to the residual tremor (Open Roadmap Question 7). These
concern the render route (`shell/video.py`), not the core.

- **[E]** FFmpeg's `zoompan` computes the window size and position as integers and masks x and y
  down to the chroma grid (every second pixel for 4:2:0), then scales that window to the output
  with bicubic `swscale` (source, `vf_zoompan.c`, FFmpeg 8.1,
  <https://ffmpeg.org/doxygen/8.1/vf__zoompan_8c_source.html>). A 2020 patch to fix the resulting
  shake (ticket 4298) exists on the mailing list; whether it was merged was not checked.
- **[O]** Two write-ups measure the effect and the remedies. One: plain `zoompan` steps spread
  over almost 2 px where a steady 3 px was asked; a 4× upscale before the filter brings the spread
  under a pixel; the `perspective` filter evaluated per frame interpolates and stays within a
  tenth of a pixel (<https://reelsdk.com/guides/ffmpeg-ken-burns>). The other, on a 3% push over
  6 s: wobble 0.27 px RMS with `zoompan`, 0.011 px with `perspective` (cubic, `eval=frame`), and
  a `scale`-then-`crop` recipe that zoomed by the wrong amount for reasons its authors did not
  find (<https://aivideoeditingflows.com/how-we-work/camera-moves/>). Both are single vendors'
  tests on stills.
- **[O]** How far a 1080p source can be enlarged: one guide puts visible softness "around 150%
  and beyond" for 1080p material. <https://myimageupscaler.com/blog/zoom-in-on-video> For scale:
  today's 608 → 1080 is already 1.78×; a 480-wide crop would be 2.25×, a 405-wide one 2.67×.
  (Arithmetic, not from a source.) Zsíros limits his system to a "more tactical" view for the
  same reason: digital zoom is capped by input resolution.

---

## Q3. Does tighter framing do anything for the viewer?

Thin, and mostly not about sport.

- **[E]** Film studies link closer shot scale to higher self-reported arousal (Canini, Benini,
  Leonardi 2011; Benini et al., IEEE Trans. Affective Computing 2019, 50 clips).
  <https://doi.org/10.1109/taffc.2019.2939251>
- **[E]** Rooney and Bálint (Frontiers in Psychology 2018): a close-up raised viewers' attention
  to a character's mental state only when the face carried emotion; a neutral close-up did no
  more than the long shot — it is the content shown, not the size alone.
  <https://www.frontiersin.org/journals/psychology/articles/10.3389/fpsyg.2017.02349/full>
- **[E]** An older experiment summarised in a 1980 dissertation (Williams): close-ups raise
  interest in interesting material and **lower** it in uninteresting material.
  <https://doi.org/10.31390/gradschool_disstheses.3525>
- **[E]** In sport, Cummins et al. (2012) find a subjective camera angle raises arousal, with the
  effect on enjoyment depending on whether the play itself was exciting.
  <https://doi.org/10.1080/15205436.2011.558805>
- **Not found:** any study quantifying shot scale or zoom timing in football broadcasts, or any
  perceptual threshold for how fast a zoom may change before it reads as a twitch.

---

## Candidates carried to the later stages

Unranked. Two lists, because the signal and the technique are separate choices.

### Signals (what says "tighten now")

| # | Signal | From | What the file would have to supply | Caveat found |
| --- | --- | --- | --- | --- |
| S1 | **Ball kinematics** — peaks of smoothed ball acceleration / change of direction (kicks), ball speed | 1.1 | `ball.x` (and `ball.y`) | 21.3% of the track is straight-line fill; the one published ball-only zoom rule uses speed in the *opposite* sense (fast → wide) |
| S2 | **Action extent** — width needed to contain the ball and the people around it (box of players near the ball, with margin) | 2.1 (Zsíros, Gandhi), 1.7 | `center_xy` / `bbox` per record, no identity | Median x-spread of *all* players is ~1 000 px, wider than any crop, so "around the ball" needs a definition; confounded by source zoom |
| S3 | **Local density near the ball** — count of people within a radius or inside the crop | 1.3 | as S2 | Integer-valued, steps of 1; not monotone with decisiveness in the one study that tested it |
| S4 | **Dispersion** — stretch index / spread of player positions | 1.4 | as S2; per-team variants need `team` | Literature shows it separates possession from non-possession; contraction at shots in one study; unreliable over short events at ≥2 m error |
| S5 | **Position / zone** — nearer the goal → tighter | 1.2, 1.7 | a goal location | No pitch coordinates in the file; nothing found that derives it from an uncalibrated panning view |
| S6 | **Source-camera scale** — median player box height as a proxy for how tight the operator already is | M.3, 1.6 | `bbox` | No source uses it this way; measured variation is >3× within window A |
| S7 | **Ball certainty** — detected vs predicted vs missing as a reason to widen | 2.1 (Zsíros, Lavigne) | `ball.source` | A reason to go wide, not a marker of the decisive moment |
| S8 | **A composite, smoothed and peak-picked** — combine several of the above into one series, smooth it, treat its peaks as the moments | 1.2 (POGBA, Dangerousity) | — | The published composites are learned or need pitch coordinates; only the shape transfers |

Out of bounds, recorded so they are not rediscovered: expected possession value and other
learned value models **[needs: learned model]**; pressure by arrival time, pitch control
**[needs: pitch coords, identity]**; homography-based pitch mapping **[needs: video analysis]**;
anything keyed to a particular player **[needs: identity]** — M.4 shows no identity survives a window.

### Techniques (how a signal becomes a width)

| # | Technique | From | Guarantee on "action in frame" | Note |
| --- | --- | --- | --- | --- |
| T1 | **Joint optimisation of centre and width with hard inclusion constraints**, L1 penalties on differences of both | 2.2(4), 2.3 | By construction | Linear programme; produces holds and eased moves |
| T2 | **The same with L2 penalties** (extend S-03's L2 smoother to a second variable, bounds as constraints) | 2.3, S-03 | By construction if bounds are constraints | Quadratic programme / bounded least squares; drifts rather than holds, per Gandhi et al. |
| T3 | **Two steps: width first, then path** — smooth a target width, then run the existing path smoother with per-frame bounds | 2.1, `change.md` (the seam) | Depends on the second step honouring per-frame bounds | No source describes it as such |
| T4 | **Required-width envelope, smoothed from above** | 2.3 (not found in sources) | By construction if smoothing never goes below the envelope | Candidate without a citation |
| T5 | **Target + low-pass + rate limit** (exponential / PI controller, optional asymmetric in/out time constants, hold) | 2.2(1), 2.2(6) | None on its own; needs a containment override after it | Causal by design; offline it can be run zero-phase or with a lead |
| T6 | **Hysteresis on a small set of widths** (Schmitt trigger, dead band, eased transitions between levels) | 2.2(2), 2.2(3), 2.2(7), 2.1 | None on its own | Closest to "wide / tight" as an editor would say it |
| T7 | **One width per segment** (per window, or per self-made segment) | 2.2(5) | Trivial once the segment's extent is known | Needs segmentation; AutoFlip pads instead of resizing |
| T8 | **Rule-driven increments** (zoom ± a step per second by state) | 2.1 (Lavigne) | None | Its authors report it lags sudden shots |

Behaviours that are orthogonal to the choice and recur across sources: express zoom rate
**relative to the current width** (log-width), not in pixels (2.4); let the move **start before**
the moment, by well under a second to about two (2.5); **containment beats comfort** when they
conflict (2.3); keep the zoom **range narrow** (0.7–1 of the widest window in the one paper that
states a range; a 1080p source leaves little room, 2.6); **widen when the ball is uncertain** (2.1).

---

## Libraries and modules for stage 2 (Context7)

Already in the stack: **numpy**, **scipy** (lock pins 1.18.1), **ffmpeg** (via the shell).
Stage 2 should confirm signatures, defaults, edge handling and bit-reproducibility.

| Library · module | Functions to look up | Why |
| --- | --- | --- |
| `scipy.optimize` | `linprog` (`method="highs"`, variants `highs-ds` / `highs-ipm`), sparse `A_ub` input, problem-size behaviour at ~1 000–3 000 samples × 2 variables, determinism of HiGHS | T1 as a linear programme |
| `scipy.optimize` | `lsq_linear` (`bounds`, `method="bvls"` / `"trf"`), `minimize(method="trust-constr")` with `LinearConstraint` / `Bounds`, `nnls` | T2; BVLS takes only box bounds on the unknowns — check whether coupled constraints (`x − s/2 ≤ ball`) can be expressed or need a change of variables to crop edges |
| `scipy.sparse` / `scipy.sparse.linalg` | `diags_array`, `eye_array`, `vstack`/`hstack`, `spsolve` | Difference operators and constraint matrices for T1/T2 |
| `scipy.signal` | `savgol_filter` (`deriv`, `delta`, `mode`), `find_peaks` (`prominence`, `distance`, `width`), `peak_prominences`, `sosfiltfilt` | S1 (smoothed derivatives, kick peaks), S8 (peak picking); zero-phase smoothing of a width target |
| `scipy.ndimage` | `maximum_filter1d`, `minimum_filter1d`, `grey_dilation`, `uniform_filter1d`, `gaussian_filter1d` (`mode`) | T4 (running maximum as an envelope; note a low-pass *after* a running max can dip below it — check what guarantee survives), anticipation by widening a peak in time |
| `scipy.interpolate` | `PchipInterpolator`, `make_interp_spline`, `Akima1DInterpolator` | Carrying a 16.67 Hz width to 50 fps without overshoot (overshoot would break a bound) |
| `scipy.spatial` | `ConvexHull`, `distance.pdist` / `cdist`, `cKDTree.query_ball_point` | S3, S4 if the planar forms are wanted; one-axis forms need only numpy |
| `numpy` | `nanpercentile` / `nanquantile` (`method`), `nanmedian`, `sort`, `partition`, `searchsorted`, `maximum.accumulate`, `lib.stride_tricks.sliding_window_view`, `log` / `exp` | S2–S4, S6 on ragged per-record player sets (padding with NaN vs. ragged lists; summation-order determinism), log-width arithmetic |
| `ijson` | `items` / `kvitems` with a deeper prefix, `basic_parse`; cost of materialising each `players` array vs. pulling only `center_xy` / `bbox` | The shell today reads only `ball.x`; reading players changes what is built per record (measured here: a full pass over both windows in ~1.6 s with whole records materialised) |
| ffmpeg filters | `crop` (`w`, `h`, `x`, `y` expressions, `exact`, per-frame evaluation of `w`/`h`), `scale` (`eval=frame`, `flags`, even-size rounding), `zoompan`, `perspective` (`eval=frame`, `interpolation`, `sense`), `sendcmd` / `-filter_complex_script` for per-frame values | Carrying a per-frame width to the render: whether `crop`'s `w`/`h` may vary per frame at all, what `scale` does to a varying input size, and which route keeps output byte-identical |

Not in the stack — look up only to decide whether a dependency is worth it under the scope guards:

| Library | What it would give | Note |
| --- | --- | --- |
| `cvxpy` (+ OSQP / Clarabel) | T1/T2 written as in the papers, including coupled constraints | Compiled solvers; cross-version determinism unknown (same note as S-03) |
| `osqp` alone | A QP solver with general linear constraints for T2 | Iterative (ADMM); bit-reproducibility would have to be shown |
| `kloppy`, `floodlight`, `databallpy` | Reference implementations of 1.1–1.4 (event detection, team spread, convex hull) | To read, not to depend on; all assume pitch coordinates |

---

## Open points handed to the later stages

1. **No signal in the literature is defined for our kind of data** (image pixels, a camera that
   pans and zooms, about 15 of 25 people visible, no calibration). Every candidate S1–S8 is a
   transfer. Which of them moves at the moments a viewer calls decisive in windows A and B is an
   empirical question for stage 3 or the plan: compute the series on both windows and lay them
   against the clips.
2. **The source camera's own zoom** (M.3) is in every pixel measure. Whether to normalise by it
   (S6), ignore it, or treat a tight source shot as already "tight enough" is undecided, and no
   source addresses it. The last 19 s of window A are the test case: 2–5 people in the file,
   box heights ~60% larger.
3. **Which way ball speed should push** — tight on the strike (the kick-detection reading) or
   wide for a fast ball (the only published ball-only zoom rule, and the operators' "don't zoom
   so tight a long pass runs out of frame") — is contradicted between sources and has to be
   decided by watching.
4. **Hold-and-move or continuous breathing** (L1/hysteresis/levels against L2/low-pass) is the
   S-03 question again for the second variable, and again cannot be settled by reading.
5. **Joint or sequential**: solve centre and width together with inclusion constraints (T1/T2),
   or keep S-03's path smoother and feed it per-frame bounds from a separately computed width
   (T3/T4). `change.md` records the review's reading that the seam in `_smoothed_grid` holds for
   array bounds; the literature's guarantee-by-construction examples are all joint.
6. **What "the action around the ball" must contain** for the guardrail: the ball alone (today's
   `check_follow`), the ball plus a margin, or the ball plus the nearest people. The sources
   define an inclusion region from named subjects; with no identities (M.4) ours has to be
   defined by proximity.
7. **Limits in pixels or in shares of the crop**: `max_offset` and the acceleration metrics are
   absolute; 2.4 says perceived motion scales with 1/width. S-03 left the per-share limit to
   this slice.
8. **The usable range**: how narrow the crop may go before the 1080p source looks soft and
   before stepping becomes visible is unmeasured (2.6 has one vendor's figure and arithmetic).
   It bounds how much "tight" there is to play with and belongs to the render route.
9. **Whether `crop` can take a per-frame width at all**, and at what cost to byte-identical
   output, is a documentation question for stage 2 and a measurement for stage 3.
10. **Sources not read in full** that later stages may want: Zsíros's thesis chapter 5–6
    (margins, FOV ranges, PI gains); Gandhi et al. section 4 (the shot-size penalty and
    parameter values); Gaddam et al. section 4.2 (zoom models and the user study outcome);
    Ariki et al. 2006 (the situation rules); Link et al. 2016 (the Zone grid and Pressure/Density
    formulas); Moura et al. 2012 (the time course of spread around shots).
