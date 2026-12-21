"""Mocha, the clay cat that follows the cursor: a sprite sheet rendered frame by frame in Blender.

The cat from the desk scene (same clay fur, same Mocha lighting: peach key, mauve rim), rebuilt
as a posable procedural model: body, head, four legs and a tail are separate parts, and every frame
builds the cat from a pose (no armature). Orthographic camera from 30 degrees above, so the cat
looks like it walks on the page. Transparent background, soft contact shadow kept inside the frame.

Frames are 96x96 (rendered at 192x192 and downsampled), 4 columns, row by row:
  rows 0-7  run, 4 frames each (trot cycle), screen directions N, NE, E, SE, S, SW, W, NW
  row 8     sit, sit blink, yawn, alert
  row 9     groom 1, groom 2, scratch 1, scratch 2
  row 10    sleep 1, sleep 2, stretch, land
=> out/mocha-sheet.png, 384x1056 RGBA. Every frame: the cat's footprint centre sits at the same
point (x 48, y 84 of 96), so feet share one baseline and the cat is centred horizontally.

Run (from the repo root; one Blender at a time):
  /Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup \
      -P art/mocha/build_mocha.py -- [--samples N] [--only 0,5,32] [--save-blend]

  --samples N    samples per frame (default 96)
  --only i,j     re-render just these frame indices (the rest of the sheet is kept from out/frames/)
  --save-blend   write out/mocha.blend with the last frame's pose
Web files and the labelled preview: tools/convert.mjs mocha (see art/mocha/NOTES.md).
"""

import bpy
import json
import math
import os
import sys
import time
from mathutils import Vector, Euler, Matrix

ARGV = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def opt(name, default=None, cast=str):
    return cast(ARGV[ARGV.index(name) + 1]) if name in ARGV else default


SAMPLES = opt("--samples", 96, int)
ONLY = opt("--only", None)
ONLY = None if ONLY is None else {int(i) for i in ONLY.split(",")}
SAVE_BLEND = "--save-blend" in ARGV

try:
    HERE = os.path.dirname(os.path.abspath(__file__))
except NameError:  # pragma: no cover
    HERE = os.path.join(os.getcwd(), "art", "mocha")
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
OUT = os.path.join(HERE, "out")
FRAMES_DIR = os.path.join(OUT, "frames")
os.makedirs(FRAMES_DIR, exist_ok=True)

# --------------------------------------------------------------------------------------
# The desk kit: everything in art/desk/build_desk.py before its main section, in a namespace
# of its own (geometry helpers, clay materials, palette, render setup, image helpers).
# --------------------------------------------------------------------------------------
DESK = os.path.join(REPO, "art", "desk", "build_desk.py")
_src = open(DESK).read()
_src = _src[:_src.index("\ndef reset():")]
K = {"__name__": "desk_kit", "__file__": DESK}
_argv = sys.argv
sys.argv = [sys.argv[0]]  # the kit parses its own flags: give it none
try:
    exec(compile(_src, DESK, "exec"), K)
finally:
    sys.argv = _argv
for _n in ("clay emit ball cone cyl cyl_between torus H C srgb mix_hex link coll scene setup_render "
           "read_rgba write_png resize sock_in").split():
    globals()[_n] = K[_n]

FRAME = 96
RENDER = 192
EL = 30.0                      # camera elevation, degrees
ORTHO = 0.70                   # ortho scale (world units across the frame)
BASE_FY = 0.83                 # where the footprint centre sits, fraction of the frame height

# --------------------------------------------------------------------------------------
# Materials (the desk cat's)
# --------------------------------------------------------------------------------------
FUR = clay("rosewater", rough=0.62, sss=0.12)
PINK = clay("flamingo", rough=0.6, sss=0.1)
NOSE = clay("red", rough=0.5)
DARK = clay("crust", rough=0.35)
LID = clay("surface0", rough=0.5)
MOUTH = clay(mix_hex("crust", "red", 0.25), rough=0.5)
TONGUE = clay(mix_hex("red", "flamingo", 0.4), rough=0.4, sss=0.1)
SHINE = emit("text", 3.0)


# --------------------------------------------------------------------------------------
# Cat parts (cat space: forward -y, up +z, ground z = 0, footprint centre at the origin)
# --------------------------------------------------------------------------------------

def parent(objs, pivot):
    for o in objs:
        if o.parent is None:
            o.parent = pivot


def empty(name, loc=(0, 0, 0), rot=(0, 0, 0)):
    e = link(bpy.data.objects.new(name, None))
    e.location, e.rotation_euler = loc, rot
    return e


def head(center, rot=(0, 0, 0), eyes="open", mouth=None, ears=1.0, r=0.118):
    """Head facing -y at center. rot: (pitch up +, roll, yaw) radians. eyes open|closed|wide.
    mouth None|yawn|lick."""
    parts = []
    parts.append(ball("h_head", (0, 0, 0), r, FUR, scale=(1.1, 1.0, 0.92)))
    parts.append(ball("h_muzzle", (0, -0.085, -0.035), 0.052, FUR, scale=(1.45, 0.9, 0.8)))
    for s in (-1, 1):
        ex = s * 0.074
        er = (math.radians(-8), math.radians(22 * s), 0)
        parts.append(cone(f"h_ear{s}", (ex, 0.01, 0.1), 0.05, 0.006, 0.09 * ears, FUR, bevel=0.012, rot=er))
        parts.append(cone(f"h_earin{s}", (ex, -0.007, 0.096), 0.029, 0.004, 0.056 * ears, PINK, bevel=0.006,
                          rot=er))
        if eyes in ("open", "wide"):
            k = 1.18 if eyes == "wide" else 1.0
            parts.append(ball(f"h_eye{s}", (s * 0.048, -0.1, 0.014), 0.023 * k, DARK, scale=(0.9, 0.6, 1.1)))
            parts.append(ball(f"h_glint{s}", (s * 0.048 + 0.007, -0.108, 0.025), 0.0065 * k, SHINE))
        else:
            parts.append(torus(f"h_lid{s}", (s * 0.048, -0.106, 0.016), 0.02, 0.0055, LID, axis="Y",
                               arc=(math.radians(195), math.radians(345))))
    parts.append(ball("h_nose", (0, -0.128, -0.022), 0.013, NOSE, scale=(1.3, 0.8, 0.9)))
    if mouth == "yawn":
        parts.append(ball("h_mouth", (0, -0.112, -0.062), 0.036, MOUTH, scale=(1.0, 0.6, 1.2)))
        parts.append(ball("h_tongue", (0, -0.13, -0.083), 0.019, TONGUE, scale=(1.2, 0.8, 0.6)))
    elif mouth == "lick":
        parts.append(ball("h_tongue", (0.012, -0.135, -0.06), 0.016, TONGUE, scale=(1.0, 1.4, 0.6)))
    piv = empty("h_pivot", center, rot)
    parent(parts, piv)
    return piv


def tail(pts, r0=0.036, r1=0.026, name="tail"):
    """Tapered tail through pts (cat space), with a round tip."""
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = 1.0
    cu.bevel_resolution = 4
    cu.use_fill_caps = True
    cu.resolution_u = 12
    sp = cu.splines.new("BEZIER")
    sp.bezier_points.add(len(pts) - 1)
    for i, (bp, p) in enumerate(zip(sp.bezier_points, pts)):
        bp.co = p
        bp.handle_left_type = bp.handle_right_type = "AUTO"
        t = i / (len(pts) - 1)
        bp.radius = r0 + (r1 - r0) * t
    cu.materials.append(FUR)
    ob = link(bpy.data.objects.new(name, cu))
    tip = ball(name + "_tip", pts[-1], r1, FUR)
    return [ob, tip]


def leg(name, hip, paw, r=0.033, paw_r=0.037, knee=None):
    parts = []
    if knee is None:
        parts.append(cyl_between(name, hip, paw, r, FUR, bevel=0.02))
    else:
        parts.append(cyl_between(name + "_a", hip, knee, r, FUR, bevel=0.02))
        parts.append(ball(name + "_k", knee, r, FUR))
        parts.append(cyl_between(name + "_b", knee, paw, r * 0.95, FUR, bevel=0.02))
    parts.append(ball(name + "_paw", paw, paw_r, FUR, scale=(1.0, 1.3, 0.72)))
    return parts


# ---- standing cat (run, land, stretch) -------------------------------------------------
HB = 0.21           # body centre height when standing
HIP = {"FL": (-0.058, -0.1), "FR": (0.058, -0.1), "HL": (-0.064, 0.1), "HR": (0.064, 0.1)}
LEG_L = 0.17


def stand(legs, bob=0.0, pitch=0.0, head_at=None, head_rot=(0, 0, 0), tail_pts=None, eyes="open",
          front_z=None, ears=1.0):
    """legs: {key: (paw_y_offset, lift)}; pitch: radians, + = front up. front_z overrides the
    shoulder height (stretch)."""
    hb = HB + bob
    rot = Matrix.Rotation(pitch, 4, "X")
    c = Vector((0, 0, hb))

    def body_pt(p):
        return c + rot @ (Vector(p) - c)

    ball("b_torso", body_pt((0, 0.0, hb)), 0.1, FUR, scale=(1.0, 1.6, 0.95), rot=(pitch, 0, 0))
    ball("b_chest", body_pt((0, -0.1, hb + 0.012)), 0.093, FUR)
    ball("b_haunch", body_pt((0, 0.1, hb + 0.002)), 0.092, FUR)
    for k, (dy, lift) in legs.items():
        hx, hy = HIP[k]
        hip = body_pt((hx, hy, hb - 0.03))
        if front_z is not None and k[0] == "F":
            hip.z = front_z
        paw = Vector((hx * 1.05, hy + dy, 0.026 + lift))
        leg(f"leg_{k}", hip, paw)
    hc = head_at if head_at is not None else body_pt((0, -0.2, hb + 0.115))
    head(tuple(hc), head_rot, eyes=eyes, ears=ears)
    tail(tail_pts if tail_pts is not None else
         [tuple(body_pt((0, 0.17, hb + 0.03))), (0, 0.25, hb + 0.08), (0, 0.28, hb + 0.18), (0, 0.26, hb + 0.26)])


def run_pose(k):
    """Trot, frame k of 4. Diagonal pairs FL+HR and FR+HL; frames 0/2 contact (legs spread),
    1/3 passing (one pair lifted, body up)."""
    p = k * math.pi / 2
    A = 0.062
    legs = {}
    for key, ph in (("FL", 0.0), ("HR", 0.0), ("FR", math.pi), ("HL", math.pi)):
        th = math.cos(p + ph)
        swing = -math.sin(p + ph) > 0.5  # moving forward: paw in the air
        legs[key] = (-A * th, 0.06 if swing else 0.0)
    bob = 0.018 * abs(math.sin(p))
    sway = 0.05 * math.sin(p)
    hb = HB + bob
    tail_pts = [(0, 0.17, hb + 0.03), (0, 0.225, hb + 0.09), (sway, 0.245, hb + 0.165), (sway * 1.7, 0.225, hb + 0.225)]
    head_at = (0, -0.2, hb + 0.12 - 0.6 * bob + 0.006)
    stand(legs, bob=bob, pitch=0.0, head_at=head_at, head_rot=(math.radians(-4), 0, 0), tail_pts=tail_pts)


def land_pose():
    legs = {"FL": (-0.012, 0.0), "FR": (0.006, 0.0), "HL": (0.01, 0.0), "HR": (-0.008, 0.0)}
    hb = HB - 0.006
    tail_pts = [(0, 0.17, hb + 0.03), (0, 0.215, hb + 0.11), (0, 0.22, hb + 0.2), (-0.03, 0.195, hb + 0.26)]
    stand(legs, bob=-0.006, head_rot=(math.radians(6), 0, math.radians(8)), tail_pts=tail_pts, eyes="wide",
          ears=1.1)


def stretch_pose():
    """Front down, rear up: shoulders low, front paws far forward, hips high, tail up."""
    legs = {"FL": (-0.15, 0.0), "FR": (-0.13, 0.0), "HL": (0.0, 0.0), "HR": (0.0, 0.0)}
    pitch = math.radians(-14)
    hb = HB + 0.01
    tail_pts = [(0, 0.13, hb + 0.06), (0, 0.2, hb + 0.12), (0, 0.235, hb + 0.2), (0, 0.205, hb + 0.26)]
    stand(legs, bob=0.01, pitch=pitch, head_at=(0, -0.23, 0.17), head_rot=(math.radians(10), 0, 0),
          tail_pts=tail_pts, eyes="closed", front_z=0.105)


# ---- sitting cat ---------------------------------------------------------------------
def sit(head_at=(0, -0.07, 0.43), head_rot=(0, 0, 0), eyes="open", mouth=None, ears=1.0, tail_mode="wrap",
        groom=None, scratch=None, lean=0.0, body_up=0.0):
    """groom: (paw position) for the raised right front paw; scratch: (knee, paw) for the raised
    right hind leg."""
    piv = empty("sit_lean", (0, 0, 0), (0, lean, 0))
    parts = []
    parts.append(ball("s_body", (0, 0.02, 0.18 + body_up), 0.15, FUR, scale=(0.95, 1.0, 1.25 + body_up)))
    parts.append(ball("s_chest", (0, -0.06, 0.26 + body_up), 0.1, FUR, scale=(1.0, 0.9, 1.1)))
    for s in (-1, 1):
        if scratch is not None and s == 1:
            continue
        parts.append(ball(f"s_haunch{s}", (s * 0.1, 0.06, 0.085), 0.1, FUR, scale=(0.9, 1.3, 0.85)))
        parts.append(ball(f"s_foot{s}", (s * 0.11, -0.05, 0.022), 0.036, FUR, scale=(1.0, 1.4, 0.7)))
    for s in (-1, 1):
        if groom is not None and s == 1:
            parts += leg(f"s_arm{s}", (s * 0.052, -0.09, 0.25 + body_up), groom, r=0.031, paw_r=0.035)
        else:
            parts += leg(f"s_arm{s}", (s * 0.05, -0.085, 0.21 + body_up), (s * 0.056, -0.12, 0.028), r=0.032)
    if scratch is not None:
        knee, paw = scratch
        parts.append(ball("s_haunchR", (0.11, 0.05, 0.1), 0.1, FUR, scale=(0.9, 1.25, 0.85)))
        parts += leg("s_scratch", (0.12, 0.04, 0.1), paw, r=0.032, paw_r=0.036, knee=knee)
    if tail_mode == "wrap":
        parts += tail([(0.0, 0.16, 0.05), (0.13, 0.12, 0.035), (0.16, -0.02, 0.03), (0.08, -0.14, 0.03)])
    elif tail_mode == "up":
        parts += tail([(0.0, 0.16, 0.06), (0.02, 0.23, 0.15), (0.03, 0.24, 0.3), (-0.02, 0.19, 0.4)])
    else:  # "side": swept out to the left
        parts += tail([(0.0, 0.16, 0.05), (-0.12, 0.18, 0.04), (-0.22, 0.1, 0.04), (-0.25, -0.02, 0.08)])
    parent(parts, piv)
    h = head(head_at, head_rot, eyes=eyes, mouth=mouth, ears=ears)
    h.parent = piv


# ---- curled cat (sleep) ------------------------------------------------------------------
def curl(breath=1.0, tip=0):
    piv = empty("curl", (0, 0, 0), (0, 0, 0))
    piv.scale = (0.86, 0.86, 0.86)
    parts = []
    parts.append(ball("c_body", (0.02, 0.03, 0.1 * breath), 0.2, FUR, scale=(1.25, 0.95, 0.55 * breath)))
    parts.append(ball("c_haunch", (0.12, 0.07, 0.12 * breath), 0.13, FUR, scale=(1.1, 1.0, 0.75 * breath)))
    if tip == 0:
        tp = [(0.27, 0.12, 0.05), (0.3, -0.06, 0.05), (0.14, -0.19, 0.045), (-0.04, -0.2, 0.045)]
    else:
        tp = [(0.27, 0.12, 0.05), (0.3, -0.06, 0.05), (0.16, -0.19, 0.05), (0.02, -0.23, 0.085)]
    parts += tail(tp, r0=0.042, r1=0.03)
    for s in (-1, 1):
        parts.append(ball(f"c_paw{s}", (-0.16 + s * 0.06, -0.21, 0.035), 0.04, FUR, scale=(1.0, 1.5, 0.7)))
    parent(parts, piv)
    h = head((-0.17, -0.12, 0.13), (math.radians(-6), math.radians(14), math.radians(-12)), eyes="closed")
    h.parent = piv


# --------------------------------------------------------------------------------------
# Frames
# --------------------------------------------------------------------------------------
DIRS = [("N", 0, 1), ("NE", 1, 1), ("E", 1, 0), ("SE", 1, -1), ("S", 0, -1), ("SW", -1, -1), ("W", -1, 0),
        ("NW", -1, 1)]


def heading_for_screen(sx, sy):
    """Yaw (radians) that points the cat (forward -y) along screen direction (sx, sy), sy up.
    Ground +y shows on screen foreshortened by sin(EL)."""
    gx, gy = sx, sy / math.sin(math.radians(EL))
    return math.atan2(gx, -gy)


FRAMES = []  # (name, builder, yaw)
for (d, sx, sy) in DIRS:
    for k in range(4):
        FRAMES.append((f"run-{d}-{k}", (lambda k=k: run_pose(k)), heading_for_screen(sx, sy)))
FACE = math.radians(12)
FRAMES += [
    ("sit", lambda: sit(), FACE),
    ("sit-blink", lambda: sit(eyes="closed"), FACE),
    ("yawn", lambda: sit(head_at=(0, -0.06, 0.45), head_rot=(math.radians(24), 0, 0), eyes="closed", mouth="yawn",
                         ears=0.9), FACE),
    ("alert", lambda: sit(head_at=(0, -0.075, 0.465), head_rot=(math.radians(4), 0, 0), eyes="wide", ears=1.25,
                          tail_mode="up", body_up=0.025), FACE),
    ("groom-1", lambda: sit(head_at=(0.01, -0.08, 0.42), head_rot=(math.radians(-22), 0, math.radians(18)),
                            eyes="closed", mouth="lick", groom=(0.075, -0.2, 0.37)), FACE),
    ("groom-2", lambda: sit(head_at=(0.012, -0.08, 0.415), head_rot=(math.radians(-28), math.radians(6),
                                                                      math.radians(24)),
                            eyes="closed", mouth="lick", groom=(0.09, -0.17, 0.32)), FACE),
    ("scratch-1", lambda: sit(head_at=(-0.01, -0.06, 0.41), head_rot=(math.radians(-6), math.radians(-14), 0),
                              eyes="closed", tail_mode="side", scratch=((0.2, -0.06, 0.2), (0.15, -0.04, 0.4)),
                              lean=math.radians(-6)), FACE),
    ("scratch-2", lambda: sit(head_at=(-0.01, -0.06, 0.41), head_rot=(math.radians(-6), math.radians(-18), 0),
                              eyes="closed", tail_mode="side", scratch=((0.21, -0.08, 0.18), (0.17, -0.07, 0.35)),
                              lean=math.radians(-8)), FACE),
    ("sleep-1", lambda: curl(1.0, 0), math.radians(25)),
    ("sleep-2", lambda: curl(1.07, 1), math.radians(25)),
    ("stretch", lambda: stretch_pose(), heading_for_screen(1, -0.3)),
    ("land", lambda: land_pose(), heading_for_screen(0.35, -1)),
]
assert len(FRAMES) == 44


# --------------------------------------------------------------------------------------
# Scene: camera, lights, catcher
# --------------------------------------------------------------------------------------

def area(name, loc, target, size, power, hexs, glossy=True):
    ld = bpy.data.lights.new(name, "AREA")
    ld.shape, ld.size = "DISK", size
    ld.energy, ld.color = power, H(hexs)[:3]
    ob = link(bpy.data.objects.new(name, ld))
    ob.location = loc
    ob.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    ob.visible_camera = False
    ob.visible_glossy = glossy
    return ob


def build_rig():
    coll("RIG")
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    el = math.radians(EL)
    d = Vector((0, -math.cos(el), math.sin(el)))  # toward the camera
    up = Vector((0, math.sin(el), math.cos(el)))
    # target so the origin projects at BASE_FY of the frame height
    h0 = (BASE_FY - 0.5) * ORTHO / math.cos(el)
    tgt = Vector((0, 0, h0))
    cd = bpy.data.cameras.new("Cam")
    cd.type, cd.ortho_scale = "ORTHO", ORTHO
    cd.clip_start, cd.clip_end = 0.1, 50
    cam = link(bpy.data.objects.new("Cam", cd))
    cam.location = tgt + d * 10
    cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam
    # Mocha lighting: warm peach key from the front-right above, mauve rim from behind-left,
    # a dim lavender fill from the camera side (not in reflections)
    area("key_peach", (1.6, -1.4, 2.4), (0, 0, 0.2), 1.6, 130.0, "peach")
    area("rim_mauve", (-1.6, 1.7, 1.3), (0, 0, 0.25), 1.6, 230.0, "mauve")
    area("fill_lav", (-0.6, -2.6, 1.4), (0, 0, 0.2), 2.0, 26.0, "lavender", glossy=False)
    w = bpy.data.worlds.new("Night")
    scene.world = w
    if w.node_tree is None:
        w.use_nodes = True
    bg = w.node_tree.nodes.get("Background") or w.node_tree.nodes.new("ShaderNodeBackground")
    sock_in(bg, "Color").default_value = H("mantle")
    sock_in(bg, "Strength").default_value = 1.0
    me = bpy.data.meshes.new("catcher")
    s = 1.2
    me.from_pydata([(-s, -s, 0), (s, -s, 0), (s, s, 0), (-s, s, 0)], [], [(0, 1, 2, 3)])
    me.materials.append(clay("#808080", name="catcher"))
    cat = link(bpy.data.objects.new("catcher", me))
    cat.is_shadow_catcher = True
    coll("CAT")
    return cam, up, h0


def clear_cat():
    c = bpy.data.collections.get("CAT")
    for ob in list(c.objects):
        data = ob.data
        bpy.data.objects.remove(ob, do_unlink=True)
        if data is not None and data.users == 0:
            if isinstance(data, bpy.types.Mesh):
                bpy.data.meshes.remove(data)
            elif isinstance(data, bpy.types.Curve):
                bpy.data.curves.remove(data)


# cat-space shift (toward the tail) for poses whose footprint sits off the body
OFFSET = {"sleep": 0.14}
CENTRE = {}  # group -> world x shift, so each animation is centred horizontally without jitter


def group_of(name):
    head, _, last = name.rpartition("-")
    return head if (last.isdigit() or last == "blink") else name


def screen_x_extent():
    """World-x extent (= screen x, the camera looks along +y) of the cat's evaluated geometry."""
    dg = bpy.context.evaluated_depsgraph_get()
    xs = []
    for o in bpy.data.collections["CAT"].objects:
        if o.type not in ("MESH", "CURVE"):
            continue
        oe = o.evaluated_get(dg)
        me = oe.to_mesh()
        mw = oe.matrix_world
        xs += [(mw @ v.co).x for v in me.vertices]
        oe.to_mesh_clear()
    return min(xs), max(xs)


def build_frame(fn, yaw, name=""):
    clear_cat()
    coll("CAT")
    before = set(bpy.data.objects.keys())
    fn()
    off = OFFSET.get(name.split("-")[0], 0.0)
    shift = empty("cat_shift", (0, off, 0))
    for o in bpy.data.objects:
        if o.name not in before and o.parent is None and o is not shift:
            o.parent = shift
    root = empty("cat_root", (0, 0, 0), (0, 0, yaw))
    shift.parent = root
    bpy.context.view_layer.update()
    g = group_of(name)
    if g not in CENTRE:
        x0, x1 = screen_x_extent()
        CENTRE[g] = -(x0 + x1) / 2
    root.location.x = CENTRE[g]
    bpy.context.view_layer.update()


def post(px):
    """Keep the catcher's (black) shadow only in a soft ellipse round the footprint, drop specks."""
    import numpy as np
    h, w = px.shape[:2]
    cx, cy = 0.5 * w, BASE_FY * h
    rx, ry = 0.3 * w, 0.085 * h
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    d = np.sqrt(((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2)
    m = 1.0 - np.clip((d - 0.6) / 0.4, 0.0, 1.0)
    m = m * m * (3 - 2 * m)
    black = px[..., :3].max(axis=2) < 0.03
    a = np.where(black, px[..., 3] * m * 0.85, px[..., 3])
    a[a < 1 / 255] = 0.0
    px[..., 3] = a
    return px


def main():
    import numpy as np
    setup_render()
    scene.cycles.adaptive_min_samples = 16
    scene.render.resolution_x = scene.render.resolution_y = RENDER
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = True
    scene.render.image_settings.color_mode = "RGBA"
    scene.view_settings.exposure = 0.0
    scene.cycles.samples = SAMPLES
    scene.render.use_persistent_data = False
    build_rig()
    t0 = time.time()
    edge_warn = []
    for i, (name, fn, yaw) in enumerate(FRAMES):
        path = os.path.join(FRAMES_DIR, f"{i:02d}-{name}.png")
        if ONLY is not None and i not in ONLY and os.path.exists(path):
            continue
        build_frame(fn, yaw, name)
        tmp = os.path.join(FRAMES_DIR, "_render.png")
        scene.render.filepath = tmp
        bpy.ops.render.render(write_still=True)
        px = post(read_rgba(tmp))
        small = resize(px, FRAME, FRAME)
        a = small[..., 3]
        if a[0].max() > 0.05 or a[-1].max() > 0.05 or a[:, 0].max() > 0.05 or a[:, -1].max() > 0.05:
            edge_warn.append(name)
        write_png(path, small)
        print(f"[mocha] {i:02d} {name}", flush=True)
    if os.path.exists(os.path.join(FRAMES_DIR, "_render.png")):
        os.remove(os.path.join(FRAMES_DIR, "_render.png"))
    dt = time.time() - t0
    # the sheet: 4 columns, row by row
    sheet = np.zeros((FRAME * 11, FRAME * 4, 4), np.float32)
    names = []
    for i, (name, _, _) in enumerate(FRAMES):
        f = read_rgba(os.path.join(FRAMES_DIR, f"{i:02d}-{name}.png"))
        r, c = divmod(i, 4)
        sheet[r * FRAME:(r + 1) * FRAME, c * FRAME:(c + 1) * FRAME] = f
        names.append(name)
    write_png(os.path.join(OUT, "mocha-sheet.png"), sheet, bits=8)
    with open(os.path.join(OUT, "frames.json"), "w") as fh:
        json.dump({"frame": FRAME, "columns": 4, "rows": 11, "names": names}, fh, indent=1)
    print(f"[mocha] mocha-sheet.png {FRAME * 4}x{FRAME * 11}; {len(FRAMES)} frames; render {dt:.1f} s")
    if edge_warn:
        print("[mocha] WARNING: alpha touches the frame edge in", edge_warn)
    if SAVE_BLEND:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "mocha.blend"), compress=True)


main()
