<!-- PLAN-REVIEW-REPORT -->
# Plan Review: Multi-window Reel (S-05) — amendment of 2026-12-13 (Phases 6 and 7)

- **Plan**: `context/changes/multi-window-reel/plan.md` — only the "Amended 2026-12-13" note,
  `## Amendment 2026-12-13`, `## Phase 6`, `## Phase 7`, their Progress blocks and the amended
  `plan-brief.md`. Phases 1-5 are history and were read for consistency only.
- **Mode**: Deep (claims verified against the code and git history directly, no sub-agent)
- **Date**: 2026-12-13
- **Verdict**: REVISE → SOUND after triage (all 10 findings fixed in the plan, 2026-12-13)
- **Findings**: 0 critical, 6 warnings, 4 observations
- **Relation to `reviews/plan-review.md`**: that file is the first review (Phases 1-5, all ten
  findings fixed) and is left untouched. This is a separate report with its own F-numbers; resume
  its triage with `/10x-plan-review context/changes/multi-window-reel/reviews/plan-review-amendment.md`.
- **Triage**: done on 2026-12-13 on the owner's word ("as recommended"): Fix A for F1 and F6, the
  single fix for the rest. The flip the report calls "Phase 7" is **Phase 8** in the plan since
  then, and its rows 7.x are 8.x; the new Phase 7 holds the two file operations. Not done here,
  because they are not the plan's: F10 items 2-4 (roadmap) and 5 (`CLAUDE.md`).

## Verdicts

| Dimension | Verdict |
|-----------|---------|
| End-State Alignment | PASS |
| Lean Execution | PASS |
| Architectural Fitness | PASS |
| Blind Spots | WARNING |
| Plan Completeness | WARNING |

## Grounding

Paths 11/11 ✓ (`shell/reel.py`, `shell/video.py`, `core/reel.py`, `core/window.py`, `cli.py`, the
six test files Phase 7 names; `core/manifest.py` and `shell/manifest.py` are new and do not exist,
as the plan says). Symbols ✓: every function, class and test the amendment names for removal or
change exists at HEAD under exactly that name (`join_parts`, `_join_command`, `concat_list_text`,
`_quote_list_path`, `_SAFE_DIRECTORY`, `ReelJoinError`, `RenderedPart`, all 8 tests of
`tests/unit/test_reel_parts.py`, the 4 + 5 + 1 tests listed for deletion, the tests listed for
changed assertions). History ✓: `git show cf80f01^:src/ai_reel_montage/shell/video.py` holds
`_render_command` with the `part=False` branch ending `-c:a aac -b:a 128k -bitexact -f mp4`, and
`git show 3a39255^:tests/integration/test_video.py` holds the three pre-join tests named in
Phase 7 #5 — the implementer does not have to guess either. Brief↔plan ✓ (decisions, phases,
manifest fields, what goes). Progress↔Phase ✓, checked mechanically: one `## Progress`, Phase 6
15/15 and Phase 7 18 + 4 / 22 titles identical to the criteria, no checkbox outside Progress.
`context/foundation/lessons.md` does not exist.

## What holds (so that it is not re-argued in triage)

The amendment is a sound design and realises the owner's decisions coherently. Checked and found
right:

- **The clear happens after every exit-2 check and after a successful probe** — by construction:
  it is step 1 of `make_clips`, which `cli._run` reaches only after `_path_problem`,
  `parse_windows`, `probe_source`, `resolve_crop` and `resolve_windows`. (What is missing is a
  test that says so — F3.)
- **The "recording is not an output" guard covers every clip, the manifest and every `.partial`**:
  it refuses the recording or the tracking file under *any* engine name, which is a superset of
  the names one run writes, and `_publishing` still refuses per clip.
- **Sub-directories are never entered**, a directory entry with an engine name is not removed,
  `--output .` and `--output <the recording's own directory>` remove only engine-shaped names.
  Hard links are harmless (the unlink precedes every write).
- **Determinism has a falsifiable criterion for each sentence**: clip alone = clip among others
  (7.9), a dropped window changes neither names nor bytes (7.10), the directory is identical on a
  re-run and under a shuffled command (7.8), manifest key order / integers / trailing newline
  (6.10, 6.12). The one hole is the manifest's `message` (F4).
- **Names**: unique by number under V5; the five pinned examples are arithmetically right at
  50 fps; the padding rule changes a window's name only when the count crosses 100, which harms
  nobody because the number already changes with the set of windows asked and one directory holds
  one run — and the ownership pattern accepts both widths, so a stale `007_…` is still cleaned.
- **Phase 6 is additive and can be committed green.** The only behavioural edit, P10's tie-break,
  touches one test that the plan names; no other test at HEAD orders two different spellings of
  one window.
- **The review's lessons are carried**: F1 (no wall-clock test, criterion 7.17 with a runnable
  grep), F2 (`test_render_guard.py`'s stderr and command-file tests stay unchanged), F4 (the new
  refusals are path problems and sit with the existing path problems), F8 (a failed manifest
  write still reports the windows already dropped).
- **Manual rows 7.19-7.22 are executable** from the command in Phase 7's Implementation Note and
  will produce exactly the two names it predicts.

## Findings

### F1 — `manifest.json` is "the engine's own file" by name alone, so a foreign file of that name is deleted

- **Severity**: ⚠️ WARNING
- **Impact**: 🔎 MEDIUM — real tradeoff; pause to reason through it
- **Dimension**: Blind Spots
- **Location**: P2 (`plan.md:698-703`); Phase 6 #2 `is_engine_file` (`:778-791`); Phase 7 #2
  `clear_engine_files` / `write_manifest` (`:991-1009`)
- **Detail**: P2 promises the run removes "the engine's own files … and nothing else, ever". For
  clips the rule is narrow enough: `NN_MMmSSs-MMmSSs.mp4` is a shape nobody else produces. For the
  manifest it is not: `manifest.json` is one of the most common file names there is (web-app and
  browser-extension manifests, dataset manifests, other tools' outputs). `--output .`, or
  `--output` pointing at any directory that already holds one, unlinks it first (P4: "the manifest
  is removed first") and writes the engine's over the gap — unrecoverably, with nothing on stdout
  or stderr saying so. Before the amendment the engine only ever overwrote the one path the user
  typed; now it picks the name itself. Nothing in the repository is at risk today (no
  `manifest.json` under `transfer-*/` or `out/`), so this is about the tool's contract, not about
  this checkout. The owner confirmed "the manifest" as an engine-owned file; whether a file the
  engine did not write counts is the part that was not asked.
- **Fix A ⭐ Recommended**: An existing `manifest.json` is treated as the engine's only if it
  reads as one — a JSON object whose `schema_version` is an integer and which has `clips` and
  `rejected` lists. Anything else under that name refuses the run at the pre-check (exit 2,
  `error: <dir>/manifest.json was not written by this tool; move it or choose another --output`),
  with nothing removed. The shape test is a pure function in `core/manifest.py` (Phase 6), the
  read is in `_path_problem`'s neighbourhood (Phase 7), with one unit test per side.
  - Strength: Keeps the confirmed name and the confirmed "one directory holds one run"; turns the
    only silent, irreversible loss the amendment can cause into a message.
  - Tradeoff: One small file read in the pre-check; a reader bound (refuse above, say, 1 MB
    without parsing) is needed so a huge foreign file is not loaded.
  - Confidence: MEDIUM — the manifest is written atomically, so a truncated engine manifest that
    would block re-runs cannot occur; a future `schema_version` must keep the three keys.
  - Blind spot: A foreign file that happens to carry those three keys is still removed.
- **Fix B**: Keep ownership by name and state it loudly: README and `--output`'s help say that
  `manifest.json` in the output directory is replaced, and the run prints one stderr line when it
  removes a manifest it cannot parse.
  - Strength: No new code path in the pre-check.
  - Tradeoff: The file is still gone when the line is read.
  - Confidence: HIGH that it works as described; LOW that it protects anyone.
  - Blind spot: None significant.
- **Decision**: FIXED via Fix A — P2 narrowed; `is_engine_manifest` (Phase 6 #2, row 6.16), `foreign_manifest` and the refusal inside `clear_engine_files` (Phase 7 #1-#2, row 7.11), exit 2 with a fixed message in the CLI (Phase 8 #3, row 8.14), README and Migration Notes.

### F2 — `clear_engine_files` leaves three cases to the implementer, and one of them lets an old manifest outlive new clips

- **Severity**: ⚠️ WARNING
- **Impact**: 🏃 LOW — quick decision; fix is obvious and narrowly scoped
- **Dimension**: Blind Spots
- **Location**: Phase 7 #2 (`plan.md:1000-1005`); P4 (`:710-712`); Phase 7 #4, exit status
  (`:1073-1078`)
- **Detail**: "An absent manifest means not a complete run" is the amendment's invariant. It holds
  on the paths the plan describes (success, subset, all dropped, killed mid-run, failed manifest
  write) and breaks on three it leaves open:
  1. **"Regular file" is not defined for a symbolic link.** `Path.is_file()` follows links;
     `lstat` does not. Under the `lstat` reading a link `manifest.json -> elsewhere/old.json` is
     "not a regular file" and is "left alone" — the old manifest then stays readable beside the
     new clips for the whole render, and for good if the process is killed or the final write
     fails. The same reading leaves a link `NN_….mp4.partial -> some/file` in place, and ffmpeg's
     `-y` then writes *through* it into a file outside the directory.
  2. **"Left alone" for a non-file `manifest.json`** (a directory of that name) lets the run
     render every clip and only then fail at the manifest, although the outcome was known before
     the first render.
  3. **What a failed removal does is not stated.** The CLI section says exit 1 "when the
     directory cannot be cleared", but the contract of `clear_engine_files` only names the
     protected-path `VideoError`. `shell/video.py` cleans up with
     `contextlib.suppress(OSError)`; an implementer copying that idiom produces a clear that
     silently keeps an undeletable old manifest and goes on to render — the exact state P4 rules
     out. Nor is it stated that the manifest is removed before the *clips* (not merely before the
     first render), which is what makes a kill in the middle of the clear safe.
  None of the three has a test in Phase 7 #5.
- **Fix**: In Phase 7 #2 state: entries are classified with `lstat`, never by following a link;
  an engine-named symbolic link is unlinked as a link (its target is never touched or written
  through); any other engine-named entry that is not a regular file raises `VideoError` before
  anything is removed; removal goes manifest, manifest's partial, then the rest in sorted name
  order; the first `OSError` aborts the clear and becomes a `VideoError` (no suppression), so a
  manifest that cannot be removed leaves the previous run whole. Add four unit tests in
  `tmp_path`: a link named `manifest.json` is removed and its target survives; a link named as a
  clip's `.partial` is removed and its target is not written; a directory named `manifest.json`
  refuses before any removal; a failing manifest removal (patched `unlink`) removes nothing else
  and reaches no render. Add one Progress row for them.
- **Decision**: FIXED — Phase 7 #1: `lstat` classification, links unlinked as links, any other non-file under an engine name refuses before removal, fixed removal order, first `OSError` aborts; rows 7.6, 7.8, 7.9, 7.10.

### F3 — "Removes nothing" on a refused run is promised by P3 but asserted only for the path checks

- **Severity**: ⚠️ WARNING
- **Impact**: 🏃 LOW — quick decision; fix is obvious and narrowly scoped
- **Dimension**: Plan Completeness
- **Location**: P3 (`plan.md:707`); Phase 7 #5, "Unchanged in their assertions" (`:1096-1097`);
  criterion 7.14 (`:1177`)
- **Detail**: The order is right today only because the clear is step 1 of `make_clips`. The
  tests that would hold it there are weakened by the plan itself: the exit-2 window tests' clause
  `shell.joined == []` "becomes *no manifest was written*". A clear moved in front of the range
  check — a natural mistake, because `resolve_windows` needs the probe and so sits later than the
  path checks — deletes a complete earlier run and then exits 2, and every one of those tests
  stays green. Criterion 7.14 says "nothing rendered, created or removed" only for the four path
  refusals; the malformed, reversed and out-of-range windows, the unusable crop and the failed
  probe have no such assertion. Related: exit 1 now means two different directory states — a
  failed probe leaves the previous run, *with its manifest*, in place, while "every window
  dropped" replaces it. A caller told to read the manifest on exit 1 (P3's whole point) reads the
  previous run's after a probe failure. The manifest's `typed` windows and `source.file` let a
  careful caller detect that, but nothing tells them to.
- **Fix**: In Phase 7 #5 the `Shell` fake records calls to `clear_engine_files`; every exit-2
  test (the path refusals and the five window/crop refusals) and the probe-failure test assert
  that list is empty as well as "no manifest written". Widen 7.14 to "every exit-2 refusal and a
  failed probe leave the directory byte-for-byte as it was" and add an integration case: a
  directory holding a finished run, then a run with one bad window among good ones — exit 2 and
  the same file hashes. In the README's exit-status section add one sentence: after exit 2, or
  exit 1 from a failed probe, the directory is untouched and any manifest in it belongs to an
  earlier run.
- **Decision**: FIXED — the `Shell` fake records calls to the clear; every exit-2 test and the probe-failure test assert it was never called (Phase 8 #4); row 8.14 widened and an integration case added; the README sentence is in Phase 8 #5.

### F4 — A `tracking_read` message can carry an absolute path and library text into the manifest, against P9

- **Severity**: ⚠️ WARNING
- **Impact**: 🏃 LOW — quick decision; fix is obvious and narrowly scoped
- **Dimension**: Blind Spots
- **Location**: P9 (`plan.md:723-725`); Phase 6 #4, `message` (`:882-884`); criteria 6.11 and 7.11
- **Detail**: The plan gives `render` a fixed sentence because its text is the tool's, and lets
  `tracking_read` and `camera_path` through as "the exception's own message, which the engine
  builds from frame numbers". That is true of `CameraPathError` and of most `TrackingError`s, but
  not of three: `src/ai_reel_montage/shell/tracking.py:209`
  (`cannot read tracking file {path}: {error}` — the path as typed, and `OSError`'s own text
  repeats it), `:129` and `:180` (`tracking file is not valid JSON: {error}` — ijson's text,
  which differs between its backends), and `:89` (a `repr` of the record). An unreadable tracking
  file therefore writes the caller's path into every `rejected` entry: the manifest "never
  carries … a path" (P9) fails, and the same run typed with a relative and an absolute
  `--tracking` gives different manifests. Criterion 7.11 checks "no absolute path" only on the
  render failure, so it stays green.
- **Fix**: State one rule in Phase 6 #4 and implement it where the outcome is recorded: a caught
  exception that wraps another one (`__cause__` is set — the tool's or a library's error) gets the
  reason's fixed sentence in the manifest; one the engine raised itself keeps its own message.
  `render` stays always fixed. Add the fixed sentence for `tracking_read`
  ("the tracking file could not be read; the cause is on stderr"), extend 6.11 to it, and extend
  7.11 with a run whose tracking file is unreadable (or not JSON), asserting the manifest holds
  neither the path nor the library's text. stderr keeps the full text, as now.
- **Decision**: FIXED — P9 extended; `manifest_message(reason, message, wrapped)` in Phase 6 #4 (row 6.11); `DroppedWindow.wrapped` in Phase 8 #2; row 8.11 and an integration case with a tracking file that is not JSON.

### F5 — The ownership pattern is described in words; its tests would not go red if it were widened

- **Severity**: ⚠️ WARNING
- **Impact**: 🏃 LOW — quick decision; fix is obvious and narrowly scoped
- **Dimension**: Plan Completeness
- **Location**: Phase 6 #2 (`plan.md:785-791`); criterion 6.9 (`:926`)
- **Detail**: This predicate is the only thing between `unlink` and a user's file, and the plan
  specifies it in prose with five rejected examples. The five catch a missing digit, a wrong
  suffix and a separator; they do not catch the ways such a pattern is usually too wide in Python:
  `re.match`/`search` instead of `fullmatch` (`x01_06m10s-07m10s.mp4`,
  `01_06m10s-07m10s.mp4.bak` pass); `$` instead of `\Z` (a name with a trailing newline passes);
  `\d` instead of `[0-9]` (Unicode digits pass); `re.IGNORECASE` (`.MP4`, `Manifest.json`);
  `.partial` allowed to repeat. The property test pins one direction only — every generated name
  is accepted. The other direction is looser than it needs to be: the described shape accepts
  names `clip_name` can never produce (seconds `60`-`99`, number `00`, one-digit minutes are
  excluded but `01_06m75s-07m10s.mp4` is not).
- **Fix**: Put the pattern in the plan literally —
  `[0-9]{2,}_[0-9]{2,}m[0-5][0-9]s([0-9]{3})?-[0-9]{2,}m[0-5][0-9]s([0-9]{3})?\.mp4`, matched with
  `re.fullmatch`, plus `manifest.json`, each optionally followed by exactly one `.partial` — and
  extend the rejected list in #2 and in 6.9 with: `x01_06m10s-07m10s.mp4`,
  `01_06m10s-07m10s.mp4.bak`, `01_06m10s-07m10s.MP4`, `Manifest.json`,
  `01_06m10s-07m10s.mp4\n`, `٠١_06m10s-07m10s.mp4`, `01_6m10s-07m10s.mp4`,
  `01_06m75s-07m10s.mp4`, `01_06m10s78-07m10s.mp4`, `01_06m10s_07m10s.mp4`,
  `01_06m10s-07m10s.mp4.partial.partial`, `manifest.json.partial.partial`, the empty string. Say
  what `clip_name` does with a number outside `1..asked` (`ValueError`).
- **Decision**: FIXED — the pattern is literal in Phase 6 #2 (`re.fullmatch`, ASCII digits, seconds below 60, one `.partial`), with the full rejected list; `clip_name` raises `ValueError` outside `1..asked`; rows 6.7 and 6.9.

### F6 — Phase 7 carries the surface of the original Phases 3, 4 and 5 in one commit, with the deleting code inside it

- **Severity**: ⚠️ WARNING
- **Impact**: 🔎 MEDIUM — real tradeoff; pause to reason through it
- **Dimension**: Plan Completeness
- **Location**: Phase 7 as a whole (`plan.md:936-1194`); P1 (`:694-697`)
- **Detail**: Unlike the old Phase 2 (first review, F2) this phase *can* end green — the flip of
  `make_reel`, the CLI and their tests is atomic by nature and cannot be cut. But it is the
  largest phase of the slice: four source files, six test files, the README; about 20 tests
  deleted, about 30 with changed assertions, about 15 new, on top of one new module that deletes
  files. The part that is separable is exactly the risky one: `clear_engine_files` and
  `write_manifest` (Phase 7 #2) call nothing in the join and are called by nothing until the
  flip. Left where they are, the code that removes files is written in the same session as a
  rewrite of forty tests, and reviewed as one diff with it. The chain's own rule is "when a plan
  phase sits on the boundary, split it".
- **Fix A ⭐ Recommended**: Split Phase 7 at change #2: a new, additive phase holding
  `shell/manifest.py`'s two file operations with their `tmp_path` tests (the F2 and F5 cases
  included) — green on its own, the engine still writing a reel — and then the flip. Route
  `/10x-implement` for both (file operations are IO by the chain's rule). The flip becomes
  Phase 8, so its Progress rows and the references to them are renumbered: the four "SUPERSEDED
  by 7.19-7.22" notes on 5.13-5.16, "row 7.22" in `## Performance Considerations`, and the brief.
  - Strength: The deleting code gets a commit and a review of its own; the flip shrinks to
    wiring and test moves.
  - Tradeoff: One more session, against the owner's wish for few; a mechanical renumbering.
  - Confidence: MEDIUM — Phase 3 of this slice was of comparable size and landed in one session,
    so the single phase is feasible; the split buys isolation, not feasibility.
  - Blind spot: None significant.
- **Fix B**: Keep one Phase 7, and add to its contract that #2 and its tests are written and
  green before anything in `shell/reel.py` or `cli.py` is touched.
  - Strength: No renumbering, no extra session.
  - Tradeoff: One commit and one diff still; the order is a sentence, not a gate.
  - Confidence: MEDIUM.
  - Blind spot: Whether the implementing session's context holds the whole phase.
- **Decision**: FIXED via Fix A — new additive Phase 7 (the two file operations, `/10x-implement`); the flip is Phase 8, its rows 8.1-8.22; references renumbered in the plan (5.13-5.16, Performance Considerations) and the brief; P1 rewritten.

### F7 — The `.mp4` refusal's wording is not pinned, and two criteria cannot go red

- **Severity**: ℹ️ OBSERVATION
- **Impact**: 🏃 LOW — quick decision; fix is obvious and narrowly scoped
- **Dimension**: Plan Completeness
- **Location**: Phase 7 #4 (`plan.md:1051-1056`); criteria 7.5 (`:1168`), 7.14, 7.18 (`:1181`)
- **Detail**: (a) `--output file.mp4` is the one call every existing user has written, and its
  refusal is described as "the message says `--output` names a directory" while the neighbouring
  messages are given verbatim; no criterion asserts its text, so "tells the user what to do" is a
  wish. (b) 7.18's command checks only that two phrases are absent from the README; "describe the
  directory, the names, the manifest and the exit codes" and the whole `cli.py` half have no
  check. (c) 7.5's grep misses the join's other leftovers: `make_reel`, `ReelResult`, and test
  names that still say "joined" / "join" after their assertions change
  (`test_windows_typed_out_of_order_give_the_same_join_as_in_order`,
  `test_a_dropped_window_is_named_and_the_rest_is_joined`,
  `test_every_window_dropped_joins_nothing_and_leaves_the_output`, the three failed-join tests,
  `test_cli_windows_typed_out_of_order_give_the_same_reel`). (d) `pyproject.toml:4` still
  describes the package as "-> one vertical 9:16 reel" and is in no phase.
- **Fix**: (a) Fix the text in #4 —
  `--output names a directory (one clip per window is written into it), not a file: <path>` for
  the `.mp4` case and `--output exists and is not a directory: <path>` for the other — and have
  the two unit tests assert them. (b) Make 7.18 runnable both ways:
  `grep -nE "reel\.mp4|joined with|one window is a reel" README.md` finds nothing and
  `grep -c "manifest.json" README.md src/ai_reel_montage/cli.py` is non-zero for both. (c) Extend
  7.5's pattern with `make_reel|ReelResult|joined|_join|join_` (the two `", ".join(` /
  `"\n".join(` calls in `cli.py` do not match) and say in #5 that the listed tests are renamed
  with their assertions. (d) Add `pyproject.toml`'s description to #6.
- **Decision**: FIXED — both messages verbatim in Phase 8 #3 and asserted whole; rows 8.5 and 8.18 widened to commands that can fail; tests renamed with their assertions; `pyproject.toml` added to Phase 8 #5.

### F8 — The test inventory misses a few tests that the new stdout shape or the new contract changes

- **Severity**: ℹ️ OBSERVATION
- **Impact**: 🏃 LOW — quick decision; fix is obvious and narrowly scoped
- **Dimension**: Plan Completeness
- **Location**: Phase 7 #5 (`plan.md:1092-1121`); `## Migration Notes` (`:1388-1400`)
- **Detail**: The inventory is otherwise exact, which is why the gaps stand out. Not in any of
  its lists: `test_success_line_reports_check_and_fallback_counts` (`tests/unit/test_cli.py:428`)
  asserts the whole single-window stdout as one line and breaks when the `asked == 1` case goes;
  the three reach-note tests (`:283`, `:295`, `:302`) index stdout lines;
  `test_failed_render_leaves_no_file` (`tests/integration/test_video.py:137`) is neither
  "unchanged" nor "back onto the render"; `_args`' default `output="out/clip.mp4"`
  (`tests/unit/test_cli.py:90`) is refused by P6 and is used by most of the file.
  `test_every_window_unreadable_writes_nothing_and_leaves_an_existing_reel`
  (`tests/integration/test_reel.py:220`) inverts its meaning under P3 and is covered only by the
  description of a new test. The sentence "the phrases they assert with `in out` are kept" is not
  true of `test_a_tracking_file_that_ends_early_keeps_both_windows_and_says_so`, which asserts
  `line.startswith(f"  {A}: 100 frames, …")` and now starts with the file name. Also, the new
  path checks touch the disk (`output` exists and is a file): the unit tier needs a seam for them
  like `_input_exists`, which #5 does not mention. Finally, Migration Notes do not say that a
  single window's stdout becomes two lines with `1 of 1 windows` — a break for anyone parsing it.
- **Fix**: Add those six tests and the `_args` default to "Assertions change" by name; correct
  the `in out` sentence to "the summary phrases are kept; assertions on a line's start change to
  the file name"; name the seam (`_output_is_file`) beside the `Shell` fake's directory seam; add
  one line to Migration Notes on the single-window stdout.
- **Decision**: FIXED — the missing tests, `_args`' default and the two seams are named in Phase 8 #4; the `in out` sentence corrected; Migration Notes gain the single-window stdout line.

### F9 — The manifest's own example breaks the invariant stated under it, and two roundings disagree

- **Severity**: ℹ️ OBSERVATION
- **Impact**: 🏃 LOW — quick decision; fix is obvious and narrowly scoped
- **Dimension**: Plan Completeness
- **Location**: Phase 6 #4 (`plan.md:821-874`); Phase 6 #1 (`:767-769`)
- **Detail**: (a) The example has `"windows_asked": 3` with one clip and one rejected window,
  while the next bullet says `windows_asked` equals `len(clips) + len(rejected)`. The golden test
  of 6.12 is likely to be written from this example. (b) The file name rounds milliseconds
  **down** (#1), the manifest's `start_ms` / `end_ms` / `duration_ms` round **half up** (#4). At
  50 fps every frame time is a whole number of milliseconds, so nothing differs on this
  recording; at 30000/1001 the name and the manifest of one clip disagree by a millisecond, and
  `duration_ms` need not equal `end_ms - start_ms`. (c) Each clip repeats `fps`, `width` and
  `height`, which are constants of the run — harmless, noted only because the schema is about to
  be frozen as version 1.
- **Fix**: (a) Make the example whole: `"windows_asked": 2`, or add the third window. (b) One
  rounding for both, floor, and define `duration_ms` as `end_ms - start_ms`; say so in #1 and #4.
  (c) Leave as is unless the owner wants a leaner schema — no action recommended.
- **Decision**: FIXED — (a) the example says `windows_asked: 2` and row 6.12's golden string must satisfy the invariant; (b) milliseconds round down in the manifest as in the name and `duration_ms` is `end_ms - start_ms` (row 6.10); (c) no action, as recommended.

### F10 — Loose ends in the documents around the amendment

- **Severity**: ℹ️ OBSERVATION
- **Impact**: 🏃 LOW — quick decision; fix is obvious and narrowly scoped
- **Dimension**: Plan Completeness
- **Location**: `plan.md:679-720` and `plan-brief.md:33-37`; `context/foundation/roadmap.md:146`,
  `:151`, `:172`, `:158`; `CLAUDE.md:3`
- **Detail**:
  1. **Plan and brief still say "(confirm)"** on P2, P3, P6 and P7, and the amendment's opening
     says "P-items the owner should still confirm before Phase 7 are marked (confirm)". The owner
     has confirmed all four (2026-12-13). An implementing session reading the plan literally will
     stop and ask again. *Owner of the fix: the plan — at triage of this review.*
  2. **`roadmap.md:151` (S-06)** still says "Whether clips carry sound at all is Open Roadmap
     Question 10", while Question 10 is closed at `roadmap.md:218` (yes, the sound stays). It
     should read "Clips carry the match's sound (Question 10, resolved 2026-12-13)".
  3. **`roadmap.md:146` (S-05 Status)** and **`:172` (Backlog Handoff)** still say "plan addendum
     next"; the addendum exists and is reviewed. `roadmap.md:144` says the sequence is "plan
     addendum, one implementation phase"; the plan made it two (P1) — three if F6 Fix A is taken.
  4. **`roadmap.md:158` (S-06 Blockers)** still says the user has not named the windows; they
     were named on 2026-11-25 (pre-existing, unrelated to the amendment, noted because the entry
     is being touched anyway).
     *Owner of 2-4: a `/10x-roadmap` amendment session (Sonnet). The plan session was right not
     to edit the roadmap. `/10x-implement` will flip S-05's Status to `in-progress` on entry by
     itself, but it does not touch `:151`, `:158` or `:172`.*
  5. **`CLAUDE.md:3`** still describes the product as producing "a finished vertical (9:16)
     reel". *Owner: the user — it is the project's instruction file; not a chain artifact.*
- **Fix**: At triage strike the four "(confirm)" markers and the sentence announcing them,
  replacing them with "confirmed by the owner, 2026-12-13", in the plan and the brief. Open one
  short `/10x-roadmap` session for items 2-4. Item 5 is the user's edit.
- **Decision**: FIXED for item 1 (the "(confirm)" markers are replaced by "confirmed 2026-12-13" in the plan and the brief). Items 2-4 are OPEN for a `/10x-roadmap` session; item 5 is the user's edit of `CLAUDE.md`.

## Can Phase 6 start as the plan stands?

Not yet, but the distance is short. Four findings change what Phase 6 itself builds: F5 (the
pattern and its rejected cases), F4 (which messages `build_manifest` lets through), F1 Fix A (a
pure "is this our manifest" test), and F9a (the example a golden test will be copied from). F6
decides whether a phase is inserted after it. F2, F3, F7 and F8 touch Phase 7 only and could be
triaged after Phase 6 has landed. Nothing found here questions the design or any decision the
owner confirmed.

**Decisions that are the user's**: F1 (A or B — recommended A) and F6 (A or B — recommended A).
Everything else has a single fix that follows from the plan's own stated rules.
