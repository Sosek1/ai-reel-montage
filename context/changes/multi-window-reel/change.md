---
change_id: multi-window-reel
title: Multi-window reel
status: plan_reviewed
created: 2026-12-12
updated: 2026-12-13
archived_at: null
---

## Product change, 2026-12-13 — the engine does not join

- **Decision (product owner, 2026-12-13):** N windows give N separate 9:16 clips in an output directory plus a manifest; joining is montage work done downstream (animated transitions, an external tool or another agent). The original "one joined reel" was called an error on the product side. Roadmap v6 (S-05, "Revised 2026-12-13") and PRD v2 (FR-006 withdrawn; FR-004, FR-007, FR-008, US-01 rewritten) carry it, commit `209e40a`.
- **State of this change:** implemented in five phases and reviewed in the old shape (code at `bf58aa9`). The plan was amended on 2026-12-13 with **Phase 6** (names, engine-owned files and the manifest as pure functions, `/10x-tdd`) **Phase 7** (the output directory's two file operations, additive, `/10x-implement`) and **Phase 8** (one clip per window into a directory, the join removed, `/10x-implement`). Those three phases are pending; after them a short implementation review, then the archive. The amendment was reviewed on 2026-12-13 (`reviews/plan-review-amendment.md`: REVISE, 0 critical / 6 warnings / 4 observations; triaged with the owner the same day, all ten fixed in the plan, which is where Phase 7 was split off and the flip became Phase 8; the first review, `reviews/plan-review.md`, covers Phases 1-5 and is unchanged). `status` was `impl_reviewed` (the old shape) and is `plan_reviewed` again since that review, so that `/10x-tdd` and `/10x-implement` advance it for Phases 6-8 — read the plan's Progress, not this field, for what is left.
- **Settled with the amendment:** `--output` is a directory and files are named `NN_<start>-<end>.mp4` with the number counted among the windows asked; a JSON manifest beside the clips; clips trimmed exactly to the window, no spare frames (Open Roadmap Question 9, closed); clips carry the match's sound (Question 10, closed); V1-V4 stand; fixed in place in this slice.
- **Superseded below:** the Outcome line, "FR-006", `## Problem`'s "one file", constraint 2's "final file", constraint 6's "final reel file ... whatever joins the parts", constraint 7 (audio is no longer open), and Unknowns 1-3 (assembly, the seam, the technique). They are kept as the record of what the slice was opened for.
- **The change id is historical:** the slice no longer produces a reel; the folder and the commits keep the name.

## Notes

- **Outcome:** the user names 3–5 windows and gets one chronological, hard-cut, vertical (9:16) reel that is byte-identical on re-runs and survives one unreadable window (the reel is built from the rest, plus a message naming the one that dropped out — never an empty result).
- **Roadmap ref:** S-05 (`context/foundation/roadmap.md`), milestone `first-watchable-reel` (M-1). **Prerequisites:** S-02 (done); the evaluation windows are named. **Parallel with:** S-03, S-04 (both done and archived). **Unblocks:** S-06 (`evaluation-set-verdict`).
- **PRD refs:** FR-004 (chronological order by match time), FR-006 (hard cuts into one continuous video), FR-007 (one vertical file, duration follows the material), US-01 (acceptance criteria: single 9:16 file with no bars; every named window present, trimmed to its boundaries, in match-time order; play in frame throughout; same inputs give the same output; a partly predicted ball track still yields a reel). Non-functional: one unreadable window yields a reel from the remaining windows plus a message naming it, never an empty result.

## Problem

The engine renders **one window per invocation**: the CLI accepts a single `--window` (a second one is a usage error, `cli.main`) and writes one clip. The product is a reel of 3–5 windows. This is the first slice that touches assembly. Everything inside a clip (path, zoom, render route) is finished and stays as it is; what is missing is everything around it: taking several windows, producing one file from them, in match order, deterministically, and not dying when one window cannot be read.

## State of the engine as read from the code on 2026-12-12 (supersedes the roadmap's F6 wording)

The roadmap's carried item F6 (from the S-02 review) describes a world that no longer exists: a per-frame `crop` expression costing ~9.6 characters per frame, a 100 000-character limit, and the question whether to move to `sendcmd`. S-04 removed that route. What is there now:

- `shell/video.py`: one `ffmpeg` call per `render_clip`, filter `sendcmd=f=<file>,scale=<w0>:<h0>,crop=1080:1920:<x0>:<y0>:exact=1,setsar=1` — i.e. `sendcmd` retargets `scale` and `crop` per frame and the output is a fixed 1080x1920. The command file is a **temporary file** (`_command_file`), written from `core.camera.sendcmd_text`, so no argument-length limit applies and the size-in-characters guard no longer exists. The earlier hindrances F6 listed (self-contained `crop_filter` string, a second temp file next to `_publishing`, the character guard) are gone or resolved in S-04.
- The question for S-05 is therefore **not** "expression vs `sendcmd`". It is what the *present* design implies for several windows (see the constraints below).
- Render is single-threaded and bit-exact (`-threads 1 -bitexact`, libx264 `veryfast`, crf 20, yuv420p, AAC 128k, MP4); `_publishing` renders to `<output>.partial`, counts frames with ffprobe and only then renames over the output. It protects the input from being the output or its partial file.
- `core/camera.py` and `core/zoom.py` stay pure; `ref_height` is a constant of the recording, not of the clip, so two windows cut from the same match get comparable widths (S-04 impl-review).

## Constraints (facts handed over, not solutions)

1. **`sendcmd` timestamps are clip-relative** (frame `n` at `floor(n·10⁶/fps)` µs from the start of the clip, set up this way by S-04 because `-ss` input seek rebases PTS to 0), and **frame 0's scale/crop values are baked into the filter chain** as well as repeated in the command file. S-04's hand-off: one ffmpeg run spanning several windows is not possible without reworking both. This is recorded as a constraint, not a decision — which assembly route to take is for research and the plan, and the plan should choose it knowingly.
2. **Per-window work is already one `render_clip` call**, which is already atomic, frame-count-checked, and silent-on-stderr-only. Whatever is built around it has to keep these guarantees for the final file, not only for the parts.
3. **F5 is still live and `cli._follow` has grown** (S-02 review, F5; confirmed by S-04): the sequence read → path → geometry → check → verdict lives in `cli._follow`, which now also owns the scale geometry and the width summary. It runs once per window in this slice, so it belongs in a shell-level function that returns a result which `cli.py` only formats. `FollowCheck.passed` already holds the pass rule. **`check_follow` must stay on the route to every render** (S-02 review F4; the right edge is enforced there and nowhere else).
4. **The 398 MB tracking file must not be loaded whole.** `load_ball_track` streams with `ijson` per window; running it several times per reel is a cost the slice must account for, not avoid by loading everything.
5. **No ffmpeg over the 99-minute source without a window.** Every call is bounded by a window.
6. **Determinism:** same inputs give byte-identical output (FR / US-01 acceptance). Applies to the final reel file, including whatever joins the parts; no wall clock, no unseeded randomness, no ordering that depends on dict/set iteration. The result must also not depend on whether a failed window was ever attempted before.
7. **Audio:** the source has an Opus audio stream, and `render_clip` maps it (`0:a:0?`) and encodes AAC. Whether the reel carries sound, and how audio behaves at a hard cut, is not something the PRD states; it is an open question, not an assumption.
8. **The zoom rule is cut-dependent** (S-04 plan-review: per-clip percentile of the operator's framing). A window cut shorter or longer gets a different zoom baseline. S-05 feeds human-named windows into it; this was accepted in S-04 and is handed here as a known property, not reopened.

## Failure behaviour — what the requirement says and what it leaves open

Stated: a single unreadable window yields a reel from the remaining windows plus a message naming the window that failed; never an empty result. Open (for research/plan to decide with the user, none decided here):

- What counts as "unreadable": a malformed window (`WindowError`), a window beyond the recording's end, a tracking read failure, a `CameraPathError` from `check_follow` (ball outside the crop), a render failure (`VideoError`). Today the CLI maps these to exit codes 2 and 1 for one window.
- What the exit code and message are when a reel was produced from a subset, and what they are when **every** window fails (no file written; the requirement forbids an *empty* result, it does not say what a fully failed run returns).
- Whether two windows that overlap, touch, or repeat, and windows given out of order, are accepted, sorted or refused (FR-004: "ordered by match time"; the CLI hands windows over in the order typed).

## Scope

**In:** several `--window` values on one invocation; ordering by match time; one output file of the joined windows with hard cuts; determinism of that file; the per-window failure isolation and the message naming the dropped window; moving the per-window sequence out of `cli.py` (F5); tests, including a determinism test on the joined file and a test where one window is deliberately unreadable and the rest survive.

**Out:** the camera path and zoom (S-03/S-04, done); the watchability verdict (S-06); transitions other than hard cuts, music, text overlays, slow-motion (PRD non-goals / parked); reordering for drama (parked); automatic moment-finding; rejecting implausible ball jumps (Open Roadmap Question 6); reducing the corner tremor (Open Roadmap Question 8, belongs to S-06's viewing). No technique or architecture is proposed here.

## Unknowns for `/10x-research`

Per the project's research rule, the first two are measured on the real recording (bounded windows, never the whole match); only a "which technique" question would need the web-then-knowledge-base route.

1. **Does assembly reproduce byte-identical output, and how much does it cost?** Both candidate shapes are unevaluated: one that renders each window to its own file and then joins them, and one that avoids a second encode. Measure on the evaluation windows: wall-clock for the whole reel against the minutes-scale guardrail, whether a re-run gives identical bytes (including the container's timestamps and whatever the join does to them), and whether a join is lossless or re-encodes (and with what effect on the cut frames).
2. **What does a hard cut between two separately rendered windows do at the seam** — frame count at the boundary, audio/video length mismatch, timestamps continuity, and whether a player on the mainstream short-form platforms accepts the result (NFR: plays without re-encoding). The frame-count check of `_publishing` needs a defined expected total for the reel.
3. **Which "which technique" choice is open**, if any, after (1) and (2) are measured — to be decided by research from the numbers, not assumed. If the one-run route turns out to be unreachable without reworking the clip-relative timestamps and the baked frame-0 values (constraint 1), research should say what that rework would touch and cost in `core/camera.py`, `sendcmd_text` and `video_filter`.
4. **Audio:** does the reel carry the match's sound, what happens at a hard cut (a click, a gap, a length drift between the audio and video of each part), and is silence acceptable? Owner: user for the product decision; research for what is measurable.
5. **The evaluation set has two windows, not 3–5.** The roadmap names 06:10–07:10 and 18:35–19:35 (frames 18 500–21 500 and 55 750–58 750), both 60 s. The requirement and US-01 say 3–5, and the S-06 reel is judged from the named windows. Is a third window (the roadmap suggests one crossing a stretch without a ball, e.g. 6:02–6:12) added for this slice's tests, and are tests done on the full 60 s windows or on shortened cuts (S-04's review noted that S-05 will feed shorter windows)? Owner: user.
6. **Cost of reading the tracking file once per window** (streaming `ijson`, 398 MB): measure it for 3–5 windows; if it dominates the reel's time, that is a finding for the plan, not an a-priori reason to change `load_ball_track`.

## References

- `context/foundation/roadmap.md` (S-05 entry, `## Evaluation set`, Open Roadmap Questions 6 and 8), `context/foundation/prd.md` (US-01, FR-004, FR-006, FR-007, NFRs).
- `context/archive/2026-12-03-adaptive-zoom/change.md` ("For S-05" bullet, F6 hand-off), `.../reviews/impl-review.md`, `.../plan.md` (clip-relative `sendcmd`), `.../research/knowledge-base.md` (`-ss` and PTS rebasing).
- `context/archive/2026-11-21-ball-following-crop/follow-ups/review-fixes.md` (F4, F5, and F6 as it was written — now outdated, see above).
- Code read for this description: `src/ai_reel_montage/shell/video.py`, `src/ai_reel_montage/cli.py`, `src/ai_reel_montage/core/camera.py` (`sendcmd_text`).
- Roadmap hygiene (not done here, left for the next step to decide): the S-05 entry's F6 bullet should be amended once research has the facts; this change.md is the corrected statement.
