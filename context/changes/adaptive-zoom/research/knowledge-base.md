---
date: 2026-12-03
stage: "2 of 3 — documentation knowledge base (Context7)"
change_id: adaptive-zoom
slice: S-04
researcher: Claude (session run for Bartosz Sosin)
git_commit: a3a6fda
status: complete
next_stage: "3 of 3 — synthesis via /10x-research, separate session, Fable"
---

# Knowledge base: S-04 adaptive-zoom (research stage 2 of 3)

## What this document is

Stage 2 of the three-stage technique research that `CLAUDE.md` rule 6 prescribes. Stage 1
(`research/web-findings.md`) collected what the literature says and left the worklist
"Libraries and modules for stage 2 (Context7)". This document works that list and answers, per
function or filter: signature and options, defaults, edge and invalid-input behaviour, what the
documentation says about reproducibility, availability at the pinned version, and cost at our
scale.

Stage 1's open point 9 — **whether ffmpeg's `crop` can take a per-frame width at all** — was
given priority, because nothing else has anywhere to land if it cannot. It is answered in Part A
and the answer is *not the obvious one*: `crop`'s `w` is **not** a per-frame expression, but it
**is** a runtime command, and that route works.

**It does not choose a signal, a technique or an architecture, and it recommends nothing.** That
is stage 3 (`/10x-research`) and `/10x-plan`.

### What was and was not touched

Nothing was run against `transfer-01a1f923/`, no project clip was rendered, and no production
code was written or changed. Every [FACT] below comes from the session scratchpad
(`…/scratchpad/ffx/`) against **synthetic material**: a `testsrc2` 1920x1080 50 fps clip encoded
with this repository's own render flags, and synthetic numpy arrays. Measurements on the real
recording and the real tracking file belong to stage 3.

### Sources and how they are labelled

| Label | Meaning |
| --- | --- |
| **[C7]** | Context7 MCP, with the library ID and the upstream page the snippet came from. |
| **[DOC]** | Official docstring / `-h filter=` help of the tool **as installed** here. |
| **[FACT]** | Established by running the tool on synthetic material in the scratchpad: existence, acceptance of an argument, observed behaviour, repeat-run hash, wall time. |
| **[INF]** | My inference from the above. Not documentation. |

Context7 library IDs used: `/websites/ffmpeg_ffmpeg-all`, `/scipy/scipy/v1.18.1`,
`/icrar/ijson`.

### Versions in play

[FACT, read from the live environment] `ffmpeg 8.0.1-3ubuntu2`; **scipy 1.18.1**, **numpy 2.5.5**,
**ijson 3.6.0** with backend `yajl2_c`. Every function below was confirmed importable with a live
signature at those pins. `uv.lock` is unchanged by this session.

---

## Part A — the render route: can a per-frame width reach ffmpeg?

This part answers stage 1's open point 9 and the part of `change.md` that says "the shell
(`shell/video.py`, `crop_x_expression`) has to carry a per-frame width to the render".

### A1. `crop` — `w` and `h` are **not** evaluated per frame

[C7 `/websites/ffmpeg_ffmpeg-all`, §39.47 crop] states it in the option text, twice:

- **`w`, `out_w`** — "This expression is evaluated during the filter configuration, **when the
  'w' or 'out_w' command is sent, or when the input frame size changes**."
- **`h`, `out_h`** — the same sentence.
- **`x`** — "This expression is evaluated **per-frame**." Same for **`y`**.

And on ordering: *"The expression for out_w may depend on the value of out_h … but they cannot
depend on x and y, as x and y are evaluated after out_w and out_h."*

So the S-02/S-03 trick — `crop=608:1080:x='<flat sum in n>':y=0` — **cannot be extended to the
width**. Putting `n` in `w` would evaluate it once, at configuration, and freeze that value.
`crop` has **no `eval` option** at all [DOC, `ffmpeg -h filter=crop`: only `out_w, w, out_h, h, x,
y, keep_aspect, exact`].

**Expression constants available to `crop`** [C7]: `x`, `y`, `in_w`/`iw`, `in_h`/`ih`,
`out_w`/`ow`, `out_h`/`oh`, `a`, `sar`, `dar`, `hsub`, `vsub`, **`n`** (input frame number, from
0), `pos` (deprecated), `t`.

### A2. …but `w` **is** a runtime command, and that route works

[C7 §39.47.2 Commands] "This filter supports the following commands: **w, out_w · h, out_h · x ·
y** … If the specified expression is not valid, it is kept at its current value."
[DOC] confirms it at this build: every one of `out_w, w, out_h, h, x, y` carries the `T` flag
(supports commands) in `ffmpeg -h filter=crop`; `keep_aspect` and `exact` do not.

Commands are delivered by the **`sendcmd`** filter placed before `crop` in the chain.

**`sendcmd` options** [DOC, `ffmpeg -h filter=sendcmd`]: `commands`/`c` (string) and
`filename`/`f` (a file). Nothing else.

**Command-file syntax** [C7, §sendcmd commands syntax]:

```
START[-END] [FLAGS] TARGET COMMAND ARG;
```

- The interval is `[START, END)`; `END` is optional and defaults to the maximum time.
- `FLAGS` defaults to `[enter]` — the command fires when the frame timestamp **enters** the
  interval. Other flags: `leave`, and `expr` (ARG is evaluated as an expression, with constants
  `PTS`, `N`, `T`, `TS`, `TE`, `TI`, `W`, `H`).
- `TARGET` is the filter class name (`crop`) or a named instance (`crop@zoom`).
- `#` to end of line is a comment.

**[FACT] It does what it says.** With a 3000-line file of the form `"<t> crop w <even px>;"`, one
line per output frame at 1/50 s steps, and the chain
`sendcmd=f=cmds.txt,crop=608:1080:x=…:y=0,scale=1080:1920,setsar=1`:

| What was checked | Result |
| --- | --- |
| Does the cropped frame size actually change per frame? | Yes. `showinfo` after `crop` reported `608x1080, 606x1080, 604x1080, …`, one distinct width per frame. |
| Does every frame get **its own** command (no drift, no skipped frame)? | Yes. Over 100 frames, **0 mismatches** against the intended width per frame index. |
| Does it survive `-ss` input seek, as `render_clip` uses it? | Yes. With `-ss 0.5` the frames enter the graph with PTS rebased to 0, so the command file is written in **clip-relative** seconds, exactly like `crop_x_expression`'s `n`. |
| Does the downstream `scale=1080:1920` cope with a changing input size? | Yes, 3000 frames rendered and the frame count checked. The encoder never sees the varying size. |
| Does `crop`'s own `n` (used by the existing x expression) keep counting across width commands? | Yes. `x='10*n'` and per-frame `w` commands ran together over 100 frames with `n` incrementing normally. |
| Byte-identical on a repeat run? | **Yes.** 3 runs of a 100-frame render → one sha256. 2 runs of a **3000-frame** render → one sha256 (`2e27dc64…`). Flags as the repo uses them: `-threads 1 -bitexact`. |
| Cost | 3000 frames of synthetic 1920x1080: **41.73 s** fixed crop vs **47.38 s** with the per-frame width (+14%). The two runs encode different content, so this is an upper-bound feel for the overhead, not an isolated measurement of it. |
| Argument-length limit | Gone. The command list is a **file** (`f=`), so `MAX_EXPRESSION_CHARS` (100 000, the Linux argv cap in `shell/video.py`) does not apply to it. 3000 lines = 65 500 bytes on disk. |

### A3. Three sharp edges of the command route — all [FACT]

These are the findings the plan has to design around.

1. **An odd width is silently rounded down, unless `exact=1`.** Commands `607, 605, 603` on a
   yuv420p stream produced `606, 604, 602` with the default `exact=0`; with `exact=1` they
   produced `607, 605, 603`. [C7] matches: *"exact — Enable exact cropping. If enabled,
   subsampled videos will be cropped at exact width/height/x/y as specified and will not be
   rounded to nearest smaller value. It defaults to 0."* The core already rounds crop x to even
   (`core/camera.py`, the module docstring); the **width** now needs the same treatment, or
   `exact=1` has to be opted into — and `exact=1` on 4:2:0 means an odd luma width over a
   half-resolution chroma plane, which was not examined here.

2. **A width command can silently move `x`.** With `x=1500` fixed and a command `crop w 800` on a
   1920-wide source (1500 + 800 = 2300 > 1920), ffmpeg emitted an 800x1080 frame whose pixels are
   **byte-identical to `crop=800:1080:x=1120`** — x was clamped to `in_w − w` without an error.
   [C7] documents it for x/y generally: *"If the evaluated value is not valid, it is approximated
   to the nearest valid value."* **Consequence:** if the core ever hands out a (width, x) pair
   whose right edge passes the picture edge, ffmpeg will quietly override the camera path rather
   than fail. This is the S-02 F4 right-edge follow-up (`change.md`) becoming a live, per-frame
   hazard, and `check_follow` is the only thing standing in front of it.

3. **An invalid width command is logged and ignored; the run still exits 0.** Commands
   `crop w 0`, `crop w -100` and `crop w nonsense` each printed one line (*"Invalid too big or non
   positive size for width '0'…"*, *"Error when evaluating the expression 'nonsense'"*) and the
   filter **kept the previous width**, as [C7] says it would. The process exited 0 and produced
   the full frame count. `render_clip`'s existing guard — count the frames of the partial file —
   **cannot see this**: the frame count is right, only the framing is wrong. Catching it needs
   either validation before the render or reading ffmpeg's stderr.

### A4. Alternative routes to a varying zoom, for completeness

Recorded because stage 1 named them; none is chosen here.

**`zoompan`** [C7 §39.296 + DOC]. Options: `zoom`/`z`, `x`, `y`, `d`, `s` (output size, default
`hd720`), `fps` (default `25`). The zoom expression **range is documented as 1–10**, default 1.
Constants include `in`, **`on`** (output frame count), `in_time`/`it`, `out_time`/`ot`, `x`, `y`,
`px`, `py`, `zoom`, `pzoom`, `duration`, `pduration`, `a`, `sar`, `dar`. There is **no `eval`
option**: the expressions are per input frame by construction, and the documented idiom for video
(rather than a still) is `d=1`.
[FACT] `zoompan=z='1+on/1000':d=1:x='iw/2-(iw/zoom/2)':y=0:s=608x1080:fps=50` ran and produced a
fixed 608x1080 output, **but it rewrote the timing**: output frames came out with `pts: 0,1,2,3…`
and `duration_time:0`, i.e. zoompan imposes its own `fps`/timebase rather than passing the
source's through. Stage 1's 2.6 reports from the FFmpeg source that `zoompan` computes its window
as integers and masks x/y to the chroma grid, which is the documented origin of its stepping; I
did not verify that in the source and did not measure the stepping.

**`scale` with `eval=frame`** [C7 scale > Options]. `eval` accepts `init` (default — "only
evaluate expressions once during the filter initialization **or when a command is processed**")
and `frame` ("evaluate expressions for each incoming frame"). So the whole picture can be scaled
by a per-frame factor and then cropped at a *fixed* 1080x1920 — which is a per-frame zoom with a
constant output size and no `sendcmd`.
[FACT] It works: `scale=w='601+n':h=1080:eval=frame` produced a different width on every frame.
Two edges: **`scale` does not round to even** — a constant `w=601` came out as `601x1080` on a
yuv420p stream — and its **`n` starts at 1 on the first output frame**, where `crop`'s `n` starts
at 0. Also note `scale` adjusts SAR to preserve display aspect ratio (observed `sar:8656/8655`
and similar), so `setsar=1` is not optional on this route. Scaling the full 1920x1080 picture
every frame, rather than a ~608 px strip, is the obvious cost; it was not measured.

**`perspective`** [C7]. Has `eval` with `init`/`frame`, `interpolation` ∈ {`linear` (default),
`cubic`}, `sense` ∈ {`source` (default), `destination`}, and corner expressions `x0..y3` whose
constants are only `W`, `H`, `in`, `on`. Stage 1's 2.6 cites two vendor write-ups measuring it at
0.011–0.1 px wobble against `zoompan`'s 0.27 px. **Not tested here.** Nothing in the documentation
speaks to how it interacts with `-bitexact`.

### A5. Two further facts about the render route

- **A filtergraph can be read from a file.** [DOC, `ffmpeg -h full`] `-filter_script` and
  `-filter_complex_script` are **deprecated** in favour of `-/filter` and `-/filter_complex`.
  [FACT] `-/filter graph.txt` rendered correctly. This is an independent way out of
  `MAX_EXPRESSION_CHARS` for the existing long x expression, whether or not the width route uses
  `sendcmd`.
- **`-reinit_filter`** [C7, Main options] is *input-side*: it reinitialises the graph when **input
  stream** parameters change mid-stream, and on reinitialisation "existing filter state is lost,
  like e.g. the frame count `n` reference available in some filters". Our source is one constant
  stream, so it did not fire in any test — but it is the documented mechanism by which an `n`
  counter can reset, and it is worth knowing that such a reset is possible at all.
- **`sws_flags` has a `bitexact` flag** [C7, sws_flags] alongside `accurate_rnd`. The repo relies
  on the global `-bitexact` today; whether the scaler flag adds anything on top is not stated in
  the documentation and was not tested. Scaler choice is `bicubic` by default; `scaler`/`sws_flags`
  accepts `fast_bilinear, bilinear, bicubic, point/neighbor, area, gaussian, sinc, lanczos,
  spline`.

---

## Part B — scipy and numpy, by module

Signatures below are `inspect.signature` at the installed pin [FACT]; option semantics are [DOC]
or [C7].

### B1. `scipy.optimize` — the constrained routes (T1, T2)

```
linprog(c, A_ub=None, b_ub=None, A_eq=None, b_eq=None, bounds=(0, None),
        method='highs', callback=None, options=None, x0=None, integrality=None)
lsq_linear(A, b, bounds=(-inf, inf), method='trf', tol=1e-10, lsq_solver=None,
           lsmr_tol=None, max_iter=None, verbose=0, *, lsmr_maxiter=None)
nnls(A, b, *, maxiter=None)
```

`linprog`'s `bounds` default is `(0, None)` [C7 tutorial/optimize.rst], i.e. non-negative
variables unless you say otherwise — a trap if you hand it a centre coordinate and forget.
`lsq_linear` exists since SciPy 0.17 and offers "a trust-region method as well as an
implementation of the Bounded-Variable Least-Squares (BVLS) algorithm" [C7
`/scipy/scipy/v1.18.1`, 0.17.0 release notes].

**The coupled-constraint question stage 1 asked** — can `x − s/2 ≤ ball` be expressed when BVLS
takes only box bounds? [INF, not from documentation] Yes, by a change of variables: solve for the
**crop edges** `l` and `r` instead of (centre, width). Then `l ≤ ball − m` and `r ≥ ball + m` are
box bounds on `l` and `r`, as are `l ≥ 0` and `r ≤ source_width`. What does **not** become a box
bound is a floor or ceiling on the width itself (`r − l ≥ w_min`), which stays a coupled linear
constraint and so needs `linprog`, `trust-constr`, or a penalty term.

**[FACT] Cost and determinism at our scale.**

| Problem | Size | Time | Repeat runs |
| --- | --- | --- | --- |
| `lsq_linear(method='trf')`, fit + second-difference penalty, lower bound = a per-sample envelope | n = 3000 | **3.65 s** | 3 runs, one hash. Bound respected exactly (0 samples below). |
| `linprog(method='highs')`, joint L1 on both edges, inclusion as box bounds, width floor/ceiling as `A_ub` rows (≈4 000 variables, ≈6 000 rows, sparse) | n = 1000 | **0.07 s** | 2 runs, one hash |
| the same, `method='highs-ds'` | n = 1000 | **0.07 s** | 2 runs, one hash — **identical to `'highs'`** |
| the same, `method='highs-ipm'` | n = 1000 | **0.16 s** | 2 runs, one hash — **different from the other two** |

The last row matters. My toy LP was degenerate (a pure L1 objective with no fit term, so the
optimum is a face, not a vertex): `highs`/`highs-ds` landed on the 900 px bound, `highs-ipm` on
720 px, both optimal, both reproducible, **both different**. [INF] Run-to-run reproducibility on
one build is therefore not the whole of "byte-identical output" for a solver route — the chosen
method is part of the contract, which is the same conclusion S-03's stage 2 reached (its open
point 7: name `highs-ds`, not `highs`). Reproducibility **across** a scipy upgrade was not tested
and cannot be established from documentation.

### B2. `scipy.ndimage` — the envelope route (T4)

```
maximum_filter1d(input, size, axis=-1, output=None, mode='reflect', cval=0.0, origin=0)
minimum_filter1d(...)   uniform_filter1d(...)   grey_dilation(input, size=None, footprint=None, …)
gaussian_filter1d(input, sigma, axis=-1, order=0, output=None, mode='reflect',
                  cval=0.0, truncate=4.0, *, radius=None)
```

Default `mode='reflect'` throughout. [FACT] All eight modes are accepted at this pin: `reflect`,
`constant`, `nearest`, `mirror`, `wrap`, `grid-mirror`, `grid-constant`, `grid-wrap`.
`gaussian_filter1d` has `order` (derivative order) and `truncate=4.0` / `radius`, so it is also a
derivative source for S1.

**Stage 1 flagged a guarantee to check: "a low-pass *after* a running max can dip below it".**
[FACT] On a 3000-sample random envelope with a size-25 running maximum, then smoothing:

| Smoother applied to the running max | Samples below the envelope | Worst dip |
| --- | --- | --- |
| `uniform_filter1d(size=25, mode='nearest')` | **0 of 3000** | 0.00 px |
| `gaussian_filter1d(sigma=8, mode='nearest')` | 74 of 3000 | **2.58 px** |
| `savgol_filter(51, 2)` | 65 of 3000 | **3.19 px** |

So the worry is real for the Gaussian and the Savitzky–Golay, and did not materialise for the
box filter at equal window length. [INF] **This is one synthetic series, not a proof.** A moving
average of a running maximum is not in general ≥ the original; nothing in the documentation
states a bound either way. If T4's "by construction" guarantee is wanted, it has to come from a
final elementwise `np.maximum(smoothed, envelope)` or from a constrained solve, not from the
choice of smoother. Stage 3 should treat "the smoother cannot dip below" as **unproven**.

### B3. `scipy.interpolate` — 16.67 Hz → 50 fps without overshoot

```
PchipInterpolator(x, y, axis=0, extrapolate=None)
Akima1DInterpolator(x, y, axis=0, *, method: Literal['akima','makima'] = 'akima', extrapolate=None)
make_interp_spline(x, y, k=3, t=None, bc_type=None, axis=0, check_finite=True)
```

[FACT] On a step-shaped width target (plateaus at 500 and 420 px) resampled 1000 → 3000 points:

| Interpolator | min | max | overshoot past the data range |
| --- | --- | --- | --- |
| `PchipInterpolator` | 420.0000 | 500.0000 | **none** |
| `Akima1DInterpolator` | 420.0000 | 500.0000 | **none** |
| `make_interp_spline(k=3)` | 411.3911 | 507.9752 | **8.6 px under, 8.0 px over** |

8 px of overshoot on a width is 8 px of crop that the bound calculation never saw. This is the
same finding S-03's stage 2 recorded for the path (its open point 4, the F4 right-edge risk); it
now applies to the second variable as well.

### B4. `scipy.signal` — the ball-kinematics signal (S1) and peak picking (S8)

```
savgol_filter(x, window_length, polyorder, deriv=0, delta=1.0, axis=-1, mode='interp', cval=0.0)
find_peaks(x, height=None, threshold=None, distance=None, prominence=None, width=None,
           wlen=None, rel_height=0.5, plateau_size=None)
peak_prominences(x, peaks, wlen=None)
sosfiltfilt(sos, x, axis=-1, padtype='odd', padlen=None)
```

- `savgol_filter`'s `delta` is **the sample spacing, used only when `deriv > 0`**; at 16.67 Hz
  that is `delta = 0.06` s, and without it a "velocity" comes out in px per sample, not px per
  second. [FACT] `deriv=1, delta=0.06` on a synthetic sine returned a peak derivative of 0.3385
  against an analytic 0.3333 — correct to the window's smoothing error.
- `savgol_filter`'s `mode` is **not** the ndimage set. [FACT] It accepts only
  `mirror | constant | nearest | wrap | interp`, default `interp`; `mode='reflect'` raises
  `ValueError`. Easy to get wrong when the two filter families sit side by side in one module.
  (Stage 1's 1.1 cites Vidal-Codina et al. using Savitzky–Golay, order 2, 7 frames at 25 Hz,
  before differencing the ball track.)
- `find_peaks` returns `(peaks, properties)`; [FACT] with `prominence=` set, the properties dict
  carries `prominences`, `left_bases`, `right_bases`. `distance` is in **samples**, not seconds.

### B5. `numpy` — per-record player aggregates (S2–S4, S6)

```
nanpercentile(a, q, axis=None, out=None, overwrite_input=False, method='linear',
              keepdims=<no value>, *, weights=None)
sliding_window_view(x, window_shape, axis=None, *, subok=False, writeable=False)
```

- [FACT] `method` accepts 13 values at this pin: `linear` (default), `lower`, `higher`,
  `nearest`, `midpoint`, `inverted_cdf`, `averaged_inverted_cdf`, `closest_observation`, `hazen`,
  `weibull`, `median_unbiased`, `normal_unbiased`. Stage 1's M.5 computed spread as p90 − p10
  without naming a method; the default `linear` interpolates **between** two players' positions,
  the `lower`/`higher`/`nearest` family lands on an actual player. [INF] Which one is used changes
  the number, so the plan should name it rather than inherit it.
- **All-NaN rows.** [FACT] `np.nanpercentile` over an all-NaN row returns `nan` and emits a
  `RuntimeWarning` — it does not raise. With the ragged per-record player sets padded to a fixed
  width with NaN (stage 1's M.3: 2 to 23 players per record), a record with no players would
  produce a warning per call, and silent NaN downstream. M.3 measured **0 records with no
  player** in either window, so this is a guard, not a present problem.
- [FACT] Repeat-run determinism and cost on a 1000 × 25 NaN-padded array:
  `nanpercentile(rows, [10, 90], axis=1)` gave one hash over 3 runs and took **0.040 s**. At this
  size nothing about summation order showed up; that is a measurement on one build, not a
  guarantee.

### B6. `scipy.spatial` and `scipy.sparse` — available and cheap

```
ConvexHull(points, incremental=False, qhull_options=None)
diags_array(diagonals, /, *, offsets=0, shape=None, format=None, dtype=…)
eye_array(m, n=None, *, k=0, dtype=float, format=None)
```

[FACT] 1000 hulls of 15 random 2-D points took **0.065 s** in total — i.e. a per-record convex
hull over a 1000-record window is free at our scale, if S4 ever wants the planar form rather than
the one-axis one. `diags_array` / `eye_array` / `vstack` / `hstack` built the difference and
constraint matrices used in B1 without trouble.

### B7. `ijson` — reading the players the shell does not read today

[C7 `/icrar/ijson`] `items(source, prefix, map_type=None, buf_size=64*1024, **config)`.
Prefixes: "a literal `item` part is appended when the parser is parsing elements of a JSON array",
parts separated by `.`. `config` takes `use_float` (**default `False`**), `multiple_values`,
`allow_comments`.

- **A deeper prefix loses the frame boundary.** [FACT] On a toy document,
  `items(…, "frames.item.players.item")` yields the player objects **one flat stream**, with
  nothing marking where one frame's players end — and `"frames.item.players.item.center_xy.item"`
  yields bare numbers. Any per-record aggregate (every one of S2, S3, S4, S6) therefore needs the
  frame-level prefix `frames.item` the shell already uses, or a hand-rolled `parse`/`basic_parse`
  loop that watches the prefixes itself.
- **`use_float=False` means `Decimal`.** [FACT] With the default, `ball.x` and each `center_xy`
  element come back as `decimal.Decimal`. `shell/tracking.py` already knows this and documents it
  (lines 18–19: "ijson hands back `Decimal` for non-integer numbers; everything is converted
  here"), converting at the boundary. Reading ~15 players per record instead of one ball position
  multiplies the number of `Decimal` objects built per record by roughly thirty; `use_float=True`
  would skip them, at the cost of changing the parse path the existing ball reader depends on.
  Neither the cost nor the equality of the two paths was measured here — stage 1's M.1 measured
  **1.5–1.6 s** for one pass over both windows with whole records materialised, which is the
  number to beat.

---

## Part C — what the documentation does not settle

Stated plainly, so stage 3 and the plan do not look for these in a manual.

1. **Nothing in the ffmpeg documentation says a `sendcmd`-driven render is reproducible.** It is
   [FACT] on this build — 3000 frames, two runs, one sha256 — and that is all. Reproducibility
   across an ffmpeg upgrade is as unestablished as it was for scipy in S-03.
2. **Whether `exact=1` is safe on 4:2:0.** The documentation says what `exact` does, not what an
   odd luma width does to the chroma planes or to libx264 downstream. Untested here.
3. **The stepping question (Open Roadmap Question 7).** No documentation quantifies `crop`'s or
   `scale`'s sub-pixel behaviour on a moving, resizing window. Stage 1's 2.6 has two vendors'
   numbers on stills, and the FFmpeg source reading for `zoompan`; neither covers the
   `sendcmd`+`crop` route this stage found. **This can only be measured**, and only on the real
   recording — it is exactly the kind of question `CLAUDE.md` rule 6 sends to measurement.
4. **How soft a 1080p source gets at a given crop width** (stage 1's open point 8). Not a
   documentation question at all.
5. **Whether a smoother can be guaranteed never to dip below an envelope** (B2). The measurement
   says the box filter did not and two others did; the documentation makes no claim either way,
   and no general bound was found.
6. **Whether `highs`, `highs-ds` and `highs-ipm` agree on a non-degenerate problem.** B1 shows
   they need not agree on a degenerate one. The real problem's degeneracy is unknown until it
   exists.
7. **Which `nanpercentile` method matches what a viewer calls "the spread of the players"** — a
   product question wearing a numerical costume.
8. **Everything stage 1 left open about the signal itself** (its open points 1–3, 6) is untouched
   here. No documentation describes a build-up/decisive-moment signal for uncalibrated,
   partially-visible, identity-free image-pixel tracking, because no library implements one.

## Part D — what this stage changes about stage 1's worklist

Recorded as fact, not as a recommendation.

- **Stage 1 open point 9 is closed.** `crop` cannot take a per-frame width as an expression; it
  can take one as a per-frame **command** via `sendcmd=f=<file>`, and that route is byte-identical
  on repeat, costs about +14% of render time at 3000 frames, and has no argument-length limit.
  Two further routes exist (`zoompan`, `scale eval=frame` + fixed `crop`) with the edges noted in
  A4. Choosing between them is stage 3's.
- **`change.md`'s seam list gains a sixth place.** Besides the five scalars it names in
  `core/camera.py`, the shell's `crop_filter` / `_render_command` must grow a second per-frame
  series and a second delivery mechanism (a command file written next to the render, or a
  filtergraph file), and `MAX_EXPRESSION_CHARS` stops being the binding limit.
- **A new hazard for the guardrail, found here, not in stage 1:** ffmpeg silently clamps `x` when
  a width command overruns the right edge (A3.2), and silently ignores an invalid width command
  while still exiting 0 (A3.3). `render_clip`'s frame-count check sees neither. The S-02 F4
  follow-up and `check_follow` are therefore load-bearing for this slice in a way they were not
  for S-03.
