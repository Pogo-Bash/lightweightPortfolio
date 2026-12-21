"""The desk: the site's hero, a toy-clay desk late at night (art/desk/SPEC.md).

Procedural, fixed seeds, re-runnable, one script. Builds everything from an empty factory-startup
file (bpy only: primitives, modifiers, curves, procedural materials, one numpy-drawn screen image)
and renders the shots:

  --shot hero     out/desk.png (2560x1440 RGBA, transparent) plus one hover layer per hotspot,
                  out/hot-<id>.png (same camera, every other object a holdout, a little brighter,
                  cropped to its alpha box + 8 px), out/hotspots.json and src/data/desk.json
  --shot objects  out/obj-<id>.png (1200x1200 RGBA): rvwasm, codonsplice, webp2p, webacity, spliceql
  --shot 404      out/404.png (1600x1000 RGBA): mocha (the cat) has knocked the server off the desk
  --shot og       out/og.png (1200x630 opaque): the hero on crust with a soft mauve glow (from desk.png)
  --shot contact  out/contact-sheet.png (everything in out/)
  --shot all      all of the above (also a comma list: hero,og)

Run (from the repo root; one Blender at a time):
  /Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup \
      -P art/desk/build_desk.py -- --shot hero [--preview] [--samples N] [--save-blend]

  --preview      50 % size, 32 samples (hover layers 16), files named out/<stem>-preview.png
  --res-pct N    render at N % (below 100 % also -preview names)
  --samples N    override the shot's samples (finals: hero 256, hover 128, objects 192, 404 224)
  --save-blend   also write out/desk.blend (the built scene)
  --base-only    hero: skip the hover layers (composition iteration)
  --no-render    build only
Web files: tools/convert.mjs (see art/desk/NOTES.md).
"""

import bpy
import bmesh
import json
import math
import os
import random
import sys
import time
from mathutils import Vector, Matrix, Euler
from bpy_extras.object_utils import world_to_camera_view

ARGV = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def opt(name, default=None, cast=str):
    return cast(ARGV[ARGV.index(name) + 1]) if name in ARGV else default


PREVIEW = "--preview" in ARGV
RES_PCT = opt("--res-pct", 50 if PREVIEW else 100, int)
SAMPLES = opt("--samples", None, int)
SAVE_BLEND = "--save-blend" in ARGV
NO_RENDER = "--no-render" in ARGV
BASE_ONLY = "--base-only" in ARGV
ALL_SHOTS = ["hero", "objects", "404", "og", "contact"]
SHOTS = opt("--shot", "all")
SHOTS = ALL_SHOTS if SHOTS == "all" else [s.strip() for s in SHOTS.split(",") if s.strip()]
ONLY = opt("--only", None)  # objects/hover: comma list of ids

try:
    HERE = os.path.dirname(os.path.abspath(__file__))
except NameError:  # pragma: no cover
    HERE = os.path.join(os.getcwd(), "art", "desk")
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
OUT = os.path.join(HERE, "out")
os.makedirs(OUT, exist_ok=True)
random.seed(7)

HOTSPOTS = ["rvwasm", "codonsplice", "spliceql", "webp2p", "webacity", "homelab", "monster", "mocha"]
PORTRAITS = ["rvwasm", "codonsplice", "webp2p", "webacity", "spliceql"]
HERO_W, HERO_H = 2560, 1440
TIMINGS = {}

# --------------------------------------------------------------------------------------
# Palette (Catppuccin Mocha; hex = sRGB display values, sockets take linear)
# --------------------------------------------------------------------------------------
C = {
    "crust": "#11111b", "mantle": "#181825", "base": "#1e1e2e", "surface0": "#313244",
    "surface1": "#45475a", "surface2": "#585b70", "overlay0": "#6c7086", "text": "#cdd6f4",
    "mauve": "#cba6f7", "lavender": "#b4befe", "blue": "#89b4fa", "sapphire": "#74c7ec",
    "teal": "#94e2d5", "green": "#a6e3a1", "peach": "#fab387", "red": "#f38ba8",
    "flamingo": "#f2cdcd", "rosewater": "#f5e0dc",
}


def srgb(hexs):
    h = C.get(hexs, hexs).lstrip("#")
    return [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]


def _lin(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def H(hexs):
    return tuple(_lin(c) for c in srgb(C.get(hexs, hexs))) + (1.0,)


def mix_hex(a, b, t):
    ca, cb = srgb(C.get(a, a)), srgb(C.get(b, b))
    return "#" + "".join(f"{int(round((x + (y - x) * t) * 255)):02x}" for x, y in zip(ca, cb))


# --------------------------------------------------------------------------------------
# Scene, collections
# --------------------------------------------------------------------------------------
scene = bpy.context.scene
for ob in list(bpy.data.objects):
    bpy.data.objects.remove(ob, do_unlink=True)
COLLS = {}
CUR = [None]


def coll(name):
    if name not in COLLS:
        c = bpy.data.collections.new(name)
        scene.collection.children.link(c)
        COLLS[name] = c
    CUR[0] = COLLS[name]
    return COLLS[name]


def link(ob):
    (CUR[0] or scene.collection).objects.link(ob)
    return ob


coll("RIG")

# --------------------------------------------------------------------------------------
# Node helpers
# --------------------------------------------------------------------------------------

def sock_in(node, name, typ=None):
    for s in node.inputs:
        if s.name == name and (typ is None or s.type == typ):
            return s
    raise KeyError(f"{node.bl_idname}: no input {name}")


def sock_out(node, name, typ=None):
    for s in node.outputs:
        if s.name == name and (typ is None or s.type == typ):
            return s
    raise KeyError(f"{node.bl_idname}: no output {name}")


def new_mat(name):
    m = bpy.data.materials.new(name)
    if m.node_tree is None:
        m.use_nodes = True
    m.node_tree.nodes.clear()
    return m


MATS = {}


def clay(hexs, rough=0.6, sss=0.06, metal=0.0, coat=0.0, emit_hex=None, emit=0.0, spec=0.4,
         transmission=0.0, ior=1.45, alpha=1.0, name=None):
    key = (hexs, rough, sss, metal, coat, emit_hex, emit, spec, transmission, ior, alpha, name)
    if key in MATS:
        return MATS[key]
    m = new_mat(name or f"clay_{hexs.lstrip('#')}")
    nt = m.node_tree
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    b = nt.nodes.new("ShaderNodeBsdfPrincipled")
    sock_in(b, "Base Color").default_value = H(hexs)
    sock_in(b, "Roughness").default_value = rough
    sock_in(b, "Metallic").default_value = metal
    sock_in(b, "Specular IOR Level").default_value = spec
    sock_in(b, "Coat Weight").default_value = coat
    sock_in(b, "IOR").default_value = ior
    if sss > 0:
        sock_in(b, "Subsurface Weight").default_value = sss
        sock_in(b, "Subsurface Radius").default_value = (1.0, 0.55, 0.4)
        sock_in(b, "Subsurface Scale").default_value = 0.03
    if transmission > 0:
        sock_in(b, "Transmission Weight").default_value = transmission
    if emit_hex and emit > 0:
        sock_in(b, "Emission Color").default_value = H(emit_hex)
        sock_in(b, "Emission Strength").default_value = emit
    if alpha < 1.0:
        sock_in(b, "Alpha").default_value = alpha
    nt.links.new(b.outputs[0], out.inputs["Surface"])
    m.diffuse_color = H(hexs)
    MATS[key] = m
    return m


def glass(hexs="#e6e9f8", rough=0.04, ior=1.35, name=None):
    return clay(hexs, rough=rough, sss=0.0, spec=0.6, transmission=1.0, ior=ior, name=name or "glass")


def metal(hexs="#c9cede", rough=0.28):
    return clay(hexs, rough=rough, sss=0.0, metal=1.0, name=f"metal_{hexs.lstrip('#')}")


def emit(hexs, strength):
    key = ("emit", hexs, strength)
    if key in MATS:
        return MATS[key]
    m = new_mat(f"emit_{hexs.lstrip('#')}_{strength:g}")
    nt = m.node_tree
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    e = nt.nodes.new("ShaderNodeEmission")
    sock_in(e, "Color").default_value = H(hexs)
    sock_in(e, "Strength").default_value = strength
    nt.links.new(e.outputs[0], out.inputs["Surface"])
    MATS[key] = m
    return m


# --------------------------------------------------------------------------------------
# Geometry helpers (all meshes get a soft bevel: toy clay)
# --------------------------------------------------------------------------------------

def mesh_obj(name, bm, m, loc=(0, 0, 0), smooth=False):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    ob.location = loc
    if m is not None:
        me.materials.append(m)
    if smooth:
        me.shade_smooth()
    return link(ob)


def add_bevel(ob, width, segs=3, angle=30):
    if width <= 1e-4:
        return ob
    mod = ob.modifiers.new("Bevel", "BEVEL")
    mod.width = width
    mod.segments = segs
    mod.limit_method = "ANGLE"
    mod.angle_limit = math.radians(angle)
    mod.harden_normals = True
    ob.data.shade_smooth()
    return ob


def rbox(name, size, loc, m, bevel=0.02, segs=3, rot=(0, 0, 0)):
    dx, dy, dz = size
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co = Vector((v.co.x * dx, v.co.y * dy, v.co.z * dz))
    ob = mesh_obj(name, bm, m, loc)
    ob.rotation_euler = rot
    return add_bevel(ob, min(bevel, 0.45 * min(dx, dy, dz)), segs)


def frustum_box(name, front, back, depth, loc, m, bevel=0.03, back_dz=0.0):
    """Box whose front face (y = -depth/2) is front=(w, h) and back face back=(w, h), the back
    face's centre raised by back_dz (CRT housings)."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        w, h = front if v.co.y < 0 else back
        dz = back_dz if v.co.y > 0 else 0.0
        v.co = Vector((v.co.x * w, v.co.y * depth, v.co.z * h + dz))
    ob = mesh_obj(name, bm, m, loc)
    return add_bevel(ob, bevel, 3)


def cone(name, center, r1, r2, depth, m, axis="Z", bevel=0.01, segs=40, rot=None):
    bm = bmesh.new()
    mat = {"X": Matrix.Rotation(math.pi / 2, 4, "Y"), "Y": Matrix.Rotation(math.pi / 2, 4, "X"),
           "Z": Matrix.Identity(4)}[axis]
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs, radius1=r1, radius2=r2,
                          depth=depth, matrix=mat)
    ob = mesh_obj(name, bm, m, center)
    if rot:
        ob.rotation_euler = rot
    return add_bevel(ob, min(bevel, 0.4 * min(depth, 2 * max(r1, r2))), 3)


def cyl(name, center, r, depth, m, axis="Z", bevel=0.01, segs=40, rot=None):
    return cone(name, center, r, r, depth, m, axis, bevel, segs, rot)


def cyl_between(name, p0, p1, r, m, bevel=0.006, segs=20):
    p0, p1 = Vector(p0), Vector(p1)
    d = p1 - p0
    bm = bmesh.new()
    rot = d.to_track_quat("Z", "Y").to_matrix().to_4x4()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs, radius1=r, radius2=r,
                          depth=d.length, matrix=rot)
    ob = mesh_obj(name, bm, m, (p0 + p1) / 2)
    return add_bevel(ob, min(bevel, 0.8 * r), 2)


def ball(name, center, radius, m, scale=(1, 1, 1), subdiv=4, rot=None):
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=subdiv, radius=radius)
    for v in bm.verts:
        v.co = Vector((v.co.x * scale[0], v.co.y * scale[1], v.co.z * scale[2]))
    ob = mesh_obj(name, bm, m, center, smooth=True)
    if rot:
        ob.rotation_euler = rot
    return ob


def torus(name, center, R, r, m, axis="Z", arc=None, seg_major=48, seg_minor=16, rot=None,
          scale=(1, 1, 1)):
    """Torus ring perpendicular to axis; arc=(a0, a1) radians keeps part of it (capped)."""
    verts, faces = [], []
    full = arc is None
    a0, a1 = (0.0, 2 * math.pi) if full else arc
    n = seg_major if full else max(4, int(seg_major * (a1 - a0) / (2 * math.pi)) + 1)
    for i in range(n):
        a = a0 + (a1 - a0) * i / (n if full else n - 1)
        for j in range(seg_minor):
            b = 2 * math.pi * j / seg_minor
            rr = R + r * math.cos(b)
            verts.append((rr * math.cos(a), rr * math.sin(a), r * math.sin(b)))
    rows = n if full else n - 1
    for i in range(rows):
        i2 = (i + 1) % n
        for j in range(seg_minor):
            j2 = (j + 1) % seg_minor
            faces.append((i * seg_minor + j, i2 * seg_minor + j, i2 * seg_minor + j2, i * seg_minor + j2))
    if not full:
        faces.append(tuple(range(seg_minor))[::-1])
        last = (n - 1) * seg_minor
        faces.append(tuple(range(last, last + seg_minor)))
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    R4 = {"Z": Matrix.Identity(4), "Y": Matrix.Rotation(math.pi / 2, 4, "X"),
          "X": Matrix.Rotation(math.pi / 2, 4, "Y")}[axis]
    me.transform(Matrix.Diagonal((*scale, 1.0)) @ R4)
    me.validate()
    me.update()
    me.shade_smooth()
    me.materials.append(m)
    ob = bpy.data.objects.new(name, me)
    ob.location = center
    if rot:
        ob.rotation_euler = rot
    return link(ob)


def shell(name, center, r_bot, r_top, height, wall, m, bottom=True, segs=48, bevel=0.004):
    """Open-topped round shell (cup, dish wall): outer radii r_bot -> r_top, wall thickness wall,
    optional floor. Origin at the bottom centre."""
    verts, faces = [], []
    rings = [(r_bot, 0.0), (r_top, height), (r_top - wall, height), (r_bot - wall, wall if bottom else 0.0)]
    for (r, z) in rings:
        for i in range(segs):
            a = 2 * math.pi * i / segs
            verts.append((r * math.cos(a), r * math.sin(a), z))
    for k in range(len(rings) - (0 if not bottom else 1)):
        k2 = (k + 1) % len(rings)
        if not bottom and k == len(rings) - 1:
            k2 = 0
        for i in range(segs):
            i2 = (i + 1) % segs
            faces.append((k * segs + i, k * segs + i2, k2 * segs + i2, k2 * segs + i))
    if bottom:
        faces.append(tuple(range(segs))[::-1])  # outer floor
        faces.append(tuple(range(3 * segs, 4 * segs)))  # inner floor
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.validate()
    me.update()
    me.materials.append(m)
    ob = link(bpy.data.objects.new(name, me))
    ob.location = center
    return add_bevel(ob, bevel, 3, angle=40)


def tube_curve(name, pts, radius, m, resolution=12, smooth=True):
    """A bevelled curve through pts (a cable, string, squiggle)."""
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = radius
    cu.bevel_resolution = 4
    cu.use_fill_caps = True
    cu.resolution_u = resolution
    if smooth:
        sp = cu.splines.new("BEZIER")
        sp.bezier_points.add(len(pts) - 1)
        for bp, p in zip(sp.bezier_points, pts):
            bp.co = p
            bp.handle_left_type = bp.handle_right_type = "AUTO"
    else:
        sp = cu.splines.new("POLY")
        sp.points.add(len(pts) - 1)
        for pp, p in zip(sp.points, pts):
            pp.co = (*p, 1.0)
    cu.materials.append(m)
    return link(bpy.data.objects.new(name, cu))


def poly_prism(name, pts2d, z0, z1, loc, m, bevel=0.01, rot=(0, 0, 0)):
    """Extruded polygon (x, y) from z0 to z1."""
    n = len(pts2d)
    verts = [(x, y, z0) for x, y in pts2d] + [(x, y, z1) for x, y in pts2d]
    faces = [tuple(range(n))[::-1], tuple(range(n, 2 * n))]
    for i in range(n):
        i2 = (i + 1) % n
        faces.append((i, i2, n + i2, n + i))
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.validate()
    me.update()
    me.materials.append(m)
    ob = link(bpy.data.objects.new(name, me))
    ob.location = loc
    ob.rotation_euler = rot
    return add_bevel(ob, bevel, 3)


# --------------------------------------------------------------------------------------
# Groups: each hotspot is a collection under an empty (built in local coordinates)
# --------------------------------------------------------------------------------------
GROUPS = {}  # id -> root empty


class Group:
    def __init__(self, gid, loc=(0, 0, 0), rz=0.0, rot=None, coll_name=None, scale=1.0):
        self.gid, self.loc, self.scale = gid, loc, scale
        self.rot = rot if rot is not None else (0.0, 0.0, math.radians(rz))
        self.coll_name = coll_name or gid

    def __enter__(self):
        self.prev = CUR[0]
        coll(self.coll_name)
        self.before = set(bpy.data.objects.keys())
        return self

    def __exit__(self, *exc):
        new = [o for o in bpy.data.objects if o.name not in self.before]
        root = link(bpy.data.objects.new(f"{self.gid}_root", None))
        for o in new:
            if o.parent is None:
                o.parent = root
        root.location = self.loc
        root.rotation_euler = self.rot
        root.scale = (self.scale,) * 3
        GROUPS[self.gid] = root
        CUR[0] = self.prev
        bpy.context.view_layer.update()
        return False


def group_objects(gid):
    c = COLLS.get(gid)
    return [o for o in c.all_objects] if c else []


def renderables(objs):
    return [o for o in objs if o.type in ("MESH", "CURVE", "FONT")]


# --------------------------------------------------------------------------------------
# The CRT screen: a tiny KDE Plasma desktop, drawn in numpy
# --------------------------------------------------------------------------------------

def plasma_image(w=768, h=576):
    import numpy as np
    img = np.zeros((h, w, 3), np.float32)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    u, v = xx / w, yy / h

    def col(k):
        return np.array(srgb(C.get(k, k)), np.float32)

    # wallpaper: deep blue gradient with Plasma-ish diagonal planes
    top, bot = col(mix_hex("crust", "blue", 0.16)), col(mix_hex("base", "blue", 0.42))
    img[:] = top + (bot - top) * (v[..., None] ** 1.2)
    for (k, off, slope, c, a) in [(0, 0.95, -0.9, "sapphire", 0.28), (1, 1.35, -1.25, "lavender", 0.18),
                                  (2, 0.55, -0.55, "blue", 0.22)]:
        mask = (v > off + slope * u).astype(np.float32)
        img = img * (1 - a * mask[..., None]) + col(c) * a * mask[..., None]

    def rect(x0, y0, x1, y1, c, a=1.0, r=0.0):
        X0, Y0, X1, Y1 = x0 * w, y0 * h, x1 * w, y1 * h
        rr = r * h
        dx = np.maximum(np.maximum(X0 + rr - xx, xx - (X1 - rr)), 0)
        dy = np.maximum(np.maximum(Y0 + rr - yy, yy - (Y1 - rr)), 0)
        inside = np.clip(rr + 0.5 - np.sqrt(dx * dx + dy * dy), 0, 1) if rr > 0 else \
            ((xx >= X0) & (xx < X1) & (yy >= Y0) & (yy < Y1)).astype(np.float32)
        m = (inside * a)[..., None]
        nonlocal img
        img = img * (1 - m) + col(c) * m

    def dot(cx, cy, r, c):
        m = np.clip(r * h + 0.5 - np.sqrt((xx - cx * w) ** 2 + (yy - cy * h) ** 2), 0, 1)[..., None]
        nonlocal img
        img = img * (1 - m) + col(c) * m

    # window 1: an editor
    rect(0.075, 0.115, 0.545, 0.62, "crust", 0.35, 0.02)  # shadow
    rect(0.06, 0.09, 0.53, 0.6, "surface0", 1.0, 0.015)
    rect(0.06, 0.09, 0.53, 0.155, "surface2", 1.0, 0.015)
    for i, c in enumerate(["green", "peach", "red"]):
        dot(0.505 - i * 0.03, 0.122, 0.012, c)
    lines = [(0.09, 0.33, "mauve"), (0.12, 0.42, "text"), (0.12, 0.3, "blue"), (0.15, 0.46, "text"),
             (0.15, 0.36, "green"), (0.12, 0.26, "text"), (0.09, 0.2, "mauve"), (0.12, 0.4, "peach")]
    for i, (x0, x1, c) in enumerate(lines):
        y = 0.19 + i * 0.048
        rect(x0, y, x1, y + 0.022, c, 0.85, 0.008)
    # window 2: a terminal, focused (mauve title bar)
    rect(0.435, 0.305, 0.935, 0.81, "crust", 0.4, 0.02)
    rect(0.42, 0.28, 0.92, 0.79, "crust", 1.0, 0.015)
    rect(0.42, 0.28, 0.92, 0.345, "mauve", 1.0, 0.015)
    for i, c in enumerate(["base", "base", "base"]):
        dot(0.895 - i * 0.03, 0.312, 0.011, c)
    for i, (x1, c) in enumerate([(0.62, "green"), (0.78, "text"), (0.7, "text"), (0.55, "teal"), (0.74, "text"),
                                  (0.6, "green")]):
        y = 0.38 + i * 0.058
        rect(0.45, y, 0.47, y + 0.026, "peach", 0.95, 0.006)
        rect(0.485, y, x1, y + 0.026, c, 0.85, 0.008)
    rect(0.45, 0.73, 0.475, 0.758, "text", 1.0)  # cursor
    # bottom panel
    rect(0.0, 0.905, 1.0, 1.0, "mantle", 0.96)
    dot(0.04, 0.952, 0.03, "blue")
    rect(0.028, 0.944, 0.052, 0.96, "base", 1.0, 0.004)
    for i, c in enumerate(["mauve", "peach", "green", "sapphire"]):
        x = 0.1 + i * 0.075
        rect(x, 0.922, x + 0.05, 0.982, c, 0.95, 0.012)
    rect(0.1, 0.988, 0.15, 0.996, "text", 0.9)  # active task underline
    for i in range(3):
        dot(0.8 + i * 0.035, 0.952, 0.011, "overlay0")
    rect(0.9, 0.935, 0.975, 0.97, "text", 0.9, 0.006)  # clock
    # CRT: scanlines and a vignette
    img *= (1 - 0.14 * ((yy.astype(np.int32) % 4) < 1))[..., None]
    vig = 1 - 0.45 * np.clip(((u - 0.5) ** 2 + (v - 0.5) ** 2) * 2.2 - 0.12, 0, 1)
    img *= vig[..., None]
    img = np.clip(img, 0, 1)
    rgba = np.concatenate([img, np.ones((h, w, 1), np.float32)], axis=2)[::-1]  # Blender: row 0 = bottom
    im = bpy.data.images.new("plasma_screen", w, h, alpha=False)
    im.colorspace_settings.name = "sRGB"
    im.pixels.foreach_set(rgba.ravel())
    im.pack()
    return im


def screen_mat(strength=1.15):
    m = new_mat("crt_screen")
    nt = m.node_tree
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = plasma_image()
    tex.interpolation = "Cubic"
    tex.extension = "EXTEND"
    nt.links.new(sock_out(tc, "UV"), tex.inputs["Vector"])
    b = nt.nodes.new("ShaderNodeBsdfPrincipled")
    sock_in(b, "Base Color").default_value = H("crust")
    sock_in(b, "Roughness").default_value = 0.18
    sock_in(b, "Coat Weight").default_value = 0.25
    sock_in(b, "Coat Roughness").default_value = 0.12
    nt.links.new(tex.outputs["Color"], sock_in(b, "Emission Color"))
    sock_in(b, "Emission Strength").default_value = strength
    nt.links.new(b.outputs[0], out.inputs["Surface"])
    return m


def screen_mesh(name, w, h, bulge, loc, m):
    """Slightly bulged CRT glass facing -y, UV 0..1."""
    nx, nz = 24, 18
    verts, faces, uvs = [], [], []
    for j in range(nz + 1):
        for i in range(nx + 1):
            s, t = i / nx, j / nz
            x, z = (s - 0.5) * w, (t - 0.5) * h
            r2 = (2 * (s - 0.5)) ** 2 + (2 * (t - 0.5)) ** 2
            verts.append((x, -bulge * (1 - 0.5 * r2), z))
            uvs.append((s, t))
    for j in range(nz):
        for i in range(nx):
            a = j * (nx + 1) + i
            faces.append((a, a + 1, a + nx + 2, a + nx + 1))
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    uv = me.uv_layers.new(name="UV")
    for poly in me.polygons:
        for li in poly.loop_indices:
            uv.data[li].uv = uvs[me.loops[li].vertex_index]
    me.shade_smooth()
    me.materials.append(m)
    ob = link(bpy.data.objects.new(name, me))
    ob.location = loc
    return ob


# --------------------------------------------------------------------------------------
# Objects (built in local coordinates, front toward -y, desk top at z = 0)
# --------------------------------------------------------------------------------------

def build_crt():
    beige = clay(mix_hex("rosewater", "surface2", 0.22), rough=0.58)
    housing = clay(mix_hex("rosewater", "surface1", 0.5), rough=0.6)
    dark = clay("surface0", rough=0.55)
    W, Hh, D = 1.12, 0.94, 0.22
    z0 = 0.13
    # stand
    cyl("crt_foot", (0, 0.12, 0.025), 0.3, 0.05, dark, bevel=0.02)
    cyl("crt_neck", (0, 0.12, 0.09), 0.16, 0.1, dark, bevel=0.02)
    # bezel and tapered housing
    rbox("crt_bezel", (W, D, Hh), (0, 0, z0 + Hh / 2), beige, bevel=0.08, segs=4)
    frustum_box("crt_back", (W * 0.86, Hh * 0.84), (W * 0.5, Hh * 0.5), 0.52,
                (0, D / 2 + 0.26 - 0.02, z0 + Hh / 2), housing, bevel=0.07, back_dz=0.04)
    # screen recess frame and glass
    sw, sh = 0.84, 0.64
    sz = z0 + Hh / 2 + 0.05
    rbox("crt_recess", (sw + 0.08, 0.04, sh + 0.08), (0, -D / 2 - 0.0, sz), dark, bevel=0.035, segs=4)
    screen_mesh("crt_screen", sw, sh, 0.03, (0, -D / 2 - 0.022, sz), screen_mat())
    # chin: power button, LED, vents
    rbox("crt_button", (0.07, 0.03, 0.04), (0.42, -D / 2 - 0.01, z0 + 0.085), clay("surface1"), bevel=0.012)
    ball("crt_led", (0.32, -D / 2 - 0.005, z0 + 0.085), 0.013, emit("green", 6.0))
    for i in range(5):
        rbox(f"crt_vent{i}", (0.05, 0.02, 0.012), (-0.42 + i * 0.065, -D / 2 - 0.005, z0 + 0.085),
             clay(mix_hex("rosewater", "surface2", 0.45)), bevel=0.005)
    # screen glow on the desk and keyboard (the emission lights it too; this adds the blue pool)
    ld = bpy.data.lights.new("crt_glow", "AREA")
    ld.shape, ld.size, ld.size_y = "RECTANGLE", sw, sh
    ld.energy, ld.color = 110.0, H("blue")[:3]
    ob = link(bpy.data.objects.new("crt_glow", ld))
    ob.location = (0, -D / 2 - 0.08, sz)
    ob.rotation_euler = (math.radians(-90), 0, 0)
    ob.visible_camera = False
    ob.visible_glossy = False


def build_keyboard():
    base = clay("surface1", rough=0.6)
    key = clay("surface2", rough=0.55)
    rbox("kb_base", (0.98, 0.36, 0.05), (0, 0, 0.025), base, bevel=0.022, segs=3,
         rot=(math.radians(3), 0, 0))
    pitch, ks = 0.068, 0.056
    accents = {(0, 0): "mauve", (3, 12): "peach", (1, 12): "lavender"}
    for r in range(4):
        for c in range(13):
            x = -0.41 + c * pitch + (0.015 * r)
            if x > 0.43:
                continue
            y = 0.105 - r * pitch
            colk = accents.get((r, c))
            rbox(f"kb_key{r}_{c}", (ks, ks, 0.028), (x, y, 0.062 + 0.004 * (r - 1.5) * -1),
                 clay(colk) if colk else key, bevel=0.011, segs=3)
    rbox("kb_space", (0.36, ks, 0.028), (0.0, 0.105 - 4 * pitch + 0.004, 0.058), key, bevel=0.011)


def build_mocha_curled():
    fur = clay("rosewater", rough=0.62, sss=0.12)
    pinkm = clay("flamingo", rough=0.6, sss=0.1)
    nose = clay("red", rough=0.5)
    dark = clay("surface0", rough=0.5)
    ball("neko_body", (0, 0.02, 0.1), 0.2, fur, scale=(1.25, 0.95, 0.55))
    ball("neko_haunch", (0.1, 0.06, 0.12), 0.13, fur, scale=(1.1, 1.0, 0.75))
    # tail wraps round the front of the body
    torus("neko_tail", (0.0, 0.0, 0.045), 0.2, 0.04, fur, arc=(math.radians(195), math.radians(345)),
          scale=(1.3, 1.05, 1.0))
    ball("neko_tailtip", (0.25 * 1.0, -0.075, 0.05), 0.043, fur)
    # head resting on the paws, front-left
    hx, hy, hz = -0.2, -0.13, 0.14
    ball("neko_head", (hx, hy, hz), 0.12, fur, scale=(1.08, 1.0, 0.88))
    ball("neko_cheek", (hx + 0.02, hy - 0.05, hz - 0.04), 0.07, fur, scale=(1.4, 1.0, 0.8))
    for s, a in ((-1, -0.35), (1, 0.35)):
        ex = hx + s * 0.068
        cone(f"neko_ear{s}", (ex, hy + 0.01, hz + 0.1), 0.045, 0.006, 0.08, fur, bevel=0.012,
             rot=(math.radians(-10), math.radians(25 * s), 0))
        cone(f"neko_earin{s}", (ex, hy - 0.006, hz + 0.095), 0.026, 0.004, 0.05, pinkm, bevel=0.006,
             rot=(math.radians(-10), math.radians(25 * s), 0))
        # closed eyes: small downward arcs
        torus(f"neko_eye{s}", (hx + s * 0.045, hy - 0.103, hz + 0.01), 0.018, 0.0045, dark, axis="Y",
              arc=(math.radians(200), math.radians(340)))
    ball("neko_nose", (hx, hy - 0.115, hz - 0.025), 0.011, nose, scale=(1.3, 0.8, 0.9))
    for s in (-1, 1):
        ball(f"neko_paw{s}", (hx + s * 0.06, hy - 0.11, 0.035), 0.04, fur, scale=(1.0, 1.5, 0.7))


def build_mocha_sitting():
    fur = clay("rosewater", rough=0.62, sss=0.12)
    pinkm = clay("flamingo", rough=0.6, sss=0.1)
    dark = clay("crust", rough=0.35)
    shine = emit("text", 3.0)
    ball("nekos_body", (0, 0.02, 0.17), 0.15, fur, scale=(0.95, 1.0, 1.25))
    ball("nekos_haunchL", (-0.1, 0.06, 0.08), 0.1, fur, scale=(0.9, 1.3, 0.85))
    ball("nekos_haunchR", (0.1, 0.06, 0.08), 0.1, fur, scale=(0.9, 1.3, 0.85))
    for s in (-1, 1):
        cyl_between(f"nekos_leg{s}", (s * 0.05, -0.08, 0.2), (s * 0.055, -0.11, 0.03), 0.032, fur, bevel=0.02)
        ball(f"nekos_paw{s}", (s * 0.056, -0.13, 0.025), 0.038, fur, scale=(1.0, 1.35, 0.7))
    torus("nekos_tail", (0.0, 0.0, 0.03), 0.17, 0.035, fur, arc=(math.radians(-20), math.radians(200)),
          scale=(1.1, 1.0, 1.0))
    # head looking down and to the side, innocent
    hx, hy, hz = 0.0, -0.08, 0.42
    head = []
    head.append(ball("nekos_head", (hx, hy, hz), 0.125, fur, scale=(1.08, 1.0, 0.92)))
    head.append(ball("nekos_muzzle", (hx, hy - 0.09, hz - 0.035), 0.05, fur, scale=(1.4, 0.9, 0.8)))
    for s in (-1, 1):
        ex = hx + s * 0.075
        head.append(cone(f"nekos_ear{s}", (ex, hy + 0.01, hz + 0.105), 0.048, 0.006, 0.085, fur, bevel=0.012,
                         rot=(math.radians(-8), math.radians(22 * s), 0)))
        head.append(cone(f"nekos_earin{s}", (ex, hy - 0.007, hz + 0.1), 0.028, 0.004, 0.052, pinkm, bevel=0.006,
                         rot=(math.radians(-8), math.radians(22 * s), 0)))
        head.append(ball(f"nekos_eye{s}", (hx + s * 0.047, hy - 0.108, hz + 0.012), 0.022, dark,
                         scale=(0.9, 0.6, 1.1)))
        head.append(ball(f"nekos_glint{s}", (hx + s * 0.047 + 0.008, hy - 0.122, hz + 0.022), 0.0065, shine))
    head.append(ball("nekos_nose", (hx, hy - 0.133, hz - 0.03), 0.012, clay("red"), scale=(1.3, 0.8, 0.9)))
    pivot = link(bpy.data.objects.new("nekos_headpivot", None))
    pivot.location = (hx, hy + 0.02, hz - 0.1)
    for o in head:
        o.location = o.location - pivot.location
        o.parent = pivot
    pivot.rotation_euler = (math.radians(34), math.radians(-14), math.radians(-30))


def build_petri():
    gl = glass("#e8ecfb", rough=0.03, ior=1.3, name="petri_glass")
    agar = clay(mix_hex("flamingo", "peach", 0.35), rough=0.42, sss=0.35, coat=0.4)
    shell("petri_dish", (0, 0, 0), 0.32, 0.32, 0.075, 0.012, gl, bevel=0.005)
    cyl("petri_agar", (0, 0, 0.026), 0.3, 0.028, agar, bevel=0.006, segs=64)
    # DNA: two strands of beads, rungs between, cut in the middle
    mauve, teal = clay("mauve", rough=0.45, sss=0.08), clay("teal", rough=0.45, sss=0.08)
    rung = clay("lavender", rough=0.5)
    L, R, n = 0.44, 0.052, 18
    gap = 0.07
    for i in range(n):
        t = i / (n - 1)
        x = -L / 2 + t * L
        x += (gap / 2 if x > 0 else -gap / 2)
        half = 1 if x > 0 else -1
        tilt = 0.08 * half  # the two halves splay apart a little
        a = t * 2 * math.pi * 1.6
        zc = 0.115
        y = x * tilt
        p1 = Vector((x, y + R * math.cos(a), zc + R * math.sin(a)))
        p2 = Vector((x, y - R * math.cos(a), zc - R * math.sin(a)))
        ball(f"dna_a{i}", p1, 0.022, mauve, subdiv=3)
        ball(f"dna_b{i}", p2, 0.022, teal, subdiv=3)
        cyl_between(f"dna_r{i}", p1, p2, 0.0075, rung)
        if i < n - 1 and (i + 1 < n / 2 or i >= n / 2):
            t2 = (i + 1) / (n - 1)
            x2 = -L / 2 + t2 * L
            if (x2 > 0) == (x > 0):
                x2 += (gap / 2 if x2 > 0 else -gap / 2)
                a2 = t2 * 2 * math.pi * 1.6
                y2 = x2 * tilt
                q1 = Vector((x2, y2 + R * math.cos(a2), zc + R * math.sin(a2)))
                q2 = Vector((x2, y2 - R * math.cos(a2), zc - R * math.sin(a2)))
                cyl_between(f"dna_sa{i}", p1, q1, 0.009, mauve)
                cyl_between(f"dna_sb{i}", p2, q2, 0.009, teal)
    # scissors: blades open round the cut, handles out over the rim toward the front-right
    steel = metal("#cdd2e2", rough=0.25)
    handle = clay("red", rough=0.5, sss=0.05, coat=0.3)
    piv = Vector((0.16, -0.17, 0.0))
    root = link(bpy.data.objects.new("scissors_root", None))
    parts = []
    for s, ang in ((1, 15), (-1, -15)):
        blade = poly_prism(f"sc_blade{s}", [(0.0, -0.032), (0.3, -0.005), (0.315, 0.004), (0.0, 0.026), (-0.035, 0.0)],
                           -0.006, 0.006, (0, 0, 0.01 * s), steel, bevel=0.004,
                           rot=(0, 0, math.radians(ang)))
        parts.append(blade)
        hb = Euler((0, 0, math.radians(ang + 180)))
        arm = Vector((0.13, 0, 0))
        arm.rotate(hb)
        parts.append(cyl_between(f"sc_arm{s}", (0, 0, 0.01 * s), (arm.x * 0.6, arm.y * 0.6, 0.01 * s), 0.014,
                                 handle, bevel=0.008))
        parts.append(torus(f"sc_ring{s}", (arm.x, arm.y, 0.01 * s), 0.052, 0.017, handle, scale=(1.25, 0.9, 1.0),
                           rot=(0, 0, math.radians(ang + 180))))
    parts.append(cyl("sc_screw", (0, 0, 0.0), 0.017, 0.04, steel, bevel=0.006))
    for p in parts:
        p.parent = root
    # pivot outside the dish, blades pointing in at the cut, lying across the rim
    root.location = (0.33, -0.16, 0.098)
    root.scale = (1.2, 1.2, 1.2)
    root.rotation_euler = (math.radians(4), math.radians(-10), math.radians(158))


def build_spliceql():
    card = clay(mix_hex("rosewater", "text", 0.5), rough=0.7, sss=0.04)
    rbox("sq_card", (0.62, 0.4, 0.014), (0, 0, 0.007), card, bevel=0.006)
    # raised code lines (no text)
    lines = [(-0.27, 0.05, "mauve"), (-0.23, 0.17, "blue"), (-0.23, -0.02, "peach"), (-0.27, 0.11, "green")]
    for i, (x0, x1, c) in enumerate(lines):
        rbox(f"sq_line{i}", (x1 - x0, 0.026, 0.012), ((x0 + x1) / 2, 0.15 - i * 0.05, 0.019), clay(c, rough=0.55),
             bevel=0.006)
        # a second token on the line
        rbox(f"sq_tok{i}", (0.05 + 0.02 * (i % 2), 0.026, 0.012), (x1 + 0.06 + 0.01 * (i % 2), 0.15 - i * 0.05, 0.019),
             clay("overlay0"), bevel=0.006)
    # chromosome: banded rod with a centromere pinch, one band raised under the lens
    bands = ["lavender", "surface2", "lavender", "text", "surface2", "lavender", "PINCH",
             "text", "surface2", "mauve", "BUMP", "mauve", "lavender", "surface2", "text"]
    x = -0.28
    y0, z0, r0 = -0.1, 0.014 + 0.045, 0.042
    seg = 0.04
    for i, b in enumerate(bands):
        if b == "PINCH":
            ball("chr_centro", (x + seg * 0.5, y0, z0), 0.03, clay("surface1"), scale=(1.1, 1, 1))
        else:
            r = r0 * (1.5 if b == "BUMP" else 1.0)
            colr = "peach" if b == "BUMP" else b
            cyl(f"chr_band{i}", (x + seg / 2, y0, z0 + (r - r0) * 0.0 + (0.012 if b == "BUMP" else 0)), r, seg * (1.25 if b == "BUMP" else 1.02),
                clay(colr, rough=0.5, sss=0.1), axis="X", bevel=0.012 if b == "BUMP" else 0.006, segs=32)
        x += seg
    ball("chr_capL", (-0.28, y0, z0), r0, clay("lavender", rough=0.5, sss=0.1), scale=(0.8, 1, 1))
    ball("chr_capR", (x, y0, z0), r0, clay("text", rough=0.5, sss=0.1), scale=(0.8, 1, 1))
    bump_x = -0.28 + seg * 10.5
    # magnifying glass over the bump, tilted toward the camera, handle to the front-right
    frame = clay("blue", rough=0.45, sss=0.05, coat=0.3)
    handle = clay("surface1", rough=0.55)
    ferrule = clay("lavender", rough=0.45)
    lens = glass("#eef1ff", rough=0.0, ior=1.5, name="lens_glass")
    root = link(bpy.data.objects.new("lens_root", None))
    parts = [
        torus("lens_frame", (0, 0, 0), 0.13, 0.024, frame, seg_major=64),
        ball("lens_glass", (0, 0, 0), 0.128, lens, scale=(1, 1, 0.16)),
        cyl_between("lens_neck", (0.15, 0, 0), (0.2, 0, 0), 0.022, ferrule, bevel=0.01),
        cyl_between("lens_handle", (0.2, 0, 0), (0.42, 0, 0), 0.034, handle, bevel=0.02),
        ball("lens_knob", (0.42, 0, 0), 0.036, handle),
    ]
    for p in parts:
        p.parent = root
    root.location = (bump_x, y0 - 0.01, 0.2)
    root.rotation_euler = (math.radians(-28), math.radians(14), math.radians(-38))


def paper_cup(pref, m, band):
    """Paper cup, axis +z, opening up, origin at the bottom centre."""
    shell(f"{pref}_cup", (0, 0, 0), 0.07, 0.098, 0.2, 0.007, m, bevel=0.003)
    # band (a little proud of the wall)
    verts_ob = shell(f"{pref}_band", (0, 0, 0.12), 0.07 + 0.028 * 0.6 + 0.003, 0.07 + 0.028 * 0.85 + 0.003, 0.05,
                     0.004, band, bottom=False, bevel=0.002)
    torus(f"{pref}_lip", (0, 0, 0.2), 0.096, 0.006, m, seg_minor=10)
    return verts_ob


def build_webp2p():
    paper = clay(mix_hex("text", "rosewater", 0.3), rough=0.7, sss=0.05)
    band = clay("blue", rough=0.6)
    band2 = clay("mauve", rough=0.6)
    string = clay("peach", rough=0.7)
    span = 0.62
    tilt = math.atan((0.098 - 0.07) / 0.2)
    zc = 0.084
    # cups lying on their sides, mouths outward, bottoms facing each other
    for s, b in ((-1, band), (1, band2)):
        root = link(bpy.data.objects.new(f"cup{s}_root", None))
        before = set(bpy.data.objects.keys())
        paper_cup(f"cup{s}", paper, b)
        for o in bpy.data.objects:
            if o.name not in before and o.parent is None and o is not root:
                o.parent = root
        # axis +z -> pointing outward along s*x; tilted so the lower side rests on the desk
        root.rotation_euler = (0, math.radians(90 * s) + s * -tilt * 0.0, 0)
        root.location = (s * span / 2, 0, zc)
        root.rotation_euler = (0, s * (math.pi / 2 - tilt), 0)
    p0 = Vector((-span / 2 + 0.004, 0, zc + 0.012))
    p1 = Vector((span / 2 - 0.004, 0, zc + 0.012))
    cyl_between("cup_string", p0, p1, 0.0055, string, bevel=0.002, segs=12)
    for s in (-1, 1):
        ball(f"cup_knot{s}", (s * (span / 2 - 0.012), 0, zc + 0.012), 0.012, string)


def build_cassette():
    shellm = clay("surface0", rough=0.55)
    label = clay("peach", rough=0.65, sss=0.06)
    win = clay("crust", rough=0.2, spec=0.6, coat=0.6)
    hub = clay("text", rough=0.5)
    tape = clay(mix_hex("peach", "crust", 0.7), rough=0.5)
    squig = clay("base", rough=0.5)
    W, D, T = 0.5, 0.32, 0.055
    rbox("cas_shell", (W, D, T), (0, 0, T / 2), shellm, bevel=0.016, segs=3)
    # label on the top face
    rbox("cas_label", (W * 0.86, D * 0.68, 0.008), (0, 0.025, T + 0.002), label, bevel=0.005)
    # window with reels
    rbox("cas_window", (W * 0.44, D * 0.22, 0.01), (0, 0.0, T + 0.006), win, bevel=0.004)
    for s in (-1, 1):
        cx = s * W * 0.15
        cyl(f"cas_tape{s}", (cx, 0.0, T + 0.004), 0.04 if s < 0 else 0.03, 0.006, tape, bevel=0.002)
        torus(f"cas_hub{s}", (cx, 0.0, T + 0.012), 0.017, 0.0055, hub, seg_minor=10)
        for k in range(6):
            a = k * math.pi / 3
            rbox(f"cas_tooth{s}_{k}", (0.008, 0.004, 0.006), (cx + 0.012 * math.cos(a), 0.012 * math.sin(a), T + 0.012),
                 hub, bevel=0.0015, rot=(0, 0, a))
    # waveform: a raised squiggle across the label above the window
    pts = []
    for i in range(41):
        t = i / 40
        x = -W * 0.37 + t * W * 0.74
        amp = 0.03 * (0.35 + 0.65 * abs(math.sin(t * math.pi * 2.3 + 0.4))) * math.sin(t * math.pi * 11)
        pts.append((x, 0.095 + amp, T + 0.012))
    tube_curve("cas_wave", pts, 0.0065, squig, smooth=True)
    # bottom trapezoid with holes
    poly_prism("cas_trap", [(-0.13, -0.155), (0.13, -0.155), (0.1, -0.1), (-0.1, -0.1)], T - 0.004, T + 0.006,
               (0, 0, 0), clay("surface1"), bevel=0.004)
    for s in (-1, 1):
        cyl(f"cas_hole{s}", (s * 0.06, -0.13, T + 0.007), 0.012, 0.004, win, bevel=0.001)


def build_server(red_led=False):
    body = clay("surface0", rough=0.55)
    panel = clay("surface1", rough=0.55)
    slot = clay("mantle", rough=0.5)
    W, D, Hh = 0.42, 0.56, 0.74
    rbox("srv_body", (W, D, Hh), (0, 0, Hh / 2 + 0.03), body, bevel=0.04, segs=4)
    for s in (-1, 1):
        for t in (-1, 1):
            cyl(f"srv_foot{s}{t}", (s * 0.15, t * 0.2, 0.015), 0.03, 0.03, slot, bevel=0.008)
    rbox("srv_panel", (W - 0.06, 0.02, Hh - 0.08), (0, -D / 2 - 0.004, Hh / 2 + 0.03), panel, bevel=0.012)
    # drive bays
    for i in range(3):
        z = Hh - 0.08 - i * 0.085
        rbox(f"srv_bay{i}", (W - 0.12, 0.02, 0.06), (-0.015, -D / 2 - 0.012, z), slot, bevel=0.01)
        ledc = ("red" if (red_led and i == 1) else ("teal" if i != 1 else "green"))
        ball(f"srv_bayled{i}", (W / 2 - 0.075, -D / 2 - 0.024, z), 0.011, emit(ledc, 9.0))
    # vents
    for r in range(5):
        for c in range(5):
            cyl(f"srv_vent{r}{c}", (-0.12 + c * 0.06, -D / 2 - 0.012, 0.13 + r * 0.05), 0.013, 0.02, slot,
                axis="Y", bevel=0.003, segs=16)
    # LED column
    for i, c in enumerate(["green", "teal", "green", "teal", "peach"]):
        ball(f"srv_led{i}", (W / 2 - 0.075, -D / 2 - 0.022, 0.13 + i * 0.05), 0.0105, emit(c, 10.0))
    # power button with a blue ring
    torus("srv_pwr_ring", (W / 2 - 0.075, -D / 2 - 0.016, 0.42), 0.022, 0.006, emit("blue", 6.0), axis="Y")
    cyl("srv_pwr", (W / 2 - 0.075, -D / 2 - 0.016, 0.42), 0.016, 0.02, panel, axis="Y", bevel=0.005)
    # a sticker on the side
    rbox("srv_sticker", (0.004, 0.12, 0.08), (W / 2 + 0.001, 0.1, Hh - 0.12), clay("mauve"), bevel=0.002)
    ld = bpy.data.lights.new("srv_glow", "POINT")
    ld.energy, ld.color, ld.shadow_soft_size = 1.4, H("teal")[:3], 0.04
    ob = link(bpy.data.objects.new("srv_glow", ld))
    ob.location = (W / 2 - 0.075, -D / 2 - 0.08, 0.25)


def build_can():
    pink = clay(mix_hex("rosewater", "red", 0.45), rough=0.36, sss=0.0, metal=0.35, coat=0.5)
    band = clay("red", rough=0.4, metal=0.3, coat=0.5)
    pale = clay("rosewater", rough=0.4, metal=0.25, coat=0.5)
    lid = metal("#d4d8e6", rough=0.22)
    r, h = 0.088, 0.34
    cyl("can_body", (0, 0, h / 2), r, h - 0.03, pink, bevel=0.012, segs=48)
    cone("can_neck", (0, 0, h - 0.008), r, r * 0.82, 0.022, lid, bevel=0.004, segs=48)
    cone("can_base", (0, 0, 0.012), r * 0.82, r, 0.022, lid, bevel=0.004, segs=48)
    torus("can_rim", (0, 0, h + 0.004), r * 0.8, 0.006, lid)
    cyl("can_top", (0, 0, h + 0.0), r * 0.78, 0.006, lid, bevel=0.002)
    rbox("can_tab", (0.05, 0.026, 0.004), (0.0, -0.02, h + 0.006), lid, bevel=0.002)
    # no brand, no logo: two plain bands
    shell("can_band", (0, 0, 0.1), r + 0.0025, r + 0.0025, 0.05, 0.003, band, bottom=False, bevel=0.001)
    shell("can_band2", (0, 0, 0.2), r + 0.0025, r + 0.0025, 0.022, 0.003, pale, bottom=False, bevel=0.001)


def build_lamp():
    body = clay("surface2", rough=0.5)
    joint = clay("overlay0", rough=0.45)
    inner = clay("rosewater", emit_hex="peach", emit=2.0, rough=0.6)
    cyl("lamp_base", (0, 0, 0.03), 0.2, 0.06, body, bevel=0.025)
    p0, p1, p2 = Vector((0, 0, 0.06)), Vector((0.06, -0.08, 0.85)), Vector((-0.2, -0.5, 1.22))
    cyl_between("lamp_arm1", p0, p1, 0.026, body, bevel=0.012)
    ball("lamp_elbow", p1, 0.045, joint)
    cyl_between("lamp_arm2", p1, p2, 0.024, body, bevel=0.012)
    ball("lamp_head_joint", p2, 0.042, joint)
    # shade: open cone pointing down-forward
    d = Vector((-0.22, -0.4, -1.0)).normalized()
    q = d.to_track_quat("-Z", "Y")
    shade = shell("lamp_shade", (0, 0, 0), 0.075, 0.2, 0.24, 0.01, body, bottom=True, bevel=0.006)
    # shell opens toward +z; flip so it opens along d
    shade.rotation_euler = (q @ Euler((math.pi, 0, 0)).to_quaternion()).to_euler()
    shade.location = p2 + d * 0.03
    liner = shell("lamp_liner", (0, 0, 0), 0.07, 0.19, 0.225, 0.004, inner, bottom=False, bevel=0.002)
    liner.rotation_euler = shade.rotation_euler
    liner.location = shade.location + d * 0.012
    bulb = ball("lamp_bulb", p2 + d * 0.15, 0.055, emit("#ffe3c4", 14.0))
    bulb.visible_shadow = False
    ld = bpy.data.lights.new("lamp_spot", "SPOT")
    ld.energy, ld.color = 600.0, H("peach")[:3]
    ld.spot_size, ld.spot_blend, ld.shadow_soft_size = math.radians(110), 0.7, 0.09
    ob = link(bpy.data.objects.new("lamp_spot", ld))
    ob.location = p2 + d * 0.17
    ob.rotation_euler = q.to_euler()


def build_mug():
    m = clay("mauve", rough=0.5, sss=0.05, coat=0.3)
    shell("mug_body", (0, 0, 0), 0.105, 0.105, 0.22, 0.014, m, bevel=0.006)
    torus("mug_handle", (0.12, 0, 0.11), 0.055, 0.016, m, axis="Y", arc=(math.radians(-90), math.radians(90)))
    cyl("mug_coffee", (0, 0, 0.18), 0.092, 0.01, clay(mix_hex("peach", "crust", 0.75), rough=0.25), bevel=0.002)


def build_plant():
    pot = clay("peach", rough=0.65, sss=0.05)
    soil = clay("crust", rough=0.9)
    cone("plant_pot", (0, 0, 0.09), 0.1, 0.13, 0.18, pot, bevel=0.015)
    torus("plant_rim", (0, 0, 0.18), 0.128, 0.018, pot)
    cyl("plant_soil", (0, 0, 0.17), 0.115, 0.01, soil, bevel=0.002)
    rnd = random.Random(3)
    for k in range(7):
        a = k * 2 * math.pi / 7 + rnd.uniform(-0.2, 0.2)
        tilt = math.radians(rnd.uniform(18, 40))
        L = rnd.uniform(0.2, 0.3)
        c = "green" if k % 2 else "teal"
        lf = ball(f"plant_leaf{k}", (0, 0, 0), L / 2, clay(c, rough=0.55, sss=0.1), scale=(0.35, 0.12, 1.0))
        dirv = Vector((math.sin(tilt) * math.cos(a), math.sin(tilt) * math.sin(a), math.cos(tilt)))
        lf.location = Vector((0, 0, 0.17)) + dirv * (L / 2)
        lf.rotation_euler = dirv.to_track_quat("Z", "Y").to_euler()


def build_desk(legs=False):
    top = clay(mix_hex("surface0", "surface1", 0.25), rough=0.62, sss=0.03)
    edge = clay("surface0", rough=0.6)
    mat_ = clay("base", rough=0.75)
    rbox("desk_top", (4.8, 2.04, 0.16), (0, 0.06, -0.08), top, bevel=0.05, segs=4)
    rbox("desk_lip", (4.76, 0.05, 0.05), (0, -0.96, -0.17), edge, bevel=0.02)
    rbox("desk_mat", (1.7, 0.95, 0.012), (-0.45, -0.42, 0.006), mat_, bevel=0.005, rot=(0, 0, math.radians(8)))
    if legs:
        for sx in (-1, 1):
            for sy in (-1, 1):
                rbox(f"desk_leg{sx}{sy}", (0.16, 0.16, 1.7), (sx * 2.0, sy * 0.92, -1.0), edge, bevel=0.04)


# --------------------------------------------------------------------------------------
# Scene layout (desk coordinates; camera from the front-right)
# --------------------------------------------------------------------------------------
LAYOUT = {
    "desk":        dict(loc=(0, 0, 0)),
    "rvwasm":      dict(loc=(-0.78, 0.45, 0.0), rz=12),
    "keyboard":    dict(loc=(-0.6, -0.28, 0.012), rz=10),
    "mocha":       dict(loc=(-1.22, -0.02, 0.012), rz=25, scale=1.2),
    "codonsplice": dict(loc=(0.32, -0.55, 0.0), rz=-20, scale=1.15),
    "spliceql":    dict(loc=(-1.68, -0.72, 0.0), rz=16, scale=1.3),
    "webp2p":      dict(loc=(1.7, -0.14, 0.0), rz=30),
    "webacity":    dict(loc=(1.3, -0.74, 0.0), rz=24, scale=1.15),
    "homelab":     dict(loc=(1.78, 0.55, 0.0), rz=22),
    "monster":     dict(loc=(0.85, 0.36, 0.0), rz=20, scale=1.2),
    "lamp":        dict(loc=(0.3, 0.78, 0.0), rz=0),
    "mug":         dict(loc=(-1.95, 0.18, 0.0), rz=160),
    "plant":       dict(loc=(-2.02, 0.72, 0.0), rz=0),
}


def build_scene(shot="hero"):
    with Group("desk", **LAYOUT["desk"]):
        build_desk(legs=(shot == "404"))
    with Group("rvwasm", **LAYOUT["rvwasm"]):
        build_crt()
    with Group("keyboard", coll_name="props", **LAYOUT["keyboard"]):
        build_keyboard()
    with Group("codonsplice", **LAYOUT["codonsplice"]):
        build_petri()
    with Group("spliceql", **LAYOUT["spliceql"]):
        build_spliceql()
    with Group("webp2p", **LAYOUT["webp2p"]):
        build_webp2p()
    with Group("webacity", **LAYOUT["webacity"]):
        build_cassette()
    with Group("monster", **LAYOUT["monster"]):
        build_can()
    with Group("lamp", coll_name="props", **LAYOUT["lamp"]):
        build_lamp()
    with Group("mug", coll_name="props", **LAYOUT["mug"]):
        build_mug()
    with Group("plant", coll_name="props", **LAYOUT["plant"]):
        build_plant()
    if shot == "404":
        # the server on the floor, tipped onto its side, front toward the camera
        with Group("homelab", loc=(2.75, -0.5, FLOOR_Z + 0.21),
                   rot=(math.radians(8), math.radians(90), math.radians(28))):
            build_server(red_led=True)
        with Group("mocha", loc=(2.0, -0.7, 0.0), rz=72, scale=1.45):
            build_mocha_sitting()
        build_404_extras()
    else:
        with Group("homelab", **LAYOUT["homelab"]):
            build_server()
        with Group("mocha", **LAYOUT["mocha"]):
            build_mocha_curled()
    build_rig(shot)


FLOOR_Z = -1.85


def build_404_extras():
    coll("props")
    floor = clay(mix_hex("base", "surface0", 0.5), rough=0.7)
    rug = clay(mix_hex("mauve", "base", 0.55), rough=0.85)
    rbox("floor", (6.4, 2.6, 0.14), (0.7, -0.25, FLOOR_Z - 0.07), floor, bevel=0.05)
    cyl("rug", (2.75, -0.55, FLOOR_Z + 0.006), 0.8, 0.012, rug, bevel=0.005, segs=64)
    cable = clay("surface2", rough=0.45)
    # the server's cables: one still on the desk, over the edge, swinging free
    pts = [(1.55, 0.45, 0.02), (1.95, 0.12, 0.02), (2.2, -0.05, -0.03), (2.27, -0.12, -0.4),
           (2.33, -0.2, -0.85), (2.4, -0.26, -1.15)]
    tube_curve("cable_dangle", pts, 0.022, cable)
    rbox("cable_plug", (0.07, 0.07, 0.12), (2.405, -0.265, -1.22), clay("lavender"), bevel=0.015)
    # and a second one from the server across the floor
    pts2 = [(2.62, -0.05, FLOOR_Z + 0.2), (2.55, 0.25, FLOOR_Z + 0.03), (2.2, 0.55, FLOOR_Z + 0.015),
            (1.7, 0.6, FLOOR_Z + 0.015)]
    tube_curve("cable_floor", pts2, 0.014, cable)


# --------------------------------------------------------------------------------------
# Lights, world, camera, render settings
# --------------------------------------------------------------------------------------
CAM = None


def area(name, loc, target, size, power, hexs, size_y=None, glossy=True):
    ld = bpy.data.lights.new(name, "AREA")
    ld.shape = "RECTANGLE" if size_y else "DISK"
    ld.size = size
    if size_y:
        ld.size_y = size_y
    ld.energy, ld.color = power, H(hexs)[:3]
    ob = link(bpy.data.objects.new(name, ld))
    ob.location = loc
    ob.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    ob.visible_camera = False
    if glossy is False:
        ob.visible_glossy = False
    return ob


def build_rig(shot):
    global CAM
    coll("RIG")
    # mauve rim from behind-left, a dim lavender fill from the camera side
    area("rim_mauve", (-3.6, 3.4, 2.6), (-0.3, 0.2, 0.4), 3.0, 480.0, "mauve")
    area("fill_lav", (4.0, -5.0, 3.2), (0, 0, 0.3), 4.0, 120.0, "lavender", glossy=False)
    area("top_soft", (0.0, -0.5, 4.5), (0, 0, 0), 3.0, 30.0, "lavender", glossy=False)
    if shot == "404":
        area("floor_key", (4.2, -3.2, 0.2), (2.6, -0.3, FLOOR_Z), 2.5, 260.0, "peach")
        area("floor_rim", (1.0, 2.8, FLOOR_Z + 1.4), (2.7, -0.3, FLOOR_Z), 2.5, 300.0, "mauve")
    w = bpy.data.worlds.new("Night")
    scene.world = w
    if w.node_tree is None:
        w.use_nodes = True
    bg = w.node_tree.nodes.get("Background") or w.node_tree.nodes.new("ShaderNodeBackground")
    sock_in(bg, "Color").default_value = H("mantle")
    sock_in(bg, "Strength").default_value = 1.0
    cd = bpy.data.cameras.new("Cam")
    CAM = link(bpy.data.objects.new("Cam", cd))
    scene.camera = CAM


def aim_camera(target, az_deg, el_deg, dist, lens, shift=(0.0, 0.0)):
    az, el = math.radians(az_deg), math.radians(el_deg)
    d = Vector((math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el)))
    CAM.location = Vector(target) + d * dist
    CAM.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
    cd = CAM.data
    cd.lens, cd.sensor_fit, cd.sensor_width = lens, "HORIZONTAL", 36.0
    cd.shift_x, cd.shift_y = shift
    cd.clip_start, cd.clip_end = 0.05, 200.0
    bpy.context.view_layer.update()


HERO_CAM = dict(target=(-0.02, 0.02, 0.33), az_deg=27.0, el_deg=28.0, dist=7.9, lens=58.0, shift=(0.0, -0.04))


def setup_render():
    scene.render.engine = "CYCLES"
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = "METAL"
        prefs.get_devices()
        for d in prefs.devices:
            d.use = d.type == "METAL"
        scene.cycles.device = "GPU"
        print("[desk] devices:", [(d.name, d.type, d.use) for d in prefs.devices])
    except Exception as e:  # pragma: no cover
        print("[desk] GPU setup failed, using CPU:", e)
    cy = scene.cycles
    cy.use_adaptive_sampling = True
    cy.adaptive_threshold = 0.01
    cy.adaptive_min_samples = 32
    cy.seed = 0
    cy.use_denoising = True
    try:
        cy.denoiser = "OPENIMAGEDENOISE"
        cy.denoising_input_passes = "RGB_ALBEDO_NORMAL"
        cy.denoising_prefilter = "ACCURATE"
        cy.denoising_use_gpu = True
    except Exception as e:
        print("[desk] denoise option:", e)
    cy.max_bounces = 8
    cy.diffuse_bounces = 4
    cy.glossy_bounces = 4
    cy.transmission_bounces = 8
    cy.transparent_max_bounces = 8
    cy.caustics_reflective = False
    cy.caustics_refractive = False
    cy.sample_clamp_indirect = 6.0
    cy.filter_width = 1.5
    scene.render.use_persistent_data = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_depth = "16"
    scene.render.image_settings.compression = 15
    try:
        scene.display_settings.display_device = "sRGB"
        scene.view_settings.view_transform = "Khronos PBR Neutral"
    except TypeError:
        scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"


def out_path(stem):
    pv = "-preview" if RES_PCT != 100 else ""
    return os.path.join(OUT, f"{stem}{pv}.png")


def render(path, w, h, samples, transparent=True, exposure=0.0, label=None):
    scene.render.resolution_x, scene.render.resolution_y = w, h
    scene.render.resolution_percentage = RES_PCT
    scene.render.film_transparent = transparent
    scene.render.image_settings.color_mode = "RGBA" if transparent else "RGB"
    scene.view_settings.exposure = exposure
    scene.cycles.samples = SAMPLES or (max(16, samples // 8) if PREVIEW else samples)
    scene.render.filepath = path
    t = time.time()
    bpy.ops.render.render(write_still=True)
    dt = time.time() - t
    TIMINGS[label or os.path.basename(path)] = round(dt, 1)
    print(f"[desk] {os.path.basename(path)}: {w * RES_PCT // 100}x{h * RES_PCT // 100}, "
          f"{scene.cycles.samples} samples, {dt:.1f} s", flush=True)
    return dt


# --------------------------------------------------------------------------------------
# Image helpers (OpenImageIO + numpy, both in Blender's Python)
# --------------------------------------------------------------------------------------

def read_rgba(path):
    """PNG -> float32 HxWx4, display values, straight alpha, row 0 = top."""
    import OpenImageIO as oiio
    import numpy as np
    cfg = oiio.ImageSpec()
    cfg.attribute("oiio:UnassociatedAlpha", 1)
    inp = oiio.ImageInput.open(path, cfg)
    px = inp.read_image(0, 0, 0, inp.spec().nchannels, oiio.FLOAT)
    inp.close()
    if px.shape[2] == 3:
        px = np.concatenate([px, np.ones(px.shape[:2] + (1,), np.float32)], axis=2)
    return px


def write_png(path, px, bits=16):
    import OpenImageIO as oiio
    h, w, c = px.shape
    spec = oiio.ImageSpec(w, h, c, oiio.UINT16 if bits == 16 else oiio.UINT8)
    if c == 4:
        spec.attribute("oiio:UnassociatedAlpha", 1)
    out = oiio.ImageOutput.create(path)
    out.open(path, spec)
    out.write_image(px.astype("float32"))
    out.close()


def resize(px, w, h):
    """Straight-alpha float image -> resized (premultiplied resample), straight alpha again."""
    import OpenImageIO as oiio
    import numpy as np
    pm = px.copy()
    if px.shape[2] == 4:
        pm[..., :3] *= pm[..., 3:4]
    buf = oiio.ImageBuf(np.ascontiguousarray(pm))
    r = oiio.ImageBufAlgo.resize(buf, roi=oiio.ROI(0, w, 0, h, 0, 1, 0, px.shape[2]))
    o = r.get_pixels(oiio.FLOAT)
    if px.shape[2] == 4:
        a = o[..., 3:4]
        o[..., :3] = np.where(a > 1e-6, o[..., :3] / np.maximum(a, 1e-6), 0.0)
    return np.clip(o, 0, 1)


def clean_alpha(px, floor=1 / 300):
    a = px[..., 3]
    px[..., 3] = (a >= floor) * a
    return px


def trim_shadow(px, box, grow=(0.12, 0.35)):
    """The catcher's shadow is black with alpha: keep it only inside a soft ellipse round the
    object's image box (fractions), so the plane's edges never show."""
    import numpy as np
    h, w = px.shape[:2]
    fx0, fy0, fx1, fy1 = box
    cx, cy = (fx0 + fx1) / 2 * w, (fy0 + fy1) / 2 * h
    rx = max(1.0, (fx1 - fx0) / 2 * w * (1 + grow[0]))
    ry = max(1.0, (fy1 - fy0) / 2 * h * (1 + grow[1]))
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    d = np.sqrt(((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2)
    m = 1.0 - np.clip((d - 0.75) / 0.3, 0.0, 1.0)
    m = m * m * (3 - 2 * m)
    black = px[..., :3].max(axis=2) < 0.03
    px[..., 3] = np.where(black, px[..., 3] * m, px[..., 3])
    return px


def alpha_box(a, thresh=0.02):
    import numpy as np
    ys, xs = np.nonzero(a > thresh)
    return int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1


def proj_box(objs, w, h):
    """Pixel box (x0, y0, x1, y1), y down, of the objects' evaluated bounding boxes."""
    dg = bpy.context.evaluated_depsgraph_get()
    xs, ys = [], []
    for o in renderables(objs):
        oe = o.evaluated_get(dg)
        for c in oe.bound_box:
            v = world_to_camera_view(scene, CAM, oe.matrix_world @ Vector(c))
            xs.append(v.x * w)
            ys.append((1 - v.y) * h)
    return min(xs), min(ys), max(xs), max(ys)


def proj_verts(objs):
    """Normalised image coords (fx, fy) of the objects' evaluated vertices (subsampled)."""
    dg = bpy.context.evaluated_depsgraph_get()
    pts = []
    for o in renderables(objs):
        oe = o.evaluated_get(dg)
        me = oe.to_mesh()
        mw = oe.matrix_world
        n = len(me.vertices)
        step = max(1, n // 1500)
        for i in range(0, n, step):
            v = world_to_camera_view(scene, CAM, mw @ me.vertices[i].co)
            pts.append((v.x, 1 - v.y))
        oe.to_mesh_clear()
    return pts


# --------------------------------------------------------------------------------------
# Shots
# --------------------------------------------------------------------------------------

def all_render_objs():
    return [o for o in scene.objects if o.type in ("MESH", "CURVE", "FONT")]


def shot_hero():
    aim_camera(**HERO_CAM)
    # the desk floats (a diorama): no catcher under it, its shadow would run off the frame edges
    path = out_path("desk")
    render(path, HERO_W, HERO_H, 256, label="hero desk.png")
    px = clean_alpha(read_rgba(path))
    write_png(path, px)
    if BASE_ONLY:
        return
    # hover layers
    W, Hh = HERO_W * RES_PCT // 100, HERO_H * RES_PCT // 100
    spots, crops = [], {}
    ids = HOTSPOTS if not ONLY else [i for i in ONLY.split(",") if i in HOTSPOTS]
    t0 = time.time()
    for gid in ids:
        mine = set(renderables(group_objects(gid)))
        for o in all_render_objs():
            o.is_holdout = o not in mine
        # brighter: a mauve rim of its own on top of the scene lights, and +0.4 EV
        bx = proj_box(mine, W, Hh)
        m = 28 * RES_PCT / 100
        r = scene.render
        r.use_border, r.use_crop_to_border = True, False
        r.border_min_x, r.border_max_x = max(0, (bx[0] - m) / W), min(1, (bx[2] + m) / W)
        r.border_min_y, r.border_max_y = max(0, 1 - (bx[3] + m) / Hh), min(1, 1 - (bx[1] - m) / Hh)
        hp = out_path(f"hot-{gid}")
        try:
            render(hp, HERO_W, HERO_H, 128, exposure=0.42, label=f"hover {gid}")
        finally:
            r.use_border = False
        px = clean_alpha(read_rgba(hp))
        pad = max(1, round(8 * RES_PCT / 100))
        x0, y0, x1, y1 = alpha_box(px[..., 3])
        x0, y0, x1, y1 = max(0, x0 - pad), max(0, y0 - pad), min(W, x1 + pad), min(Hh, y1 + pad)
        write_png(hp, px[y0:y1, x0:x1])
        crops[gid] = (x0, y0, x1 - x0, y1 - y0)
        print(f"[desk] hot-{gid}: {x1 - x0}x{y1 - y0} at ({x0}, {y0})", flush=True)
    for o in all_render_objs():
        o.is_holdout = False
    TIMINGS["hover total"] = round(time.time() - t0, 1)
    for gid in ids:
        x, y, w, h = crops[gid]
        spots.append({"id": gid, "x": round(100 * x / W, 2), "y": round(100 * y / Hh, 2),
                      "w": round(100 * w / W, 2), "h": round(100 * h / Hh, 2),
                      "labelX": round(100 * (x + w / 2) / W, 2), "labelY": round(100 * y / Hh, 2)})
    data = {"width": HERO_W, "height": HERO_H, "spots": spots}
    with open(out_path("hotspots").replace(".png", ".json"), "w") as f:
        json.dump({"render": [W, Hh], "crops_px": crops, **data}, f, indent=2)
    if RES_PCT == 100 and not ONLY:
        dst = os.path.join(REPO, "src", "data", "desk.json")
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst, "w") as f:
            f.write(json_compact(data))
        print("[desk] wrote", dst)


def json_compact(data):
    lines = [f'{{ "width": {data["width"]}, "height": {data["height"]},', '  "spots": [']
    for i, s in enumerate(data["spots"]):
        sep = "," if i < len(data["spots"]) - 1 else ""
        lines.append("    " + json.dumps(s) + sep)
    lines.append("  ] }")
    return "\n".join(lines) + "\n"


CATCHER = [None]


def ensure_catcher(size=(6.0, 4.0), loc=(0, 0, -0.42)):
    if CATCHER[0] is None:
        coll("RIG")
        bm = bmesh.new()
        bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=0.5)
        ob = mesh_obj("catcher", bm, clay("#808080", name="catcher"))
        ob.is_shadow_catcher = True
        CATCHER[0] = ob
    ob = CATCHER[0]
    ob.scale = (size[0], size[1], 1)
    ob.location = loc
    ob.hide_render = False
    return ob


def shot_objects():
    ids = PORTRAITS if not ONLY else [i for i in ONLY.split(",") if i in PORTRAITS]
    saved = {o.name: o.hide_render for o in all_render_objs()}
    for gid in ids:
        mine = set(renderables(group_objects(gid)))
        for o in all_render_objs():
            o.hide_render = o not in mine
        root = GROUPS[gid]
        dg = bpy.context.evaluated_depsgraph_get()
        pts = []
        for o in mine:
            oe = o.evaluated_get(dg)
            pts += [oe.matrix_world @ Vector(c) for c in oe.bound_box]
        lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
        hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
        ctr = (lo + hi) / 2
        foot = max(hi.x - lo.x, hi.y - lo.y)
        cat = ensure_catcher((foot * 2.2, foot * 2.2), (ctr.x, ctr.y, 0.0005))
        cat.hide_render = False
        # same three-quarter view as the hero, framed so the object fills ~75 %
        scene.render.resolution_x = scene.render.resolution_y = 1200
        dist = 4.0
        sx = sy = 0.0
        for _ in range(6):
            aim_camera(ctr, HERO_CAM["az_deg"], HERO_CAM["el_deg"] + 4, dist, 60.0, (sx, sy))
            fp = proj_verts(mine)
            fx0, fx1 = min(p[0] for p in fp), max(p[0] for p in fp)
            fy0, fy1 = min(p[1] for p in fp), max(p[1] for p in fp)
            s = max(fx1 - fx0, fy1 - fy0)
            dist *= s / 0.75
            sx += ((fx0 + fx1) / 2 - 0.5)
            sy -= ((fy0 + fy1) / 2 - 0.5)
        aim_camera(ctr, HERO_CAM["az_deg"], HERO_CAM["el_deg"] + 4, dist, 60.0, (sx, sy))
        # the desk's bounce is gone without the desk: a soft peach key from the front-right
        key = area("portrait_key", ctr + Vector((1.8, -2.4, 2.6)), ctr, 2.0, 320.0, "peach")
        p = out_path(f"obj-{gid}")
        render(p, 1200, 1200, 192, label=f"portrait {gid}")
        bpy.data.objects.remove(key, do_unlink=True)
        fp = proj_verts(mine)
        box = (min(q[0] for q in fp), min(q[1] for q in fp), max(q[0] for q in fp), max(q[1] for q in fp))
        write_png(p, clean_alpha(trim_shadow(read_rgba(p), box)))
    for o in all_render_objs():
        o.hide_render = saved.get(o.name, False)
    if CATCHER[0]:
        CATCHER[0].hide_render = True


def shot_404():
    # the props that would sit where the cat and the drop are
    for o in all_render_objs():
        n = o.name
        if any(n.startswith(p) for p in ("cup", "cas_", "petri", "dna_", "sc_", "sq_", "chr_", "lens_", "plant", "mug")):
            o.hide_render = True
    cat = ensure_catcher((7.0, 5.0), (1.2, -0.1, FLOOR_Z - 0.141))
    cat.hide_render = True
    aim_camera((1.75, -0.35, -0.55), 22.0, 13.0, 8.8, 50.0, (0.0, 0.0))
    p = out_path("404")
    render(p, 1600, 1000, 224, label="404")
    write_png(p, clean_alpha(read_rgba(p)))


def shot_og():
    import numpy as np
    src = os.path.join(OUT, "desk.png")
    if not os.path.exists(src):
        src = out_path("desk")
    hero = read_rgba(src)
    # the desk runs off the hero's right and bottom edges: fade it out there instead of a hard cut
    h0, w0 = hero.shape[:2]
    fy = np.clip((h0 - 1 - np.arange(h0, dtype=np.float32)) / (0.07 * h0), 0, 1)
    fx = np.clip((w0 - 1 - np.arange(w0, dtype=np.float32)) / (0.06 * w0), 0, 1)
    fx = np.minimum(fx, np.clip(np.arange(w0, dtype=np.float32) / (0.04 * w0), 0, 1))
    f = fy[:, None] * fx[None, :]
    hero[..., 3] *= f * f * (3 - 2 * f)
    x0, y0, x1, y1 = alpha_box(hero[..., 3], 0.05)
    hero = hero[y0:y1, x0:x1]
    W, Hh = 1200, 630
    s = min(W * 0.94 / hero.shape[1], Hh * 0.92 / hero.shape[0])
    hw, hh = int(round(hero.shape[1] * s)), int(round(hero.shape[0] * s))
    small = resize(hero, hw, hh)
    yy, xx = np.mgrid[0:Hh, 0:W].astype(np.float32)
    bg = np.ones((Hh, W, 3), np.float32) * np.array(srgb("crust"), np.float32)
    for (cx, cy, rx, ry, c, a) in [(0.47, 0.55, 0.62, 0.7, "mauve", 0.42), (0.6, 0.6, 0.28, 0.34, "peach", 0.14)]:
        d = np.sqrt(((xx / W - cx) / rx) ** 2 + ((yy / Hh - cy) / ry) ** 2)
        f = a * np.clip(1 - d, 0, 1) ** 2
        bg = bg * (1 - f[..., None]) + np.array(srgb(c), np.float32) * f[..., None]
    ox, oy = (W - hw) // 2, (Hh - hh) // 2 + 4
    a = small[..., 3:4]
    reg = bg[oy:oy + hh, ox:ox + hw]
    bg[oy:oy + hh, ox:ox + hw] = small[..., :3] * a + reg * (1 - a)
    # light dither against banding in the glow
    bg += (np.random.default_rng(1).random(bg.shape, np.float32) - 0.5) / 255.0
    write_png(os.path.join(OUT, "og.png"), np.clip(bg, 0, 1), bits=8)
    print("[desk] og.png 1200x630")


def shot_contact():
    import numpy as np
    W = 2400
    bgc = np.array(srgb("base"), np.float32)
    rows = []

    def load(stem):
        p = out_path(stem) if stem not in ("og",) else os.path.join(OUT, "og.png")
        return read_rgba(p) if os.path.exists(p) else None

    def over(dst, img, x, y):
        h, w = img.shape[:2]
        a = img[..., 3:4] if img.shape[2] == 4 else 1.0
        dst[y:y + h, x:x + w] = img[..., :3] * a + dst[y:y + h, x:x + w] * (1 - a)

    hero = load("desk")
    if hero is not None:
        # left: the hero; right: the hero with every hover layer laid over it (alignment check)
        hw = W // 2 - 30
        hh = int(hero.shape[0] * hw / hero.shape[1])
        a = np.ones((hh + 40, W, 3), np.float32) * bgc
        small = resize(hero, hw, hh)
        over(a, small, 20, 20)
        lit = hero.copy()
        meta = out_path("hotspots").replace(".png", ".json")
        if os.path.exists(meta):
            crops = json.load(open(meta))["crops_px"]
            for gid, (x, y, w, h) in crops.items():
                hp = load(f"hot-{gid}")
                if hp is None:
                    continue
                al = hp[..., 3:4]
                lit[y:y + h, x:x + w, :3] = hp[..., :3] * al + lit[y:y + h, x:x + w, :3] * (1 - al)
                lit[y:y + h, x:x + w, 3:4] = al + lit[y:y + h, x:x + w, 3:4] * (1 - al)
        over(a, resize(lit, hw, hh), W // 2 + 10, 20)
        rows.append(a)
    # hover layers in a strip
    hots = [load(f"hot-{g}") for g in HOTSPOTS]
    hots = [h for h in hots if h is not None]
    if hots:
        th = 260
        a = np.ones((th + 40, W, 3), np.float32) * bgc
        x = 20
        for h in hots:
            s = min(th / h.shape[0], 400 / h.shape[1])
            sm = resize(h, max(1, int(h.shape[1] * s)), max(1, int(h.shape[0] * s)))
            if x + sm.shape[1] > W:
                break
            over(a, sm, x, 20)
            x += sm.shape[1] + 24
        rows.append(a)
    objs = [load(f"obj-{g}") for g in PORTRAITS]
    objs = [o for o in objs if o is not None]
    if objs:
        s = (W - 20 * (len(objs) + 1)) // len(objs)
        a = np.ones((s + 40, W, 3), np.float32) * bgc
        for i, o in enumerate(objs):
            over(a, resize(o, s, s), 20 + i * (s + 20), 20)
        rows.append(a)
    e404, og = load("404"), load("og")
    if e404 is not None or og is not None:
        ims = [im for im in (e404, og) if im is not None]
        hgt = int(min(700, (W - 40 - 30 * (len(ims) - 1)) / sum(im.shape[1] / im.shape[0] for im in ims)))
        a = np.ones((hgt + 40, W, 3), np.float32) * bgc
        x = 20
        for im in (e404, og):
            if im is None:
                continue
            w = int(im.shape[1] * hgt / im.shape[0])
            over(a, resize(im, w, hgt), x, 20)
            x += w + 30
        rows.append(a)
    if not rows:
        print("[desk] contact: nothing to show")
        return
    sheet = np.concatenate(rows, axis=0)
    write_png(out_path("contact-sheet"), np.clip(sheet, 0, 1), bits=8)
    print("[desk] contact-sheet.png", sheet.shape[1], "x", sheet.shape[0])


# --------------------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------------------

def reset():
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    for c in list(bpy.data.collections):
        bpy.data.collections.remove(c)
    for blocks in (bpy.data.meshes, bpy.data.curves, bpy.data.lights, bpy.data.cameras, bpy.data.materials,
                   bpy.data.images, bpy.data.worlds):
        for b in list(blocks):
            blocks.remove(b)
    COLLS.clear()
    MATS.clear()
    GROUPS.clear()
    CATCHER[0] = None
    coll("RIG")


setup_render()
T0 = time.time()
built = None
for shot in SHOTS:
    if shot in ("og", "contact"):
        if not NO_RENDER:
            (shot_og if shot == "og" else shot_contact)()
        continue
    want = "404" if shot == "404" else "hero"
    if built != want:
        reset()
        t = time.time()
        build_scene(want)
        print(f"[desk] built {want} scene: {len(scene.objects)} objects, {time.time() - t:.1f} s", flush=True)
        built = want
        if SAVE_BLEND:
            bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, f"desk-{want}.blend"), compress=True)
    if NO_RENDER:
        continue
    {"hero": shot_hero, "objects": shot_objects, "404": shot_404}[shot]()
print("[desk] timings:", json.dumps(TIMINGS))
print(f"[desk] done in {time.time() - T0:.1f} s")
