# Phase 5 viewing (row 5.10) — and the open question it left

**Status: the one finding of the S-04 implementation review that was not closed (F6). Written as a
return point, so that S-06 does not have to reconstruct it.** Nothing here is work in progress;
it becomes work only under the condition in the last section.

## 1. What was watched, and what was said

Material: `out/s04-A.mp4` and `out/s04-B.mp4` — windows A (06:10–07:10) and B (18:35–19:35),
rendered by the product command with no params at all, so with the phase-4 verdict as the default
(`operator-travel`, floor 486 px). This is the plan's own closing check: "the two final clips,
rendered with the default rule, still look like the Phase 4 verdict".

Each clip was watched **on its own, at its full size** — not as one half of a side-by-side pair,
which is how every clip in phase 4 was watched. That difference is the point of section 2.

What the user said, as recorded on 2026-12-12 and not paraphrased further:

- they raised **a feeling of more shake** than the earlier finals;
- they then accepted the row with **"załóżmy że jest okej"** ("let's assume it's okay").

Nothing else about steadiness was said at 5.10, and no judgement was recorded for or against any
constant. The acceptance is real and the slice shipped on it; the impression was not retracted.

What was checked in response, and what it settles: the two files are **byte-identical (sha256)**
to `out/s04/A-operator-travel-486.mp4` and `out/s04/B-operator-travel-486.mp4`, the phase-4
candidates the user had called "much smaller [tremor], practically not visible". That establishes
that phase 5 did not change the picture — the default wiring is faithful. It does **not** establish
that the clips are steady, and it does not explain the impression: the same pixels were read two
ways, and the question is why.

## 2. Why this is not closed: the evidence is asymmetric

The acceptance evidence for steadiness and the one contrary impression were not gathered the
same way, and the difference runs the wrong way:

| | Phase 4 (points 4.1–4.3, the basis for the verdict **and** for calling roadmap Question 7 resolved) | Phase 5 (row 5.10) |
| --- | --- | --- |
| What was on screen | eight `hstack` pairs, 2160x1920 — two 1080-wide clips side by side | one clip, 1080x1920, by itself |
| Effective size of each clip | about half width on any screen | full |
| Verdict on steadiness | "much smaller, practically not visible"; the route "worked in 100%" | **a feeling of more shake** |

Halving a picture is the most effective way there is to hide sub-pixel tremor and scaler crawl.
So the one viewing conducted at the size the product is actually delivered at is the one that read
as shakier — and it is the only such viewing there has been. This is the reason the matter stays
open; it is not a procedural quibble about note-keeping.

## 3. What is known, so nobody starts from zero

Measured during the implementation review (2026-12-12), on both evaluation windows, in output
pixels, by `tests/metrics.py::tremor`:

- **The vertical tremor is entirely the zoom's contribution.** 0.000 px RMS at a fixed width
  against 0.21–0.32 px RMS at the default rule, jumps to 0.99 px. With a still width `scaled_h`
  and the crop's `y` are rounded once and never again; a width that moves re-rounds them —
  801–901 times per 3 000-frame window.
- **Horizontally nothing changed**: 0.27–0.30 px RMS either way.
- **The honest total** — a point at the crop's corner, both axes — is **0.37 px (A) and 0.44 px (B)
  at the default, against 0.28 px at a fixed width**. The route this replaced measured 1.00–1.33 px,
  so the slice's gain is real and large; but the plan's "independent of width" does not hold in the
  corner, and the headroom behind the ≤ 0.5 px claim is **0.06 px**, not the 0.22 px the horizontal
  figure alone suggested.
- Both axes and the corner are now asserted (`tests/integration/test_camera_path.py`, bounds
  0.5 px RMS per axis and at the corner, 1.6 px horizontal and 1.3 px vertical jumps). Replacing
  the floor in `y = (scaled_h - OUT_H) // 2` with `numpy.round` fails all four adaptive-rule
  tremor tests, so the bound has teeth.
- A caution for whoever quotes these numbers: the RMS includes a **static placement offset** the
  eye cannot see (0.09–0.18 px in y, ~0 in x here; on a constant-width path the vertical RMS is
  that offset entirely, with zero motion). The **jump** is the figure that answers "does the
  picture move".
- **The second candidate cause is unmeasured, and it is the first thing to measure if anyone
  returns.** The whole picture is resampled at a new scale factor 801–901 times per window.
  Scaler aliasing — grass crawling or shimmering as the scale steps — is a different mechanism
  from geometric rounding, is not captured by any metric in this repository, and could easily be
  the larger term. Phase 4's point 4.3 looked for exactly this by eye and found nothing, but it
  looked at half-width pairs.

Also still unexamined, from the same viewing round and for the same reason: points **4.5**
(window B's goalmouth tightness) and **4.6** (window A's dead time), neither discussed by the user.

## 4. The condition for coming back

This stays a note unless the following happens.

**Trigger.** During S-06's viewing, watch one S-04 clip at full size next to `out/s04/A-fixed.mp4`
or `B-fixed.mp4` (the fixed-width render of the same window, same route) at the **same** size —
not as an `hstack` pair, but one after the other, each full frame. Ten seconds of a stretch where
the width is moving is enough: window A t=14–18 s or t=34–41 s, window B t=52–56 s.

**What makes it real work.** Any of these turns it into a slice:

- the adaptive clip reads as less steady than the fixed one *at equal size* — that is the
  comparison phase 4 never made;
- the turf crawls or shimmers while the width moves and is still while it does not — that points
  at scaler aliasing, not at the geometry, and the first step is then to measure it (frame-to-frame
  difference on a static region, split by whether the scale changed on that frame) before touching
  anything;
- the impression survives on material other than these two windows.

**What closes it instead.** The two read the same at equal size: the 5.10 impression was the
viewing, not the artefact. Record that here and the question is answered.

**What not to do either way.** Do not tune the geometry or the zoom rule against the impression
alone. The bound is met, the figures above are the whole of what is known, and the second
candidate cause has not been measured — fitting a fix to a guess is what this note exists to
prevent. Roadmap Open Question 8 holds the same conclusion in one paragraph.
