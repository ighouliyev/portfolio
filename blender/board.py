"""Build the hero circuit board, export GLB + trace routes, render a poster.

Run: blender -b --factory-startup --python board.py -- <outdir> [--render]
Blender is Z-up; glTF export converts to Y-up (three: x=bx, y=bz, z=-by).
Deterministic: all randomness comes from SEED.
"""
import bpy, bmesh, json, math, os, random, sys
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else ["."]
OUT = argv[0]
RENDER = "--render" in argv
SEED = 7
rnd = random.Random(SEED)
os.makedirs(OUT, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

# ---------- materials ----------
def mat(name, color, rough=0.5, metal=0.0, emit=None, strength=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if emit:
        b.inputs["Emission Color"].default_value = (*emit, 1)
        b.inputs["Emission Strength"].default_value = strength
    return m

def srgb(h):
    h = h.lstrip("#"); c = [int(h[i:i+2], 16) / 255 for i in (0, 2, 4)]
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c)

M = {
    "board": mat("board", srgb("#0d1a17"), 0.62),
    "mask_edge": mat("mask_edge", srgb("#132823"), 0.5),
    "chip": mat("chip", srgb("#111214"), 0.38),
    "chip_text": mat("chip_text", srgb("#8a9199"), 0.3, 0.7),
    "metal": mat("metal", srgb("#c9ccd1"), 0.28, 1.0),
    "gold": mat("gold", srgb("#d9a441"), 0.3, 1.0),
    "silk": mat("silk", srgb("#d8dcd6"), 0.8),
    "plastic": mat("plastic", srgb("#16181b"), 0.55),
    "passive": mat("passive", srgb("#5b4a38"), 0.5),
    "pad": mat("pad", srgb("#b88a3c"), 0.35, 1.0),
}

def box(name, size, loc, material, bevel=0.0, segs=2):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.object; o.name = name
    o.scale = size
    bpy.ops.object.transform_apply(scale=True)
    if bevel:
        mod = o.modifiers.new("bevel", "BEVEL"); mod.width = bevel; mod.segments = segs
        mod.limit_method = "ANGLE"
    o.data.materials.append(material)
    for p in o.data.polygons: p.use_smooth = True
    return o

def text(name, body, loc, size, material, extrude=0.004, rot=0.0, align="CENTER"):
    bpy.ops.object.text_add(location=loc, rotation=(0, 0, rot))
    o = bpy.context.object; o.name = name
    o.data.body = body; o.data.size = size; o.data.extrude = extrude
    o.data.align_x = align; o.data.align_y = "CENTER"
    o.data.materials.append(material)
    bpy.ops.object.convert(target="MESH")
    return o

parts = []
BW, BH, T = 10.0, 6.0, 0.12
parts.append(box("board", (BW, BH, T), (0, 0, -T / 2), M["board"], bevel=0.05, segs=3))

# mounting holes: gold rings
for sx in (-1, 1):
    for sy in (-1, 1):
        bpy.ops.mesh.primitive_torus_add(major_radius=0.17, minor_radius=0.045,
                                         location=(sx * (BW / 2 - 0.35), sy * (BH / 2 - 0.35), 0.0))
        o = bpy.context.object; o.scale.z = 0.35; o.data.materials.append(M["gold"]); parts.append(o)

# ---------- main SoC ----------
def chip(name, cx, cy, s, h, pins, label=None, label_size=0.5):
    out = [box(name, (s, s, h), (cx, cy, h / 2 + 0.01), M["chip"], bevel=0.02)]
    pin_pts = []
    step = s / (pins + 1)
    for side in range(4):
        for i in range(pins):
            t = -s / 2 + step * (i + 1)
            if side == 0: x, y, sz = cx + t, cy + s / 2 + 0.07, (0.05, 0.16, 0.025)
            elif side == 1: x, y, sz = cx + t, cy - s / 2 - 0.07, (0.05, 0.16, 0.025)
            elif side == 2: x, y, sz = cx + s / 2 + 0.07, cy + t, (0.16, 0.05, 0.025)
            else: x, y, sz = cx - s / 2 - 0.07, cy + t, (0.16, 0.05, 0.025)
            out.append(box(f"{name}_pin{side}_{i}", sz, (x, y, 0.0135), M["metal"]))
            ox = {0: 0, 1: 0, 2: 1, 3: -1}[side]; oy = {0: 1, 1: -1, 2: 0, 3: 0}[side]
            pin_pts.append(((x + ox * 0.1, y + oy * 0.1), (ox, oy)))
    if label:
        out.append(text(f"{name}_label", label, (cx, cy, h + 0.012), label_size, M["chip_text"], 0.003))
    return out, pin_pts

soc, soc_pins = chip("soc", 0.0, 0.2, 1.9, 0.17, 12, "IG", 0.62)
parts += soc
parts.append(text("soc_sub", "ENGINEERING", (0.0, -0.35, 0.183), 0.13, M["chip_text"], 0.002))
mcu, mcu_pins = chip("mcu", 3.1, -1.3, 1.05, 0.12, 7)
parts += mcu

# radio module with shield can (left)
parts.append(box("module_pcb", (1.7, 1.25, 0.05), (-3.2, 1.1, 0.025), M["mask_edge"], bevel=0.01))
parts.append(box("module_can", (1.3, 0.95, 0.14), (-3.25, 1.1, 0.12), M["metal"], bevel=0.025, segs=3))
for i in range(5):  # antenna meander in gold
    parts.append(box(f"ant{i}", (0.05, 0.26, 0.004), (-2.42 + 0.0, 0.62 + i * 0.22, 0.052), M["gold"]))

# header 2x6
parts.append(box("header", (0.5, 1.5, 0.18), (4.35, 1.2, 0.09), M["plastic"], bevel=0.015))
for r in range(6):
    for c in range(2):
        parts.append(box(f"hpin{r}{c}", (0.06, 0.06, 0.42), (4.23 + c * 0.24, 0.6 + r * 0.24, 0.21), M["gold"]))

# USB-C at the left edge
parts.append(box("usbc", (0.6, 0.62, 0.22), (-4.72, -1.6, 0.11), M["metal"], bevel=0.1, segs=4))
parts.append(box("usbc_mouth", (0.05, 0.46, 0.09), (-5.02, -1.6, 0.11), M["plastic"], bevel=0.03, segs=3))
# crystal
bpy.ops.mesh.primitive_cylinder_add(radius=0.2, depth=0.1, location=(-1.65, -1.0, 0.06))
o = bpy.context.object; o.scale.x = 1.8; o.data.materials.append(M["metal"]); parts.append(o)

# passives along the routes are placed later
silk = [text("silk1", "IG-01  REV.B", (-3.6, -2.55, 0.002), 0.2, M["silk"], 0.0005, align="LEFT"),
        text("silk2", "SOFTWARE · SYSTEMS · HARDWARE", (1.2, -2.6, 0.002), 0.16, M["silk"], 0.0005, align="LEFT")]
parts += silk

# ---------- traces: Manhattan routes with 45-degree corners ----------
def route(a, d, b):
    """From pin point a leaving in direction d to target b; 45° jog in the middle."""
    (ax, ay), (bx, by) = a, b
    pts = [(ax, ay)]
    lead = 0.25 + rnd.random() * 0.35
    sx, sy = ax + d[0] * lead, ay + d[1] * lead
    pts.append((sx, sy))
    dx, dy = bx - sx, by - sy
    if d[0] == 0:  # vertical start: go vertical, diagonal, horizontal
        diag = min(abs(dx), abs(dy) * 0.6)
        my = by - math.copysign(diag, dy) if dy else by
        pts.append((sx, my)); pts.append((sx + math.copysign(diag, dx), by)); pts.append((bx, by))
    else:
        diag = min(abs(dy), abs(dx) * 0.6)
        mx = bx - math.copysign(diag, dx) if dx else bx
        pts.append((mx, sy)); pts.append((bx, sy + math.copysign(diag, dy))); pts.append((bx, by))
    clean = [pts[0]]
    for p in pts[1:]:
        if math.dist(p, clean[-1]) > 1e-3: clean.append(p)
    return clean

def fan(pins, lead0, diag, run_range, skip):
    """Parallel buses: pins on one side leave straight, bend 45 degrees away from the
    side's middle by the same amount, then run straight. Translated copies of one shape
    never cross each other."""
    out = []
    sides = {}
    for (p, d) in pins:
        sides.setdefault(d, []).append(p)
    for d, ps in sides.items():
        ps.sort(key=lambda q: q[0] if d[0] == 0 else q[1])
        mid = len(ps) / 2
        for i, (x, y) in enumerate(ps):
            if rnd.random() < skip:
                continue
            sgn = -1 if i < mid else 1          # bend away from the middle of the side
            k = (i - mid + 0.5)                 # stagger the leads so bends nest
            lead = lead0 + abs(k) * 0.0         # same lead: buses stay parallel
            ox, oy = d
            a = (x, y)
            b = (x + ox * lead, y + oy * lead)
            if ox == 0:
                c = (b[0] + sgn * diag, b[1] + oy * diag)
            else:
                c = (b[0] + ox * diag, b[1] + sgn * diag)
            run = rnd.uniform(*run_range)
            e = (c[0] + ox * run, c[1] + oy * run)
            e = (max(-BW / 2 + 0.25, min(BW / 2 - 0.25, e[0])), max(-BH / 2 + 0.25, min(BH / 2 - 0.25, e[1])))
            if math.dist(c, e) < 0.15:
                e = c
            pts = [a, b, c] + ([e] if e != c else [])
            out.append(pts)
    return out

OBST = {  # (cx, cy, half-width, half-height): keep-out areas for traces
    "soc": (0.0, 0.2, 1.22, 1.22), "mcu": (3.1, -1.3, 0.78, 0.78), "module": (-3.2, 1.1, 0.95, 0.75),
    "header": (4.35, 1.2, 0.4, 0.92), "usbc": (-4.72, -1.6, 0.5, 0.5), "crystal": (-1.65, -1.0, 0.48, 0.32),
    "silk1": (-2.55, -2.55, 1.15, 0.2), "silk2": (3.15, -2.6, 2.05, 0.18),
}

def clip(pts, own):
    """Cut a route where it first enters a keep-out area (not its own chip)."""
    out = [pts[0]]
    for j in range(len(pts) - 1):
        a, b = Vector(pts[j]), Vector(pts[j + 1])
        n = max(1, int((b - a).length / 0.04))
        for k in range(1, n + 1):
            q = a.lerp(b, k / n)
            for name, (cx, cy, hw, hh) in OBST.items():
                if name != own and abs(q.x - cx) < hw and abs(q.y - cy) < hh:
                    back = a.lerp(b, max(0, k - 3) / n)
                    if (back - a).length > 0.05:
                        out.append((back.x, back.y))
                    return out
        out.append(pts[j + 1])
    return out

def keep(routes, own, min_len=0.7):
    res = []
    for r in routes:
        c = clip(r, own)
        L = sum(math.dist(c[i], c[i + 1]) for i in range(len(c) - 1))
        if len(c) >= 2 and L >= min_len:
            res.append(c)
    return res

targets = keep(fan(soc_pins, 0.22, 0.55, (0.8, 2.8), 0.35), "soc") + keep(fan(mcu_pins, 0.18, 0.35, (0.3, 1.0), 0.45), "mcu", 0.45)

# copper (dim) traces as geometry, with a pad + via at the far end
TW = 0.045
def strip(name, pts, width, z, material):
    bm = bmesh.new()
    left, right = [], []
    for i, p in enumerate(pts):
        a = Vector(pts[max(i - 1, 0)]); b = Vector(pts[min(i + 1, len(pts) - 1)])
        t = (b - a).normalized(); n = Vector((-t.y, t.x))
        left.append(bm.verts.new((p[0] + n.x * width / 2, p[1] + n.y * width / 2, z)))
        right.append(bm.verts.new((p[0] - n.x * width / 2, p[1] - n.y * width / 2, z)))
    for i in range(len(pts) - 1):
        bm.faces.new((left[i], right[i], right[i + 1], left[i + 1]))
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); bpy.context.collection.objects.link(o)
    o.data.materials.append(material); return o

copper = mat("copper", srgb("#2f5a4c"), 0.45, 0.3)
for i, pts in enumerate(targets):
    parts.append(strip(f"trace{i}", pts, TW, 0.0015, copper))
    end = pts[-1]
    bpy.ops.mesh.primitive_cylinder_add(radius=0.07, depth=0.01, location=(end[0], end[1], 0.004))
    o = bpy.context.object; o.data.materials.append(M["pad"]); parts.append(o)
    # a passive on longer routes
    L = sum(math.dist(pts[j], pts[j + 1]) for j in range(len(pts) - 1))
    if L > 1.6 and rnd.random() < 0.5:
        j = max(range(len(pts) - 1), key=lambda k: math.dist(pts[k], pts[k + 1]))
        (x0, y0), (x1, y1) = pts[j], pts[j + 1]
        mx, my = (x0 + x1) / 2, (y0 + y1) / 2
        ang = math.atan2(y1 - y0, x1 - x0)
        body = box(f"r{i}", (0.22, 0.11, 0.07), (mx, my, 0.036), M["passive"], bevel=0.01)
        body.rotation_euler.z = ang; parts.append(body)
        for s in (-1, 1):
            cap = box(f"r{i}c{s}", (0.05, 0.115, 0.075), (mx + math.cos(ang) * 0.11 * s, my + math.sin(ang) * 0.11 * s, 0.038), M["metal"])
            cap.rotation_euler.z = ang; parts.append(cap)

# routes for the web scene, in three.js coordinates (x, z) with z = -y
routes = [[[round(x, 4), round(-y, 4)] for (x, y) in pts] for pts in targets]
with open(os.path.join(OUT, "routes.json"), "w") as f:
    json.dump({"seed": SEED, "board": [BW, BH], "width": TW, "routes": routes}, f, separators=(",", ":"))
print("ROUTES", len(routes))

# ---------- export ----------
bpy.ops.object.select_all(action="DESELECT")
for o in parts: o.select_set(True)
bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, "board.glb"), use_selection=True,
                          export_apply=True, export_yup=True, export_draco_mesh_compression_enable=False)
print("GLB", os.path.getsize(os.path.join(OUT, "board.glb")))

# ---------- poster render ----------
if RENDER:
    glow = mat("glow", srgb("#38f2c0"), 0.4, 0, emit=srgb("#38f2c0"), strength=6.0)
    for i, pts in enumerate(targets):
        if i % 2 == 0:
            strip(f"glow{i}", pts, TW * 0.55, 0.003, glow)
    world = bpy.data.worlds.new("w"); scene.world = world; world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (*srgb("#05080a"), 1)
    world.node_tree.nodes["Background"].inputs[1].default_value = 0.4
    def area(loc, energy, size, color=(1, 1, 1)):
        bpy.ops.object.light_add(type="AREA", location=loc)
        l = bpy.context.object; l.data.energy = energy; l.data.size = size; l.data.color = color
        l.rotation_euler = (Vector((0, 0, 0)) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    area((-6, -5, 7), 900, 6, (0.85, 0.92, 1.0))
    area((7, 4, 4), 500, 4, (0.6, 1.0, 0.9))
    area((0, 8, 2), 300, 8, (0.5, 0.7, 1.0))
    bpy.ops.object.camera_add(location=(8.5, -12.5, 9.5))
    cam = bpy.context.object; scene.camera = cam; cam.data.lens = 45
    cam.rotation_euler = (Vector((0.3, 0.1, 0)) - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam.data.dof.use_dof = True; cam.data.dof.focus_distance = (cam.location - Vector((0.3, 0.1, 0))).length
    cam.data.dof.aperture_fstop = 2.8
    scene.render.engine = "CYCLES"
    p = bpy.context.preferences.addons["cycles"].preferences
    p.compute_device_type = "OPTIX"; p.get_devices()
    for d in p.devices: d.use = d.type == "OPTIX"
    scene.cycles.device = "GPU"; scene.cycles.samples = 256; scene.cycles.use_denoising = True
    scene.render.resolution_x, scene.render.resolution_y = 2400, 1260
    scene.view_settings.view_transform = "AgX"; scene.view_settings.look = "AgX - Medium High Contrast"
    scene.render.filepath = os.path.join(OUT, "poster.png")
    bpy.ops.render.render(write_still=True)
    print("POSTER done")
