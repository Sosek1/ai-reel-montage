# AI Reel Montage

CLI montage engine: match recording + ball tracking + 3-5 named timestamp windows -> one
vertical 9:16 reel. See `context/foundation/` for shape notes, PRD and stack.

    uv sync
    uv run pytest

The integration tests need ffmpeg and the recording under `transfer-*/` and skip without them.
Where both are present, run `REEL_REQUIRE_SOURCE=1 uv run pytest` so that a missing input fails
the run instead of skipping it.

## Usage

Cut windows of a recording into one vertical 1080x1920 H.264 reel with the match audio:

    uv run ai-reel-montage --input match.mp4 \
      --window 10:04.78-10:14.78 --window 18:40-18:50 --window 6:20-6:30 --output out/reel.mp4

`--window A-B` takes each side as seconds (`604.78`), `mm:ss[.fff]` (`10:04.78`) or
`h:mm:ss[.fff]`. Boundaries snap to the nearest source frame. Repeat `--window` for every moment;
one window is a reel of one. Windows are ordered by match time whatever the order typed, and are
joined with hard cuts: no transition, and the sound of each window starts with its first picture.
Overlapping, touching and repeated windows are accepted as given: the footage repeats in the reel,
and a touching pair shows a cut with a camera jump. No count is enforced.

Exit status:

- **2** - a window is malformed, empty, reversed or reaches outside the recording (or a path is
  unusable, or the recording is narrower than 9:16). Nothing is rendered or written; the message
  names the window as typed and, for a window outside the recording, the recording length.
- **0** - the reel was written. If a window could not be read or rendered (tracking file, camera
  path or render failure), it is left out: one `error: window ... dropped: ...` line per dropped
  window goes to stderr, and the success line says `K of N windows` and names the windows the reel
  holds, in order. Exit 0 therefore does not mean every window is in the reel.
- **1** - nothing could be produced: every window was dropped, or the recording could not be
  probed or the reel not joined. No file is written and an existing output file is left untouched.
  If the join fails, the windows that had already dropped are still listed, before the join's line.

The same inputs give a byte-identical reel. An existing output file is overwritten; the output may
be neither the input file nor the tracking file. A tracking-file failure at one point of the file
costs every later window too, because each window's read starts at the top of the file and stops
early; the windows before it are kept.

### Following the ball

Add the tracking file and the crop follows the ball instead of sitting in the centre:

    uv run ai-reel-montage --input match.mp4 --tracking full_match_tracks.json \
      --window 6:20-6:30 --output out/clip.mp4

The crop is always 9:16 and its width changes over the clip. It follows a smoothed path: the
ball's position is passed through a low-pass filter (half gain at 0.25 Hz), so the frame moves like
deliberate camera work instead of chasing every sample. The ball may sit up to 46% of the crop
width from its centre, and a rule keeps it inside that limit even on a fast pass; the crop never
leaves the picture.

The zoom follows the source camera operator's own framing. The width runs between 486 px (a
2.22x upscale) and 607 px, the widest 9:16 window of the 1080 px picture: it tightens where the
operator's camera is zoomed in on the players (their boxes in the tracking file grow) and widens
again as the play opens up, never faster than 10% a second and never narrower than the ball's
travel over the next second or two needs. It also widens whenever the ball is high or low in the
picture, so the ball stays in frame in x and in y. The width is read against a reference box height
(68 px) that belongs to this recording's camera position, so a window cut anywhere gets the same
width at the same frame; a recording from another camera position needs its own value. The clip
is rendered by scaling the picture and cutting a fixed 1080x1920 window out of it, which keeps a
motionless point of the picture steady to under half an output pixel, sideways and vertically
alike (measured 0.44 px at the corner of the frame while the width moves, 0.28 px while it does
not — against 1.00-1.33 px for the route this replaced).

Without `--tracking` the crop stays fixed in the centre of the picture and the success line ends
with `centre crop`.

False detections in the tracking file are followed, not filtered: if the file puts the ball in
the wrong place for a few seconds, the camera goes there too. The smoothed path softens such a
swing but does not remove it.

The tracking file holds a position every third frame and some stretches without a ball. The clip
is always produced; where the file has no position the crop is decided by three rules:

- across a stretch without a ball the crop keeps moving along the same smooth path, bridging from
  the last known position to the next known one, and these frames count as fallback frames;
- when a position is known on one side only (the window touches the start or end of the track),
  the nearest known position is held;
- when the track holds no position at all, the crop stays in the centre.

The success line reports `ball inside crop in A/B tracked frames, C frames on fallback, width L-H px (median M)`. `B` counts
the frames for which the file gives a position (at the frame or on both sides of it) and `A` how
many of them have the ball inside the crop; `C` counts the frames framed by the rules above, which
are not checked against any ball. If `A` is less than `B` nothing is written and the exit status
is 1. A window entirely inside a stretch without a ball prints `0/0`.
