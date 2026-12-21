# Mocha: the cursor cat's sprite sheet

The clay cat from the desk (same fur, ears, eyes, nose materials; peach key, mauve rim, lavender fill)
as a posable procedural model, rendered frame by frame. Script: `art/mocha/build_mocha.py`. It runs the
top of `art/desk/build_desk.py` (everything before its main section) for the clay materials, geometry
helpers and render setup, so the two stay in step; build_desk.py itself is unchanged by this.

## Re-render

```sh
B=/Applications/Blender.app/Contents/MacOS/Blender
$B -b --factory-startup -P art/mocha/build_mocha.py            # 44 frames, ~40 s on an M4 Max
(cd tools && node convert.mjs mocha)                            # web files + labelled preview, ~2 s
```

Flags: `--samples N` (default 96), `--only 8,9,10` (re-render just these frame indices; the sheet is
re-assembled from `out/frames/`), `--save-blend`.

## Files

| File | What |
|---|---|
| `art/mocha/out/mocha-sheet.png` | master, 384x1056 RGBA 8-bit: 4 columns x 11 rows of 96x96 frames |
| `art/mocha/out/frames/NN-name.png` | each frame on its own |
| `art/mocha/out/frames.json` | frame size, columns, rows and the 44 names in order |
| `art/mocha/out/mocha-preview.png` | every frame at 2x and at 48 px, with index, name and the baseline |
| `public/art/mocha-sheet.webp` | 110 KB, lossy q90 (lossless was over 120 KB) |
| `public/art/mocha-sheet.avif` | 89 KB, q72 |

## Frame order (index = row * 4 + column)

| Row | Frames |
|---|---|
| 0-7 | run, 4 frames each, screen directions N, NE, E, SE, S, SW, W, NW (indices 0-31) |
| 8 | 32 sit, 33 sit blink, 34 yawn, 35 alert |
| 9 | 36 groom 1, 37 groom 2, 38 scratch 1, 39 scratch 2 |
| 10 | 40 sleep 1, 41 sleep 2, 42 stretch, 43 land |

## Geometry of a frame

- Orthographic camera, 30 degrees down, looking along world +y (screen up = away from the viewer).
  A screen direction (sx, sy) is the ground direction (sx, sy / sin 30), so the diagonals really head
  45 degrees on screen.
- Ortho scale 0.70 world units across a frame; rendered at 192x192, 96 samples, OIDN, downsampled
  (Lanczos, premultiplied) to 96x96.
- **Baseline:** the cat's footprint centre (the point under its body, between its feet) is at
  y = 0.83 x 96 = 79.7 px in every frame; feet stand on that ground point. In the N and S runs the near
  paws reach a little below it and the far ones a little above (the ground recedes up the screen).
- **Horizontal centring:** each animation (a run direction, sit + blink, groom 1-2, scratch 1-2,
  sleep 1-2, and each single pose) is shifted as a whole so its silhouette is centred; frames inside
  an animation share the same shift, so nothing jitters. The sleeping cat is also moved 0.14 back
  along its own axis so its head clears the bottom.
- Sit fills 75 of 96 px (78 %); nothing touches the frame edges (at least 3 px clear; the script warns
  if alpha reaches an edge). Soft contact shadow from a shadow catcher, kept to an ellipse round the
  footprint.

## Poses

- **Run:** a trot. Diagonal pairs (front-left + hind-right, front-right + hind-left); frames 0 and 2
  are contact (legs spread), 1 and 3 passing (one pair lifted, body 18 mm up, head dips a little);
  the tail sways side to side across the cycle.
- **Sit / blink / yawn / alert:** facing the viewer, turned 12 degrees to the right. Yawn: head back,
  mouth open with a tongue, eyes shut. Alert: taller, ears up, wide eyes, tail up behind.
- **Groom:** the cat's left front paw raised to its mouth, head turned and tipped down to it, tongue
  out, eyes shut. **Scratch:** right hind leg up behind the right ear, body leaning, tail swept out.
- **Sleep:** curled like the desk cat, 86 % size; frame 2 breathes 7 % bigger and the tail tip lifts.
- **Stretch:** front paws far forward, shoulders down, rump and tail up, heading right and slightly
  toward the viewer. **Land:** standing square, tail straight up, wide eyes, facing the viewer.

## Differences from the brief

- The webp is lossy q90 (110 KB), not lossless; lossless came out over 120 KB.
- Mirror pairs (E/W, NE/NW, SE/SW) are rendered separately, not flipped, so the light stays on the
  same side.
