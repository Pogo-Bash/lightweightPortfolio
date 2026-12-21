// Turns the desk masters (art/desk/out/*.png, made by art/desk/build_desk.py) into the web files
// (art/desk/SPEC.md, "Deliverables"). Usage, from tools/: node convert.mjs [group ...]
// groups: hero (desk + hover layers), objects, 404, og. Default: all.
//
//   desk.png        -> public/art/desk-{960,1600,2560}.{avif,webp}
//   hot-<id>.png    -> public/art/hot-<id>.{avif,webp}  (crop scaled by 1600/2560: it sits on the 1600 base)
//   obj-<id>.png    -> public/art/obj-<id>-{320,640}.{avif,webp}
//   404.png         -> public/art/404-{800,1600}.{avif,webp}
//   og.png          -> public/og.jpg (quality 82)
//
// Quality starts at AVIF 60 / WebP 82. Budgets (AVIF): desk-1600 under 140 KB, desk-1600 plus every
// hover layer under 350 KB. If over, AVIF quality steps down by 3 (not below 40) for the group;
// WebP is held to 1.5x the AVIF budget the same way.
import { mkdir, stat, writeFile } from "node:fs/promises";
import sharp from "sharp";

const src = new URL("../art/desk/out/", import.meta.url);
const dst = new URL("../public/art/", import.meta.url);
const pub = new URL("../public/", import.meta.url);

const HOT = ["rvwasm", "codonsplice", "spliceql", "webp2p", "webacity", "homelab", "monster", "neko"];
const OBJ = ["rvwasm", "codonsplice", "webp2p", "webacity", "spliceql"];
const START = { avif: Number(process.env.AVIF_Q ?? 60), webp: Number(process.env.WEBP_Q ?? 82) };
const MIN = { avif: 40, webp: 60 };
const KB = 1024;

const exists = (u) => stat(u).then(() => true, () => false);
const master = (stem) => new URL(`${stem}.png`, src).pathname;

async function encode(stem, width, fmt, quality) {
  const img = sharp(master(stem)).resize({ width, kernel: "lanczos3" });
  return fmt === "avif"
    ? img.avif({ quality, effort: 6 }).toBuffer()
    : img.webp({ quality, alphaQuality: 90, effort: 6 }).toBuffer();
}

async function width(stem) {
  return (await sharp(master(stem)).metadata()).width;
}

// jobs: [{ stem, out, width }]; budget: { jobs: [...indexes counted], kb } or null
async function run(name, jobs, budget) {
  const rows = [];
  for (const fmt of ["avif", "webp"]) {
    let q = START[fmt];
    let bufs;
    for (;;) {
      bufs = await Promise.all(jobs.map((j) => encode(j.stem, j.width, fmt, q)));
      if (!budget) break;
      const limit = (fmt === "avif" ? budget.kb : budget.kb * 1.5) * KB;
      const counted = budget.count.reduce((s, i) => s + bufs[i].length, 0);
      const single = budget.single ? bufs[budget.single.index].length <= (fmt === "avif" ? budget.single.kb : budget.single.kb * 1.5) * KB : true;
      if ((counted <= limit && single) || q - 3 < MIN[fmt]) {
        if (counted > limit || !single) console.warn(`${name} ${fmt}: over budget at q${q}`);
        rows.push(`${name} ${fmt}: counted ${(counted / KB).toFixed(1)} KB of ${(limit / KB).toFixed(0)} at q${q}`);
        break;
      }
      q -= 3;
    }
    for (const [i, j] of jobs.entries()) {
      const out = new URL(`${j.out}.${fmt}`, j.root ?? dst).pathname;
      await writeFile(out, bufs[i]);
      rows.push(`  ${`${j.out}.${fmt}`.padEnd(30)} ${String(j.width).padStart(5)} px ${(bufs[i].length / KB).toFixed(1).padStart(7)} KB  q${q}`);
    }
  }
  console.log(rows.join("\n"));
}

const groups = process.argv.slice(2);
const want = (g) => !groups.length || groups.includes(g);
await mkdir(dst, { recursive: true });

if (want("hero") && (await exists(new URL("desk.png", src)))) {
  const W = await width("desk");
  const jobs = [960, 1600, 2560].map((w) => ({ stem: "desk", out: `desk-${w}`, width: w }));
  const hot = [];
  for (const id of HOT) {
    if (!(await exists(new URL(`hot-${id}.png`, src)))) { console.warn(`skip hot-${id}: no master`); continue; }
    hot.push({ stem: `hot-${id}`, out: `hot-${id}`, width: Math.max(1, Math.round((await width(`hot-${id}`)) * 1600 / W)) });
  }
  const all = [...jobs, ...hot];
  const count = [1, ...hot.map((_, i) => jobs.length + i)];
  await run("hero", all, { count, kb: 350, single: { index: 1, kb: 140 } });
}

if (want("objects")) {
  const jobs = [];
  for (const id of OBJ) {
    if (!(await exists(new URL(`obj-${id}.png`, src)))) { console.warn(`skip obj-${id}: no master`); continue; }
    for (const w of [320, 640]) jobs.push({ stem: `obj-${id}`, out: `obj-${id}-${w}`, width: w });
  }
  if (jobs.length) await run("objects", jobs, null);
}

if (want("404") && (await exists(new URL("404.png", src)))) {
  await run("404", [800, 1600].map((w) => ({ stem: "404", out: `404-${w}`, width: w })), null);
}

if (want("og") && (await exists(new URL("og.png", src)))) {
  const buf = await sharp(master("og")).flatten({ background: "#11111b" }).jpeg({ quality: 82, mozjpeg: true }).toBuffer();
  await writeFile(new URL("og.jpg", pub), buf);
  console.log(`og.jpg 1200x630 ${(buf.length / KB).toFixed(1)} KB q82`);
}
