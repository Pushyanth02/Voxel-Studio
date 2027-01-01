"""Deterministic metric sets, actor-local modules and camera blocking."""

import math
import random

import numpy as np
from scipy.spatial.transform import Rotation

from . import duel, lighting, occlusion
from .parts import Boxes, I, actor
from .rig import dimensions, evaluate, yaw
from .wardrobe import resolve

LIGHT = {
    "platform": "-.68 .59 .66 .81 .659 .545 .46 .56 .76 .83 1.42 1.79 32 61 91 17 34 64 .087",
    "vault": "-.62 .64 .77 1.0 .83 .62 .54 .52 .62 .79 .76 1.15 131 65 48 43 21 34 .046",
    "garden": "-.48 .62 .72 1 .92 .72 .58 .67 .78 .83 1.25 1.15 165 217 209 62 144 184 .107",
}
GOLD = 0xF4B45C
WOOD = 0x7D3D31
DARK = 0x202139
CYAN = 0x4DF9ED


def place(scene, name, pos, rotation=I, scale=1, models=None):
    add = scene.local(np.asarray(pos), rotation, scale)
    if models and name in models:
        for row in models[name]["boxes"]:
            add(*row)
    elif name == "lamp":
        add(0, 1, 0, 0.075, 2, 0.075, DARK)
        add(0, 0.11, 0, 0.24, 0.22, 0.24, 0x393446)
        add(0, 1.94, 0, 0.32, 0.09, 0.32, GOLD)
        add(0, 2.17, 0, 0.24, 0.4, 0.24, 0xFFA745, 1.3)
        add(0, 2.18, 0, 0.16, 0.32, 0.255, 0xFFEC9C, 1.4)
        add(0, 2.41, 0, 0.4, 0.09, 0.4, DARK)
        add(0, 2.5, 0, 0.26, 0.12, 0.26, 0x9B5240)
        add(0, 2.6, 0, 0.075, 0.14, 0.075, GOLD)
    elif name == "shelter":
        add(0, 1.52, 0, 3.32, 3.1, 0.45, 0x302537)
        add(0, 1.32, 0.24, 2.26, 2.64, 0.12, 0x120F27)
        for d in (-1, 1):
            add(d * 1.44, 1.56, 0.27, 0.46, 3.12, 0.52, 0x87726B)
            add(d * 1.44, 2.14, 0.591, 0.19, 0.42, 0.18, 0xFFAD51, 2.1)
            for j in range(3):
                add(
                    d * (1.34 - j * 0.18),
                    2.75 + j * 0.23,
                    0.28,
                    0.65,
                    0.25,
                    0.55,
                    0x986F5A,
                )
        add(0, 3.47, 0, 4.6, 0.27, 1.5, 0x724B46)
        add(0, 3.06, 0.5, 0.55, 0.55, 0.24, GOLD)
        add(0, 3.06, 0.65, 0.33, 0.33, 0.12, 0x971432)
    elif name == "banner":
        add(0, 1, 0, 0.78, 1.87, 0.05, 0x862836)
        for d in (-1, 1):
            add(0.33 * d, 1, 0.035, 0.044, 1.87, 0.03, GOLD)
        add(0, 2, 0, 1.1, 0.09, 0.09, WOOD)
        add(0, 1.21, 0.06, 0.33, 0.33, 0.04, GOLD)
        add(0, 1.21, 0.09, 0.21, 0.21, 0.04, 0x862836)
    elif name == "rubble":
        for i in range(17):
            width = 0.11 + 0.23 * abs(math.sin(i * 3.83))
            add(
                math.sin(i * 7) * 0.78,
                width * 0.36,
                math.cos(i * 5) * 0.45,
                width,
                width * 0.72,
                width * 0.81,
                (0x504859, 0x827173, 0x595461)[i % 3],
            )
    elif name == "brazier":
        for d in (-1, 1):
            add(d * 0.21, 0.36, 0, 0.1, 0.72, 0.16, DARK)
        add(0, 0.78, 0, 0.65, 0.2, 0.56, 0x593C32)
        add(0, 0.88, 0, 0.7, 0.06, 0.58, GOLD)
        for i in range(5):
            h = 0.27 + 0.17 * math.sin(i * 8)
            add(0.1 * (i - 2), 0.9 + h * 0.5, 0, 0.11, h, 0.28, 0xFF8433, 1.2)
    elif name == "pine":
        add(0, 1, 0, 0.28, 2, 0.28, WOOD)
        for i, c in enumerate([0x125564, 0x15706C, 0x1F927F, 0x69B876]):
            w = 1.52 - 0.31 * i
            add(0, 1.08 + i * 0.53, 0, w, 0.74, w, c)
            add(0.08, 1.24 + i * 0.53, 0.07, w * 0.83, 0.51, w * 1.08, c)
    elif name == "bench":
        for x in (-0.61, 0.61):
            add(x, 0.22, 0, 0.12, 0.44, 0.42, DARK)
            add(x, 0.62, -0.19, 0.08, 0.78, 0.09, DARK)
        for i in range(3):
            add(0, 0.48, -0.17 + 0.17 * i, 1.6, 0.08, 0.14, WOOD)
            add(0, 0.63 + 0.14 * i, -0.2, 1.6, 0.12, 0.07, 0xB95C3E)
    elif name == "crate":
        add(0, 0.33, 0, 0.65, 0.65, 0.65, 0x99512E)
        for x in (-0.28, 0.28):
            add(x, 0.34, 0, 0.086, 0.68, 0.69, 0xED9B50)
            add(0, x + 0.33, 0, 0.68, 0.08, 0.68, 0xD68744)
    elif name == "books":
        for i, c in enumerate([0x177D7E, 0xA33131, 0x304263, 0xCC7634]):
            add(0.03 * (i % 2), 0.05 + 0.1 * i, 0, 0.43, 0.096, 0.3, c)
            add(0.03 * (i % 2), 0.05 + 0.1 * i, 0.15, 0.25, 0.021, 0.005, GOLD)
    elif name == "pot":
        add(0, 0.18, 0, 0.38, 0.36, 0.38, 0xCA6649)
        add(0, 0.35, 0, 0.45, 0.1, 0.45, 0xF8AE70)
        for i in range(7):
            h = 0.24 + 0.19 * math.cos(i * 2)
            add(
                0.19 * math.sin(i),
                0.4 + h / 2,
                0.16 * math.cos(i),
                0.129,
                h,
                0.129,
                0x47B864 if i % 2 else 0x87D64D,
            )
    elif name in ("clock", "gate"):
        gate = name == "gate"
        radius = 1.53 if gate else 0.57
        mid = radius + 0.11
        if not gate:
            add(0, mid, -0.055, 1, 1, 0.11, DARK)
        for i in range(32):
            a = i * math.pi / 16
            ring = rotation @ Rotation.from_euler("z", -a).as_matrix()
            row = scene.local(
                np.asarray(pos) + rotation[:, 1] * mid * scale, ring, radius * scale
            )
            row(0, 1, 0, 0.229, 0.17, 0.25, GOLD if i % 4 else 0xB0633E)
            if gate or i % 2 == 0:
                row(
                    0,
                    0.88,
                    0.08,
                    0.068,
                    0.13,
                    0.17,
                    CYAN if gate else GOLD,
                    1 if gate else 0.4,
                )
            if gate:
                row(0, 1.16, 0, 0.196, 0.16, 0.28, 0x25425A)
        if not gate:
            add(0, mid + 0.17, 0.1, 0.052, 0.38, 0.08, 0xFFE79A, 0.6)
            add(0.119, mid, 0.11, 0.277, 0.054, 0.07, 0xFFE79A, 0.6)


def backdrop(scene, location):
    add = scene.local(np.zeros(3), I)
    rng = random.Random(82)
    for i in range(-8, 9):
        add(
            i,
            -0.104,
            0,
            0.994,
            0.208,
            18,
            {"vault": 0x733B36, "garden": 0x607A72, "platform": 0x284266}[location],
        )
        add(i, 0.002, -1.5, 0.99, 0.007, 0.023, GOLD)
    if location == "vault":
        for i in range(-4, 5):
            x = i * 1.64
            add(x, 2.5, -3.9, 1.65, 5, 0.42, 0x391D2C)
            add(x - 0.8, 2.6, -3.61, 0.15, 5.2, 0.45, WOOD)
            add(x - 0.8, 2.6, -3.36, 0.035, 5.2, 0.035, GOLD, 0.2)
            for j in range(7):
                y = 0.1 + j * 0.65
                add(x, y, -3.5, 1.56, 0.09, 0.57, 0x9B4832)
                if i == 0:
                    continue
                for k in range(10):
                    h = rng.uniform(0.28, 0.54)
                    c = rng.choice([0x23757A, 0x582936, 0xBB5142, 0x374369, 0xB67B40])
                    u = x - 0.65 + 0.143 * k
                    add(u, y + h / 2 + 0.04, -3.51, 0.132, h, 0.33, c)
                    add(u, y + h * 0.6, -3.34, 0.113, 0.029, 0.02, GOLD)
        place(scene, "gate", (0, 0, -3.06), scale=0.95)
    elif location == "platform":
        for i in range(44):
            x = rng.uniform(-14, 14)
            h = rng.uniform(0.3, 5)
            z = rng.uniform(-14, -7)
            add(x, h / 2 - 1, z, 1, h + 2, 1, 0x162546)
            for j in range(9):
                add(
                    x + rng.choice([-0.32, 0, 0.32]),
                    h * rng.random(),
                    z + 0.51,
                    0.1,
                    0.15,
                    0.03,
                    rng.choice([0xFFB543, 0x5399DE]),
                    0.55,
                )
        for y in (0.15, 0.91, 3.32, 3.6):
            add(0, y, -2.86, 20, 0.09, 0.18, 0x366284)
        for x in range(-10, 11):
            add(x, 0.5, -2.86, 0.06, 1, 0.08, 0x346584)
            if x % 3 == 0:
                add(x, 1.81, -2.92, 0.16, 3.62, 0.26, 0x293951)
                add(x, 3.3, -2.9, 0.38, 0.32, 0.28, GOLD)
        add(0, 3.52, -2.8, 19, 0.043, 0.03, 0xFFD084, 0.98)
        place(scene, "clock", (0, 2.12, -2.55))
    else:
        for i in range(32):
            place(
                scene,
                "pine",
                (rng.uniform(-14, 14), -0.7, rng.uniform(-13, -5)),
                scale=rng.uniform(0.65, 2),
            )
        for k in (-1, 1):
            for i in range(6):
                x = k * (2.6 + i * 0.56)
                add(x, 0.26, -1.7, 0.67, 0.52, 1.5, 0x26725E)
                for j in range(12):
                    u = x + rng.uniform(-0.28, 0.28)
                    h = rng.uniform(0.62, 1.04)
                    z = -1.7 + rng.uniform(-0.8, 0.8)
                    add(u, h - 0.2, z, 0.036, 0.4, 0.036, 0x74A843)
                    add(
                        u,
                        h,
                        z,
                        0.119,
                        0.105,
                        0.12,
                        rng.choice([0xFA6085, 0xFFD35B, 0xFFEADE]),
                        0.16,
                    )
            place(scene, "pine", (k * 3, 0, -3.6), scale=1.39)
        add(0, 0.23, -4, 14, 0.46, 0.6, 0x93B0A4)
        add(0, 0.46, -4, 14, 0.1, 0.74, 0xE9D4AB)


def pose_at(entry, design, heading, t, face):
    """Sample directly at t. Animation never depends on the last rendered frame."""
    action = entry.get("motion", "idle")
    base, phase = {
        "attack": ("reaction", t),
        "equip": ("idle", t),
        "hold": ("idle", t),
        "fall": ("reaction", t),
        "rise": ("sit", 0.5 + 0.5 * t),
        "kneel": ("sit", 0.5 * t),
    }.get(action, (action, t))
    pose = evaluate(
        design.get("profile", "tall"),
        base,
        phase,
        face={k: v for k, v in face.items() if k in ("open", "round")},
        heading=heading,
        style="block",
    )
    pose["face"].update(face)
    joints, frames = pose["joints"], pose["frames"]
    if action in ("equip", "hold", "attack"):
        # Recover to the same ready pose after the cut. Carry the wrist
        # rotation on the prop socket as well as the hand.
        weight = min(1, t / 0.82) if action == "equip" else 1
        phase = 0.46 * weight
        direct(pose, {"gesture": "offer"}, phase)
        swing = 0.0
        if action == "attack":
            swing = float(
                np.interp(t, [0, 0.32, 0.56, 0.7, 1], [0, -1.35, 0.88, 0.94, 0])
            )
            pivot = joints["shoulder.r"]
            rot = (
                frames["chest"]
                @ Rotation.from_euler("x", swing).as_matrix()
                @ frames["chest"].T
            )
            for part in ("elbow.r", "wrist.r", "palm.r"):
                joints[part] = pivot + rot @ (joints[part] - pivot)
        frames["grip"] = (
            frames["feet"]
            @ Rotation.from_euler("x", swing + 1.45 * (1 - weight)).as_matrix()
        )
    if action == "fall":
        # Tip about the feet, rebound on contact, settle on the back.
        u = min(1, t / 0.77)
        angle = -1.57 * u * u + 0.14 * math.sin(math.pi * (t - 0.77) / 0.23) ** 2 * (
            t > 0.77
        )
        rot = yaw(heading) @ Rotation.from_euler("x", angle).as_matrix() @ yaw(-heading)
        for k in joints:
            joints[k] = rot @ joints[k] + np.array([0, 0.225 * math.sin(angle) ** 2, 0])
        for k in frames:
            frames[k] = rot @ frames[k]
        pose["plants"] = {}
    return pose


def direct(pose, entry, t, sight=None):
    """Joint-space gestures preserve segment lengths and floor contacts."""
    j, f = pose["joints"], pose["frames"]
    gesture = entry.get("gesture")
    weight = math.sin(math.pi * t) ** 2
    if gesture in ("offer", "halt"):
        sign = -1 if entry.get("hand", "right") == "right" else 1
        suffix = ".r" if sign < 0 else ".l"
        stop = gesture == "halt"

        # Anticipate with the shoulder. Flex the elbow later, then settle.
        def smooth(x):
            u = max(0, min(1, x))
            return u * u * (3 - 2 * u)

        speed = 0.26 if stop else 0.43
        lift = smooth(t / speed) * smooth((1 - t) / 0.34)
        bend = smooth((t - 0.065) / speed) * smooth((1 - t) / 0.28)
        upper = (1.06 if stop else 0.83) * lift
        lower = upper + (1.69 if stop else 0.93) * bend
        pivot = (
            f["chest"]
            @ Rotation.from_euler(
                "z", sign * (0.29 if stop else 0.16) * lift
            ).as_matrix()
        )
        parent = j["shoulder" + suffix]
        previous = parent
        for part, angle in [("elbow", upper), ("wrist", lower), ("palm", lower)]:
            k = part + suffix
            old = j[k]
            direction = pivot @ np.array([0, -math.cos(angle), math.sin(angle)])
            j[k] = parent + direction * np.linalg.norm(old - previous)
            parent, previous = j[k], old
    if sight is None and gesture not in ("nod", "shake"):
        return
    pitch = 0.20 * weight if gesture == "nod" else 0.0
    turn = 0.27 * weight * math.sin(4 * math.pi * t) if gesture == "shake" else 0.0
    old = f["head"]
    if sight is not None:
        local = old.T @ sight
        az = math.atan2(local[0], local[2])
        elevation = math.atan2(local[1], math.hypot(local[0], local[2]))
        turn += 0.76 * az
        pitch -= min(0.18, max(-0.18, elevation))
        pose["face"]["gaze"] = float(np.clip(az, -1, 1))
    rel = f["chest"].T @ old
    current = math.atan2(rel[0, 2], rel[2, 2])
    turn = float(np.clip(current + turn, -0.73, 0.73)) - current
    f["head"] = old @ yaw(turn) @ Rotation.from_euler("x", pitch).as_matrix()
    delta = f["head"] @ old.T
    for k in ("head", "mouth", "eye.l", "eye.r"):
        j[k] = j["neck"] + delta @ (j[k] - j["neck"])


def perform(scene, design, origin, pose, models):
    start = len(scene.items)
    actor(scene, pose, design["look"])
    u = dimensions(pose["profile"], "block")["unit"]
    j, f = pose["joints"], pose["frames"]
    chest = scene.local(j["neck"], f["chest"], u)
    head = scene.local(j["neck"], f["head"], u)
    _, palette = resolve(design["look"])
    fabric, trim = palette[3:5]
    gear = design.get("gear", [])
    if "coat" in gear:
        for k in (-1, 1):
            chest(k * 2.76, -6.35, 0, 2.56, 12.8, 4.34, fabric)
            chest(k * 1.46, -6.35, 2.21, 0.34, 12.8, 0.28, trim)
            chest(k * 2.87, -8, 2.23, 1.74, 0.7, 0.22, DARK)
            for i in range(3):
                chest(k * 2.34, -3 - 1.5 * i, 2.31, 0.41, 0.41, 0.23, GOLD)
    if "pack" in gear:
        chest(0, -5, -3.6, 7, 8, 3, WOOD)
        chest(0, -2.5, -3.8, 7.5, 2.5, 3.5, 0xCD7D43)
        for k in (-1, 1):
            chest(k * 3, -4, 2.32, 0.84, 8.3, 0.48, WOOD)
    if "scarf" in gear:
        chest(0, -0.91, 0, 8.5, 1.68, 5.1, trim)
        chest(-2.04, -3.3, 2.59, 1.86, 4.79, 0.67, trim)
        chest(-2.04, -5.41, 2.96, 1.85, 0.35, 0.119, GOLD)
    if "cap" in gear:
        head(0, 7.65, 0, 8.46, 1.9, 8.47, fabric)
        head(0, 6.93, 1.33, 8.75, 0.65, 10.5, trim)
        head(0, 7.81, 4.34, 1.41, 1.24, 0.31, GOLD)
    if "goggles" in gear:
        head(0, 6.28, 0, 8.47, 1.08, 8.52, WOOD)
        for k in (-1, 1):
            head(k * 2.12, 6.51, 4.38, 3.23, 2.28, 0.72, GOLD)
            head(k * 2.12, 6.51, 4.78, 2.56, 1.61, 0.34, 0x154052)
            head(k * 2.12 - 0.67, 6.84, 4.96, 0.68, 0.53, 0.11, CYAN, 0.65)
    if "attach" in design:
        a = design["attach"]
        anchor, frame = {
            "head": (j["neck"] + 8.5 * u * f["head"][:, 1], f["head"]),
            "back": (j["chest"] - 4 * u * f["chest"][:, 2], f["chest"]),
            "left": (j["palm.l"], f["feet"]),
            "right": (j["palm.r"], f.get("grip", f["feet"])),
        }[a["socket"]]
        if a["socket"] in ("left", "right"):
            anchor = anchor + frame[:, 2] * 2.6 * u - frame[:, 1] * 1.5 * u
        place(scene, a["id"], anchor, frame, a.get("scale", 1), models)
    scale = design.get("scale", 1)
    for i in range(start, len(scene.items)):
        p, size, c, rot, g = scene.items[i]
        scene.items[i] = (origin + p * scale, tuple(q * scale for q in size), c, rot, g)
    return origin + j["head"] * scale, origin + j["pelvis"] * scale


class Stage:
    def __init__(self, spec, models, aspect):
        self.spec = spec
        self.models = models
        self.ratio = {"portrait": 9 / 16, "square": 1, "landscape": 16 / 9}[aspect]
        self.loc = spec["set"]
        self.lights = []

        def light(x, y, z, c, r, g):
            self.lights.append(f"5 {x} {y} {z} 0 0 0 1 {c} {r} {g}\n")

        if self.loc == "vault":
            light(0, 1.55, -2.6, 0x58CEFF, 2, 0.52)
        bg = Boxes()
        backdrop(bg, self.loc)
        for p in spec["props"]:
            place(
                bg,
                p["id"],
                tuple(p.get(v, 0) for v in ("x", "y", "z")),
                yaw(p.get("yaw", 0)),
                p.get("scale", 1),
                models,
            )
            x, y, z = (p.get(k, 0) for k in ("x", "y", "z"))
            scale = p.get("scale", 1)
            if p["id"] == "lamp":
                light(x, y + 2.17 * scale, z, 0xFFB35E, 1.66 * scale, 1.38)
            if p["id"] == "brazier":
                light(x, y + 1.14 * scale, z, 0xFF8433, 1.6 * scale, 1.22)
            if p["id"] == "gate":
                light(x, y + 1.6 * scale, z, 0x4DFFFF, 2 * scale, 0.65)
        self.header = f"-4 {len(bg.items)}\n" + bg.packet() + "-4 0\n"

        self.background = bg.items
        self.visibility = None

    def layout(self, i, probe=False):
        faces = []
        s = self.spec
        t = i / max(1, s["frames"] - 1)
        smooth = t * t * (3 - 2 * t)
        scene = Boxes()
        heads = {}
        roots = []
        beats = s.get("duel")
        pair = duel.poses(beats, i) if beats else None
        cast = {}
        positions = {}
        for k, e in enumerate(s["actors"]):
            name = e["id"]
            x = e.get("x", (k - (len(s["actors"]) - 1) / 2) * 1.36)
            origin = np.array((x, 0.0, e.get("z", 0)))
            face = {}
            if s["speaker"] == name:
                if s.get("visemes"):
                    face = dict(
                        zip(("open", "round", "teeth", "cheek"), s["visemes"][i])
                    )
                elif s["mouth"]:
                    face = {"open": s["mouth"][i], "round": s["mouth"][i] * 0.56}
            design = s["cast"][name]
            if pair:
                pose = pair[k]
                origin = np.zeros(3)
                pose["face"].update(face)
                if design.get("attach", {}).get("socket") in ("left", "right"):
                    design = {key: v for key, v in design.items() if key != "attach"}
            else:
                pose = pose_at(e, design, e.get("yaw", -0.32 * np.sign(x)), t, face)
            cast[name] = (e, design, origin, pose)
            positions[name] = origin + pose["joints"]["head"] * design.get("scale", 1)
        # All gaze targets come from one snapshot, independent of draw order.
        for name, (e, design, origin, pose) in cast.items():
            sight = (
                positions[e["look_at"]] - positions[name] if "look_at" in e else None
            )
            direct(pose, e, t, sight)
            start = len(scene.items)
            h, r = perform(scene, design, origin, pose, self.models)
            if probe and (
                s["camera"] in ("orbit", "wide")
                or name == (s["focus"] or next(iter(cast)))
            ):
                points = [
                    origin + pose["joints"][k] * design.get("scale", 1)
                    for k in ("eye.l", "eye.r", "mouth")
                ]
                faces.append(
                    (
                        start,
                        len(scene.items),
                        points,
                        pose["frames"]["head"][:, 2],
                        name,
                    )
                )
            heads[name] = h
            roots.append(r)
        cam = s["camera"]
        if cam == "follow":
            name = s["focus"] or next(iter(heads))
            entry, design, origin, pose = cast[name]
            scale = design.get("scale", 1.0)
            size = dimensions(pose["profile"], "block")["height"] * scale
            # Analytic tracking uses planted feet, suppressing gait sway and
            # preventing discontinuities when the subject crosses world zero.
            root = (
                origin
                + np.mean([pose["joints"][k] for k in ("ankle.l", "ankle.r")], axis=0)
                * scale
            )
            forward = pose["frames"]["feet"][:, 2]
            target = root + 0.18 * size * forward
            target[1] = size * 0.535
            distance = 2.43 * size
            height = size * (1.51 - 0.12 * smooth) * max(1, 0.68 / self.ratio)
            az = math.atan2(forward[0], forward[2]) - 0.47 + 0.34 * smooth
            rise = 0.17 * size
        elif heads and cam in ("close", "medium"):
            name = s["focus"] or next(iter(heads))
            head = heads[name]
            close = cam == "close"
            target = head - [0, 0.089 if close else 0.28, 0]
            height = (
                (1.08 if close else 1.79)
                * (1 - 0.084 * smooth)
                * max(1, 0.84 / self.ratio)
            )
            distance = 2.16 if close else 3.37
            az = 0.21 * math.cos(math.pi * t) - 0.17 * np.sign(cast[name][2][0])
            rise = 0.062
        else:
            center = np.mean(roots, axis=0) if roots else np.array([0.0, 1.0, 0.0])
            center[1] = max([h[1] for h in heads.values()] or [1.8]) * 0.57 + 0.08
            target = center
            span = max([abs(r[0] - center[0]) * 2 for r in roots] or [2])
            height = max(2 * center[1] + 0.7, (span + 1.55) / self.ratio) * (
                1.065 - 0.065 * smooth
            )
            distance = max(4.7, height * 1.48) + max(
                [abs(r[2] - center[2]) for r in roots] or [0]
            )
            az = (0.55 if cam == "orbit" else 0.19) * (2 * smooth - 1)
            rise = 0.69 if cam == "orbit" else 0.31
        if beats:
            # Keep both soles and blade tips in frame during the strike.
            height = max(3.0, 4.28 / self.ratio)
            distance = max(5.8, height * 1.42)
            target = np.array([0.08, 1.16, 0.0])
            rise = 0.27
            az = (0.34 if cam == "orbit" else 0.12) * (2 * smooth - 1)
            target[1] += duel.shake(beats, i)
        eye = target + [distance * math.sin(az), rise, distance * math.cos(az)]
        return scene, eye, target, height, faces

    def frame(self, i):
        s = self.spec
        t = i / max(1, s["frames"] - 1)
        beats = s.get("duel")
        scene, eye, target, height, _ = self.layout(i)
        if s.get("visibility", "off") != "off":
            if self.visibility is None:
                self.visibility = occlusion.choose(self)
            eye = occlusion.adjust(
                eye, target, (self.visibility["yaw_degrees"], self.visibility["lift_m"])
            )
        effects = "37 0 .15 -1.18 0 0 0 1 9 4.2 2.1 0 105 91 16765817 .34 .8\n"
        if self.loc == "platform":
            effects = "37 0 .1 -1.5 0 0 0 1 11 4.8 2.5 1 210 51 8105703 3.18 .91\n"
        effects += "".join(self.lights)
        impact = ""
        if beats:
            from .direction import sparks
            from .fight import EVENT

            age, point, _ = duel.at(beats, i)
            impact = sparks(scene, EVENT["bind"] + age, True, np.array(point))
            effects += impact
        header = " ".join(
            map(
                str,
                [
                    i,
                    round(i / 30, 7),
                    5,
                    *eye,
                    *target,
                    height,
                    0,
                    1,
                    len(scene.items) + 1 + len(self.lights) + bool(impact),
                ],
            )
        )
        return (
            lighting.packet(s["lighting"], t)
            + LIGHT[self.loc]
            + " 0\n"
            + header
            + "\n"
            + effects
            + (scene.packet() if scene.items else "")
        )


def impact(t, when, duration, start, contact, rebound=0.0):
    """Sample a strike in world space. Return the tip and signed seconds from contact.

    The approach accelerates to the specified contact point. Hold there, or
    rebound a fraction of the travel. The signed offset also drives FX and sound.
    """
    if duration <= 0 or not 0 <= rebound <= 1:
        raise ValueError("invalid strike duration or rebound")
    age = t - when
    progress = max(0, min(1, 1 + age / duration)) ** 2
    if age > 0:
        progress -= rebound * math.sin(math.pi * min(1, age / duration)) ** 2
    start, contact = np.asarray(start), np.asarray(contact)
    return start + (contact - start) * progress, age


def pickup(t, start, duration, rest, hand):
    """Transfer a loose prop to a tracked hand, with zero blend speed at both ends."""
    if duration <= 0:
        raise ValueError("invalid pickup duration")
    u = max(0, min(1, (t - start) / duration))
    blend = u * u * (3 - 2 * u)
    return np.asarray(rest) * (1 - blend) + np.asarray(hand) * blend
