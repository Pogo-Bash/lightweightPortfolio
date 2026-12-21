# The desk: how it is made

Toy-clay desk at night, Catppuccin Mocha (`SPEC.md`). One procedural script, fixed seeds:
`art/desk/build_desk.py` (Blender 5.x, Cycles on the GPU (Metal), OIDN denoise). Masters land in
`art/desk/out/` (gitignored); `tools/convert.mjs` (sharp) turns them into the web files.

## Re-render

From the repo root, one Blender at a time:

```sh
B=/Applications/Blender.app/Contents/MacOS/Blender
$B -b --factory-startup -P art/desk/build_desk.py -- --shot all     # ~70 s on an M4 Max
(cd tools && npm install && npm run convert)                         # = node convert.mjs, ~5 s
```

`--shot` takes `hero`, `objects`, `404`, `og`, `contact`, `all`, or a comma list (`hero,og,contact`).
`og` and `contact` only compose existing masters (no render): run them after `hero` / the others.

Flags:

- `--preview`: 50 % size, samples / 8 (min 16); files named `out/<stem>-preview.png`, no desk.json.
- `--res-pct N`: render at N % (below 100 also `-preview` names).
- `--samples N`: override every render's samples.
- `--base-only`: hero without the hover layers (composition passes).
- `--only id,id`: hover layers / portraits for just these ids (does not rewrite desk.json).
- `--save-blend`: also write `out/desk-hero.blend` / `out/desk-404.blend` (built scene, before rendering).
- `--no-render`: build only.

`node convert.mjs [hero|objects|404|og ...]` converts a subset.

## What each file is

| Master (`art/desk/out/`) | Size | Web files |
|---|---|---|
| `desk.png` | 2560x1440 RGBA, transparent | `public/art/desk-{960,1600,2560}.{avif,webp}` |
| `hot-<id>.png` (8: rvwasm, codonsplice, spliceql, webp2p, webacity, homelab, monster, mocha) | its crop at 2560 | `public/art/hot-<id>.{avif,webp}`, crop x 1600/2560 |
| `hotspots.json` | crops in px + the desk.json data | `src/data/desk.json` (written by the hero shot) |
| `obj-<id>.png` (rvwasm, codonsplice, webp2p, webacity, spliceql) | 1200x1200 RGBA | `public/art/obj-<id>-{320,640}.{avif,webp}` |
| `404.png` | 1600x1000 RGBA | `public/art/404-{800,1600}.{avif,webp}` |
| `og.png` | 1200x630 opaque | `public/og.jpg` (q82, mozjpeg) |
| `contact-sheet.png` | 2400 wide | top: hero, and hero with every hover layer laid over it (alignment check); hover strip; portraits; 404 and OG |

## How the pieces work

- **Groups.** Each object is built in local coordinates (front toward -y, desk top z = 0) inside a
  `Group(id, loc, rz, scale)`: a collection named after the id under one empty. `LAYOUT` in the script
  holds every placement. Non-hotspots (keyboard, lamp, mug, plant) are in the `props` collection.
- **Look.** Every mesh gets a 3-4 segment angle-limited bevel with harden normals; clay is Principled,
  roughness ~0.6, subsurface weight 0.03-0.35 (agar and the cat the most). Lights: the lamp spot (peach,
  600 W, the warm pool), a mauve area rim from behind-left, a dim lavender fill and top light from the
  camera side (invisible to glossy, so the CRT glass stays dark), a blue area light in front of the CRT
  screen, a small teal point at the server LEDs. World mantle at 1.0 (barely any light). View transform
  Khronos PBR Neutral.
- **CRT screen.** A tiny KDE Plasma desktop drawn in numpy (`plasma_image`: dark blue wallpaper with
  diagonal planes, an editor window, a focused terminal with a mauve title bar, the bottom panel with
  launcher, tasks, tray and clock; scanlines and a vignette), packed into the file and used as emission
  on a slightly bulged glass mesh.
- **Hover layers.** Same camera; every other mesh `is_holdout = True` (so occlusion matches the base),
  +0.42 EV so a cross-fade over the base reads as lit up. Rendered as a border render round the object's
  projected bounds, then cropped to the alpha box (alpha > 0.02) + 8 px. desk.json: x/y/w/h are that crop
  in percent of 2560x1440, labelX = crop centre x, labelY = crop top. The page lays `hot-<id>` over the
  spot rect, so the layer fills its rect exactly.
- **Portraits.** Only that object renders (others `hide_render`); same lights plus a soft peach key from
  the front-right (the desk's bounce is gone); a shadow catcher under it, its shadow kept only inside a
  soft ellipse round the object (`trim_shadow`) so the plane's edges never show. Camera: the hero's
  azimuth, 4 degrees higher, 60 mm, distance and shift iterated until the object's projected vertices fill
  75 % of the frame.
- **404.** The same desk with legs and a floor slab, the front props hidden; the server lies on its side
  on a mauve rug (one LED red), a cable with a lavender plug dangles over the desk edge, a sitting mocha (the cat) on
  the edge looks down. Transparent background.
- **OG.** Composed in numpy from `desk.png`: crust, a soft mauve and a small peach radial glow, the hero
  (its right/bottom edge, where the desk runs out of frame, faded out) fitted to 94 x 92 %.

## Timings and sizes (2026-12-21, Apple M4 Max, Metal)

| Render | Samples | Time |
|---|---|---|
| desk.png 2560x1440 | 256 | 11.4 s |
| 8 hover layers (border renders) | 128 | 8.7 s total |
| 5 portraits 1200x1200 | 192 | 6.3-8.7 s each, 35.6 s total |
| 404.png 1600x1000 | 224 | 4.0 s |
| `--shot all` end to end | | 66 s |

Web (AVIF q60 / WebP q82, effort 6; nothing needed stepping down):

- `desk-1600.avif` 50.1 KB (budget 140); desk-1600 + all hover AVIFs 99.2 KB (budget 350).
- desk AVIF 960/1600/2560: 27.6 / 50.1 / 71.2 KB; WebP 40.0 / 71.9 / 120.2 KB.
- hover AVIF: rvwasm 10.8, codonsplice 9.7, spliceql 7.2, webp2p 4.5, webacity 3.2, homelab 5.3,
  monster 2.5, mocha 6.0 KB.
- portraits 640 AVIF: 5.0-16.7 KB; 404-1600.avif 28.7 KB; og.jpg 47.4 KB.

## Decisions and caveats

- `spliceql` (magnifier over a banded chromosome with a raised peach band, on an index card with raised
  code lines) replaced `hacwrapper` (envelope + padlock) per the owner; it sits front-left, far from the
  petri dish (front-centre).
- The homelab server is on the desk (right end), not under it: the desk is a floating slab.
- No shadow catcher under the hero desk: its shadow ran off the frame edges as a hard cut. The desk does
  run off the right edge and the bottom-right corner (3/4 view of a long desk); nothing important is there.
- Hotspot rects overlap a little where objects do: mocha's rect clips the CRT foot and the top of the
  magnifier, webp2p's top clips the server's bottom. Spots are listed back to front-ish; mocha is last.
- The can has no logo or text: pink body, a red and a rosewater band, silver lid and tab.
