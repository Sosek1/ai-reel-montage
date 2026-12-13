<!-- PLAN-REVIEW-REPORT -->
# Plan Review: Multi-window Reel (S-05)

- **Plan**: `context/changes/multi-window-reel/plan.md`
- **Mode**: Deep
- **Date**: 2026-12-13
- **Verdict**: REVISE → SOUND after triage (all 10 findings fixed in the plan, 2026-12-13)
- **Findings**: 3 critical, 5 warnings, 2 observations

## Verdicts

| Dimension | Verdict |
|-----------|---------|
| End-State Alignment | WARNING |
| Lean Execution | WARNING |
| Architectural Fitness | WARNING |
| Blind Spots | FAIL |
| Plan Completeness | FAIL |

## Grounding

7/7 paths ✓ (3 new: `core/reel.py`, `shell/reel.py`, `tests/integration/test_reel.py`; 4 existing),
symbols ✓ (`duration_time` `core/window.py:118`, `seek_time` `:110`, `FrameRange` `:41`,
`_publishing` `shell/video.py:135`, `render_clip` `:251`, `_follow` `cli.py:100`, the
`--window may be given only once` check `cli.py:94`, `TrackingError` `shell/tracking.py:41`),
brief↔plan ✓ (phases, the five V-decisions and the scope match line for line),
Progress↔Phase ✓ (one `## Progress`, five phase blocks, 9/10/9/12/14 criteria matched one to one,
no stray checkboxes in the phase bodies).

The route itself is well-founded: research built and measured all three candidates on the real
recording, and the plan carries the winner over with its guarantees intact. The findings below are
about the edges of that carry-over, not about the route.

## Findings

### F1 — Phase 5's recipes for "one unreadable window" contradict the settled V1 and research finding 11

- **Severity**: ❌ CRITICAL
- **Impact**: 🔎 MEDIUM — real tradeoff; pause to reason through it
- **Dimension**: Blind Spots
- **Location**: Phase 5 → Changes Required #1 (`plan.md:505-507`); criterion 5.8
- **Detail**: Phase 5 copies research's list of "cheap, deterministic ways to make a window
  unreadable" verbatim: (a) a window past the end of the recording, (b) a small tracking file with
  one record removed, (c) a bounded stream-copy with a zeroed stretch. That list was written before
  V1 was settled, and two of its three entries no longer do what the criterion needs:
  (a) under V1 a window outside the recording **refuses the whole run** at the pre-check with exit 2
  — it does not drop a window, and Phase 4's own criterion 4.8 asserts exactly that, so the two
  criteria contradict each other;
  (b) per research finding 11 a tracking defect at frame F fails **every window whose read reaches
  F** — a contiguous tail. With three windows, removing one record drops the window at F *and*
  everything after it, so criterion 5.8 ("a two-window reel") fails unless the defect is placed
  after the second window's read ends.
  Only (c) is a clean single-window drop as written. The implementer following the plan literally
  hits a red test and has to re-derive the policy from V1.
- **Fix** ⭐: In Phase 5 #1 replace the inherited list with the two recipes that match V1 and name
  where each defect goes: the render failure (a bounded stream-copy with a zeroed stretch under the
  **third** window) as the primary case for 5.8, and a tracking record removed **after the second
  window's range** as a second case that is explicitly expected to drop the tail. Delete "a window
  past the end of the recording" from this list and leave it where it belongs — Phase 4's 4.8.
  - Strength: Makes 5.8 reachable and turns finding 11 from a note in the brief into an asserted
    behaviour.
  - Tradeoff: The render-failure recipe needs a bounded copy fixture that the integration tier does
    not have yet; research shows it costs seconds to build.
  - Confidence: HIGH — V1 and criterion 4.8 are unambiguous, finding 11 was measured twice.
  - Blind spot: Whether a zeroed stretch in an AV1 stream-copy reliably produces stderr on *this*
    ffmpeg build in a 3-window reel was measured once, on a single window.
- **Decision**: FIXED — Phase 5's recipe list replaced: a render failure under the third window as the primary case, a tracking record removed after the second window as a tail-drop case, and "a window past the end of the recording" left to Phase 4's criterion 4.8.

### F2 — Phase 2 cannot be committed green as scoped

- **Severity**: ❌ CRITICAL
- **Impact**: 🔎 MEDIUM — real tradeoff; pause to reason through it
- **Dimension**: Plan Completeness
- **Location**: Phase 2 → Changes Required #1 (`plan.md:271-283`); criterion 2.7; Phase 5 #2
- **Detail**: Phase 2 renames `render_clip` to `render_part` and changes its output from MP4/AAC to
  Matroska/`pcm_s16le`, listing `shell/video.py` as the only file it touches. The call sites and the
  pinned assertions are elsewhere and are not scheduled until Phase 3 (the CLI) and Phase 5 (the
  tests):
  - `src/ai_reel_montage/cli.py:35` imports `render_clip` and `:171` calls it — after the rename the
    package no longer imports, so *every* test fails, not just the video ones;
  - `tests/unit/test_render_guard.py:22` imports `render_clip`;
  - `tests/unit/test_cli.py:67` does `monkeypatch.setattr(cli, "render_clip", render)`;
  - `tests/integration/test_video.py:90` asserts the output's audio `codec_name == "aac"`;
  - `tests/integration/test_cli_e2e.py` probes the CLI's `.mp4` output with `probe_source`, which
    reads `nb_frames` — a field Matroska does not reliably carry.
  Criterion 2.7 demands `REEL_REQUIRE_SOURCE=1 uv run pytest` passes at the end of Phase 2. As
  scoped it cannot. Phases 2 and 3 collapse into one commit, which is the thing the phase split
  exists to prevent.
- **Fix A ⭐ Recommended**: Make Phase 2 purely additive. It adds `render_part`, the concat list
  builder and the join **next to** the existing `render_clip`, touching no call site; Phase 3 then
  switches the CLI to the reel route, deletes `render_clip`, and takes Phase 5's item #2 ("existing
  render tests follow the part") with it — the tests move in the same commit as the code they pin.
  - Strength: Each phase is green on its own; the per-window render keeps a working caller until
    there is a replacement for it; Phase 5 is left with only what needs the real recording.
  - Tradeoff: `video.py` briefly holds two render functions, and Phase 3 grows by the test move.
  - Confidence: HIGH — the breakages above are all mechanical and verified at the named lines.
  - Blind spot: Whether `probe_source` works on the Matroska part at all (it needs `nb_frames`) —
    Phase 2's criterion 2.8 asserts "the frame count the window asks for" and must use
    `_count_frames`, not `probe_source`.
- **Fix B**: Keep the rename in Phase 2 but widen its file list to `cli.py`, `tests/unit/test_cli.py`,
  `tests/unit/test_render_guard.py` and `tests/integration/test_video.py`, and move the CLI onto the
  join in the same phase.
  - Strength: One container change, one commit, no transitional second function.
  - Tradeoff: Phase 2 becomes the phase that also rewires the CLI — the F5 boundary blurs and the
    commit is the largest in the slice.
  - Confidence: MEDIUM — workable, but it merges what Phase 3 exists to separate.
  - Blind spot: The e2e byte-identity test would then be pinning the new route a phase before it is
    orchestrated.
- **Decision**: FIXED via Fix A — Phase 2 is additive (`render_part`, the list builder and the join beside `render_clip`, no call site touched, criterion 2.12 pins it); Phase 3 gains item #4, which deletes `render_clip` and moves its tests; criterion 2.8 now counts with `_count_frames`.

### F3 — The subset reel's byte identity is promised but no criterion tests it

- **Severity**: ❌ CRITICAL
- **Impact**: 🏃 LOW — quick decision; fix is obvious and narrowly scoped
- **Dimension**: End-State Alignment
- **Location**: Phase 5 criteria 5.6 and 5.8; `plan-brief.md` → Open Risks, first bullet
- **Detail**: The brief states the one thing in this slice that is an inference rather than a
  measurement — "a reel of windows {1,2,4} is the same file whether 3 failed or was never named" is
  derived from two measured facts, and the subset case itself was never run twice — and says
  outright: "Phase 5 turns it into a test". Phase 5 does not. 5.6 runs the **three-window** command
  twice; 5.8 runs the dropped-window case **once** and only asserts the reel has two windows and
  names the dropped one. Constraint 6 in `change.md` ("the result must not depend on whether a
  failed window was ever attempted") is therefore the only requirement of this slice left unverified
  at the end of it.
- **Fix**: Add criterion 5.x to Phase 5: the two-window reel produced by a three-window run that
  drops one is byte-identical to the reel of those same two windows named alone. The parts are
  short, so this is one extra render pass, not a new fixture.
- **Decision**: FIXED — Phase 5 criterion 5.10: the two-window reel from a three-window run is byte-identical to the reel of those two windows named alone.

### F4 — Criterion 3.6 (`check_follow` on the route to every render) has no mechanism

- **Severity**: ⚠️ WARNING
- **Impact**: 🔎 MEDIUM — real tradeoff; pause to reason through it
- **Dimension**: Plan Completeness
- **Location**: Phase 3 → Success Criteria, "`check_follow` is still called on the route to every
  render"; Changes Required #1 (`plan.md:359-360`)
- **Detail**: This is the one constraint `change.md` singles out as non-negotiable (S-02 review F4:
  the right edge is enforced there and nowhere else), and after F5 it is also the constraint most
  easily lost, because the sequence moves file. The criterion is stated as a fact to be true, not as
  something a command checks. Nothing pins it today either: `check_follow` appears in
  `tests/unit/test_camera.py`, `tests/integration/test_camera_path.py` and
  `tests/integration/test_tracking.py` — all of them testing the function itself, none testing that
  the render route passes through it. The nearest thing, `tests/unit/test_cli.py:67`, monkeypatches
  `cli.render_clip` and will itself be rewritten in this phase. So the plan asserts the property at
  exactly the moment its only incidental cover disappears.
- **Fix A ⭐ Recommended**: Name the test in Phase 3 #1: a unit test against the new shell function
  with a geometry that fails `check_follow`, monkeypatching the render, asserting the render is
  never called and the window comes back as a camera-path drop. Replace criterion 3.6 with that
  test's name.
  - Strength: Turns the slice's hardest-to-see invariant into a red test if someone reorders the
    sequence; costs one unit test with no ffmpeg.
  - Tradeoff: None material.
  - Confidence: HIGH — the existing `test_cli.py` monkeypatch shows the shape works at this seam.
  - Blind spot: It pins "not called", not "called with the checked geometry"; the stronger assertion
    is that the windows handed to the render are the object `check_follow` passed.
- **Fix B**: Keep 3.6 as a static check — a test that greps the shell module for the call order.
  - Strength: Cheap and cannot be satisfied by accident.
  - Tradeoff: Pins text, not behaviour; rots on any rename.
  - Confidence: LOW — this project's tests pin behaviour everywhere else.
  - Blind spot: Would pass if the call existed on a branch the render never takes.
- **Decision**: FIXED via Fix A — Phase 3 #1 names `test_render_is_never_reached_when_check_follow_fails` and takes the stronger assertion too (the render receives the geometry object the check was given); criterion 3.6 is now that test.

### F5 — The shell-level "source is the output" guard loses its subject, and the plan does not move it

- **Severity**: ⚠️ WARNING
- **Impact**: 🔎 MEDIUM — real tradeoff; pause to reason through it
- **Dimension**: Blind Spots
- **Location**: Phase 2 #3 (the join contract, `plan.md:303-311`); Phase 5 #2 (`:509-518`)
- **Detail**: `_publishing` refuses to render when `source` resolves to the output or its partial
  file (`shell/video.py:143-146`), pinned by `test_source_named_as_the_partial_file_survives`
  (`tests/integration/test_video.py:151-158`). It is the shell's own copy of the protection
  `cli._path_problem` performs — deliberately duplicated, as both docstrings say, because the output
  is renamed over and the partial file is removed.
  After this slice the per-window render publishes into a **temporary part path**, so that guard can
  never fire for anything the user owns: comparing the recording to a path under a fresh temporary
  directory is always false. The deliverable is published by the join, and the join's contract in
  Phase 2 #3 does not say what it passes as `_publishing`'s `source`. Phase 5 #2 moves only
  `test_failed_render_leaves_existing_output_untouched` and does not mention this one. The engine
  silently drops from two independent defences of the recording to one.
- **Fix**: State in Phase 2 #3 that the join passes the **recording** as `_publishing`'s `source`,
  and in the test move (Phase 3 under F2's Fix A) carry
  `test_source_named_as_the_partial_file_survives` over to the join with its assertion intact.
  - Strength: Keeps the duplication that `shell/video.py`'s docstring describes as intentional.
  - Tradeoff: The join signature gains an argument it does not otherwise need.
  - Confidence: HIGH — the guard and its test are both at the named lines.
  - Blind spot: The tracking file is protected only by `cli._path_problem`; that is already true
    today and this slice does not change it.
- **Decision**: FIXED — Phase 2 #3 states the join passes the recording as `_publishing`'s `source` (criterion 2.11), and `test_source_named_as_the_partial_file_survives` moves to the join in Phase 3 #4.

### F6 — Two stale "10%" figures survive the cost-model recalibration

- **Severity**: ⚠️ WARNING
- **Impact**: 🏃 LOW — quick decision; fix is obvious and narrowly scoped
- **Dimension**: Plan Completeness
- **Location**: `plan.md:46` (Current State Analysis) and `plan.md:121` (What We're NOT Doing)
- **Detail**: Commit `b10e99c` recalibrated the cost model to the product's real shape (four ~15 s
  moments, a ~90 s reel) and the Performance section now says the tracking reads are **20%** of the
  run there, ending with "worth re-reading with these proportions rather than the 10% figure". Two
  earlier passages still carry the superseded number unqualified: `:46` "For 3-5 windows it is
  roughly 10% of the reel's time", and — more consequentially — `:121`, where "Research measured the
  reads at about 10% of the reels in scope" is the **stated reason** for not pulling the single-pass
  lever. The plan's own conclusion now rests on a figure the plan elsewhere retires.
- **Fix**: At `:46` write "about 10% of a reel of 60 s windows and about 20% at the product's shape
  (see Performance Considerations)". At `:121` keep the decision but rest it on what still holds:
  the guardrail is met at every measured shape, so the lever is recorded, not pulled — and name the
  proportion as 20%, not 10%.
- **Decision**: FIXED — both passages qualified: `:46` now says 10% at 60 s windows and 20% at the product's shape, `:121` rests the decision on the guardrail holding at every measured shape.

### F7 — V2 is not distinguishable by a script, and `error:` on exit 0 contradicts the CLI's own contract

- **Severity**: ⚠️ WARNING
- **Impact**: 🔎 MEDIUM — real tradeoff; pause to reason through it
- **Dimension**: End-State Alignment
- **Location**: Settled decisions V2 (`plan.md:161-163`); Phase 4 #2; criterion 4.9
- **Detail**: Two things follow from V2 that the plan does not say out loud.
  (a) **A caller cannot tell a complete reel from a subset reel.** Both exit 0. Research set this out
  as variant (a) with exactly this consequence ("a script or S-06's harness sees success; a missing
  window is only visible to someone reading stderr"), and the choice is defensible — but the plan
  then requires nothing on stdout that makes the gap machine-legible either: criterion 4.9 asks for
  "the kept windows in order", which a script can only interpret by knowing how many it asked for.
  S-06's harness is the first consumer and is a sibling of this engine.
  (b) **`error: …` lines accompany an exit 0 run.** `cli.py`'s module docstring states the engine's
  contract as "Engine errors are returned by `main` as an exit code with one `error: ...` line on
  stderr", and `_fail` couples the message to a non-zero code. V2 breaks that pairing. No phase
  updates the docstring, and Phase 3 explicitly aims to reduce `cli.py` "to argument parsing, path
  checks and formatting, as the module's own docstring already claims it is" — while leaving that
  docstring wrong in a new way.
- **Fix A ⭐ Recommended**: Keep exit 0 (the user settled it), and make the gap legible without a new
  exit code: the stdout success line states the count it holds against the count asked for
  (e.g. "2 of 3 windows"), criterion 4.9 asserts that, and Phase 4 adds the one-line docstring
  amendment saying a dropped window prints `error: …` on stderr with exit 0.
  - Strength: A caller reads one number from stdout instead of parsing stderr; the contract document
    stops lying; no third exit code, which is what V3's reasoning depends on.
  - Tradeoff: Touches the pinned stdout format — the existing e2e assertions match substrings of it,
    so the addition has to go where it does not break them.
  - Confidence: HIGH — `tests/integration/test_cli_e2e.py` asserts with `in out`, so an added clause
    is safe if the existing phrases stay contiguous.
  - Blind spot: Whether S-06's harness reads stdout at all is unknown; nobody has written it.
- **Fix B**: Take research's variant (b) — a distinct exit code (3) for a subset reel.
  - Strength: The cleanest signal; "complete / partial / nothing" separate without text parsing.
  - Tradeoff: Reopens a decision the user already settled, and a caller treating non-zero as failure
    discards a usable reel — the reason it was rejected.
  - Confidence: MEDIUM — technically trivial, but it is a product reversal, not a plan fix.
  - Blind spot: None significant.
- **Decision**: FIXED via Fix A — V2 keeps exit 0; the stdout line states the kept count against the asked count (`2 of 3 windows`, criterion 4.9) and Phase 4 amends `cli.py`'s module docstring (criterion 4.13).

### F8 — Criterion 5.9 puts a ~3.5-minute real render into the suite that runs before every commit

- **Severity**: ⚠️ WARNING
- **Impact**: 🏃 LOW — quick decision; fix is obvious and narrowly scoped
- **Dimension**: Plan Completeness
- **Location**: Phase 5 → Automated Verification, "The reel's wall-clock stays in minutes for the two
  evaluation windows"
- **Detail**: Two problems in one line. First, it is listed as **automated** but is not an assertion:
  "stays in minutes" has no threshold a test can fail on. Second, the two evaluation windows are 60 s
  each; research measured that reel at 182-200 s of rendering plus the reads. `CLAUDE.md` requires
  `REEL_REQUIRE_SOURCE=1 uv run pytest` to pass before **every** commit, and the existing integration
  tier deliberately uses 2 s windows (`tests/integration/test_cli_e2e.py:1`: "2 s windows only").
  This single criterion would multiply the pre-commit suite's runtime by an order of magnitude for
  every later slice.
- **Fix**: Move it to Manual Verification next to 5.14, which already covers producing that exact
  reel for S-06 — one render, done by hand, timed once. If an automated guardrail is wanted, assert a
  concrete bound on the **short** three-window reel instead (e.g. under 3× its own duration), which
  the suite already renders.
- **Decision**: FIXED — the wall-clock of the evaluation-window reel moves to Manual (5.16); the automated tier gets a concrete bound on the short three-window reel (5.11).

### F9 — The run-level branch of the drop decision has no production caller, and criterion 1.9 cannot fail

- **Severity**: 💡 OBSERVATION
- **Impact**: 🏃 LOW — quick decision; fix is obvious and narrowly scoped
- **Dimension**: Lean Execution
- **Location**: Phase 1 #2 (`plan.md:228-237`); criterion 1.9
- **Detail**: Phase 1 builds an enumeration of failure reasons plus "a predicate saying whether a
  reason drops only its window or refuses the whole run, encoding settled decision V1". But under V1
  the run-level reasons (malformed, reversed, out of range) are caught by the CLI's pre-check before
  the per-window stage is ever entered — the predicate's run-level branch is never consulted in
  production. And criterion 1.9 ("every failure reason is classified, with no reason unclassified")
  is vacuous as stated: the enum defines its own universe, so it is true by construction. Note also
  that the enum list omits `FramingError`, which `cli.py:173` maps to exit 2 today.
  The decision table is good design, but as planned it is a table with one live column and a test
  that cannot go red.
- **Fix**: Give the predicate its caller — Phase 4's pre-check decides "refuse the run" by asking it,
  so V1 has one home — and move the totality check to Phase 3, where it bites: a test that every
  exception class `shell/reel.py` catches maps to a reason, so adding an exception without
  classifying it fails.
- **Decision**: FIXED — Phase 4's pre-check asks the predicate what to refuse, the totality check moves to Phase 3 (criterion 3.7) as a test over the exceptions `shell/reel.py` catches, and `FramingError` joins the enumeration.

### F10 — The part naming scheme inside the temporary directory is unspecified

- **Severity**: 💡 OBSERVATION
- **Impact**: 🏃 LOW — quick decision; fix is obvious and narrowly scoped
- **Dimension**: Plan Completeness
- **Location**: Phase 3 #2 (`plan.md:365-373`); Critical Implementation Details (`:190-192`)
- **Detail**: The plan says where parts live and that the directory is always removed, but never says
  what a part is called. V5 accepts repeated and overlapping windows, so two entries can carry the
  same window text or the same frame range; and the concat list is built from the part paths, which
  is the artefact byte identity depends on. Naming from the window text would make the list depend on
  how the user typed the window rather than on what it resolves to.
- **Fix**: State in Phase 3 #2 that parts are named by their **position in the sorted list**
  (`part-000.mkv`, …), which is collision-free for duplicates, independent of the typed text, and
  makes the concat list's own text deterministic.
- **Decision**: FIXED — Phase 3 #2: parts are named by their position in the sorted list (`part-000.mkv`, …).
