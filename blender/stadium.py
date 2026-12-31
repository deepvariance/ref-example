"""Night kick: a low-poly football stadium, made only with Python for Blender 5.3 (Eevee).

It builds the whole scene and its loop of 156 frames. It loads no models, pictures or add-ons.
It uses no os, open() or handlers, so it also passes the safe mode of mcp-for-blender 2.7.

In Blender: open a new file, paste this into the Text Editor, run it, press F12 or Ctrl+F12.
It DELETES everything in the open file first.
"""
import bpy
import math
import random
from mathutils import Vector, noise

FPS, LAST = 24, 156          # frame 157 would look like frame 1
KICK, HIT, LAND = 6, 62, 86  # the ball is kicked, passes the posts, reaches the crowd
WALL = 0.0                   # the posts stand at y = 0, the camera looks along +y
TAU = math.tau
rnd = random.Random(7)

NIGHT = (0.012, 0.007, 0.035)
VIOLET = (0.36, 0.08, 1.0)
LILAC = (0.62, 0.38, 1.0)
PINK = (1.0, 0.16, 0.62)
WARM = (1.0, 0.72, 0.42)
WHITE = (0.95, 0.92, 1.0)

# ---------------------------------------------------------------- helpers

for block in (bpy.data.objects, bpy.data.meshes, bpy.data.curves, bpy.data.lights, bpy.data.cameras,
              bpy.data.materials, bpy.data.node_groups, bpy.data.actions):
    for item in list(block):
        block.remove(item)
scene = bpy.context.scene


def link(name, data):
    ob = bpy.data.objects.new(name, data)
    scene.collection.objects.link(ob)
    return ob


def mesh(name, verts, faces, mat=None, colours=None, smooth=False):
    """An object from plain lists. `colours` has one (r, g, b) for each vertex."""
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    if colours:
        layer = me.color_attributes.new("Col", "FLOAT_COLOR", "POINT")
        flat = [c for rgb in colours for c in (rgb[0], rgb[1], rgb[2], 1.0)]
        layer.data.foreach_set("color", flat)
    me.polygons.foreach_set("use_smooth", [smooth] * len(me.polygons))
    if mat:
        me.materials.append(mat)
    me.update()
    return link(name, me)


def material(name, colour=(0.5, 0.5, 0.5), rough=0.7, glow=0.0, vertex=False, metal=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    n = m.node_tree.nodes["Principled BSDF"]
    n.inputs["Base Color"].default_value = (*colour, 1)
    n.inputs["Roughness"].default_value = rough
    n.inputs["Metallic"].default_value = metal
    n.inputs["Emission Color"].default_value = (*colour, 1)
    n.inputs["Emission Strength"].default_value = glow
    if vertex:
        a = m.node_tree.nodes.new("ShaderNodeVertexColor")
        a.layer_name = "Col"
        m.node_tree.links.new(a.outputs["Color"], n.inputs["Base Color"])
        m.node_tree.links.new(a.outputs["Color"], n.inputs["Emission Color"])
    return m


def strength(m):
    return m.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"]


def key(target, path, values, index=-1, kind="BEZIER"):
    """Keys from a list of (frame, value)."""
    owner = target.id_data
    for frame, value in values:
        if index >= 0:
            target.location[index] = value
        elif path == "default_value":
            target.default_value = value
        elif path == "scale":
            target.scale = value
        elif path == "location":
            target.location = value
        elif path == "rotation_euler":
            target.rotation_euler = value
        elif path == "energy":
            target.energy = value
        elif path == "bevel_factor_start":
            target.bevel_factor_start = value
        elif path == "bevel_factor_end":
            target.bevel_factor_end = value
        target.keyframe_insert(path, index=index, frame=frame)
    if kind != "BEZIER":
        for layer in owner.animation_data.action.layers:
            for strip in layer.strips:
                for bag in strip.channelbags:
                    for curve in bag.fcurves:
                        for k in curve.keyframe_points:
                            k.interpolation = kind


def box(verts, faces, at, size):
    """Adds a box to two lists, so that thousands of them become one object."""
    n = len(verts)
    x, y, z = at
    a, b, c = size
    verts += [(x + i * a, y + j * b, z + k * c) for k in (0, 1) for j in (-0.5, 0.5) for i in (-0.5, 0.5)]
    faces += [(n + p, n + q, n + r, n + s) for p, q, r, s in
              ((0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5))]


def tube(name, points, radius, mat, sides=8):
    c = bpy.data.curves.new(name, "CURVE")
    c.dimensions = "3D"
    c.bevel_depth = radius
    c.bevel_resolution = max(0, sides // 4 - 1)
    c.use_fill_caps = True
    s = c.splines.new("POLY")
    s.points.add(len(points) - 1)
    for p, at in zip(s.points, points):
        p.co = (*at, 1)
    if mat:
        c.materials.append(mat)
    return link(name, c)


def gradient(name, colour, top):
    """A glow that adds light and hides nothing. It fades with the vertex colour.

    With top = 0 it does not fade, and its strength is yours to set or to key."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.surface_render_method = "BLENDED"
    t = m.node_tree
    t.nodes.clear()
    out, add, glow, clear, fade, power = [t.nodes.new(k) for k in (
        "ShaderNodeOutputMaterial", "ShaderNodeAddShader", "ShaderNodeEmission", "ShaderNodeBsdfTransparent",
        "ShaderNodeVertexColor", "ShaderNodeMath")]
    fade.layer_name = "Col"
    glow.inputs["Color"].default_value = (*colour, 1)
    power.operation = "MULTIPLY"
    power.inputs[1].default_value = top
    t.links.new(fade.outputs["Color"], power.inputs[0])
    if top:
        t.links.new(power.outputs["Value"], glow.inputs["Strength"])
    t.links.new(glow.outputs[0], add.inputs[0])
    t.links.new(clear.outputs[0], add.inputs[1])
    t.links.new(add.outputs[0], out.inputs["Surface"])
    return m


# ---------------------------------------------------------------- field

GRASS_A, GRASS_B = (0.040, 0.230, 0.135), (0.018, 0.140, 0.090)
YARD = 0.9144
GOAL = WALL - 10 * YARD

verts, faces, cols = [], [], []
STEP = 5 * YARD / 2
for j in range(-34, 8):
    for i in range(-14, 14):
        x, y = i * STEP, GOAL + j * STEP
        zone = GOAL - 0.01 <= y < WALL - 0.2 and abs(x + STEP / 2) < 10.5 * STEP
        band = GRASS_A if (j // 2) % 2 else GRASS_B
        if zone:
            band = (0.20, 0.035, 0.58) if (i + j) % 2 else (0.13, 0.020, 0.42)
        shade = 0.82 + 0.36 * rnd.random()
        for t in range(2):   # two triangles with their own shade: that is the low-poly look
            tone = shade * (1.0 if t else 0.88)
            n = len(verts)
            corner = [(x, y, 0), (x + STEP, y, 0), (x + STEP, y + STEP, 0), (x, y + STEP, 0)]
            verts += [corner[0], corner[1], corner[2]] if t else [corner[0], corner[2], corner[3]]
            faces.append((n, n + 1, n + 2))
            cols += [tuple(c * tone for c in band)] * 3
mesh("Field", verts, faces, material("Grass", rough=0.62, vertex=True), cols)

verts, faces = [], []
SIDE = 10.5 * STEP
for k in range(0, 15):
    y = GOAL - k * 5 * YARD
    box(verts, faces, (0, y, 0.004), (2 * SIDE, 0.26 if k == 0 else 0.13, 0.012))
for k in range(1, 70):
    for x in (-SIDE + 0.5, -3.2, 3.2, SIDE - 0.5):
        box(verts, faces, (x, GOAL - k * YARD, 0.004), (0.7, 0.11, 0.012))
for x in (-SIDE, SIDE):
    box(verts, faces, (x, GOAL - 27, 0.004), (0.3, 75, 0.012))
box(verts, faces, (0, WALL - 0.05, 0.004), (2 * SIDE, 0.3, 0.012))
mesh("Lines", verts, faces, material("Chalk", (0.75, 0.72, 0.9), 0.6, 0.35))

# ---------------------------------------------------------------- stands

SEGMENTS = 88


def ring(out):
    """A rounded rectangle around the field, `out` metres further out."""
    a, b, points = 29 + out, 58 + out, []
    for k in range(SEGMENTS):
        t = TAU * k / SEGMENTS
        c, s = math.cos(t), math.sin(t)
        points.append((math.copysign(abs(c) ** 0.55, c) * a, -46 + math.copysign(abs(s) ** 0.55, s) * b))
    return points


def band(verts, faces, a, za, b, zb):
    """Joins two rings with faces."""
    n = len(verts)
    verts += [(x, y, za) for x, y in a] + [(x, y, zb) for x, y in b]
    for k in range(SEGMENTS):
        m = (k + 1) % SEGMENTS
        faces.append((n + k, n + m, n + SEGMENTS + m, n + SEGMENTS + k))


rows = [(1.0 * r, 1.5 + 0.62 * r) for r in range(10)] + [(11.6 + 0.92 * r, 9.6 + 0.82 * r) for r in range(12)]
verts, faces = [], []
for (o, z), (o2, z2) in zip(rows, rows[1:]):
    band(verts, faces, ring(o), z, ring(o + 0.98), z)
    band(verts, faces, ring(o + 0.98), z, ring(o + 1.0), z2)
band(verts, faces, ring(rows[-1][0]), rows[-1][1], ring(rows[-1][0] + 1.4), rows[-1][1])
band(verts, faces, ring(rows[-1][0] + 1.4), rows[-1][1], ring(rows[-1][0] + 1.4), 24)
mesh("Stands", verts, faces, material("Concrete", (0.050, 0.036, 0.105), 0.75))

v, f, c = [], [], []
wall = ring(0)
for k in range(SEGMENTS):    # the wall around the field, in two colours
    (x, y), (x2, y2) = wall[k], wall[(k + 1) % SEGMENTS]
    n = len(v)
    v += [(x, y, 0), (x2, y2, 0), (x2, y2, 1.5), (x, y, 1.5)]
    f.append((n, n + 1, n + 2, n + 3))
    c += [(0.16, 0.04, 0.50) if k % 2 else (0.07, 0.02, 0.25)] * 4
mesh("Wall", v, f, material("Wall", rough=0.6, glow=0.18, vertex=True), c)

verts, faces = [], []
band(verts, faces, ring(23.4), 23.6, ring(12.5), 21.6)
band(verts, faces, ring(12.5), 21.6, ring(12.5), 22.3)
band(verts, faces, ring(12.5), 22.3, ring(23.9), 24.6)
mesh("Roof", verts, faces, material("Roof", (0.13, 0.06, 0.34), 0.6))
verts, faces = [], []
for (x, y), (x2, y2) in list(zip(ring(12.6), ring(23.3)))[::2]:   # ribs under the roof
    n = len(verts)
    verts += [(x, y, 21.5), (x2, y2, 23.5), (x2, y2, 22.2), (x + (x2 - x) * 0.1, y + (y2 - y) * 0.1, 21.2)]
    faces.append((n, n + 1, n + 2, n + 3))
mesh("Ribs", verts, faces, material("Ribs", (0.30, 0.16, 0.75), 0.6, 0.10))

# The crowd: small boxes in four groups. Each group is one object that hops at its own time.
CROWD = [(0.22, 0.05, 0.62), (0.32, 0.08, 0.85), (0.10, 0.05, 0.34), (0.45, 0.22, 0.95),
         (0.66, 0.55, 0.95), (0.66, 0.07, 0.46), (0.09, 0.14, 0.60)]
groups = [([], [], []) for _ in range(4)]
phones = [([], []) for _ in range(5)]
steps = ([], [])          # small lights on the stairs
for o, z in rows:
    line = ring(o + 0.55)
    for k in range(SEGMENTS):
        a, b = Vector(line[k]), Vector(line[(k + 1) % SEGMENTS])
        if a.y < -34:        # nobody behind the camera
            continue
        stairs = 1.5 if k % 6 == 0 else 0
        if stairs:
            q = a.lerp(b, 0.7 / (b - a).length)
            box(*steps, (q.x, q.y - 0.35, z + 0.02), (0.55, 0.06, 0.06))
        seats = max(1, int((b - a).length / 0.62))
        for s in range(seats):
            if rnd.random() < 0.08 or (s + 0.5) * 0.62 < stairs:
                continue
            p = a.lerp(b, (s + 0.5 + rnd.uniform(-0.18, 0.18)) / seats)
            v, f, c = groups[rnd.randrange(4)]
            tall = rnd.uniform(0.62, 0.9)
            tone = [ch * rnd.uniform(0.55, 1.15) for ch in rnd.choice(CROWD)]
            box(v, f, (p.x, p.y, z), (0.40, 0.34, tall))
            box(v, f, (p.x, p.y, z + tall + 0.03), (0.24, 0.24, 0.26))
            c += [tone] * 8 + [[0.42, 0.26, 0.30]] * 8
            if rnd.random() < 0.045:
                box(*phones[rnd.randrange(5)], (p.x, p.y - 0.25, z + tall + 0.25), (0.11, 0.03, 0.15))

crowd = material("Crowd", rough=0.8, glow=0.035, vertex=True)
for g, (v, f, c) in enumerate(groups):
    ob = mesh(f"Crowd {g}", v, f, crowd, c)
    hops = [(1, 0.0)]
    for frame in range(1, LAST + 2, 3):
        joy = 0.05
        if frame > HIT:
            joy += 0.62 * min(1, (frame - HIT) / 6) * max(0.0, 1 - (frame - HIT) / (LAST - HIT - 6))
        hops.append((frame, joy * abs(math.sin(TAU * (frame - 1) / 26 + g * 0.8))))
    key(ob, "location", hops, index=2)

mesh("Stair lights", *steps, material("Stair light", WARM, glow=1.6))
for g, (v, f) in enumerate(phones):
    m = material(f"Phones {g}", (0.80, 0.78, 1.0), glow=5)
    mesh(f"Phones {g}", v, f, m)
    key(strength(m), "default_value",
        [(1 + 13 * n, 9.0 if (n + g) % 4 == 0 else 2.0) for n in range(0, 13)])

# A band of light between the tiers. The wave comes from a counter that moves by whole periods.
verts, faces = [], []
inner = ring(9.93)
band(verts, faces, inner, 8.35, inner, 9.25)
cols = [(k / SEGMENTS, 0, 0) for k in range(SEGMENTS)] * 2
led = material("Ribbon", VIOLET, glow=4)
mesh("Ribbon", verts, faces, led, cols)
nt = led.node_tree
at, wave, sine, scale, move = [nt.nodes.new(t) for t in (
    "ShaderNodeVertexColor", "ShaderNodeMath", "ShaderNodeMath", "ShaderNodeMath", "ShaderNodeValue")]
split = nt.nodes.new("ShaderNodeSeparateColor")
at.layer_name = "Col"
wave.operation, sine.operation, scale.operation = "MULTIPLY_ADD", "SINE", "MULTIPLY_ADD"
wave.inputs[1].default_value = TAU * 22
scale.inputs[1].default_value, scale.inputs[2].default_value = 1.1, 1.3
nt.links.new(at.outputs["Color"], split.inputs["Color"])
nt.links.new(split.outputs["Red"], wave.inputs[0])
nt.links.new(move.outputs["Value"], wave.inputs[2])
nt.links.new(wave.outputs["Value"], sine.inputs[0])
nt.links.new(sine.outputs["Value"], scale.inputs[0])
nt.links.new(scale.outputs["Value"], nt.nodes["Principled BSDF"].inputs["Emission Strength"])
key(move.outputs["Value"], "default_value", [(1, 0.0), (LAST + 1, TAU * 4)], kind="LINEAR")

rim = material("Rim light", (0.42, 0.14, 1.0), glow=3.2)
for out, z, r in ((12.4, 21.75, 0.06), (0.0, 1.5, 0.045)):
    line = [(x, y, z) for x, y in ring(out)]
    tube("Rim", line + line[:1], r, rim, 4)

# ---------------------------------------------------------------- goal posts

neon = material("Neon", (0.46, 0.15, 1.0), 0.3, 3)
R = 0.15
tube("Uprights", [(-2.82, 0, 11.6), (-2.82, 0, 3.05), (2.82, 0, 3.05), (2.82, 0, 11.6)], R, neon, 12)
tube("Neck", [(0, 0, 3.05), (0, 0.7, 2.95), (0, 1.5, 2.3), (0, 1.75, 1.5), (0, 1.75, 0)], R * 1.15, neon, 12)
v, f = [], []
box(v, f, (0, 1.75, 0), (0.95, 0.95, 1.9))
mesh("Pad", v, f, material("Pad", (0.16, 0.04, 0.46), 0.5))
key(strength(neon), "default_value",
    [(1, 1.7), (HIT - 2, 1.7), (HIT + 3, 12.0), (HIT + 26, 4.0), (LAST - 12, 1.7), (LAST + 1, 1.7)])

# ---------------------------------------------------------------- ball and trail


def flight(u):
    """The place of the ball: u = 0 at the kick, 1 between the posts."""
    return Vector((2.45 * (1 - u) ** 1.25 if u < 1 else 0.6 * (1 - u), -31 + 31 * u, 0.3 + 18.93 * u - 11.83 * u * u))


END = 1.45
RINGS, SIDES = 9, 10
verts, faces, cols = [], [], []
LEATHER, STRIPE = (0.80, 0.24, 0.06), (0.95, 0.92, 1.0)
for r in range(RINGS + 1):
    t = -1 + 2 * r / RINGS
    radius = 0.43 * max(0.0, 1 - abs(t) ** 2.1) ** 0.85
    for s in range(SIDES):
        a = TAU * s / SIDES
        verts.append((t * 0.74, radius * math.cos(a), radius * math.sin(a)))
faces = [(r * SIDES + s, r * SIDES + (s + 1) % SIDES, (r + 1) * SIDES + (s + 1) % SIDES, (r + 1) * SIDES + s)
         for r in range(RINGS) for s in range(SIDES)]
BIG = 1.25                 # larger than life, so that it reads in a small GIF
ball = mesh("Ball", verts, faces, material("Leather", LEATHER, 0.5, 0.55))
ball.data.materials.append(material("Stripe", STRIPE, 0.5, 0.5))
for p in ball.data.polygons:
    if p.index // SIDES in (1, RINGS - 2):
        p.material_index = 1
v, f = [], []
box(v, f, (0, 0, 0.415), (0.52, 0.035, 0.05))
for k in range(5):
    box(v, f, (-0.2 + 0.1 * k, 0, 0.42), (0.035, 0.17, 0.05))
laces = mesh("Laces", v, f, ball.data.materials[1])
laces.parent = ball

STEPS = LAND - KICK
TURNS = 3.0
path = []
for n in range(STEPS + 1):
    u = END * n / STEPS
    path.append(flight(u))
    ball.location = path[-1]
    ball.keyframe_insert("location", frame=KICK + n)
    ball.rotation_euler = (0.35, 0.25 - TAU * TURNS * n / STEPS, math.radians(82))
    ball.keyframe_insert("rotation_euler", frame=KICK + n)
key(ball, "scale", [(1, (0, 0, 0)), (KICK, (0, 0, 0)), (KICK + 1, (BIG,) * 3), (LAND - 5, (BIG,) * 3), (LAND, (0, 0, 0))])

# The trail is one curve along the same points. Only the start and the end of its bevel move.
trail_glow = material("Trail", (1.0, 0.10, 0.60), glow=2.4)
trail = tube("Trail", path, 0.13, trail_glow, 8)
c = trail.data
taper = tube("Taper", [(0, 0.02, 0), (0.45, 0.45, 0), (0.8, 1, 0), (1, 0.45, 0)], 0, None)
taper.hide_render = True
c.taper_object = taper
c.use_map_taper = True      # the taper follows the visible part, so the tail always ends in a point
c.bevel_factor_mapping_start = c.bevel_factor_mapping_end = "SEGMENTS"
TAIL = 20
for frame in range(1, LAST + 2):
    n = frame - KICK
    c.bevel_factor_end = min(1.0, max(0.0, (n - 1.5) / STEPS))
    c.bevel_factor_start = min(1.0, max(0.0, (n - TAIL) / STEPS))
    c.keyframe_insert("bevel_factor_end", frame=frame)
    c.keyframe_insert("bevel_factor_start", frame=frame)

# ---------------------------------------------------------------- what happens when it is good

for delay, size, colour in ((0, 15, LILAC), (7, 10, PINK)):
    m = gradient("Wave", colour, 0)
    glow = next(n for n in m.node_tree.nodes if n.type == "EMISSION")
    bpy.ops.mesh.primitive_torus_add(major_segments=40, minor_segments=4, major_radius=1, minor_radius=0.009,
                                     location=(0, 0.1, 7.3), rotation=(math.pi / 2, 0, 0))
    wave_ring = bpy.context.object
    wave_ring.name = "Wave"
    wave_ring.data.materials.append(m)
    start = HIT + delay
    key(wave_ring, "scale", [(1, (0, 0, 0)), (start - 1, (0, 0, 0)), (start, (0.4,) * 3), (start + 26, (size,) * 3),
                             (start + 27, (0, 0, 0))])
    key(glow.inputs["Strength"], "default_value", [(start, 7.0), (start + 12, 2.2), (start + 26, 0.0)])

PAPER = [material(f"Paper {n}", col, 0.6, 1.3) for n, col in enumerate((VIOLET, LILAC, PINK, WHITE, WARM))]
for n in range(330):
    side = -1 if n % 2 else 1
    s = rnd.uniform(0.09, 0.19)
    bit = mesh("Paper", [(-s, -s * 0.6, 0), (s, -s * 0.6, 0), (s, s * 0.6, 0), (-s, s * 0.6, 0)], [(0, 1, 2, 3)],
               rnd.choice(PAPER))
    speed = Vector((-side * rnd.uniform(-2.2, 4.4), rnd.uniform(-5.2, 1.5), rnd.uniform(3.0, 9.5)))
    at = Vector((side * 2.82, 0, rnd.choice((11.6, 11.6, 3.2))))
    spin = Vector((rnd.uniform(-9, 9), rnd.uniform(-9, 9), rnd.uniform(-9, 9)))
    birth, life = HIT + rnd.randrange(0, 5), rnd.randrange(58, 84)
    key(bit, "scale", [(1, (0, 0, 0)), (birth, (0, 0, 0)), (birth + 2, (1, 1, 1)), (birth + life - 14, (1, 1, 1)),
                       (birth + life, (0, 0, 0))])
    for frame in range(birth, birth + life + 1, 4):
        bit.location, bit.rotation_euler = at, spin * ((frame - birth) / FPS)
        bit.keyframe_insert("location", frame=frame)
        bit.keyframe_insert("rotation_euler", frame=frame)
        for _ in range(4):   # thrown up, then braked by the air
            speed += Vector((0, 0, -6.5)) / FPS
            speed *= 0.955
            at = at + speed / FPS
        at.x += 0.05 * math.sin(frame * 0.4 + n)
        at.z = max(0.05, at.z)

# ---------------------------------------------------------------- floodlights and sky


beam = gradient("Beam", (0.50, 0.34, 1.0), 0.07)
lamp = material("Lamp", (0.88, 0.84, 1.0), glow=16)
steel = material("Steel", (0.10, 0.08, 0.20), 0.5)
for x, y, z, tx, ty in ((-25, 24, 28.5, 5, -9), (25, 24, 28.5, -5, -9), (-39, -8, 32, 0, -14), (39, -8, 32, 0, -14)):
    head, aim = Vector((x, y, z)), Vector((tx, ty, 0))
    tube("Mast", [(x, y + 1.6, 6), (x, y + 1.6, z + 0.5)], 0.32, steel, 4)
    v, f = [], []
    pv, pf = [], []
    box(pv, pf, (0, 0.2, -1.9), (7.4, 0.2, 3.8))
    for i in range(6):
        for j in range(3):
            box(v, f, (-3 + 1.2 * i, 0, -1.65 + 1.2 * j), (0.86, 0.22, 0.86))
    for ob in (mesh("Lamps", v, f, lamp), mesh("Panel", pv, pf, steel)):
        ob.location = head
        ob.rotation_euler = (aim - head).to_track_quat("-Y", "Z").to_euler()
    spot = link("Spot", bpy.data.lights.new("Spot", "SPOT"))
    spot.location = head + (aim - head).normalized()
    spot.rotation_euler = (aim - head).to_track_quat("-Z", "Y").to_euler()
    spot.data.energy, spot.data.color = 26000, (0.74, 0.66, 1.0)
    spot.data.spot_size, spot.data.spot_blend, spot.data.shadow_soft_size = 0.9, 0.7, 1.2
    # Light in the air: three open cones, bright at the lamp and gone at the ground.
    for wide in (4.0, 7.0, 10.0):
        axis = (aim - head).normalized()
        u = axis.orthogonal().normalized()
        w = axis.cross(u)
        reach, v, f, c = (aim - head).length * 0.66, [], [], []
        for r in range(9):
            t = r / 8
            for s in range(16):
                a = TAU * s / 16
                v.append(head + axis * reach * t + (u * math.cos(a) + w * math.sin(a)) * (1.6 + wide * t))
                c.append(((1 - t) ** 2.2,) * 3)
        f = [(r * 16 + s, r * 16 + (s + 1) % 16, (r + 1) * 16 + (s + 1) % 16, (r + 1) * 16 + s)
             for r in range(8) for s in range(16)]
        mesh("Beam", v, f, beam, c, smooth=True).visible_shadow = False

v, f = [], []
for _ in range(420):
    a, h = rnd.uniform(-0.75, 0.75), rnd.uniform(0.20, 0.75)
    p = Vector((math.sin(a) * math.cos(h), math.cos(a) * math.cos(h), math.sin(h))) * 400
    s = rnd.choice((0.35, 0.35, 0.5, 0.85))
    box(v, f, p, (s, s, s))
mesh("Stars", v, f, material("Star", (0.8, 0.78, 1.0), glow=2.2))

bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=17, location=(-95, 330, 168))
moon = bpy.context.object
for p in moon.data.vertices:
    p.co *= 1 + 0.045 * noise.noise(p.co * 0.16)
moon.data.materials.append(material("Moon", (0.75, 0.62, 1.0), 0.9, 0.12))
sun = link("Moonlight", bpy.data.lights.new("Moonlight", "SUN"))
sun.rotation_euler = (math.radians(50), math.radians(-50), 0)
sun.data.energy, sun.data.color = 1.6, (0.55, 0.45, 1.0)

for at, size, energy, colour, name in (((0, -3, 7), 6, 900, VIOLET, "Post light"), ((0, -34, 9), 14, 1500, LILAC, "Fill")):
    ob = link(name, bpy.data.lights.new(name, "AREA"))
    ob.location, ob.data.size, ob.data.energy, ob.data.color = at, size, energy, colour
    if name == "Fill":
        ob.rotation_euler = (math.radians(55), 0, 0)
    else:
        key(ob.data, "energy", [(1, 500), (HIT - 2, 500), (HIT + 3, 6000), (HIT + 30, 1200), (LAST - 12, 500)])

world = bpy.data.worlds.new("Night")
scene.world = world
world.use_nodes = True
sky = world.node_tree.nodes["Background"]
sky.inputs["Color"].default_value = (*NIGHT, 1)
sky.inputs["Strength"].default_value = 1.0

# ---------------------------------------------------------------- camera

cam = link("Camera", bpy.data.cameras.new("Camera"))
scene.camera = cam
cam.data.lens = 26
cam.data.clip_end = 1000
for frame in range(1, LAST + 2, 2):
    swing = TAU * (frame - 1) / LAST
    place = Vector((-0.6 - 0.75 * math.sin(swing), -26.6 + 1.1 * (1 - math.cos(swing)), 2.7 + 0.30 * (1 - math.cos(swing))))
    look = Vector((0.1, 0, 6.7))
    if HIT < frame < HIT + 16:
        shake = 0.10 * (1 - (frame - HIT) / 16)
        look += Vector((shake * math.sin(frame * 2.1), 0, shake * math.sin(frame * 2.9)))
    cam.location = place
    cam.rotation_euler = (look - place).to_track_quat("-Z", "Y").to_euler()
    cam.keyframe_insert("location", frame=frame)
    cam.keyframe_insert("rotation_euler", frame=frame)

# ---------------------------------------------------------------- picture

scene.frame_start, scene.frame_end = 1, LAST
r = scene.render
r.engine = "BLENDER_EEVEE"
r.fps, r.resolution_x, r.resolution_y, r.resolution_percentage = FPS, 1920, 1080, 100
r.threads_mode, r.threads = "FIXED", 4
r.use_motion_blur, r.motion_blur_shutter = True, 0.35
e = scene.eevee
e.taa_render_samples = 48
e.use_raytracing = True
e.motion_blur_steps = 2
scene.view_settings.view_transform = "Khronos PBR Neutral"
scene.view_settings.exposure = 0.35

comp = bpy.data.node_groups.new("Bloom", "CompositorNodeTree")
comp.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
layers, glare, end = [comp.nodes.new(k) for k in (
    "CompositorNodeRLayers", "CompositorNodeGlare", "NodeGroupOutput")]
glare.inputs["Type"].default_value = "Bloom"
glare.inputs["Threshold"].default_value = 1.2
glare.inputs["Strength"].default_value = 0.45
glare.inputs["Size"].default_value = 0.55
comp.links.new(layers.outputs["Image"], glare.inputs["Image"])
comp.links.new(glare.outputs["Image"], end.inputs[0])
scene.compositing_node_group = comp

scene.frame_set(HIT)
print("built:", len(bpy.data.objects), "objects,", sum(len(m.polygons) for m in bpy.data.meshes), "faces")
