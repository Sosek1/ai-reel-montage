# Phase 4 viewing verdict (user, 2026-12-02)

Clips watched: `out/s03-A.mp4`, `out/s03-B.mp4` against `out/s03-research/` (raw S-02, L2 0.25 Hz,
L1 straight pans). Recorded as given, for `/10x-impl-review`. No constant was changed in this phase.

| Point | Verdict |
| --- | --- |
| 4.9 deliberate camera work, jitter gone | Much better than raw, comparable to the research clip. **Partly**: a small residual tremor remains. Reads like a good phone held by hand, everything stays sharp, not static and not strongly shaking, but not a gimbal. Not reduced to zero. |
| 4.10 character of the comparison clips | Yes, very similar to the research L2 0.25 Hz clips. |
| 4.11 A, first half second | Yes. No lurch; a calm pan right towards the ball (which is in the goal). Tolerated for now. |
| 4.12 A, 5-10 s swing | Yes, accepted false detection. |
| 4.13 A, 49-60 s, 2 px stepping | Not visible as judder; only the same slight tremor as everywhere else. |
| 4.14 B, 53-57 s stop at the edge | Not a snap; it is smoothed out. Reads as a zoom-like move onto the ball, then the camera follows it right "as if kicked" and left again to the ball behind the goal. |
| 4.15 ball never read as lost | Yes. The camera does not lose the ball. It loses track when more than one ball is in frame. Once in the first clip the ball was on the edge and a cross was not visible. |
| 4.16 runner-up (straight pans) | Nothing argues for it; this path is fine. User's standing view: parameters should be adapted per clip to what happens in it. |

## For `/10x-impl-review`

- Residual small tremor (4.9) is the one open quality point. Candidates are the 2 px even-pixel
  stepping and the cut-off; the user did not name a cause and wants no change in this slice.
- Per-clip parameter choice (4.16) is already out of scope here (`PathParams` is data); the user
  repeats that it is wanted later.
- 4.15: a cross at the frame edge in window A was not visible once; the ball was on the 280 px
  limit. Possible note for S-04 (zoom) / limit discussion.
