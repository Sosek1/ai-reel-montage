<!-- IMPL-REVIEW-REPORT -->
# Implementation Review: Multi-window Reel (S-05)

- **Plan**: `context/changes/multi-window-reel/plan.md`
- **Scope**: Full plan (phases 1–5), implementation `bd7b9c1..5805bc8`
- **Reviewed phases**: 1, 2, 3, 4, 5
- **Date**: 2026-12-13
- **Verdict**: NEEDS ATTENTION → all 9 findings fixed in triage (2026-12-13, TRIAGE_SHA); manual rows 5.13–5.16 still open for the user
- **Findings**: 0 critical, 3 warnings, 6 observations

## Verdicts

| Dimension | Verdict |
|-----------|---------|
| Plan Adherence | WARNING |
| Scope Discipline | PASS |
| Safety & Quality | WARNING |
| Architecture | PASS |
| Pattern Consistency | PASS |
| Success Criteria | FAIL |

`Success Criteria` is FAIL for one reason only: criterion 5.11 is not met as written (F1). Every
other automated criterion holds. The manual rows 5.13–5.16 are unticked on purpose and are not
counted against the slice.

## What was checked, and how

The code and every test body of the diff were read (not test names). Beyond reading, this session
ran the following on the real recording, bounded windows only:

| Probe | Result |
| --- | --- |
| `REEL_REQUIRE_SOURCE=1 uv run pytest` | 329 passed in 431 s (two renders of the three-window fixture: 42.9 s, i.e. ≈ 3.6× per run) |
| `uv run ruff check`, `ruff format --check src tests`, `uv run mypy` | all clean |
| `core/` import scan for `subprocess`, `os`, `pathlib`, `json`, `ijson`, `time`, `random`, `shell`, `cli` | none |
| Per-stage timing of a window: tracking read, part render at 1 / 2 / 5 / 10 s, join, frame counts | see F1 |
| Nine deliberate breaks against the unit tier, in a scratch copy of the tree | six survive — see F2, F4, F9 |
| V4 on a truncated copy of the **real** tracking file (last record at frame 19 347) | works — see F9 |
| A reversed window among valid ones, through the real CLI | message does not say which window — see F3 |

Scoped product context: `ai-reel-montage` is not in `~/sosek-workflow/context/registry.md`, and the
repo has no `context/foundation/lessons.md`; the review ran without either.

### What holds up, said plainly

- **The route is the plan's route.** Parts are Matroska with `pcm_s16le`, the join copies the video
  and is the only AAC encode, the concat list carries an explicit `duration` per entry printed by
  `duration_time`, `-bitexact` and `-threads 1` are on both commands, and N = 1 takes the same path.
- **`check_follow` is on the route to every tracked render, and the object identity is real.**
  `shell/reel.py:92-124` returns the very `RenderWindows` it handed to `check_follow`, and
  `render_window` (`:141-142`) passes that object to `render_part`. Rebuilding the geometry after
  the check turns `test_render_receives_the_geometry_object_check_follow_was_given` red (deliberate
  break M6). The centre-crop route has no geometry to check, which is as before.
- **Determinism is proven where it matters, on real material**: the three-window reel twice
  (`tests/integration/test_reel.py:148`), typed order (`test_cli_e2e.py:78`), and — the slice's one
  inference — the subset reel against the same two windows named alone (`test_reel.py:226-229`).
  The surviving parts keep their positions (`part-000`, `part-002`) and the reel's bytes still
  match the two-window run, so neither the part names nor the temporary path reach the output.
- **All ten plan-review findings landed in code**, with one caveat: F9 landed in the letter, not in
  the spirit (F4 below). F1 (recipes: `test_reel.py:186-229`, `:247-287`), F2 (phase 2 commit
  `34226c0` touches only `shell/video.py` and tests), F3 (`:226-229`), F4 (both tests present and
  biting), F5 (`join_parts` passes the recording as `_publishing`'s `source`;
  `test_source_named_as_the_partial_file_survives` moved to the join), F6 (plan text), F7
  (`K of N windows`, docstring amended), F8 (the evaluation reel is manual), F10 (positional names).
- **The temporary directory is removed on every path** (`TemporaryDirectory` as a context manager,
  pinned for success and for a failed join), and the concat list file in a `finally`.
- **The two core calls in the pre-check and the `WindowError` subclasses are sound, though outside
  the plan's letter.** Parsing before the probe keeps the pinned behaviour that a malformed window
  never reaches ffprobe (`tests/unit/test_cli.py:130-134`), and the subclasses are the smallest way
  to carry the reason out of `to_frame_range` without parsing its message. No finding.
- **V3 on real material is covered for N = 1** (`test_reel.py:232-241`: exit 1, the earlier file
  intact, no partial file). The several-window all-dropped case is unit-only, but it differs from
  N = 1 only in the message prefix, which `tests/unit/test_cli.py:228-238` pins exactly. Adequate.
- **`## Progress` matches reality.** Row 5.11 is honestly unticked; only its stated cause is wrong
  (F1). Phase 2's commit is labelled `10x-implement` although the plan routed it through
  `/10x-tdd` — a process deviation whose visible cost is F2.

## Findings

### F1 — Criterion 5.11 is unmet, its recorded cause is wrong, and the test was loosened to a bound that measures the machine

- **Severity**: ⚠️ WARNING
- **Impact**: 🔎 MEDIUM — real tradeoff; pause to reason through it
- **Dimension**: Success Criteria
- **Location**: `tests/integration/test_reel.py:36-38`, `:176-180`; `plan.md` Progress row 5.11 and
  `## Performance Considerations`
- **Detail**: The plan asked for "under three times its own duration"; the test asserts under six,
  and the Progress row explains the miss by "a fixed cost of about 2.5 s (seek) plus 1.2 s (tracking
  read)" per window. Measured here, on the same windows:

  | Stage | Research (run1.jsonl) | This session |
  | --- | --- | --- |
  | Part render, 10 s window at 6:26 | 15–16 s (1.5–1.6 s/s) | 22.2 s (2.2 s/s) |
  | Part render at 1 / 2 / 5 / 10 s | — | 2.7 / 5.2 / 11.9 / 22.2 s → slope ≈ 2.15 s/s, **intercept ≈ 0.8 s** |
  | Tracking read at 6.2–6.4 min | 0.89 s | 1.2–1.3 s |
  | Tracking read at 50 min | 0.12–0.14 s per match minute | 7.7 s (0.155 s per match minute) |
  | Frame count of a 5 s part / of a 10 s reel (`ffprobe -count_frames`) | — | 1.4–1.8 s / 3.1 s |
  | Join's own ffmpeg run, 10 s reel | — | 0.5 s |

  Three things follow.
  1. **The fixed per-window cost is about 0.8 s of render overhead plus the read, not 2.5 s of
     seek.** The 2.5 s figure does not reproduce.
  2. **Every stage is slower than in research by the same factor, 1.39–1.46** — the read (pure
     Python), the render, and the evaluation reel (299 s against the plan's ≈ 210 s). A uniform
     factor across unrelated stages is the machine, not the model: this laptop is currently on the
     `power-saver` profile (`scaling_governor = powersave`). Whether research ran on another profile
     is not recorded; one re-run of the short reel on `balanced` would settle it.
  3. **The cost model does have a real hole, but a different one: the reel is decoded twice for
     counting.** Each part is counted by `_publishing`, and the joined reel is counted again — about
     0.3 s per reel-second per pass at today's speed. Research's "join 5.2–5.6 s" excluded the
     second pass; in product it costs about 10% of the run (F6).

  A model that fits both the 22–25 s short reel and the 299 s evaluation reel:
  `speed × (1.8 × reel seconds + 0.12 × Σ match minutes + 0.6 × windows)`, with `speed` = 1.0 at
  research's pace and ≈ 1.4 today. For the short reel that is 2.5× at research's pace (the 3× bound
  had a margin of about 15%) and 3.5× today (measured 3.7–4.1×). **The product guardrail holds either way**:
  four 15 s moments spread over the match come to about 2.2 min at research's pace and about 3.1 min
  on power-saver; the two evaluation windows to 3.7 and 5 min. "Minutes, not hours" is not at risk.

  So the 6× bound is not a calibrated guardrail: it passes or fails on the power profile and on
  whatever else the machine is doing, and `CLAUDE.md` makes a red suite a blocked commit. A wall-
  clock ratio on a 6 s reel cannot be made tight and stable at once.
- **Fix A ⭐ Recommended**: Take the wall-clock assertion out of the pre-commit suite, correct the
  record, and leave the guardrail where it is already measured by hand (5.16).
  Concretely: delete `test_a_short_three_window_reel_renders_in_a_bounded_time` and
  `RENDER_TIME_FACTOR`; rewrite Progress 5.11 as "withdrawn — a wall-clock ratio on a 6 s reel
  measures the machine's power profile; guardrail covered by 5.16" with the table above; add the
  corrected model and the second counting pass to `## Performance Considerations`.
  - Strength: Removes the one test in the suite that can go red with no code change; the plan stops
    carrying a cause that does not reproduce.
  - Tradeoff: No automated tripwire for a gross slowdown (e.g. a second encode creeping into the
    join) — though `test_join_copies_video_and_encodes_audio_exactly_once` already pins that at the
    command level.
  - Confidence: HIGH — the uniform 1.4× factor and the 0.8 s intercept were measured here.
  - Blind spot: The power-profile explanation is inferred from the uniform factor; the profile was
    not switched in this session (a system setting, not changed without asking).
- **Fix B**: Keep the test as a gross-regression tripwire at 6×, renamed and re-commented as such,
  and still correct row 5.11 and the model.
  - Strength: Catches a doubling of the render cost without anyone timing by hand.
  - Tradeoff: Stays a wall-clock assertion in a gating suite; at 3.7–4.1× measured it has about 50%
    headroom, which a parallel session running the suite can eat.
  - Confidence: MEDIUM — fine on an idle machine, unknown under contention.
  - Blind spot: No run of the suite under load was made.
- **Decision**: FIXED via Fix A (TRIAGE_SHA) — the wall-clock test and `RENDER_TIME_FACTOR` are removed; Progress 5.11 is recorded as withdrawn; `## Performance Considerations` carries the measurement table, the corrected model and the second counting pass, and states that the power-profile explanation is an inference from the uniform factor, not a measurement. The "2.5 s seek" cause is gone from the plan.

### F2 — The join's silent-stderr rule, its list-file clean-up and the parts-directory guard are not pinned by any test

- **Severity**: ⚠️ WARNING
- **Impact**: 🏃 LOW — quick decision; fix is obvious and narrowly scoped
- **Dimension**: Safety & Quality
- **Location**: `src/ai_reel_montage/shell/video.py:357` (`silent=True`), `:360-362` (unlink);
  `src/ai_reel_montage/shell/reel.py:163-164` (`_SAFE_DIRECTORY`); missing from
  `tests/unit/test_reel_parts.py`
- **Detail**: Three deliberate breaks leave all 263 unit tests green, and nothing in the
  integration tier exercises them either (no test makes the join write to stderr):
  - `join_parts` calling `_run` without `silent=True` — the plan's Key Discovery is precisely that a
    wrong join "fails silently" and that the silent-stderr rule is what stands between the engine
    and a damaged reel; for the part the rule is pinned
    (`test_render_fails_when_ffmpeg_writes_to_stderr`), for the join it is not;
  - the concat list file never being removed ("The list file is removed whatever happens");
  - the `_SAFE_DIRECTORY` check being deleted.

  This is where Phase 2 going through `/10x-implement` instead of the planned `/10x-tdd` shows.
  The builder tests that exist are good — exact list text, exact codec/flag values — so the
  contract of the *text functions* is pinned; the behaviour of `join_parts` around the subprocess
  is not.
- **Fix**: Three unit tests in the style of `tests/unit/test_render_guard.py` (`subprocess.run`
  replaced): the join fails and leaves no output when ffmpeg writes to stderr on exit 0; the
  `reel-concat-*.txt` file is gone after a failed join; `make_reel` raises `VideoError` when
  `tempfile` yields a directory with a space in it.
- **Decision**: FIXED (TRIAGE_SHA) — `test_join_fails_and_leaves_no_file_when_ffmpeg_writes_to_stderr_on_exit_0`, `test_concat_list_file_is_removed_after_a_failed_join` (`tests/unit/test_reel_parts.py`) and `test_a_parts_directory_with_an_unsafe_path_is_refused_before_any_render` (`tests/unit/test_shell_reel.py`). Each goes red under its deliberate break (no `silent=True`; no unlink; no `_SAFE_DIRECTORY` check).

### F3 — A reversed or empty window refuses the run without saying which window, and the README says it does

- **Severity**: ⚠️ WARNING
- **Impact**: 🏃 LOW — quick decision; fix is obvious and narrowly scoped
- **Dimension**: Plan Adherence
- **Location**: `src/ai_reel_montage/core/window.py:103`; `src/ai_reel_montage/core/reel.py:89-90`;
  `README.md:29-31`
- **Detail**: Run in this session:
  `--window 386-388 --window 390-390 --window 396-398` → `error: window is empty or reversed: it
  must cover at least one frame`, exit 2. With one window per run that message was enough; with
  five it leaves the user to find the culprit by eye. The plan's contract is "exits 2 with its own
  `error: ...` line", and the README states "the message names the window". The other two
  run-level messages do identify their window (the malformed one quotes the typed text, the
  out-of-range one prints the window in seconds — normalised, not as typed).
  `test_a_reversed_window_among_valid_ones_exits_2_and_renders_nothing` asserts only the phrase.
- **Fix**: In `resolve_windows`, build the `RunRefused` message from the typed text
  (`window 390-390 is empty or reversed: …`), and do the same for the out-of-range case so all
  three name the window as the user typed it; tighten the unit test to assert the text.
- **Decision**: FIXED (TRIAGE_SHA) — all three run-level messages are built from the typed text: `invalid window '<typed>': …` (a bad time now names its window), `window <typed> is empty or reversed: it must cover at least one frame`, `window <typed> is outside the recording (<length> s)`. Unit tests assert the full text; the README now says "names the window as typed" and it is true.

### F4 — V1 still has three homes; the predicate is consulted only after the decision is made (plan-review F9, letter not spirit)

- **Severity**: 💡 OBSERVATION
- **Impact**: 🔎 MEDIUM — real tradeoff; pause to reason through it
- **Dimension**: Plan Adherence
- **Location**: `src/ai_reel_montage/cli.py:125-130`; `src/ai_reel_montage/core/reel.py:43`, `:50-57`,
  `:73-93`; `src/ai_reel_montage/shell/reel.py:161`
- **Detail**: The plan wanted "V1 has exactly one home" with the pre-check asking the predicate.
  What exists:
  - `parse_windows` / `resolve_windows` raise `RunRefused` unconditionally — the refusal is decided
    by *which function wraps which exception*, not by `_RUN_LEVEL`;
  - `cli.py:126` then asks `refuses_run(exc.reason)`, which is true by construction. Deleting the
    guard leaves the suite green; removing `OUTSIDE_RECORDING` from `_RUN_LEVEL` does not turn that
    window into a drop, it turns it into an uncaught traceback;
  - `FailureReason.UNUSABLE_CROP` is never constructed. `FramingError` is raised inside `make_reel`
    and caught by its own `except` in `cli.py:129-130` with a hard-coded 2, bypassing both
    `RunRefused` and the predicate.

  No behaviour is wrong — every V1 case exits as settled and is tested. But the table is
  documentation with a test, not the decision; a future change to V1 has to be made in three places.
- **Fix A ⭐ Recommended**: Give the crop its `RunRefused`: check the crop in the pre-check (a core
  function next to `resolve_windows` that wraps `FramingError` as
  `RunRefused(UNUSABLE_CROP, …)`), pass the `CropBox` into `make_reel`, and leave the CLI with one
  `except RunRefused`. Keep the predicate guard as the assertion it is, with a one-line comment
  saying so.
  - Strength: Every run-level reason travels one road; the enum has no dead member; `make_reel`
    stops raising a run-level error from inside the per-window stage.
  - Tradeoff: `make_reel`'s signature changes; a handful of unit tests follow.
  - Confidence: HIGH — `centre_crop` is pure and already in `core/framing.py`.
  - Blind spot: None significant.
- **Fix B**: Accept the shape, and say so: amend the plan's "one home" sentence and the comment at
  `cli.py:119-120` to describe the guard as a consistency assertion.
  - Strength: No code churn at the end of a slice.
  - Tradeoff: The dead enum member and the second `except` stay.
  - Confidence: HIGH.
  - Blind spot: None significant.
- **Decision**: FIXED via Fix A (TRIAGE_SHA) — `core.reel.resolve_crop` wraps `FramingError` as `RunRefused(UNUSABLE_CROP, …)` in the pre-check; `make_reel` takes the `CropBox`; the CLI has one `except RunRefused` and its predicate check is commented as an assertion. Exit status 2 for an unusable crop is unchanged.

### F5 — `_render_command` keeps the retired MP4/AAC profile alive, and two tests exercise it instead of the part

- **Severity**: 💡 OBSERVATION
- **Impact**: 🏃 LOW — quick decision; fix is obvious and narrowly scoped
- **Dimension**: Plan Adherence
- **Location**: `src/ai_reel_montage/shell/video.py:192-195`, `:229`;
  `tests/unit/test_reel_parts.py:59-70`; `tests/unit/test_render_guard.py:56-62`
- **Detail**: The plan: "`render_clip` goes … the MP4/AAC profile moves entirely into the join."
  `render_clip` went, but `_render_command(..., part=False)` — the default — still builds the old
  MP4/AAC command, and production never asks for it (both callers pass `part=True`). It survives
  because `test_part_command_is_matroska_with_pcm_audio_and_the_same_video_encode` compares the part
  against it, and `test_render_command_carries_the_filter_of_the_windows` builds the default
  (i.e. dead) profile without noticing.
- **Fix**: Drop the `part` parameter so the function builds the part and nothing else; assert the
  part's video settings as literal values (`libx264`, `veryfast`, `crf 20`, `yuv420p`) instead of
  equality with a twin that no longer ships.
- **Decision**: FIXED (TRIAGE_SHA) — `_render_command` has no `part` parameter and builds only the Matroska/PCM part; the test asserts `libx264`, `veryfast`, `crf 20`, `yuv420p`, `-threads 1` and the filter as literal values.

### F6 — The reel is fully decoded twice just to count frames; the second pass could be a packet count

- **Severity**: 💡 OBSERVATION
- **Impact**: 🏃 LOW — quick decision; fix is obvious and narrowly scoped
- **Dimension**: Safety & Quality
- **Location**: `src/ai_reel_montage/shell/video.py:107-127` (`_count_frames`), `:153`, `:351`
- **Detail**: `_publishing` runs `ffprobe -count_frames` (a full decode) on every part and then
  again on the joined reel. Measured on a 10 s reel: 3.06 s for the reel's count against 0.07 s for
  `-count_packets` on the same file. The join copies the video stream from parts that were each
  already decode-counted, so for the reel a packet count proves the same thing — that the join
  neither lost nor duplicated a picture. The second pass is about 10% of a run (≈ 35 s of the 299 s
  evaluation reel) and is the part of F1's gap that is the model's fault.
- **Fix**: Not for this slice — record it next to the single-pass tracking read as a lever in
  `## Performance Considerations`, with the two numbers. If taken later: a `count` strategy
  argument on `_publishing`, packets for the join, frames for the parts.
- **Decision**: FIXED as recorded (TRIAGE_SHA) — no code change; the lever is written into `## Performance Considerations` with both numbers (3.06 s against 0.07 s), next to the single-pass tracking read.

### F7 — Parts are written to the system temporary directory, which on this machine is RAM

- **Severity**: 💡 OBSERVATION
- **Impact**: 🏃 LOW — quick decision; fix is obvious and narrowly scoped
- **Dimension**: Safety & Quality
- **Location**: `src/ai_reel_montage/shell/reel.py:162`
- **Detail**: `/tmp` here is `tmpfs` (16 GB, memory-backed). Parts measured at 10.2 MB per 10 s, so
  the evaluation reel holds about 120 MB of intermediates in RAM and a 150 s reel about 150 MB — on
  top of the 0.53 GB the plan quotes as the peak ("peak memory stays at one render's"). Harmless at
  every shape in scope; the plan's statement is simply not true on a tmpfs `/tmp`. A killed run
  (`SIGKILL`) also leaves `reel-parts-*` behind there until reboot.
- **Fix**: Note it in `## Performance Considerations`. If it ever matters, `dir=output.parent`
  puts the parts beside the deliverable — but the `_SAFE_DIRECTORY` rule would then apply to the
  user's own output path, so that is a design change, not a one-liner.
- **Decision**: FIXED as recorded (TRIAGE_SHA) — no code change; `## Performance Considerations` notes where the parts live (tmpfs here, about 1 MB per reel-second) and the peak-memory sentence is corrected.

### F8 — When the join fails, the windows already dropped are never reported

- **Severity**: 💡 OBSERVATION
- **Impact**: 🏃 LOW — quick decision; fix is obvious and narrowly scoped
- **Dimension**: Safety & Quality
- **Location**: `src/ai_reel_montage/shell/reel.py:175-183`; `src/ai_reel_montage/cli.py:131-132`,
  `:136-137`
- **Detail**: `make_reel` collects `dropped` and then calls `join_parts`; if the join raises
  `VideoError`, the exception leaves with the list. The CLI prints the join's message and exits 1,
  and the user never learns that, say, window 3 had already failed for its own reason — which may be
  the thing to fix first. Separately, `cli.py:137` uses `_fail(message, 1)` purely as a print and
  discards the code, which reads as if a drop exited 1.
- **Fix**: Carry the drops on the join failure (a `VideoError` subclass with a `dropped` attribute,
  or return the drops alongside re-raising) and print them before the join's line; split `_fail`
  into a `_report(message)` that prints and the `return code` at the call sites that need it.
- **Decision**: FIXED (TRIAGE_SHA) — `make_reel` raises `ReelJoinError` (a `VideoError`) carrying the windows already dropped; the CLI prints one line per dropped window, then the join's line, exit 1. `_fail` is split into `_report(message)` and explicit `return` codes.

### F9 — `track_reaches` is the right definition; its boundary is untested and V4 had never run on a real file

- **Severity**: 💡 OBSERVATION
- **Impact**: 🏃 LOW — quick decision; fix is obvious and narrowly scoped
- **Dimension**: Success Criteria
- **Location**: `src/ai_reel_montage/core/reel.py:106-120`; `tests/unit/test_reel.py:109-123`;
  `tests/unit/test_cli.py:241-268`
- **Detail**: The definition the implementing session chose is sound, for a reason worth writing
  down: `read_ball_track` keeps **every** record, ball or no ball (`shell/tracking.py:149`), and
  `_samples` enforces the stride, so the last two indices always differ by exactly the stride and
  the last index is where the *file* (or the reader's early stop, which is past the window) ended —
  not where the ball was last seen. A window inside a run without a ball therefore still "reaches",
  and the pinned behaviour at `tests/integration/test_cli_e2e.py:51-60` is untouched.
  Two gaps:
  - the boundary is unpinned — changing `end + stride > last` to `>=`, or making the one-sample
    branch return `True`, leaves the suite green (the tests use tracks that end far from the
    boundary);
  - every V4 test fakes the track. This session ran the real path: the real tracking file truncated
    at frame 19 347, windows `386-388` (file ends inside it) and `396-398` (file ends before it).
    Both rendered, exit 0, `2 of 2 windows`, with `48/48 tracked, 52 on fallback` and `0/0 tracked,
    100 on fallback`, each line ending `tracking file does not reach this window`. It works. The
    wording is slightly loose for the first case (the file reaches the window but not its end).
- **Fix**: Two unit cases at the boundary (last record at `last - stride` → not reached; at
  `last - stride + 1` → reached) and one for the single-sample branch; optionally one integration
  case reusing `_write_damaged_tracking` with a lower end frame, so V4 is pinned on real records.
- **Decision**: FIXED (TRIAGE_SHA) — boundary and single-sample unit tests added (both go red under `>=` and under `return True`), the docstring says why the definition is right, and `test_a_tracking_file_that_ends_early_keeps_both_windows_and_says_so` pins V4 on real records.
