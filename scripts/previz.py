"""
previz.py - build a blockout ("previz") animation in Blender from a JSON shot spec,
then render it as a reference video for AI video models such as Seedance 2.5.

Works three ways:
  1. Inside a running Blender through Blender MCP (execute_blender_code):
        import sys; sys.path.insert(0, r"/path/to/skill/scripts")
        import importlib, previz; importlib.reload(previz)
        spec = previz.load_spec(r"/path/to/shot.json")
        previz.build(spec)                      # builds a new scene "Previz_<name>"
        previz.render_stills(spec, r"/path/to/stills")   # check framing
        previz.render_video(spec, r"/path/to/previz.mp4")
  2. Headless with the Blender app:
        blender -b -P previz.py -- shot.json previz.mp4 [--stills DIR] [--engine eevee] [--save shot.blend]
  3. Headless with the `bpy` Python package (pip install bpy):
        python previz.py shot.json previz.mp4 [--stills DIR] ...

Everything is built in its own scene, so the user's other scenes are never touched.
Actors face +Y in their local space. Units are meters and seconds.
"""

import json
import math
import os
import sys

import bpy
import bmesh
from mathutils import Vector, Euler

# ----------------------------------------------------------------------------- spec

DEFAULTS = {
    "name": "shot",
    "fps": 24,
    "duration": 6.0,
    "resolution": [1080, 1920],
    "engine": "workbench",
    "seed": 7,
    "environment": {"preset": "street"},
    "actors": [],
    "camera": {"mode": "static", "pos": [6, -8, 2], "look_at": [0, 0, 1]},
}

PALETTE = [
    [0.85, 0.20, 0.12], [0.15, 0.45, 0.85], [0.95, 0.75, 0.10],
    [0.20, 0.70, 0.35], [0.65, 0.30, 0.80], [0.95, 0.50, 0.15],
]


def load_spec(path):
    with open(path, "r", encoding="utf-8") as fh:
        spec = json.load(fh)
    return normalize_spec(spec)


def normalize_spec(spec):
    out = dict(DEFAULTS)
    out.update(spec or {})
    out["environment"] = dict(DEFAULTS["environment"], **(spec.get("environment") or {}))
    out["camera"] = dict(spec.get("camera") or DEFAULTS["camera"])
    for i, actor in enumerate(out["actors"]):
        actor.setdefault("id", f"actor{i + 1}")
        actor.setdefault("type", "humanoid")
        actor.setdefault("color", PALETTE[i % len(PALETTE)])
        if "path" not in actor:
            actor["path"] = [{"t": 0, "pos": actor.get("pos", [0, 0, 0])}]
    return out


def frame_count(spec):
    return max(1, int(round(float(spec["duration"]) * int(spec["fps"]))))


# ----------------------------------------------------------------------------- helpers

def _ease(u, mode):
    u = max(0.0, min(1.0, u))
    if mode in ("in_out", "smooth", True):
        return u * u * (3 - 2 * u)
    if mode == "in":
        return u * u
    if mode == "out":
        return 1 - (1 - u) * (1 - u)
    return u


def sample_path(path, t):
    """Position on a waypoint path [{t, pos, ease?}] at time t (seconds)."""
    pts = sorted(path, key=lambda p: p.get("t", 0))
    if t <= pts[0].get("t", 0):
        return Vector(pts[0]["pos"])
    for a, b in zip(pts, pts[1:]):
        ta, tb = a.get("t", 0), b.get("t", 0)
        if ta <= t <= tb:
            u = 0.0 if tb == ta else (t - ta) / (tb - ta)
            u = _ease(u, b.get("ease", "linear"))
            return Vector(a["pos"]).lerp(Vector(b["pos"]), u)
    return Vector(pts[-1]["pos"])


_MATS = {}


def mat(color, name=None):
    key = tuple(round(c, 3) for c in color[:3])
    if key in _MATS and _MATS[key].name in bpy.data.materials:
        return _MATS[key]
    m = bpy.data.materials.new(name or "previz_%02x%02x%02x" % tuple(int(c * 255) for c in key))
    rgba = (key[0], key[1], key[2], 1.0)
    m.diffuse_color = rgba  # used by Workbench
    try:
        if m.node_tree is None:
            m.use_nodes = True
        bsdf = m.node_tree.nodes.get("Principled BSDF")
        if bsdf:
            bsdf.inputs["Base Color"].default_value = rgba
            bsdf.inputs["Roughness"].default_value = 0.8
    except Exception:
        pass
    _MATS[key] = m
    return m


def _link(obj, coll):
    coll.objects.link(obj)
    return obj


def empty(name, coll, parent=None, loc=(0, 0, 0)):
    obj = bpy.data.objects.new(name, None)
    obj.empty_display_size = 0.3
    obj.location = loc
    if parent:
        obj.parent = parent
    return _link(obj, coll)


def box(name, size, center, coll, color, parent=None, origin=None):
    """Axis-aligned box. `origin` is the pivot (in parent space); defaults to the center."""
    origin = Vector(origin if origin is not None else center)
    c = Vector(center) - origin
    hx, hy, hz = (s / 2 for s in size)
    verts = [(c.x + sx * hx, c.y + sy * hy, c.z + sz * hz)
             for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)]
    faces = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    me.materials.append(mat(color))
    obj = bpy.data.objects.new(name, me)
    obj.location = origin
    if parent:
        obj.parent = parent
    return _link(obj, coll)


def wheel(name, radius, width, center, coll, color, parent=None, segments=16):
    """Cylinder whose axis is X, pivot at its center."""
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=segments,
                          radius1=radius, radius2=radius, depth=width)
    bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0),
                     matrix=Euler((0, math.radians(90), 0)).to_matrix())
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat(color))
    obj = bpy.data.objects.new(name, me)
    obj.location = center
    if parent:
        obj.parent = parent
    return _link(obj, coll)


def cone(name, radius, depth, center, coll, color, parent=None, segments=10):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=segments, radius1=radius, radius2=0, depth=depth)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat(color))
    obj = bpy.data.objects.new(name, me)
    obj.location = center
    if parent:
        obj.parent = parent
    return _link(obj, coll)


class _Rand:
    """Tiny deterministic PRNG so builds are repeatable without touching global random state."""

    def __init__(self, seed):
        self.s = (int(seed) * 2654435761) & 0xFFFFFFFF or 1

    def next(self):
        self.s ^= (self.s << 13) & 0xFFFFFFFF
        self.s ^= self.s >> 17
        self.s ^= (self.s << 5) & 0xFFFFFFFF
        return self.s / 0xFFFFFFFF

    def uniform(self, a, b):
        return a + (b - a) * self.next()


# ----------------------------------------------------------------------------- environment

def build_environment(env, coll, seed):
    preset = env.get("preset", "street")
    length = float(env.get("length", 160))
    rnd = _Rand(seed)
    ground = env.get("ground_color", [0.35, 0.36, 0.38])

    if preset == "street":
        road_w = float(env.get("road_width", 9))
        walk_w = float(env.get("sidewalk_width", 4))
        box("road", (road_w, length, 0.1), (0, 0, -0.05), coll, env.get("road_color", [0.2, 0.2, 0.21]))
        for side in (-1, 1):
            x = side * (road_w / 2 + walk_w / 2)
            box(f"sidewalk_{side}", (walk_w, length, 0.3), (x, 0, 0.0), coll, [0.55, 0.55, 0.55])
        dash, gap = 3.0, 3.0
        y = -length / 2
        i = 0
        while y < length / 2:
            box(f"lane_{i}", (0.15, dash, 0.02), (0, y + dash / 2, 0.01), coll, [0.95, 0.85, 0.3])
            y += dash + gap
            i += 1
        if env.get("buildings", True):
            for side in (-1, 1):
                y = -length / 2
                j = 0
                while y < length / 2:
                    w = rnd.uniform(6, 14)
                    h = rnd.uniform(6, 22)
                    d = rnd.uniform(6, 10)
                    shade = rnd.uniform(0.45, 0.8)
                    tint = [shade * rnd.uniform(0.9, 1.1), shade, shade * rnd.uniform(0.85, 1.05)]
                    x = side * (road_w / 2 + walk_w + d / 2 + 0.2)
                    box(f"bld_{side}_{j}", (d, w - 0.4, h), (x, y + w / 2, h / 2), coll, tint)
                    y += w
                    j += 1
            for k, y in enumerate(range(int(-length / 2) + 6, int(length / 2), 18)):
                for side in (-1, 1):
                    x = side * (road_w / 2 + 0.6)
                    box(f"lamp_{side}_{k}", (0.12, 0.12, 4.5), (x, y, 2.25), coll, [0.2, 0.2, 0.22])
                    box(f"lampHead_{side}_{k}", (0.9, 0.25, 0.15), (x - side * 0.4, y, 4.5), coll, [0.9, 0.9, 0.8])
    elif preset == "room":
        w, d, h = env.get("room_size", [10, 12, 3.2])
        box("floor", (w, d, 0.1), (0, 0, -0.05), coll, env.get("ground_color", [0.55, 0.45, 0.35]))
        wall = env.get("wall_color", [0.82, 0.8, 0.75])
        box("wall_back", (w, 0.2, h), (0, d / 2, h / 2), coll, wall)
        box("wall_left", (0.2, d, h), (-w / 2, 0, h / 2), coll, wall)
        box("wall_right", (0.2, d, h), (w / 2, 0, h / 2), coll, wall)
    elif preset == "field":
        box("ground", (length, length, 0.1), (0, 0, -0.05), coll, env.get("ground_color", [0.3, 0.55, 0.25]))
        for k in range(int(env.get("trees", 30))):
            x, y = rnd.uniform(-length / 3, length / 3), rnd.uniform(-length / 3, length / 3)
            if abs(x) < 6:
                continue
            hgt = rnd.uniform(3, 7)
            box(f"trunk_{k}", (0.3, 0.3, hgt * 0.4), (x, y, hgt * 0.2), coll, [0.4, 0.27, 0.15])
            cone(f"crown_{k}", hgt * 0.3, hgt * 0.75, (x, y, hgt * 0.4 + hgt * 0.37), coll, [0.15, 0.45, 0.2])
    else:  # "empty"
        box("ground", (length, length, 0.1), (0, 0, -0.05), coll, ground)

    for k, prop in enumerate(env.get("props", [])):
        box(prop.get("id", f"prop_{k}"), prop.get("size", [1, 1, 1]), prop.get("pos", [0, 0, 0.5]),
            coll, prop.get("color", [0.6, 0.6, 0.6]))


# ----------------------------------------------------------------------------- actors

ACTOR_HEIGHT = {"humanoid": 1.8, "motorbike": 1.6, "car": 1.5, "box": 1.0}


def build_humanoid(actor, coll, root, seated=False, z0=0.0):
    c = actor["color"]
    skin = actor.get("skin_color", [0.85, 0.68, 0.55])
    legs = actor.get("legs_color", [0.15, 0.17, 0.22])
    s = float(actor.get("scale", 1.0))
    parts = {}
    hip_z = z0 + 0.92 * s
    parts["torso"] = box(f"{actor['id']}_torso", (0.46 * s, 0.26 * s, 0.6 * s),
                         (0, 0, hip_z + 0.3 * s), coll, c, parent=root)
    parts["head"] = box(f"{actor['id']}_head", (0.26 * s, 0.26 * s, 0.28 * s),
                        (0, 0, hip_z + 0.76 * s), coll, skin, parent=root)
    # dark eye strip on the front of the head so facing direction reads on camera
    box(f"{actor['id']}_eyes", (0.2 * s, 0.03 * s, 0.05 * s),
        (0, 0.135 * s, hip_z + 0.8 * s), coll, [0.05, 0.05, 0.06], parent=root)
    for side, label in ((-1, "L"), (1, "R")):
        sh = (side * 0.31 * s, 0, hip_z + 0.55 * s)
        parts["arm" + label] = box(f"{actor['id']}_arm{label}", (0.14 * s, 0.14 * s, 0.62 * s),
                                   (sh[0], 0, sh[2] - 0.29 * s), coll, c, parent=root, origin=sh)
        hp = (side * 0.12 * s, 0, hip_z)
        parts["leg" + label] = box(f"{actor['id']}_leg{label}", (0.17 * s, 0.18 * s, 0.9 * s),
                                   (hp[0], 0, hip_z - 0.45 * s), coll, legs, parent=root, origin=hp)
    if seated:
        for label in ("L", "R"):
            parts["leg" + label].rotation_euler = (math.radians(80), 0, 0)
            parts["arm" + label].rotation_euler = (math.radians(70), 0, 0)
        parts["torso"].rotation_euler = (math.radians(-15), 0, 0)
    return parts


def build_motorbike(actor, coll, root):
    c = actor["color"]
    dark = [0.08, 0.08, 0.09]
    r = 0.33
    parts = {"wheels": []}
    for y, label in ((0.72, "F"), (-0.72, "B")):
        parts["wheels"].append(wheel(f"{actor['id']}_wheel{label}", r, 0.16, (0, y, r), coll, dark, parent=root))
    box(f"{actor['id']}_frame", (0.22, 1.35, 0.25), (0, 0, 0.55), coll, dark, parent=root)
    box(f"{actor['id']}_tank", (0.36, 0.55, 0.28), (0, 0.22, 0.82), coll, c, parent=root)
    box(f"{actor['id']}_seat", (0.3, 0.6, 0.1), (0, -0.3, 0.8), coll, dark, parent=root)
    box(f"{actor['id']}_tail", (0.25, 0.4, 0.15), (0, -0.7, 0.85), coll, c, parent=root)
    box(f"{actor['id']}_fork", (0.08, 0.08, 0.65), (0, 0.66, 0.65), coll, [0.6, 0.6, 0.62], parent=root)
    box(f"{actor['id']}_bars", (0.75, 0.06, 0.06), (0, 0.55, 1.05), coll, dark, parent=root)
    box(f"{actor['id']}_lamp", (0.2, 0.08, 0.16), (0, 0.78, 0.95), coll, [1, 0.95, 0.7], parent=root)
    if actor.get("rider", True):
        rider = dict(actor)
        rider["id"] = actor["id"] + "_rider"
        rider["color"] = actor.get("rider_color", [0.12, 0.12, 0.14])
        rp = empty(rider["id"] + "_root", coll, parent=root, loc=(0, -0.2, 0))
        build_humanoid(rider, coll, rp, seated=True, z0=-0.05)
    return parts


def build_car(actor, coll, root):
    c = actor["color"]
    dark = [0.06, 0.06, 0.07]
    r = 0.36
    parts = {"wheels": []}
    for x in (-0.85, 0.85):
        for y in (1.35, -1.35):
            parts["wheels"].append(wheel(f"{actor['id']}_w{x}_{y}", r, 0.25, (x, y, r), coll, dark, parent=root))
    box(f"{actor['id']}_body", (1.8, 4.3, 0.7), (0, 0, 0.7), coll, c, parent=root)
    box(f"{actor['id']}_cabin", (1.6, 2.2, 0.6), (0, -0.3, 1.35), coll, [0.25, 0.3, 0.35], parent=root)
    for x in (-0.6, 0.6):
        box(f"{actor['id']}_light{x}", (0.35, 0.05, 0.15), (x, 2.16, 0.8), coll, [1, 0.95, 0.7], parent=root)
    return parts


def build_actor(actor, coll):
    root = empty(actor["id"], coll)
    kind = actor["type"]
    if kind == "humanoid":
        parts = build_humanoid(actor, coll, root)
    elif kind == "motorbike":
        parts = build_motorbike(actor, coll, root)
    elif kind == "car":
        parts = build_car(actor, coll, root)
    else:
        size = actor.get("size", [1, 1, 1])
        box(actor["id"] + "_mesh", size, (0, 0, size[2] / 2), coll, actor["color"], parent=root)
        parts = {}
    return root, parts


def animate_actor(actor, root, parts, spec):
    fps = int(spec["fps"])
    n = frame_count(spec)
    path = actor["path"]
    face = actor.get("face_motion", True)
    yaw = math.radians(float(actor.get("yaw_deg", 0)))
    prev_pos = sample_path(path, 0)
    dist = 0.0
    phase = 0.0
    prev_yaw = yaw
    for f in range(1, n + 1):
        t = (f - 1) / fps
        pos = sample_path(path, t)
        ahead = sample_path(path, t + 1.0 / fps)
        vel = (ahead - pos) * fps
        speed = vel.length
        if face and Vector((vel.x, vel.y)).length > 0.05:
            yaw = math.atan2(-vel.x, vel.y)
        # keep yaw continuous (no 360 jumps)
        while yaw - prev_yaw > math.pi:
            yaw -= 2 * math.pi
        while yaw - prev_yaw < -math.pi:
            yaw += 2 * math.pi
        roll = 0.0
        if actor["type"] == "motorbike":
            yaw_rate = (yaw - prev_yaw) * fps
            roll = max(-0.5, min(0.5, -yaw_rate * speed * 0.08)) * float(actor.get("lean", 1.0))
        root.location = pos
        root.rotation_euler = (0, roll, yaw)
        root.keyframe_insert("location", frame=f)
        root.keyframe_insert("rotation_euler", frame=f)

        dist += (pos - prev_pos).length
        prev_pos = pos
        prev_yaw = yaw

        for w in parts.get("wheels", []):
            radius = w.dimensions.z / 2 or 0.33
            w.rotation_euler = (dist / radius, 0, 0)
            w.keyframe_insert("rotation_euler", frame=f)

        if actor["type"] == "humanoid":
            gait = actor.get("gait", "auto")
            if gait == "auto":
                gait = "idle" if speed < 0.2 else ("walk" if speed < 3.0 else "run")
            amp = {"idle": 0.04, "walk": 0.5, "run": 0.9}.get(gait, 0.5)
            stride = {"idle": 1.0, "walk": 1.4, "run": 2.6}.get(gait, 1.4)
            phase += (speed / stride) * 2 * math.pi / fps if gait != "idle" else 2 * math.pi * 0.3 / fps
            swing = math.sin(phase) * amp
            for label, sign in (("L", 1), ("R", -1)):
                leg = parts.get("leg" + label)
                arm = parts.get("arm" + label)
                if leg:
                    leg.rotation_euler = (sign * swing, 0, 0)
                    leg.keyframe_insert("rotation_euler", frame=f)
                if arm:
                    arm.rotation_euler = (-sign * swing * 0.8, 0, 0)
                    arm.keyframe_insert("rotation_euler", frame=f)
            torso = parts.get("torso")
            if torso:
                torso.rotation_euler = (-0.25 if gait == "run" else 0.0, 0, 0)
                torso.keyframe_insert("rotation_euler", frame=f)


# ----------------------------------------------------------------------------- camera

def _actor_center(spec, actor_id, t):
    for a in spec["actors"]:
        if a["id"] == actor_id:
            h = ACTOR_HEIGHT.get(a["type"], 1.0) * float(a.get("scale", 1.0))
            return sample_path(a["path"], t) + Vector((0, 0, h * 0.6))
    raise ValueError(f"camera refers to unknown actor '{actor_id}'")


def _actor_yaw(spec, actor_id, t, fps):
    for a in spec["actors"]:
        if a["id"] == actor_id:
            p0, p1 = sample_path(a["path"], t), sample_path(a["path"], t + 1.0 / fps)
            v = p1 - p0
            if Vector((v.x, v.y)).length > 1e-4:
                return math.atan2(-v.x, v.y)
            return math.radians(float(a.get("yaw_deg", 0)))
    return 0.0


def _point(spec, value, t):
    if isinstance(value, str):
        return _actor_center(spec, value, t)
    return Vector(value)


def camera_at(spec, t):
    """Return (position, look_at, lens) for time t."""
    cam = spec["camera"]
    mode = cam.get("mode", "static")
    fps = int(spec["fps"])
    dur = float(spec["duration"])
    u = 0.0 if dur <= 0 else t / dur
    lens = float(cam.get("lens", 35))
    if "lens_end" in cam:
        lens = lens + (float(cam["lens_end"]) - lens) * _ease(u, cam.get("ease", "in_out"))

    if mode in ("follow", "chase", "tracking"):
        target = cam["target"]
        default_off = {"follow": [3.5, -6, 1.6], "chase": [0, -6, 1.8], "tracking": [6, 0, 1.2]}[mode]
        off = Vector(cam.get("offset", default_off))
        if "offset_end" in cam:
            off = off.lerp(Vector(cam["offset_end"]), _ease(u, cam.get("ease", "in_out")))
        tc = _actor_center(spec, target, t)
        if cam.get("relative", True):
            off.rotate(Euler((0, 0, _actor_yaw(spec, target, t, fps))))
        look = tc + Vector(cam.get("look_offset", [0, 0, 0]))
        pos = tc + off
    elif mode == "orbit":
        center = _point(spec, cam.get("target", [0, 0, 1]), t)
        a0 = math.radians(float(cam.get("start_deg", -30)))
        a1 = math.radians(float(cam.get("end_deg", 60)))
        a = a0 + (a1 - a0) * _ease(u, cam.get("ease", "in_out"))
        r = float(cam.get("radius", 6))
        off = Vector((math.sin(a) * r, -math.cos(a) * r, float(cam.get("height", 0.5))))
        tgt = cam.get("target")
        if isinstance(tgt, str) and cam.get("relative", True):
            off.rotate(Euler((0, 0, _actor_yaw(spec, tgt, t, fps))))
        pos = center + off
        look = center
    elif mode in ("dolly", "crane"):
        p0, p1 = Vector(cam["from"]), Vector(cam["to"])
        pos = p0.lerp(p1, _ease(u, cam.get("ease", "in_out")))
        look = _point(spec, cam.get("look_at", [0, 0, 1]), t)
    elif mode == "keyframes":
        keys = sorted(cam["keys"], key=lambda k: k["t"])
        if t <= keys[0]["t"]:
            k0 = k1 = keys[0]
            v = 0.0
        elif t >= keys[-1]["t"]:
            k0 = k1 = keys[-1]
            v = 0.0
        else:
            for k0, k1 in zip(keys, keys[1:]):
                if k0["t"] <= t <= k1["t"]:
                    break
            v = _ease((t - k0["t"]) / max(1e-6, k1["t"] - k0["t"]), k1.get("ease", "in_out"))
        pos = Vector(k0["pos"]).lerp(Vector(k1["pos"]), v)
        look = _point(spec, k0.get("look_at", [0, 0, 1]), t).lerp(_point(spec, k1.get("look_at", [0, 0, 1]), t), v)
        l0, l1 = float(k0.get("lens", lens)), float(k1.get("lens", lens))
        lens = l0 + (l1 - l0) * v
    else:  # static
        pos = Vector(cam.get("pos", [6, -8, 2]))
        look = _point(spec, cam.get("look_at", [0, 0, 1]), t)

    shake = float(cam.get("shake", 0))
    if shake:
        s = shake
        pos = pos + Vector((
            s * (math.sin(t * 7.1) * 0.6 + math.sin(t * 13.7 + 1.3) * 0.4),
            s * (math.sin(t * 5.3 + 2.1) * 0.5 + math.sin(t * 11.9) * 0.3),
            s * (math.sin(t * 9.4 + 0.7) * 0.6 + math.sin(t * 17.3 + 2.9) * 0.4),
        ))
    return pos, look, lens


def build_camera(spec, coll):
    cam_data = bpy.data.cameras.new("PrevizCam")
    cam_data.sensor_width = 36
    cam_obj = bpy.data.objects.new("PrevizCam", cam_data)
    _link(cam_obj, coll)
    fps = int(spec["fps"])
    n = frame_count(spec)
    prev = None
    for f in range(1, n + 1):
        t = (f - 1) / fps
        pos, look, lens = camera_at(spec, t)
        cam_obj.location = pos
        rot = (look - pos).to_track_quat("-Z", "Y").to_euler()
        if prev is not None:
            rot.make_compatible(prev)
        prev = rot.copy()
        cam_obj.rotation_euler = rot
        cam_data.lens = lens
        cam_obj.keyframe_insert("location", frame=f)
        cam_obj.keyframe_insert("rotation_euler", frame=f)
        cam_data.keyframe_insert("lens", frame=f)
    return cam_obj


# ----------------------------------------------------------------------------- scene + render

def _set_engine(scene, engine):
    names = {
        "workbench": ["BLENDER_WORKBENCH"],
        "eevee": ["BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"],
        "cycles": ["CYCLES"],
    }.get(str(engine).lower(), [engine])
    for name in names:
        try:
            scene.render.engine = name
            return name
        except TypeError:
            continue
    raise ValueError(f"render engine '{engine}' is not available in this Blender")


def build(spec, make_active=True):
    """Build the previz into a fresh scene named Previz_<name>. Returns the scene."""
    spec = normalize_spec(spec)
    _MATS.clear()
    scene_name = "Previz_" + spec["name"]
    old = bpy.data.scenes.get(scene_name)
    if old is not None:
        if len(bpy.data.scenes) == 1:
            bpy.data.scenes.new("Scene")
        bpy.data.scenes.remove(old)
    scene = bpy.data.scenes.new(scene_name)
    coll = scene.collection

    fps = int(spec["fps"])
    scene.render.fps = fps
    scene.frame_start = 1
    scene.frame_end = frame_count(spec)
    scene.render.resolution_x, scene.render.resolution_y = spec["resolution"]
    scene.render.resolution_percentage = 100

    world = bpy.data.worlds.new(scene_name + "_world")
    sky = spec["environment"].get("sky_color", [0.62, 0.72, 0.85])
    world.color = sky[:3]
    try:
        if world.node_tree is None:
            world.use_nodes = True
        bg = world.node_tree.nodes.get("Background")
        if bg:
            bg.inputs[0].default_value = (*sky[:3], 1)
            bg.inputs[1].default_value = 1.0
    except Exception:
        pass
    scene.world = world

    sun_data = bpy.data.lights.new("Sun", "SUN")
    sun_data.energy = float(spec["environment"].get("sun_strength", 3.0))
    sun = bpy.data.objects.new("Sun", sun_data)
    sun.rotation_euler = Euler([math.radians(a) for a in spec["environment"].get("sun_angle_deg", [50, 10, 35])])
    _link(sun, coll)

    build_environment(spec["environment"], coll, spec.get("seed", 7))
    for actor in spec["actors"]:
        root, parts = build_actor(actor, coll)
        animate_actor(actor, root, parts, spec)
    scene.camera = build_camera(spec, coll)

    _set_engine(scene, spec.get("engine", "workbench"))
    sh = scene.display.shading
    sh.light = "STUDIO"
    sh.color_type = "MATERIAL"
    sh.show_shadows = True
    sh.show_cavity = True
    scene.display.shadow_focus = 0.6
    if scene.render.engine == "CYCLES":
        scene.cycles.samples = int(spec.get("samples", 16))
        scene.cycles.use_denoising = False
    try:
        scene.eevee.taa_render_samples = int(spec.get("samples", 16))
    except Exception:
        pass
    scene.frame_set(1)

    if make_active:
        # MCP runs code from a timer, where context.window can be None; fall back to the first window.
        win = getattr(bpy.context, "window", None)
        if win is None:
            wm = getattr(bpy.context, "window_manager", None)
            wins = list(wm.windows) if wm else []
            win = wins[0] if wins else None
        if win is not None:
            try:
                win.scene = scene
            except Exception:
                pass
    return scene


def _scene_for(spec):
    scene = bpy.data.scenes.get("Previz_" + normalize_spec(spec)["name"])
    return scene or build(spec)


def render_video(spec, out_path, engine=None):
    """Render the previz as an H.264 MP4. Returns the output path."""
    scene = _scene_for(spec)
    if engine:
        _set_engine(scene, engine)
    out_path = os.path.abspath(out_path)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    img = scene.render.image_settings
    try:
        img.media_type = "VIDEO"  # Blender 5.0+
    except (AttributeError, TypeError):
        pass
    img.file_format = "FFMPEG"
    ff = scene.render.ffmpeg
    ff.format = "MPEG4"
    ff.codec = "H264"
    ff.constant_rate_factor = "HIGH"
    ff.audio_codec = "NONE"
    base = os.path.splitext(out_path)[0]
    scene.render.filepath = base
    scene.render.use_file_extension = True
    with bpy.context.temp_override(scene=scene) if hasattr(bpy.context, "temp_override") else _null():
        bpy.ops.render.render(animation=True, scene=scene.name)
    produced = _find_video(base, scene)
    if produced and produced != out_path:
        os.replace(produced, out_path)
    return out_path


def render_stills(spec, out_dir, times=None, engine=None):
    """Render PNG stills at given times (seconds) to check framing. Returns the file paths."""
    spec = normalize_spec(spec)
    scene = _scene_for(spec)
    if engine:
        _set_engine(scene, engine)
    out_dir = os.path.abspath(out_dir)
    os.makedirs(out_dir, exist_ok=True)
    if times is None:
        beats = [b["t"][0] if isinstance(b.get("t"), list) else b.get("t", 0) for b in spec.get("beats", [])]
        dur = float(spec["duration"])
        times = sorted(set([0.0, dur / 2, max(0.0, dur - 1.0 / spec["fps"])] + [float(x) for x in beats]))
    img = scene.render.image_settings
    try:
        img.media_type = "IMAGE"
    except (AttributeError, TypeError):
        pass
    img.file_format = "PNG"
    paths = []
    for t in times:
        f = min(scene.frame_end, 1 + int(round(t * spec["fps"])))
        scene.frame_set(f)
        path = os.path.join(out_dir, f"still_{t:05.2f}s.png")
        scene.render.filepath = path
        with bpy.context.temp_override(scene=scene) if hasattr(bpy.context, "temp_override") else _null():
            bpy.ops.render.render(write_still=True, scene=scene.name)
        paths.append(path)
    return paths


class _null:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _find_video(base, scene):
    folder = os.path.dirname(base) or "."
    stem = os.path.basename(base)
    cands = [os.path.join(folder, fn) for fn in os.listdir(folder)
             if fn.startswith(stem) and fn.lower().endswith((".mp4", ".mkv", ".mov", ".avi"))]
    return max(cands, key=os.path.getmtime) if cands else None


def describe(spec):
    """Short text summary of the built shot (handy to print back through MCP)."""
    spec = normalize_spec(spec)
    cam = spec["camera"]
    lines = [f"Shot '{spec['name']}': {spec['duration']}s at {spec['fps']} fps, "
             f"{spec['resolution'][0]}x{spec['resolution'][1]}, env={spec['environment'].get('preset')}",
             f"Camera: {cam.get('mode')} lens {cam.get('lens', 35)}mm"]
    for a in spec["actors"]:
        p0 = sample_path(a["path"], 0)
        p1 = sample_path(a["path"], float(spec["duration"]))
        lines.append(f"Actor {a['id']} ({a['type']}): {tuple(round(v, 1) for v in p0)} -> "
                     f"{tuple(round(v, 1) for v in p1)}, travels {round((p1 - p0).length, 1)} m")
    return "\n".join(lines)


# ----------------------------------------------------------------------------- CLI

def _cli(argv):
    import argparse
    ap = argparse.ArgumentParser(description="Build and render a Blender previz from a shot spec.")
    ap.add_argument("spec")
    ap.add_argument("out", nargs="?", help="output .mp4 (omit to only build/stills)")
    ap.add_argument("--stills", help="folder for framing stills")
    ap.add_argument("--engine", help="workbench | eevee | cycles")
    ap.add_argument("--save", help="save the .blend here")
    args = ap.parse_args(argv)
    spec = load_spec(args.spec)
    if args.engine:
        spec["engine"] = args.engine
    build(spec)
    print(describe(spec))
    if args.stills:
        for p in render_stills(spec, args.stills):
            print("still:", p)
    if args.out:
        print("video:", render_video(spec, args.out))
    if args.save:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(args.save))
        print("blend:", args.save)


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    _cli(argv)
