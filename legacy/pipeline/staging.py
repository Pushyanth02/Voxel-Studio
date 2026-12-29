"""Deterministic action and contact tracks. All clocks use project seconds."""

import math
from functools import partial
import numpy as np
from .timeline import need, label
from .assets import seed
from . import performance as perf

MARKS = (
    "dust brow chin nose scorch crack mouth bruise sleeve temple jaw knee hem tear stain".split()
)
ANCHORS = {
    "chest": (0, 0.79, 0.24),
    "collar": (0, 0.94, 0.24),
    "leftShoulder": (-0.31, 0.93, 0.19),
    "rightShoulder": (0.31, 0.93, 0.19),
    "upperBack": (0, 0.92, -0.23),
    "neck": (0, 1.04, -0.18),
}
SIDES = ("left", "right")


def norm(t):
    return max(0.0, min(1.0, t))


def ease(t):
    x = norm(t)
    return x * x * (3 - 2 * x)


def fields(obj, allowed):
    need(isinstance(obj, dict), "expected event object")
    extra = set(obj) - set(allowed.split())
    need(not extra, "unknown staging fields " + str(sorted(extra)))


def point(v):
    need(
        isinstance(v, list)
        and len(v) == 3
        and all(type(x) in (int, float) and math.isfinite(x) for x in v),
        "expected finite xyz",
    )
    return np.array(v, dtype=float)


def event(p, actor, at, desc):
    need(
        actor in p.objects and p.objects[actor]["type"] == "actor", str(actor) + " is not an actor"
    )
    need(0 <= at < p.duration, desc + " outside cut")
    p.actions.append((at, actor, desc))


def prepare(p):
    p.actions, p.wear, p.links, p.falls = [], {}, {}, {}
    for name, obj in list(p.objects.items()):
        if obj["type"] != "actor":
            continue
        phase = obj.get("stridePhase", 0)
        need(isinstance(phase, (int, float)) and 0 <= phase < 1, name + " invalid stridePhase")
        for item in obj.get("wear", []):
            fields(item, "id at until marks side strength ramp")
            key = label(item["id"])
            at, end = item["at"], item.get("until", p.duration)
            duration = item.get("ramp", 0)
            strength = item.get("strength", 1)
            marks = item["marks"]
            event(p, name, at, "wear " + key)
            need(
                at < end <= p.duration and 0 <= duration <= end - at and 0 < strength <= 1,
                name + " bad wear interval or intensity",
            )
            need(
                isinstance(marks, list)
                and marks
                and all(m in MARKS for m in marks)
                and len(set(marks)) == len(marks),
                name + " unknown or duplicate mark",
            )
            layers = p.wear.setdefault(name, {})
            need(key not in layers, name + " duplicate wear id")
            k = seed(p.p.get("seed", 0), name + "/" + key)
            side = item.get("side", SIDES[k % 2])
            need(side in SIDES, name + " invalid wear side")
            layers[key] = (
                at,
                end,
                duration,
                strength,
                [MARKS.index(m) for m in marks],
                1 if side == "right" else -1,
                k,
            )
        need(
            sum(len(row[4]) for row in p.wear.get(name, {}).values()) <= 64,
            name + " too many marks",
        )
    for f in p.p.get("knockbacks", []):
        fields(f, "actor start hit settle height distance pitch recoil dust brace")
        name, a, b, c = f["actor"], f["start"], f["hit"], f["settle"]
        event(p, name, a, "launch")
        event(p, name, b, "wall impact")
        event(p, name, c, "ground lock")
        obj = p.objects[name]
        need(
            name not in p.falls and not {"sit", "kneel", "step"} & obj.keys(),
            name + " knockback owns sit, step and kneel",
        )
        height, distance = f.get("height", 0.45), f["distance"]
        pitch, recoil = f.get("pitch", 30), f.get("recoil", 0.1)
        need(
            a < b < b + recoil < c
            and 0.03 <= recoil <= 0.25
            and 0 < distance <= 100
            and 0 < height <= 10
            and 0 < pitch <= 50,
            name + " invalid knockback",
        )
        brace = f.get("brace")
        need(brace is None or brace in SIDES, name + " invalid brace")
        pos = p.props.get((name, "pos"), lambda t: [0, 0, 0])
        rot = p.props.get((name, "rot"), lambda t: [0, 0, 0])
        scale = p.props.get((name, "scale"), lambda t: [1])
        lean = p.props.get((name, "lean"), lambda t: [0])
        origin = np.array(pos(a), float)
        angles = rot(a)
        need(
            abs(angles[0]) + abs(angles[2]) < 1e-6 and scale(a)[0] > 0,
            name + " needs upright root",
        )
        forward = np.array([math.sin(angles[1]), 0, math.cos(angles[1])])
        p.falls[name] = f
        params = (
            a,
            b,
            c,
            height,
            distance,
            math.radians(pitch),
            recoil,
            origin,
            forward,
            lean(a)[0],
        )
        for key, base in [("pos", pos), ("lean", lean), ("sit", lambda t: [0])]:
            p.props[name, key] = partial(fall, key, base, params)
        p.props[name, "rot"] = lambda t, r=rot, start=a: r(min(t, start))
        p.props[name, "scale"] = lambda t, s=scale, start=a: s(min(t, start))
        need(type(f.get("dust", True)) is bool, "dust must be boolean")
        if f.get("dust", True):
            key = label("puff_" + name)
            need(key not in p.objects, "reserved effect name " + key)
            center = (
                origin - distance * forward + [0, 0.82 * scale(a)[0] * perf.SIZES[obj["rig"]], 0]
            )
            p.objects[key] = dict(type="residue", style=2, color="#918376", at=b, life=0.52)
            p.props[key, "pos"] = lambda t, x=center.tolist(): x
    for item in p.p.get("handLinks", []):
        fields(item, "actor hand target anchor offset start end blendIn blendOut")
        n, side, target, anchor = (item[k] for k in ("actor", "hand", "target", "anchor"))
        a, b = item["start"], item["end"]
        enter, leave = item.get("blendIn", 0.1), item.get("blendOut", 0.1)
        event(p, n, a, "reach " + target + " " + anchor)
        need(
            target in p.objects
            and p.objects[target]["type"] == "actor"
            and n != target
            and side in SIDES
            and anchor in (*ANCHORS, "leftWrist", "rightWrist", "torso"),
            n + " bad hand link",
        )
        need(
            a < b <= p.duration and min(enter, leave) >= 0 and enter + leave < b - a,
            n + " invalid hand link interval",
        )
        point(item.get("offset", [0, 0, 0]))
        key = n, side
        links = p.links.setdefault(key, [])
        need(all(b <= x["start"] or a >= x["end"] for x in links), n + " overlapping hand links")
        links.append(item)
        event(p, n, (a + enter + b - leave) / 2, "hold " + target + " " + anchor)
        if b < p.duration:
            event(p, n, b, "release " + side)


def fall(key, base, params, t):
    a, b, c, h, d, pitch, recoil, origin, forward, lean = params
    if t < a:
        return base(t)
    q = norm((t - a) / (b - a))
    impact = norm((t - b) / recoil)
    drop = norm((t - b - recoil) / (c - b - recoil))
    pulse = 4 * impact * (1 - impact)
    if key == "pos":
        return (origin - forward * (d * q) + [0, 4 * h * q * (1 - q), 0]).tolist()
    if key == "sit":
        return [0.105 * pulse + drop * drop]
    return [
        lean * (1 - ease(q * 5))
        - pitch * ease(q * 5)
        + 0.14 * pulse
        + (pitch - 0.11) * ease(impact)
    ]


def layers(p, n, t):
    data = []
    for a, b, ramp, s, marks, sign, k in p.wear.get(n, {}).values():
        if a <= t < b:
            strength = s * (ease((t - a) / ramp) if ramp else 1)
            if strength > 0:
                for code in marks:
                    data.extend([code, sign, k, strength])
    return [len(data) // 4, *data]


def frame(p, n, t):
    """Same pivot order as human() in engine/rigs.hpp."""
    role = p.objects[n]["rig"]
    size = perf.SIZES[role] * p.get(n, "scale", t, 1)
    _, _, _, nod, lean = perf.gait(p, n, t)
    sit, kneel = p.get(n, "sit", t), p.get(n, "kneel", t)
    bob = 0.008 * math.sin(t * 3.7 + perf.RIGS.index(role)) * (1 - sit) + nod
    root = perf.rotation(p.get(n, "rot", t, perf.ZERO))
    bend = perf.rotation([p.get(n, "lean", t) + lean, p.get(n, "twist", t), 0])
    pivot = np.array(p.get(n, "pos", t, perf.ZERO)) + root.apply(
        [0, size * (0.52 + bob - 0.355 * sit - 0.19 * kneel), 0]
    )
    return pivot, root * bend, size


def body(p, n, t, v):
    pivot, r, size = frame(p, n, t)
    return pivot + r.apply((np.array(v) - [0, 0.52, 0]) * size)


def anchor_position(p, item, t, chain):
    n, anchor = item["target"], item["anchor"]
    offset = point(item.get("offset", [0, 0, 0]))
    if anchor.endswith("Wrist"):
        side = anchor[:-5]
        hand = np.array(perf.socket(p, n, side, t, chain))
        pivot, r, size = frame(p, n, t)
        i = 1 if side == "right" else -1
        a = np.array([0.309 * i, 0.925, 0.005])
        q = r.inv().apply(hand - pivot) / size + [0, 0.52, 0]
        axis = q - a
        length = np.linalg.norm(axis)
        axis /= max(1e-6, length)
        out = np.array([0.43 * i, -1, -0.6])
        out -= axis * (axis @ out)
        elbow = (a + q) * 0.5 + out / max(1e-6, np.linalg.norm(out)) * math.sqrt(
            max(0, 0.059 - length**2 / 4)
        )
        return hand + r.apply(((elbow - q) * 0.41 + offset) * size)
    return body(p, n, t, offset + ANCHORS.get(anchor, perf.ZERO))


def linked(p, n, side, t, chain):
    f = p.falls.get(n)
    if f and side == f.get("brace") and t >= f["hit"]:
        s = perf.SIZES[p.objects[n]["rig"]] * p.get(n, "scale", t, 1)
        sign = 1 if side == "right" else -1
        target = np.array(p.get(n, "pos", t)) + perf.rotation(p.get(n, "rot", t)).apply(
            np.array([0.343 * sign, 0.082 + 0.355 * (1 - p.get(n, "sit", t)), -0.034]) * s
        )
        return target, ease((t - f["hit"]) / (f["settle"] - f["hit"]))
    for item in p.links.get((n, side), []):
        a, b = item["start"], item["end"]
        if a <= t < b:
            enter, leave = item.get("blendIn", 0.1), item.get("blendOut", 0.1)
            w = min(ease((t - a) / enter) if enter else 1, ease((b - t) / leave) if leave else 1)
            if w:
                need(
                    p.get(item["target"], "visible", t, 1) >= 0.5,
                    f"{n} missing hand link target at {t:.3f}s",
                )
                return anchor_position(p, item, t, chain), w
    return None, 0


def check(p):
    for key, links in p.links.items():
        n, side = key
        need(p.falls.get(n, {}).get("brace") != side, n + " brace conflicts with hand link")
        for item in links:
            a, b = item["start"], item["end"]
            mid = (a + item.get("blendIn", 0.1) + b - item.get("blendOut", 0.1)) / 2
            perf.socket(p, n, side, mid)
    # Check reach before rendering. The native worker also checks exposure subsamples.
    for n, side in sorted(
        set(p.links) | {(n, f["brace"]) for n, f in p.falls.items() if f.get("brace")}
    ):
        peak = 0.0
        for i in range(p.frames):
            t = i / p.fps
            if p.get(n, "visible", t, 1) < 0.5:
                continue
            if not any(x["start"] <= t < x["end"] for x in p.links.get((n, side), ())) and not (
                p.falls.get(n, {}).get("brace") == side and t >= p.falls[n]["hit"]
            ):
                continue
            size = perf.SIZES[p.objects[n]["rig"]] * p.get(n, "scale", t, 1)
            need(size > 0, n + " invalid scale")
            a = body(p, n, t, [0.309 if side == "right" else -0.309, 0.925, 0.005])
            d = np.linalg.norm(a - perf.socket(p, n, side, t)) / size
            need(
                d <= 0.492,
                f"{n}.{side} unreachable hand at {t:.3f}s ({d:.4f} > 0.492), move the shoulder or adjust offset",
            )
            peak = max(peak, float(d))
        p.metrics[f"{n}.{side}.maxReach"] = round(peak, 6)
    for at, n, desc in sorted(p.actions):
        i = min(p.frames - 1, math.ceil(at * p.fps - 1e-8))
        shot = next(sh for sh in p.shots if sh[1] <= i < sh[2])
        p.evidence.append(
            dict(
                shot=shot[0],
                frame=i,
                object=n,
                channel="staging",
                value=at,
                fact={"action": n + " " + desc},
            )
        )
