# Multi-window Reel (S-05) — Plan Brief (amended 2026-12-13: clips and a manifest, no joining)

> Full plan: `context/changes/multi-window-reel/plan.md`
> Research: `context/changes/multi-window-reel/research.md`

## Amended 2026-12-13 — read this first

**The engine no longer joins.** Product owner's decision (roadmap v6, PRD v2): N windows give **N
separate 9:16 clips in an output directory plus `manifest.json`**; joining with transitions is
montage work done downstream. S-05 was built and reviewed as "several windows -> one joined reel"
(code at `bf58aa9`); everything below this section describes that as-built shape and is kept as
history. Three more phases, 6, 7 and 8, remove the join. What stays: match order, the per-window
sequence in the shell, per-window failure isolation, the exit codes, byte identity.

**The command line's contract changes — this is a break, on purpose:**

- `--output` names a **directory** for every count of windows, one included. `--output clip.mp4`
  is refused (exit 2) instead of creating a directory with that name.
- The result is files the engine names — `01_06m10s-07m10s.mp4`, `02_18m35s-19m35s.mp4` — and
  `manifest.json`. Callers read the manifest, not a file they named.
- One directory holds one run: the engine's own files in it are replaced by every run that passes
  the pre-check, also by one that then loses every window. Other files are never touched.

| Decision | Choice | Why (1 sentence) | Source |
| --- | --- | --- | --- |
| Output | `--output` is a directory; clip = number in match order + window time; the number counts among windows asked | Order is readable from the listing and a dropped window does not rename the others | Plan (user) |
| Manifest | JSON beside the clips: clips with windows and lengths in match order, rejected windows with reasons | The montage step needs to know what exists and what is missing without parsing stderr | Plan (user) |
| Spare frames for transitions | None; clips trimmed exactly to the window | A caller who wants a margin names a wider window (Question 9 closed) | Plan (user) |
| Sound | Clips carry the match audio | Kept as it is; silence is the montage step's choice (Question 10 closed) | Plan (user) |
| Failure policy | V1-V4 stand: bad input refuses the run (2), a failure mid-run costs its window, all lost is 1 | Nothing in the product change touches it | Plan (user) |
| Where it is fixed | In S-05, then a short review and archive | No new slice for a removal | Plan (user) |
| Phases | Three (6 pure/TDD, 7 the two file operations, 8 the flip — both `/10x-implement`), not the one asked for; the third came from the amendment's review, so the deleting code lands alone | The project's own rule splits a phase where numbers end and files begin; phase 6 is additive and green alone | Plan |
| Stale files | A run first removes the engine's own files (clip-shaped names, the manifest, their `.partial`) and nothing else; a `manifest.json` the engine did not write refuses the run (exit 2) instead of being removed | The directory then never mixes two runs and never contradicts its manifest | Plan, confirmed by the owner 2026-12-13 |
| Manifest when every window drops | Written, with no clips and every window rejected; exit 1 | "Rejected and why" is most needed there; one rule; and it marks the run complete | Plan, confirmed by the owner 2026-12-13 |
| Completeness | Manifest removed first, written last | A killed run leaves clips without a manifest, which reads as "incomplete" | Plan |
| `--output x.mp4` or an existing file | Exit 2 | The old call must fail loudly, not create a directory called `x.mp4` | Plan, confirmed by the owner 2026-12-13 |
| Time in the name | From the frames the clip holds; total minutes, no hour field (`75m30s`); off-second boundaries as `10m04s780` | Two spellings of a window give one name; football counts minutes | Plan, confirmed by the owner 2026-12-13 |
| Manifest numbers | Integers only: frames and milliseconds | No float is ever formatted, so the bytes cannot vary | Plan |
| Manifest messages | Never tool output or a path; a render failure, and any failure wrapping a tool's or library's error (an unreadable tracking file), gets a fixed sentence | ffmpeg's text holds temporary file names and would break byte identity | Plan |
| Repeated windows | Exact ties ordered by the typed text | Otherwise the manifest would depend on the order typed | Plan |
| Render | Straight to MP4/AAC; `render_part` is `render_clip` again | The clip is the deliverable; profile recovered from `cf80f01^` | Plan |

| Phase | Route | What it delivers | Key risk |
| --- | --- | --- | --- |
| 6. Names, engine-owned files, manifest as pure functions | `/10x-tdd` | `clip_name`, `is_engine_file`, `build_manifest`, `manifest_text`, order independent of typing — additive, the reel still works | The ownership predicate is what a delete relies on: too wide and it removes a user's file |
| 7. The output directory's two file operations | `/10x-implement` | `clear_engine_files`, `foreign_manifest`, `write_manifest` with their tests in a temporary directory — additive, the reel still works | Deleting files: links, non-files, a removal that fails, somebody else's `manifest.json`, the recording under an engine name |
| 8. One clip per window into a directory; the join removed | `/10x-implement` | Direct MP4/AAC clips, the run over a directory, the manifest on disk, the CLI contract, tests moved off the join, README | The clear must stay the first step of the run: every refusal (exit 2) and a failed probe leave the directory as it was |

**Manifest (schema 1), in short:** `schema_version`, `source` (file name, size, fps as
`num`/`den`, frames), `tracking_file`, `windows_asked`, `clips[]` (`number`, `file`, `window`
with the text typed plus frames and milliseconds, `frames`, `duration_ms`, `fps`, `width`,
`height`, `tracking_reached`, `follow` counts and crop widths) and `rejected[]` (`number`,
`window`, `reason` as `tracking_read` / `camera_path` / `render`, `message`). Full contract with
an example: plan, Phase 6, change 4.

**What goes:** `join_parts`, `concat_list_text`, the temporary parts directory, `ReelJoinError`,
`_SAFE_DIRECTORY`, the Matroska/PCM intermediate, `tests/unit/test_reel_parts.py`, the join and
seam tests. **Cost:** the join's run, the second frame-count pass over the reel (about 35 s of the
299 s evaluation run) and the intermediates in RAM all disappear; predicted about 260 s for the
two evaluation windows, to be hand-timed (8.22).

**Open risks of the amendment:** a failed re-run into a directory removes the previous run's
clips (that is the price of "never contradicts"); the clips each start with an AAC start-up
packet, so a downstream stream-copy join would reintroduce the measured ~30 ms hole per seam —
the README says to decode them; the manifest does not say whether a clip has audio, because the
engine does not probe for it; manual rows 5.13-5.16 are superseded by 8.19-8.22 and were never
ticked.

**Done when:** three windows typed in any order give `01_`, `02_`, `03_` clips plus a manifest,
byte-identical on a re-run; a clip is the same bytes whether rendered alone or among others; a
dropped window costs only its own file and is named in the manifest; and the user has watched the
two evaluation clips and read their manifest.

---

_Everything below describes S-05 as built and reviewed before the amendment._

## What & Why

The product is a reel of 3-5 moments; the engine renders one window per invocation. S-05 is the
first slice that touches assembly: several `--window` values on one call, joined in match order
into one vertical 9:16 file with hard cuts, byte-identical on a re-run, and surviving a window it
cannot read — the reel is built from the rest and the dropped window is named, never an empty
result. It unblocks S-06, where the whole reel is finally judged by eye.

## Starting Point

`cli.main` rejects a second `--window` and `_run` renders exactly one clip. Everything inside a
window is finished and stays as it is: the smoothed path, the adaptive zoom, and one ffmpeg run per
window with a `sendcmd`-driven `scale` + fixed 1080x1920 `crop`, rendered to a `.partial` file whose
frame count is checked before it is renamed into place, under a rule that treats anything on
ffmpeg's stderr as a failed render even on exit 0. What is missing is everything around a window —
and the per-window sequence still sits in `cli._follow`, which is F5 from the S-02 review, carried
since.

## Desired End State

One command with three windows typed in any order writes one reel holding them in match time order,
hard-cut, with the match audio continuous across every seam. A second run gives the same bytes. When
one window cannot be read or rendered, the other two still become a reel: stdout names the windows
it holds, stderr names the one that dropped and why, exit status 0.

## Key Decisions Made

| Decision | Choice | Why (1 sentence) | Source |
| --- | --- | --- | --- |
| Assembly route | Hybrid: per-window part with PCM audio, concat demuxer with video copied and one AAC encode | The only measured route with both a clean seam and per-window isolation of render failures, at +5 s | Research |
| Copy-join of today's MP4 parts | Rejected | A ~30 ms hole in the sound at every seam and 27-32 ms of lip-sync drift per seam, invisible to the engine's stderr rule | Research |
| One ffmpeg process for the whole reel | Rejected (kept as fallback) | A render failure in one window fails the whole reel and attributing it needs log parsing | Research |
| Evaluation set | Stays at two windows; tests get a third short one | With two windows, dropping one leaves a reel with no seam, so the test would not exercise what it is for | User, before research |
| Audio | Untouched, as in the recording | No audio rules designed up front; whether the hard cut is audible belongs to S-06's viewing | User, before research |
| V1 — what refuses the run | Malformed, reversed and out-of-range windows refuse the whole run before anything renders; tracking, camera-path and render failures drop their own window | Input mistakes are known in under a second and cost nothing to fix, instead of a 3-4 minute render of a reel missing a moment | Plan |
| V2 — reel from a subset | Exit 0, one stderr line per dropped window, stdout names the kept windows in order and the kept count against the asked count (`2 of 3 windows`) | The NFR asks for a reel plus a message, not a failure; exit 0 alone cannot tell a complete reel from a subset, so the count carries that for a caller | Plan, count added at plan review |
| V3 — every window dropped | No file, existing output untouched, exit 1 (an input mistake has already exited 2 at the pre-check) | Keeps today's split and the single-window behaviour as the N=1 case, with no third exit code | Plan |
| V4 — tracking does not reach a window | Keep the window, say so in the summary | Closes the one measured silent gap without disturbing the pinned behaviour for a run without a ball | Plan |
| V5 — order, overlap, count | Sort by frame range; accept overlapping, touching and repeated windows; do not enforce 3-5 | Sorting serves FR-004 and determinism at once; merging would change the framing of both windows (137 of 300 frames differ) | Plan |
| N = 1 | Takes the same part + join route | One code path and one set of guarantees; the output bytes change but no test pins a hash and the stream profile is unchanged | Plan |

## Scope

**In scope:** several `--window` values on one invocation; ordering by match time; one joined output
file with hard cuts; byte identity of that file; per-window failure isolation and the message naming
what dropped; moving the per-window sequence out of `cli.py` (F5); tests including a three-window
case, determinism of the join, seam assertions and a deliberately unreadable window.

**Out of scope:** the camera path and zoom (done); the watchability verdict (S-06); transitions
other than hard cuts, music, text, slow-motion; reordering for drama; automatic moment-finding;
merging overlapping windows; enforcing the 3-5 count; changing `load_ball_track` to a single pass.

## Architecture / Approach

Per window, in match order: read the track, build the path, derive the geometry, run `check_follow`,
render a part into a temporary directory (named by position in the sorted list, `part-000.mkv`, …) — Matroska with `pcm_s16le` audio, the video encoded
exactly as today. Then one concat-demuxer pass over the surviving parts: video stream copied,
audio encoded to AAC once, explicit per-entry durations taken from the engine's own frame counts,
published through the existing atomic publish against the summed frame total. The sequence that
produces a part moves from `cli._follow` into a shell function returning, per window, either a part
or a typed reason it dropped; `cli.py` is left with parsing, exit codes and text. The run-level /
window-level split and the ordering live in `core/` as pure logic.

## Phases at a Glance

| Phase | Route | What it delivers | Key risk |
| --- | --- | --- | --- |
| 1. Core: order, frame total, drop decision | `/10x-tdd` | Deterministic match-time ordering, the reel's expected frame count, the run-level/window-level split as pure logic | Thin phase; the real risk is leaving a reason unclassified |
| 2. Shell: part format and concat join | `/10x-tdd` | Parts with PCM audio, a concat list with explicit durations, a join under the silent-stderr rule — all added *beside* `render_clip`, so the phase is green on its own | The join is silent at `-v error` when it damages the sound — PCM in the part is what prevents it |
| 3. F5: sequence out of the CLI, reel orchestrated | `/10x-implement` | One window to one result, the reel built from survivors, the temporary directory always removed; `render_clip` retires and its tests follow the part and the join | `check_follow` must stay on the route to every render (S-02 F4) — pinned here by a named test, not by a claim |
| 4. CLI contract: windows, exit codes, messages | `/10x-tdd` | Several `--window`, the settled failure policy, the tracking-coverage statement | The pinned "window without a ball still renders" must keep its meaning |
| 5. Real material: three windows, determinism, seam | `/10x-implement` | Integration tests on the recording — including the subset reel's byte identity — and a README that names the reel | Only here can a wrong seam or a non-reproducible join actually show |

**Prerequisites:** S-02 done (it is); the evaluation windows named (they are); ffmpeg and the
recording under `transfer-*/` for the integration tier.
**Estimated effort:** ~5 sessions, one per phase; Phase 5 is the slowest in wall-clock because it
renders real windows.

## Open Risks & Assumptions

- The subset reel's byte identity is an inference from two measured facts (a part's bytes depend
  only on its window; the join's bytes depend only on the list of parts) — the subset case itself
  was not run twice. Phase 5 criterion 5.10 turns it into a test: the two-window reel that falls out
  of a three-window run is compared byte for byte with the reel of those two windows named alone.
- A tracking defect removes a contiguous tail of windows, not one in the middle, because every read
  streams from the top of the file. The requirement is still met, but one cause will name several
  windows in the message — Phase 5 asserts the tail rather than pretending it is one window, and the
  single-window drop is tested through a render failure instead.
- Nobody has listened to a seam. The sound is hard-cut like the picture and the waveform step at the
  cut has the shape of a click; whether it is heard in stadium noise is for S-06.
- Platform acceptance was not tested. The reel's stream profile and atom order equal today's single
  clip, which is the only evidence offered.
- Matroska stores timestamps in milliseconds; 50 fps is exact, a rate like 30000/1001 would not be.
  Only one recording exists here, so this is untested inference.
- Rendering is linear in the reel's duration (1.58 s per second of material at both 10 s and 60 s
  windows, no per-window fixed cost), but each window's tracking read is priced by its position in
  the match, not its length. The research numbers were taken on 60 s development windows, where the
  reads are ~10%; at the product's real shape — four 15 s moments, about a two-minute run — they are
  ~20%, and a third of the run for short moments late in a match. The guardrail holds at every one
  of these shapes; what changes is what the single-pass read lever is worth.

## Success Criteria (Summary)

- Three windows typed in any order come out as one vertical reel in match time order, hard-cut,
  with the frame count equal to the sum of its windows and the audio starting on each window's first
  video frame.
- The same command run twice gives byte-identical output.
- One unreadable window among three costs that window and nothing else: a two-window reel, the
  dropped one named, exit 0, and a stdout line saying `2 of 3 windows` so a caller sees the gap
  without reading stderr — and a run that loses every window writes nothing and leaves an existing
  output untouched.
