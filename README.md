# AI Reel Montage

CLI montage engine: match recording + ball tracking + 3-5 named timestamp windows -> one
vertical 9:16 reel. See `context/foundation/` for shape notes, PRD and stack.

    uv sync
    uv run pytest

The integration tests need ffmpeg and the recording under `transfer-*/` and skip without them.
Where both are present, run `REEL_REQUIRE_SOURCE=1 uv run pytest` so that a missing input fails
the run instead of skipping it.

## Usage

Cut one window of a recording into a vertical 1080x1920 H.264 clip with the match audio:

    uv run ai-reel-montage --input match.mp4 --window 10:04.78-10:14.78 --output out/clip.mp4

`--window A-B` takes each side as seconds (`604.78`), `mm:ss[.fff]` (`10:04.78`) or
`h:mm:ss[.fff]`. Boundaries snap to the nearest source frame. Exactly one window per run.

A window that is empty, reversed or reaches outside the recording is rejected: nothing is written,
the message names the window and the recording length, and the exit status is 2. A render or probe
failure exits with status 1. The same inputs give a byte-identical clip. An existing output file is
overwritten; the output may be neither the input file nor the tracking file.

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
