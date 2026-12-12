---
date: 2026-12-12T15:31:56+01:00
researcher: Claude Fable 5.2 (session run for Bartosz Sosin; started on Opus 5, switched by the user)
git_commit: 070194a71478839985e43b8fbbfd5183119be435
branch: main
repository: ai-reel-montage
topic: "S-05 multi-window-reel: how to assemble 3–5 windows into one reel — measured on the real recording: byte identity, cost, what happens at the seam (frames, timestamps, audio), the tracking read per window, and what can fail per window"
tags: [research, multi-window-reel, assembly, concat, determinism, audio, failure-behaviour, tracking-read]
status: complete
last_updated: 2026-12-12
last_updated_by: Claude Fable 5.2
---

# Research: S-05 multi-window-reel — assembly, seams and failure behaviour, measured

**Date**: 2026-12-12T15:31:56+01:00
**Researcher**: Claude Fable 5.2 (session run for Bartosz Sosin)
**Git Commit**: 070194a71478839985e43b8fbbfd5183119be435
**Branch**: main
**Repository**: ai-reel-montage

## Research Question

`change.md` lists six unknowns for assembling several windows into one reel. The user's brief for
this session: measure, do not read — byte identity of the joined file, its cost against the
"minutes" guardrail, what happens at the seam (frame count, timestamp continuity, audio/video
length drift), whether the join is lossless, and the cost of one streaming tracking read per
window for 3–5 windows; and treat **failure behaviour as a full subject**: what can go wrong per
window, how each case looks in the code today, and the variants for a subset reel and for a run
where every window fails.

**Method and its limits.** `CLAUDE.md` rule 6: these are empirical questions, so this is one
session of measurements and **the three-stage technique research was not run** (see finding 12
for why no "which technique" question was left over). Every number below comes from a command
run in this session against `transfer-01a1f923/` (recording: AV1 1920x1080, 50 fps, 297 469
frames, Opus audio; tracking file 380 MB on disk), with ffmpeg 8.0.1 on a 16-core machine, unless
labelled **inference**. Every ffmpeg call was bounded by a window; the tracking file was only
ever streamed. Scratch scripts, not product code; kept outside the repository in
`~/.config/Claude/side-session-notes/local_5cea3b08-…/s05-research-measurements/`.
Timings were taken while other short experiments of this session ran on the same machine, so
they are upper bounds and differences of ±10% between routes are noise.

**What this document cannot do.** Nobody listened to a seam or watched a reel, and no file was
uploaded to a short-form platform. Audibility of the cut and platform acceptance are stated as
not verified.

**Conventions.** Window A = 06:10–07:10 (frames 18 500–21 499), B = 18:35–19:35 (55 750–58 749).
The **five-window reel** is 1:00–1:10, A, B, 45:00–45:10, 95:00–95:10 in match order:
7 500 frames, 150 s, four seams. The **tiny reel** is 6:10–6:13, 18:35–18:38, 45:00–45:03:
450 frames, two seams. Three assembly routes were measured:

- **copy-join** — today's `render_clip` once per window (MP4, AAC), then ffmpeg's concat demuxer
  with `-c copy`.
- **one-run** — one ffmpeg process; the recording opened once per window, each input with its own
  `-ss`/`-t` and its own `sendcmd,scale,crop` chain, joined by the `concat` filter, encoded once.
- **hybrid** — `render_clip`'s command once per window with the audio kept as PCM in a Matroska
  part (video encode unchanged), then the concat demuxer with video `-c copy` and one AAC encode.

## Decisions taken by the user before this research (recorded, not reopened)

1. **Unknown 5 is closed: the evaluation set stays at two windows.** The per-window operations
   are the same for every window and were proven by S-01 to S-04, so a new evaluation window
   would say nothing about what happens inside a window. **But the tests need at least one case
   with three windows**, for a specific reason: with two windows, dropping one leaves a reel
   without a single seam, so the test would not exercise what it is meant to exercise. The third
   test window is any short cut, not a curated evaluation window. (Consistent with the existing
   end-to-end tests, which use 2 s windows — `tests/integration/test_cli_e2e.py:1`; a 3 s window
   costs 4–6 s to render here, finding 2.)
2. **Audio (unknown 4) stays untouched, as in the recording.** No audio handling is designed up
   front. This document reports what each join does to the sound at the seam (findings 4–6);
   anything bad is a finding for the plan, not a reason to invent rules now.
3. **Failure behaviour is worked out in this slice** as a subject in its own right (section
   "Failure behaviour").

## Summary

1. **All three routes are byte-identical on a second run and all three finish in minutes.**
   Five-window reel (150 s): copy-join 250–266 s, one-run 210–221 s, hybrid about 222 s — 1.4 to
   1.8 times the reel's own duration, no route separable from another within the noise. The join
   step itself costs 0.26 s (copy) or 5.2–5.6 s (hybrid) (findings 1–3).
2. **A plain copy-join is lossless in the picture but damages the sound track at every seam.**
   Each separately rendered part carries its own AAC start-up packet; after the join it is played
   in the middle of the reel. Measured on the five-window reel: about 30 ms of near-silence at
   each of the 4 seams, and the sound falls 27–32 ms further behind the picture per seam —
   117.65 ms late in the last window, the audio track 144 ms longer than the video. ffmpeg reports
   this only as a warning; at the engine's `-v error` level the join is silent, so the existing
   "anything on stderr is a failure" rule would not catch it (finding 4).
3. **One-run and hybrid both give a clean seam:** 7 500 frames at a constant 20 ms step, audio of
   every window starting on the same sample as its first video frame (0.00 ms offset at all four
   seams), audio 16 ms longer than video at the very end. The sound is hard-cut like the picture:
   the waveform jumps at the cut (finding 5). Nobody listened; whether that is audible is for
   S-06's viewing.
4. **The one-run route is reachable with a smaller rework than S-04's hand-off assumed** — the
   clip-relative timestamps and the baked frame-0 values both stay valid, because each window is
   its own input and its own chain. The one real change is that `sendcmd` targets must name a
   filter instance: with today's command text in a multi-chain graph 298 of 450 frames came out
   wrong, with no error (finding 6).
5. **Failure isolation is what separates the routes.** A damaged stretch of the recording makes
   ffmpeg exit 0 with the full frame count; only stderr shows it. With one process per window
   that fails exactly one window; in one-run it fails the whole reel, and telling which window
   was to blame needs either a parse of ffmpeg's log prefixes or a second pass (finding 10).
6. **Recommendation: the hybrid route** — per-window parts through the existing `render_clip`
   guarantees, PCM audio in the part, one stream-copy join. It is the only measured route that
   has a clean seam *and* per-window isolation of render failures, at +5 s. Reasons and what the
   plan must handle are in "Recommendation"; the rejected routes are listed with their numbers.
7. **Reading the tracking file once per window does not dominate:** 9.8 s for A + B + one window
   at 45:00, 23.1 s for the five-window reel (against 197–246 s of rendering). The cost grows
   with the window's position in the match, about 0.13 s per match minute; the worst case of five
   windows in the last ten minutes is 62.8 s. One pass over the whole file costs 13.1 s
   (finding 8).
8. **Several things that look like "an unreadable window" are not failures today**, and two of
   them are silent: a window beyond the coverage of the tracking file renders on the fallback
   with exit 0, and a tracking defect at one place fails every window from that place on, not
   one window (findings 9, 11). What counts as "unreadable", the exit code of a subset reel and
   the behaviour when every window fails are product decisions — listed in "Left to the user".

## Detailed Findings

### 1. Per-window render and read cost, and byte identity of the parts

Today's route (`load_ball_track` → `camera_path` → `scale_geometry` → `check_follow` →
`render_clip`), timed per stage with the engine's own functions (`parts_measure.py`), run twice:

| Window | Frames | Tracking read (s) | Path + geometry + check (s) | Render (s) | Part size | Same bytes on run 2 |
| --- | --- | --- | --- | --- | --- | --- |
| 1:00–1:10 | 500 | 0.20 / 0.19 | 0.001 | 16.22 / 15.03 | 6.5 MB | yes |
| A 6:10–7:10 | 3 000 | 0.89 / 0.92 | 0.011 | 86.66 / 105.0 | 50.1 MB | yes |
| B 18:35–19:35 | 3 000 | 2.56 / 2.37 | 0.010 | 95.51 / 95.09 | 48.3 MB | yes |
| 45:00–45:10 | 500 | 5.23 / 5.18 | 0.003 | 16.34 / 16.75 | 9.4 MB | yes |
| 95:00–95:10 | 500 | 11.6 / 11.06 | 0.001 | 15.16 / 14.0 | 7.0 MB | yes |
| **Sum** | 7 500 | 20.5 / 19.7 | 0.03 | 229.9 / 245.9 | 121 MB | |

- Rendering runs at about 1.5–1.75 s per second of clip; the pure-core work is negligible.
- The two evaluation windows alone: 182–200 s of rendering plus 3.3–3.5 s of reading, for a
  120 s reel.
- A decode-only pass over a 10 s window (`-f null`, no scale, no encode) took 0.99 s: the cost is
  the scale and the single-threaded x264 encode, not the AV1 decode.
- Peak memory of one render: 0.53 GB (process tree).

### 2. Cost and byte identity of the three routes (five-window reel, 150 s)

| Route | Work before the join | Join | Total | Same bytes on run 2 | Peak memory |
| --- | --- | --- | --- | --- | --- |
| copy-join | read 19.7–20.5 s + render 229.9–245.9 s | 0.26 s | 250–266 s | yes (also when joined from run 2's parts) | 0.53 GB |
| one-run | read + path 18.6–20.2 s | — (ffmpeg 191.1–200.1 s) | 210–221 s | yes | 1.43 GB |
| hybrid | read ≈ 20 s (taken from the row above) + render 196.9 s | 5.2–5.6 s | ≈ 222 s | yes | 0.53 GB (inference: same render command) |

- "Minutes, not hours" (`context/foundation/prd.md:50`, `:115`) holds for every route with a wide
  margin: 3.5–4.4 minutes for a 150 s reel. The render-time spread between rows is within what
  one window shows between its own two runs (A: 86.66 vs 105.0 s), so **cost does not pick the
  route**.
- One-run memory grows with the number of windows: 0.53 GB for one input, 1.43 GB for five —
  about 0.22 GB per additional window (five AV1 decoders open at once).
- Intermediate disk for the hybrid: 141 MB of parts for the 150 s reel (116 MB for MP4 parts).
- Hybrid parts are themselves reproducible byte for byte (checked on a 3 s part, Matroska and
  NUT).

### 3. Is the join lossless?

- **copy-join and hybrid: yes for the picture.** The decoded frames of the joined five-window
  file hash identically to the decoded frames of the five parts in order (framemd5 over 7 500
  frames), and the video packets of the hybrid join are bit-identical to those of the copy-join
  (packet MD5). No second encode takes place.
- **one-run: there is no join; one encode.** Before encoding, its frames are identical to the
  per-window route's frames: 450 of 450 on the tiny reel (framemd5 of the filter output of both
  routes). After encoding the bytes differ from the parts (one x264 rate control runs across the
  whole reel; file size 121.36 MB against 121.21 MB), which is one generation either way.
- **Re-encoding finished parts through the `concat` filter is a second generation and also
  breaks the frame cadence:** 10.83 s for the 9 s tiny reel (a full second encode), and because
  each part's decoded audio is 8 ms longer than its video the filter pads the video timeline —
  reported average frame rate 22500/451 instead of 50, duration 9.02 s for 450 frames.

### 4. The seam of a plain copy-join (measured, five-window reel)

`seam.py`: packet timestamps of the joined file, and its audio decoded to PCM and located against
each part's own decoded audio.

- Video: 7 500 packets, constant step of 20 ms, but the first frame is at 0.021016 s (the muxer
  delays the picture to cover the first audio start-up packet).
- ffmpeg prints `Non-monotonic DTS … changing to …` once per seam (4 times) at `-v warning`, and
  **nothing at `-v error`**; exit code 0, same output bytes either way.
- Each part's AAC stream starts with a 1 024-sample start-up packet that its own MP4 hides with an
  edit list. Joined by copy, that packet stays in the middle of the stream, as does the part's
  untrimmed tail. Result, relative to the first video frame of each window:

  | Window in the reel | Audio late by |
  | --- | --- |
  | 1 | 0.32 ms |
  | 2 | 26.98 ms |
  | 3 | 58.98 ms |
  | 4 | 90.98 ms |
  | 5 | 117.65 ms |

- At each of the 4 seams the 5 ms RMS blocks drop to 0–37 for about 30 ms before the incoming
  window's sound starts (against 56–3 423 in the blocks before): a short hole in the sound.
- Decoded audio is 150.144 s against 150.000 s of video.
- Scope: this is ffmpeg's own demuxer and decoder reading the file. Another player may treat the
  mid-stream start-up packets differently; that was not measured.

### 5. The seam of one-run and of the hybrid (measured, five-window reel)

Identical in every number below for both routes:

- Video: 7 500 packets, first at 0, constant 20 ms step; container says 150.000000 s, 7 500
  frames, average frame rate 50/1. Frame count of the reel = sum of the windows' frame counts —
  this is the expected total `_publishing` needs (`src/ai_reel_montage/shell/video.py:135`).
- Audio: one continuous AAC stream (7 033 packets, no timestamp discontinuity), one start-up
  packet at the very beginning only. Each window's sound starts on exactly the sample of its
  first video frame: **0.00 ms at all five windows**. Decoded audio 150.016 s — 16 ms longer than
  the video, at the end of the file only.
- The sound is cut as hard as the picture. Sample-to-sample step at the cut against the mean step
  in the 100 ms before it, one-run reel: 118 vs 3, 1 389 vs 13, 1 407 vs 397, 395 vs 17. A step
  that much larger than its surroundings is the shape of a click; whether it is heard in stadium
  noise was not judged (nobody listened).
- One-run: x264 placed an I-frame on the first frame of every window (frames 500, 3 500, 6 500,
  7 000) — by its scene-cut detection, observed on this reel, not forced. In the hybrid the first
  frame of each part is a keyframe by construction.
- Output profile, both: H.264 High, level 4.2, yuv420p, 1080x1920, 50 fps, 6.3 Mb/s; AAC-LC
  48 kHz stereo 128 kb/s; `moov` at the end of the file — the same profile and atom order as
  today's single clip, so S-05 changes nothing that a platform would see differently from S-01's
  clip. Platform acceptance itself was not tested.

### 6. What the one-run route needs (unknown 3, constraint 1)

- **Clip-relative `sendcmd` timestamps and baked frame-0 values do not block it.** With the
  recording opened once per window (`-ss A -t dA -i src -ss B -t dB -i src …`), every input's
  timestamps start at 0 and every chain has its own frame-0 values, so
  `sendcmd_text` (`src/ai_reel_montage/core/camera.py:398`) and the baked values in
  `video_filter` (`src/ai_reel_montage/shell/video.py:171`) are valid per chain unchanged. S-04's
  hand-off ("not possible without reworking both") holds for one *input* spanning several windows,
  not for one *process*.
- **What does have to change:** (a) command targets. `sendcmd_text` writes `scale w …` /
  `crop x …`, which addresses every filter of that class in the graph. In the three-chain graph
  that gave 298 wrong frames of 450, exit 0, empty stderr. With instance names
  (`scale@k0`, `crop@k0` in both the graph and the command file) all 450 frames match the
  per-window route. So `sendcmd_text` gains a target-name argument and `video_filter` an instance
  name. (b) `-vf` becomes `-filter_complex` with one chain per input, `trim=end_frame=N` per
  chain (there is one `-frames:v` for the whole output), a `concat` filter, and N command files
  instead of one. (c) a recording without audio: `[k:a:0]` in the graph is a hard error
  ("matches no streams"), where today's `-map 0:a:0?` is optional
  (`src/ai_reel_montage/shell/video.py:202`) — a second graph shape is needed.
- A single window sent through the one-run graph gives different bytes from today's
  `render_clip` (same frames, different graph and muxing). No test pins a hash (0 hex digests in
  `tests/`), so that breaks nothing, but it means either two render paths or a changed
  single-window output.

### 7. The hybrid's intermediate format (facts for the plan)

- Matroska parts with `pcm_s16le`: join is silent at `-v error` (at `-v warning` it prints
  "Guessed Channel Layout: stereo"), timing exact at 50 fps.
- NUT parts: the join came out with a wrong timeline (9.042 s, average rate 460800/9259 for the
  tiny reel) unless every entry of the concat list carries an explicit `duration`. With explicit
  durations both containers give 450 frames at 50/1 and 9.000 s, and the Matroska result is
  byte-identical to the one without them. **Explicit durations in the list make the timeline
  independent of what the part's container reports.**
- Matroska stores timestamps in milliseconds. 50 fps is exact; a recording at a rate such as
  30000/1001 would not be (**inference**, not measured — only one recording exists here).
- The joined file's video time base is 1/16000 instead of today's 1/12800; frame times are the
  same.

### 8. Tracking read per window (unknown 6)

`read_cost.py`, using `load_ball_track` as the engine does (ijson backend `yajl2_c`, 500 context
frames):

| Set of windows | Per-window reads (s) | Sum | Longest |
| --- | --- | --- | --- |
| A, B, 45:00 | 1.01, 2.71, 6.08 | 9.8 s | 6.1 s |
| five-window reel | 0.24, 1.08, 2.88, 6.25, 12.7 | 23.1 s | 12.7 s |
| five 10 s windows in the last 10 minutes | 12.12, 12.19, 12.49, 12.86, 13.12 | 62.8 s | 13.1 s |

- Each read starts at the top of the file and stops when its window's track is complete
  (`src/ai_reel_montage/shell/tracking.py:132`), so the cost is the window's position in the
  file: about 0.13 s per match minute.
- One pass over all 99 157 records through the engine's own record parser: 13.1 s, peak 55 MB.
  So a single pass serving every window costs at most 13.1 s where N separate reads cost the sum.
- Against rendering: 23.1 s of 220–266 s for the five-window reel (about 10%); in the worst-case
  row the reads (62.8 s) approach the rendering of five 10 s windows (about 75–84 s at the measured 15.0–16.75 s each). **Finding
  for the plan, per `change.md`: it does not dominate the reels this slice is about; it would for
  many short windows late in the match.**

### 9. What can go wrong per window, and what happens today (measured through the CLI)

Today's mapping: `cli._run` returns 2 for `WindowError`/`FramingError` and 1 for
`VideoError`/`TrackingError`/`CameraPathError` (`src/ai_reel_montage/cli.py:172-175`), one line
`error: …` on stderr, nothing written.

| Case | Today | Exit | Time to fail | Whose problem |
| --- | --- | --- | --- | --- |
| Malformed window text (`abc`) | `invalid window 'abc': expected <start>-<end>` | 2 | 0.3 s | that window |
| Reversed or zero-length window | `window is empty or reversed…` | 2 | 0.5 s | that window |
| Window partly or wholly past the end | `window 5940-5970 s is outside the recording (5949.38 s)` | 2 | 0.5 s | that window |
| Tracking file has a skipped/repeated frame at F | `frame 19503: expected frame 19500…` | 1 | read time | **every window whose read reaches F** (finding 11) |
| Tracking file truncated / invalid JSON at byte X | `tracking file is not valid JSON…` | 1 | read time | every window whose read reaches X |
| Window beyond the last tracked frame (file is valid but shorter) | **renders**, `0/0 tracked frames, 100 frames on fallback` | 0 | — | nobody is told |
| Window inside a run without a ball | renders on the fallback (pinned: `test_cli_window_inside_a_run_without_ball_still_renders`) | 0 | — | by design |
| Ball outside the crop (`check_follow` fails) or the smoother does not converge | `CameraPathError` | 1 | — | that window; not reproducible on this recording (the ball stays inside over the whole match, S-04) |
| Damaged stretch of the recording | `ffmpeg reported problems: [libdav1d …]`, no file | 1 | render time | that window (finding 10) |
| Input missing, not a video, output path unusable, tracking file missing, tracking fps ≠ recording fps | error before anything renders | 2 or 1 | < 1 s | **the whole run — no subset can exist** |

Two rows deserve attention:

- **"Beyond tracking coverage" is silent.** With a valid tracking file that ends at frame 20 997,
  the window 18:35–18:37 rendered with exit 0, every frame on the fallback. It prints the same
  summary line as a window inside a run without a ball, which is a pinned, intended behaviour
  (US-01: a partly predicted ball track still yields a reel). The engine cannot tell the two
  apart today.
- **The last four rows of the table are run-level, not window-level.** They hit every window
  identically, so "build the reel from the rest" has no meaning for them.

### 10. A render failure, and why it separates the routes

Simulated on a bounded copy: 30 s of the recording stream-copied to its own file, 300 kB zeroed
in the middle.

- Raw ffmpeg on the damaged stretch: **exit 0, the full 150 frames written**, 490 lines on
  stderr. Without `_run(…, silent=True)` (`src/ai_reel_montage/shell/video.py:59`) a broken
  picture would be published; with it the window fails with `VideoError`, exit 1, no file, the
  neighbouring windows of the same file render normally.
- The same stretch as the middle window of a one-run graph: exit 0, all 450 frames, 490 stderr
  lines — the **whole reel** fails the silent-stderr rule. About half of the lines carry the
  prefix `[vist#1:0/av1 …`, i.e. the index of the input that failed, so the culprit *can* be
  read from the log, but that is the format of this ffmpeg version's log, not a contract.
  Alternatively a decode-only pass finds it: 490 stderr lines on the damaged stretch, 0 on a
  clean one, at about 1 s per 10 s of window (finding 1). Either way the surviving windows are
  encoded a second time.
- With one process per window (copy-join, hybrid) the failed window is simply absent from the
  list that is joined; the others are not rendered again.

### 11. A tracking defect is not a per-window event

Because every read streams from the top of the file and stops early: with a frame missing at
19 500, the window 5:00–5:02 renders; the window on it (6:29–6:31) **and the window after it**
(6:50–6:52) both fail with the same message. A truncated file behaves the same way (1:00–1:02
renders, 6:50–6:52 fails). In a chronological reel a tracking defect therefore removes a
contiguous tail of windows, never one in the middle. The requirement's "one unreadable window"
is met by this (the earlier windows survive and the failed ones are named), but the message will
name several windows for one cause.

### 12. Is any "which technique" question left? (unknown 3)

No. The candidate routes were all built and measured; they are separated by requirement fit
(clean seam: finding 4 vs 5; failure isolation: finding 10; rework: finding 6), not by a
technique nobody here has tried. What measurement cannot settle is of a different kind — hearing
the cut, watching the reel, a platform upload — and none of that is answered by a web search or a
documentation lookup either. So the three-stage route was deliberately not run.

### 13. Order, overlap, duplicates (facts; the policy is the user's)

- Nothing technical stops out-of-order, overlapping or repeated windows: the one-run graph
  rendered the same window twice plus a third overlapping it into 450 frames without complaint,
  and the per-window routes treat every window independently.
- **Two touching windows are not the same picture as one merged window.** 6:10–6:13 + 6:13–6:16
  against 6:10–6:16: 137 of 300 frames differ before encoding. The camera path and the zoom
  baseline are computed per window (constraint 8), so merging touching or overlapping windows
  would change the framing, and keeping them apart shows a camera jump at a cut where the
  footage itself is continuous.
- The frame range is the natural sort key (`FrameRange.start_frame`,
  `src/ai_reel_montage/core/window.py:41`); FR-004 asks for match order.

## Failure behaviour — variants and their consequences

What follows from the measurements, without choosing the product behaviour.

**Stages at which a window can drop out, in order:** parse (0.3 s, no IO) → range check against
the recording (needs the probe, 0.1 s) → tracking read → path and `check_follow` → render. The
first two are known for every window before any rendering starts; the rest are known one window
at a time. `check_follow` stays on the route to every render in all variants (constraint 3).

**"The result must not depend on whether a failed window was attempted before" (constraint 6).**
For the per-window routes this follows from two measured facts: a part's bytes depend only on its
window (finding 2), and the join's bytes depend only on the list of parts (finding 2, joined from
run 2's parts = joined from run 1's). So a reel of windows {1, 2, 4} is the same file whether 3
failed or was never named — provided parts live in a temporary directory that is always removed
and the list is sorted by frame range (**inference** from those two facts; the subset case
itself was not run twice). For one-run it holds trivially: the failed window is not in the graph.

**V1 — what counts as "unreadable" (drop and continue) and what refuses the whole run.**

| Variant | Consequence |
| --- | --- |
| a. Everything window-level drops: typo, out of range, tracking defect, camera-path error, render failure | Literal reading of the NFR. A typo in one of five windows costs a 3–4 minute render of a reel that lacks a moment the user wanted; the message is the only sign. |
| b. Input mistakes (malformed, reversed, out of range) refuse the run before anything renders; data and render failures drop | The mistakes are known in under a second and the user fixes them at no cost; "unreadable" then means "the material could not be read", which is what the NFR's wording ("unreadable input window") most plainly describes. A window past the end of the recording falls on the "refuse" side although it could be argued either way. |
| c. As (b), but out of range drops and only malformed text refuses | Splits the cases by "could not be understood" against "understood but not available". |

**V2 — exit code and message when a reel was built from a subset.**

| Variant | Consequence |
| --- | --- |
| a. Exit 0, the reel written, one stderr line per dropped window naming it and the reason | A script or S-06's harness sees success; a missing window is only visible to someone reading stderr. |
| b. A distinct non-zero code (for example 3), the reel written, same stderr lines | A caller can tell "complete", "partial" and "nothing" apart without parsing text; a caller that treats any non-zero as failure will discard a usable reel. Codes 1 and 2 are taken (`src/ai_reel_montage/cli.py:172-175`). |
| c. Exit 0 by default with a `--strict` switch that turns any dropped window into a failure with no file | Two behaviours to test and document. |

In every variant the success line on stdout has to say which windows the reel holds, in order,
and the reel's expected frame total is the sum over the surviving windows only.

**V3 — every window fails.** The requirement forbids an *empty* result; no file is the only
outcome that honours it. What remains open:

| Question | Variants and consequence |
| --- | --- |
| Exit code | One code for "nothing produced" whatever the causes — or 2 when every failure was an input mistake and 1 otherwise, mirroring today's split. The second keeps the single-window behaviour unchanged as the N = 1 case. |
| An output file that already exists from an earlier run | Today a failed render leaves it untouched (`_publishing`, pinned by `test_failed_render_leaves_existing_output_untouched`). Kept: nothing of the user's is destroyed, but a stale reel sits at the output path after a failed run. Removed: the path never holds a reel that does not match the last run, at the price of deleting a file on failure. |

**V4 — a window with no tracked ball at all.** Today it renders on the fallback and is not a
failure; that is pinned for a run without a ball. The measured gap is that a window *beyond the
tracking file's coverage* looks the same (finding 9). Variants: leave it (silent blind window in
a reel); say so in the message without dropping the window; treat "0 tracked frames" as
unreadable and drop it (changes the pinned test's meaning for runs without a ball, unless the two
cases are told apart by whether the tracking file reaches the window — a fact the reader has and
does not report today).

**V5 — order, overlap, duplicates, count** (finding 13).

| Question | Variants and consequence |
| --- | --- |
| Order typed ≠ match order | Sort silently (FR-004 read as "the reel is in match order"); or refuse and ask for match order. Sorting makes the output independent of the order typed, which also serves determinism. |
| Overlapping or repeated windows | Accept as given (footage repeats in the reel); refuse; or merge — merging changes the framing of both (137 of 300 frames differed for touching windows). |
| Touching windows | Accept as two (a cut with a camera jump on continuous footage); or merge (same caveat). |
| Fewer than 3 or more than 5 | The PRD says 3–5; nothing technical limits it (one-run memory grows 0.22 GB per window, the per-window routes do not grow). A subset reel can end up with 1 or 2 windows anyway, so a lower bound on the *input* does not bound the *output*. Today's single-window call is N = 1. |

## Recommendation

**Assemble by the hybrid route**: for each window, in frame order, run the existing per-window
sequence and `render_clip` into a part in a temporary directory, with the part's audio kept as
PCM; join the surviving parts with the concat demuxer (video stream copy, one AAC encode, explicit
per-entry durations); publish through `_publishing` with the expected frame total = the sum of
the surviving windows' frames.

Why this one:

- It is the only measured route with **both** a clean seam (finding 5: 0.00 ms audio offset at
  every window, constant frame step) **and** natural isolation of render failures (finding 10:
  a failed window is absent from the list, nothing else is rendered again). S-05's defining
  requirement is the second.
- It keeps constraint 2 as it stands: every window still goes through `render_clip` with its
  atomic publish, frame count check and silent-stderr rule; `sendcmd_text`, `video_filter` and
  the pure core are untouched.
- Cost is the same as the alternatives within noise, +5 s for the join (finding 2); memory does
  not grow with the number of windows.
- Byte identity was measured for the parts, for the join, and for the join built from a second
  set of parts.

What the plan has to handle on this route (facts, not design):

- `render_clip` produces MP4 + AAC today; the part needs PCM audio and a container that carries
  it (Matroska measured; NUT only with explicit durations; finding 7). Whether a single window
  also goes through part + join (one path, different bytes from today's clip, no pinned hash) or
  keeps the direct render (two paths) is a plan choice.
- The join must run under the same silent-stderr rule, at `-v error` (finding 7).
- Parts in a temporary directory that is always removed; the concat list is a second temporary
  file with paths that need the same care as the command file's
  (`src/ai_reel_montage/shell/video.py:233`).
- `_publishing` currently counts frames against one `n_frames`; for the reel it is the sum
  (finding 5).
- F5: the per-window sequence in `cli._follow` (`src/ai_reel_montage/cli.py:100`) moves to a
  shell-level function returning a result per window (rendered part, or the reason it dropped);
  `cli.py` only sorts out exit code and text.
- Tests: at least one three-window case (decision 1), a determinism test on the joined file, a
  seam test (frame total, constant frame step, audio offset — `seam.py` shows what is cheap to
  assert), and a dropped-window case. Cheap, deterministic ways to make a window unreadable that
  were exercised here: a window past the end of the recording (0.5 s), a small tracking file
  with one record removed, and a bounded stream-copy of the recording with a zeroed stretch for
  the render failure.

## Rejected routes

| Route | Why not |
| --- | --- |
| **copy-join of today's MP4/AAC parts** | Audio hole of about 30 ms at every seam and 27–32 ms of added lip-sync error per seam (117.65 ms after four), audio 144 ms longer than video; the defect is invisible to the engine's stderr rule at `-v error` (finding 4). Decision 2 says audio stays as in the recording — this route alters it. |
| **Re-encode the finished parts through the `concat` filter** | A second generation of the picture for nothing, a second full encode in time (10.83 s per 9 s), and a broken frame cadence (22500/451 fps) (finding 3). |
| **one-run (one ffmpeg process, one input per window)** | Seam as clean as the hybrid and no intermediate files, but a render failure in one window fails the reel and attributing it needs log parsing or a second pass, after which the survivors are encoded again (finding 10); needs instance-named `sendcmd` targets whose absence fails silently with wrong frames (finding 6), a second graph for a recording without audio, N command files, and memory that grows per window. It remains the fallback if intermediate files turn out to be unwanted. |
| **One input spanning several windows** | Not measured: constraint 1 stands for it (absolute timestamps, frame-0 values per window) and it would decode everything between the windows, against constraint 5's spirit. |
| **Changing `load_ball_track` to one pass for all windows, now** | Reads are about 10% of the reels in scope (finding 8); `change.md` asks not to change it a priori. Recorded as a known lever worth at most the sum-minus-longest (10.4 s on the five-window reel, 49.7 s in the worst case measured). |

## Left to the user (product decisions — none taken here)

1. **V1** — which window-level problems drop the window and which refuse the run (in
   particular: a typo, and a window past the end of the recording).
2. **V2** — exit code of a run that produced a reel from a subset: 0 with a message, a distinct
   code, or a strict switch.
3. **V3** — exit code when every window fails, and whether an existing output file is left or
   removed.
4. **V4** — a window with no tracked ball because the tracking file does not reach it: silent,
   named in the message, or dropped.
5. **V5** — out-of-order (sort or refuse), overlapping/repeated/touching windows (accept, refuse
   or merge), and whether the 3–5 count is enforced on the input.
6. **Listening** — the hard audio cut at each seam (finding 5) has the waveform shape of a click
   and was not listened to. Under decision 2 it is reported, not treated; if it is heard in
   S-06's viewing, that is where a rule would come from.

## Code References

- `src/ai_reel_montage/cli.py:94` — a second `--window` is a usage error today.
- `src/ai_reel_montage/cli.py:100-131` — `_follow`: the per-window sequence F5 asks to move.
- `src/ai_reel_montage/cli.py:155-179` — `_run`: order of checks and the exit-code mapping.
- `src/ai_reel_montage/shell/video.py:49-61` — `_run(silent=True)`: stderr on exit 0 is a failure.
- `src/ai_reel_montage/shell/video.py:135-163` — `_publishing`: partial file, frame count, rename.
- `src/ai_reel_montage/shell/video.py:171-179` — `video_filter`: frame-0 values baked in.
- `src/ai_reel_montage/shell/video.py:182-230` — `_render_command`: `-ss` before `-i`, `0:a:0?`, AAC, MP4.
- `src/ai_reel_montage/shell/video.py:233-248` — `_command_file`: the temporary `sendcmd` file.
- `src/ai_reel_montage/core/camera.py:398-429` — `sendcmd_text`: clip-relative times, class-name targets.
- `src/ai_reel_montage/shell/tracking.py:132-172` — `read_ball_track`: one pass, stops early.
- `src/ai_reel_montage/core/window.py:41-45`, `:90-101` — `FrameRange`, `to_frame_range` validation.
- `tests/integration/test_cli_e2e.py:51-60` — the pinned "window without a ball still renders".
- `tests/integration/test_video.py:142` — the pinned "failed render leaves existing output untouched".

## Architecture Insights

- The per-window unit (`render_clip` with its publish guarantees) is already the right grain for
  failure isolation; assembly is a list operation on finished parts.
- ffmpeg's exit code is not a signal anywhere in this pipeline: a damaged input, a mistargeted
  `sendcmd` and a drifting copy-join all exit 0. The first is caught by stderr, the other two by
  nothing but a measurement of the output — which is why the reel needs its own checks (frame
  total, and what a seam test asserts), not only the parts' checks.
- Failures divide into run-level and window-level before they divide by exception type; today's
  exception classes do not carry that distinction.

## Historical Context (from prior changes)

- `context/archive/2026-12-03-adaptive-zoom/change.md` ("For S-05") — S-04's hand-off that one
  ffmpeg run over several windows needs both the timestamps and the frame-0 values reworked.
  Verdict now: **partial** — true for one input spanning windows, not for one process with one
  input per window (finding 6).
- `context/foundation/roadmap.md` S-05, bullet F6 — describes the per-frame crop expression and
  its 100 000-character limit. Verdict: **superseded** by S-04's `sendcmd` route, as `change.md`
  already says; the roadmap bullet is still to be amended (not done here).
- `context/archive/2026-11-21-ball-following-crop/follow-ups/review-fixes.md` F4, F5 — still
  live: `check_follow` on the route to every render; the sequence out of `cli.py`.
- `context/archive/2026-11-21-first-playable-clip/research.md` — the single-clip profile and the
  `-ss` before `-i` trim that every route here relies on.

## Related Research

- `context/archive/2026-12-03-adaptive-zoom/research.md` and `research/knowledge-base.md` —
  `sendcmd`, `-ss` and PTS rebasing.
- `context/archive/2026-11-25-smooth-camera-path/research.md` — the track's context frames, which
  set where each tracking read stops.

## Open Questions

- The six items under "Left to the user".
- Platform acceptance of the reel was not tested; the reel's stream profile and atom order equal
  today's single clip (finding 5), which is the only evidence offered.
- A recording at a non-integer frame rate through Matroska parts (finding 7) — no such recording
  exists in the project; explicit durations in the concat list are the measured mitigation for
  the timeline, the per-frame timestamps were not checked.
- Whether x264's I-frame at each seam in the one-run route is guaranteed — only relevant if that
  route is taken.
