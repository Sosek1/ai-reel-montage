# Phase 4 viewing — re-rendered pairs on the scale route (verdict: operator-travel, 486 px, user 2026-12-12)

Material: `out/s04/` (ten clips) and `out/s04/pairs/` (eight pairs, left | right as named), git-ignored.
Rendered 2026-12-06 through the product code (`load_ball_track` → `camera_path` → `scale_geometry`
→ `check_follow` → `render_clip`) with explicit `PathParams`; nothing computed by helper scripts.
Windows A = 06:10-07:10 (frames 18 500-21 500), B = 18:35-19:35 (55 750-58 750). No constant was
changed in this phase. Old-route clips for comparison: `out/s04-research/pairs/`.

## Checks and render times (snippet output, exit 0)

| Clip | tracked | inside | fallback | passed | render | width px |
| --- | --- | --- | --- | --- | --- | --- |
| A-fixed | 2975 | 2975 | 25 | yes | 80.8 s | 608-608 |
| A-operator (426) | 2975 | 2975 | 25 | yes | 86.4 s | 426-608 |
| A-operator-travel (426) | 2975 | 2975 | 25 | yes | 84.3 s | 426-608 |
| A-operator-486 | 2975 | 2975 | 25 | yes | 87.6 s | 486-608 |
| A-operator-travel-486 | 2975 | 2975 | 25 | yes | 85.8 s | 486-608 |
| B-fixed | 3000 | 3000 | 0 | yes | 82.9 s | 608-608 |
| B-operator (426) | 3000 | 3000 | 0 | yes | 86.9 s | 426-608 |
| B-operator-travel (426) | 3000 | 3000 | 0 | yes | 86.7 s | 533-608 |
| B-operator-486 | 3000 | 3000 | 0 | yes | 87.4 s | 486-608 |
| B-operator-travel-486 | 3000 | 3000 | 0 | yes | 85.7 s | 533-608 |

Total 14 min 31 s for the ten. Gate before commit: ruff check, ruff format, mypy clean; `REEL_REQUIRE_SOURCE=1 uv run pytest` 258 passed in 177 s. Eight pairs built with ffmpeg `hstack` (2160x1920, 3000 frames).
Width is `path.width` (unrounded, per frame). B-travel at 426 never goes below 533 px: the travel
envelope holds window B calm, as research finding 7 said.

## What to watch, in this order

Watch `A-fixed-vs-operator` first — that pair is the whole question. Left is fixed 608 px, right
is the operator rule at the 426 px floor.

1. **4.1 `A-fixed-vs-operator` and `B-fixed-vs-operator`: does the adaptive side shake more than
   the fixed side?** Research's verdict on the old route was "closer, as intended, but shakier".
   The route measured 1.00-1.33 → 0.29-0.37 px RMS.
2. **4.2 Same pairs, old route next to new** (`out/s04-research/pairs/A-fixed-vs-operator.mp4`
   against `out/s04/pairs/A-fixed-vs-operator.mp4`): does the new one read as steady?
3. **4.3 Turf while the width moves** (a rescaled picture could shimmer locally; the planning
   figure was whole-frame): window A t=14-18 s and t=34-41 s, window B t=52-56 s. Any flicker or
   crawl on the grass on the right side that the left does not have is a finding against the
   route decision, not against a constant.
4. **4.4 Verdict on the rule**: (a) operator-led, (b) operator∨travel, (c) keep the width fixed.
   Look at `{A,B}-fixed-vs-operator-travel` and `{A,B}-operator-vs-operator-travel` after the
   first pair.
5. **4.5 Window B, t≈56 s** (goalmouth at 426 px): losing the group around the ball while the ball
   stays in frame — acceptable, or should tightness be bounded? `B-operator-426-vs-operator-486`
   shows the bounded version.
6. **4.6 Window A, t=41-60 s (dead time)**: maximally tight over a dead ball — as accepted in
   planning, or does it change the verdict?
7. **4.7 Zoom rate r = 0.1**: reads as an operator breathing with the game, or as a mechanical
   push? If mechanical, the slice returns to `/10x-plan` for a second candidate rate.
8. **4.8 Floor**: `{A,B}-operator-426-vs-operator-486` — is 426 px (2.54× upscale) detail
   acceptable on tight stretches, or is 486 px (2.22×) the floor?

## Verdict (to fill in by the user)

| Point | Verdict |
| --- | --- |
| 4.1 adaptive shakes more than fixed? | No. Tremor "much smaller, practically not visible"; the new route worked "in 100%". |
| 4.2 new route steady next to old | Yes (same remark). |
| 4.3 turf during width changes | No flicker reported. |
| 4.4 **rule** (a / b / c) | **(b) operator∨travel** — "the most balanced of the three". Every variant from this iteration was called sufficient. |
| 4.5 B goalmouth at 426 | Not discussed separately; tighter variants judged to darken colours slightly, so tightness is bounded. |
| 4.6 A dead time | Not discussed; no objection raised. |
| 4.7 rate r = 0.1 | **Confirmed by the user 2026-12-12** (after phase 4, during the review triage): the rate reads as intended and stays at r = 0.1 e-folds/s. |
| 4.8 **floor** (426 / 486) | **486** — more zoom slightly darkens colours. |

Also noted: a cross played from outside the picture cuts the player off in every variant, so
the rule does not affect it (pair `A-fixed-vs-operator-travel`).

Chosen rule: **operator-travel**   Chosen floor: **486 px** (confirmed by the user, 2026-12-12)
Chosen rate: **r = 0.1 e-folds/s** (confirmed by the user, 2026-12-12, after this phase)

Still open, with no user judgement recorded either way: **4.5** (window B's goalmouth tightness)
and **4.6** (window A's dead time). S-06 is pointed at both from the roadmap.

Consequences, from the plan: a "no" on 4.1-4.3 goes back to the plan as a finding against the
route, not into a constant. A "mechanical" on 4.7 returns the slice to `/10x-plan` for a second
rate candidate. Option (c) is legitimate: Phase 5 then ships the route and the mechanism, the
roadmap says S-04 delivered no zoom, and S-06 is told so.

Extra for the user: `out/s04/pairs/B-raw-vs-final.mp4` — window B uncut-by-camera centre crop (S-01,
no tracking) on the left, `B-operator-travel-486` on the right.

## Render snippet (run from the repository root with `uv run python`)

```python
"""Phase 4 render snippet: ten candidate clips through the product pipeline, no CLI flags."""
import glob
import sys
import time
from fractions import Fraction
from pathlib import Path

from ai_reel_montage.core.camera import (
    PathParams, ball_centre, ball_centre_y, camera_path, check_follow, context_frames, scale_geometry,
)
from ai_reel_montage.core.framing import centre_crop
from ai_reel_montage.core.window import FrameRange
from ai_reel_montage.shell.tracking import load_ball_track
from ai_reel_montage.shell.video import probe_source, render_clip

D = glob.glob("transfer-01a1f923")[0]
SRC = Path(glob.glob(f"{D}/*.mp4")[0])
TRK = Path(f"{D}/full_match_tracks.json")
WINDOWS = {"A": FrameRange(18_500, 3_000), "B": FrameRange(55_750, 3_000)}  # 6:10-7:10, 18:35-19:35
CANDIDATES = {
    "fixed": PathParams(rule="fixed"),
    "operator": PathParams(rule="operator", w_min=426.0),
    "operator-travel": PathParams(rule="operator-travel", w_min=426.0),
    "operator-486": PathParams(rule="operator", w_min=486.0),
    "operator-travel-486": PathParams(rule="operator-travel", w_min=486.0),
}
OUT = Path("out/s04")
info = probe_source(SRC)
fps, W, H = info.fps, info.width, info.height
failed = False
for wname, frames in WINDOWS.items():
    for cname, params in CANDIDATES.items():
        track = load_ball_track(TRK, frames, fps, context_frames(fps, params))
        path = camera_path(frames, track, W, H, fps, params)
        windows = scale_geometry(path, W, H)
        chk = check_follow(windows, path, ball_centre(frames, track), ball_centre_y(frames, track), W, H)
        out = OUT / f"{wname}-{cname}.mp4"
        t0 = time.monotonic()
        if chk.passed:
            render_clip(SRC, frames, fps, centre_crop(W, H), out, windows=windows)
        dt = time.monotonic() - t0
        print(f"{out.name}: tracked={chk.tracked} inside={chk.inside} fallback={chk.fallback} "
              f"passed={chk.passed} render={dt:.1f}s width={path.width.min():.0f}-{path.width.max():.0f}", flush=True)
        failed |= not chk.passed
sys.exit(1 if failed else 0)
```

The eight pairs: for each window `W` in A, B and each `(L, R)` in `(fixed, operator)`,
`(fixed, operator-travel)`, `(operator, operator-travel)`, `(operator, operator-486)`:
`ffmpeg -i W-L.mp4 -i W-R.mp4 -filter_complex hstack=inputs=2 -c:v libx264 -preset fast -crf 20 -pix_fmt yuv420p pairs/W-L-vs-R.mp4`
(the last pair is named `W-operator-426-vs-operator-486`).
