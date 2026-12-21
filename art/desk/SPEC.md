# Desk scene: art spec and contract

The site's hero: a toy-clay desk late at night, rendered in Blender, in the Catppuccin Mocha palette.
Every object on the desk stands for a project and is a hotspot on the page. Same family as the Swaptic
town (`~/dev/agencysetup/swaptic/art/town/build_town.py`): procedural, fixed seeds, re-runnable, one script.

## Look
- Toy clay: soft bevels on everything (bevel modifier, 3+ segments), rounded corners, slightly chunky
  proportions, matte (roughness 0.55-0.7), a touch of subsurface. No photoreal detail, no text textures
  that need to be read except where noted.
- Night. The room is dark. Key light: a desk lamp, warm peach (#fab387) pool on the desk. Rim / fill:
  mauve (#cba6f7) from behind-left. The CRT screen glows (emission) and lights the area around it blue
  (#89b4fa). Small teal/green LED points on the server.
- Palette (Mocha): crust #11111b, mantle #181825, base #1e1e2e, surface0 #313244, surface1 #45475a,
  surface2 #585b70, overlay0 #6c7086, text #cdd6f4, mauve #cba6f7, lavender #b4befe, blue #89b4fa,
  sapphire #74c7ec, teal #94e2d5, green #a6e3a1, peach #fab387, red #f38ba8, flamingo #f2cdcd,
  rosewater #f5e0dc. Stay in these (lit values will vary, base colours should come from here).
- Camera: three-quarter view from front-right, a little above the desk (about 25-30 deg down), mild
  perspective (50-70 mm). The desk runs off the left and right edges a little; nothing important near
  the edges. The background is transparent (film transparent); a shadow catcher plane under the desk
  is fine but the desk itself sits on nothing (it can be a floating slab, like a diorama).

## Objects (ids are the contract: the page uses them)
| id | object | links to |
|---|---|---|
| `rvwasm` | chunky beige-to-surface CRT monitor, screen shows a tiny KDE Plasma desktop (dark blue wallpaper, a bottom panel bar, two little window rectangles). The hero object: centre-left, biggest | plasmaontheweb.com |
| `codonsplice` | a petri dish with a short DNA double helix (mauve + teal beads) lying in it, and small scissors cutting it | codonsplice repo |
| `webp2p` | two paper cups joined by a taut string (tin-can telephone) | webP2P repo |
| `webacity` | a cassette tape, label peach, with a little waveform drawn as a raised squiggle | webacity repo |
| `spliceql` | a chunky clay magnifying glass over a short striped chromosome, one band under the lens raised (a copy-number bump, mauve/peach), on an index card with a few raised code lines. Stands for SpliceQL and its use case cnvlens. Keep it apart from the petri dish | spliceql project |
| `homelab` | a small server / mini PC box under or beside the desk with blinking LEDs | homelab post |
| `monster` | an energy drink can, pink/rosewater (Monster Ultra Rosa vibe, no logo, no brand text) | none (easter egg) |
| `mocha` | a small white/rosewater clay cat asleep, curled on or next to a keyboard in front of the CRT | none (easter egg) |

Also on the desk, not hotspots: a keyboard, the desk lamp, a mug, maybe a plant. Keep it uncluttered:
every hotspot must be clearly readable as its own thing at 1280 px wide.

## Deliverables
Script: `art/desk/build_desk.py` (Blender 5.x, `-b --factory-startup -P`, flags `--preview`,
`--shot hero|objects|404|og|all`, `--samples N`, `--save-blend`). Masters in `art/desk/out/`
(gitignored). Web files via `tools/convert.mjs` (sharp) into `public/art/`.

1. **Hero** `desk.png`, 2560x1440 RGBA, transparent background.
   Web: `public/art/desk-{960,1600,2560}.{avif,webp}`. AVIF at 1600 under ~140 KB.
2. **Hover layers**: for each hotspot id, the same camera, only that object's visible pixels (others set
   to holdout so occlusion is correct), cropped to its bounding box plus 8 px. Render it a little
   brighter than the base (raise the mauve rim for that object, or a small emission boost) so cross-fading
   it over the base reads as "lit up". Web: `public/art/hot-<id>.{avif,webp}` at the crop size relative
   to the 1600 wide base (scale crop by 1600/2560).
3. **Hotspot map** `src/data/desk.json`:
   ```json
   { "width": 2560, "height": 1440,
     "spots": [ { "id": "rvwasm", "x": 31.2, "y": 22.5, "w": 18.0, "h": 30.1,
                  "labelX": 40.2, "labelY": 20.0 } ] }
   ```
   x/y/w/h: the hover layer's crop rect in percent of the hero. labelX/labelY: percent position for a
   tooltip anchor (top-centre of the object, in percent). One entry per hotspot id.
4. **Object portraits** for project cards: `rvwasm`, `codonsplice`, `webp2p`, `webacity`, `spliceql`,
   each alone, transparent, three-quarter view, same lights, square 1200x1200, object filling ~75%.
   Web: `public/art/obj-<id>-{320,640}.{avif,webp}`.
5. **404** `404.png` 1600x1000 RGBA: mocha has knocked the little server off the desk edge: server lying
   tipped over on the floor, a cable dangling from the desk, mocha sitting on the desk edge looking down,
   innocent. Web: `public/art/404-{800,1600}.{avif,webp}`.
6. **OG image** `og.png` 1200x630 opaque: the hero framed on a crust (#11111b) background with soft
   mauve glow; no text (the page adds none). Web: `public/og.jpg` (quality 82).
7. A contact sheet `art/desk/out/contact-sheet.png` and `art/desk/NOTES.md` (how to re-render, flags,
   timings, what each file is).

Budget: the whole hero (base + all hover layers) under ~350 KB AVIF at 1600.
