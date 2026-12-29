"""Stateless poses at an arbitrary time. Shared by sockets, QA and native packets."""

import math
import numpy as np
from scipy.spatial.transform import Rotation
from .timeline import need, label, RIGS
from .assets import seed

# Must match sizeOf in rigs.hpp. Coordinates are Y-up, facing +Z.
SIZES = dict(zip(RIGS, (1, 1.13, 0.75, 1.11, 1.1, 1.15, 1.05, 1.14, 1.04, 0.98, 1.12)))
ZERO = (0.0, 0.0, 0.0)


def rotation(angles):
    x, y, z = angles
    return Rotation.from_euler("YXZ", [y, x, z])


def prepare(p):
    p.cycles = {}
    p.grips = {}
    p.supports = {}
    p.phase = {}
    for name, obj in p.objects.items():
        if obj["type"] != "actor":
            continue
        p.phase[name] = seed(p.p.get("seed", 0), name) / 10000000
        mode = obj.get("locomotion")
        if mode is None:
            continue
        need(
            mode in ("walk", "run") and "step" not in obj,
            name + " requires walk or run without a competing step track",
        )
        # Use a fixed analysis clock across draft, final, and isolated shot renders.
        times = np.arange(math.ceil(p.duration * 60) + 1) / 60
        pos = np.array([p.get(name, "pos", t, ZERO) for t in times])
        size = SIZES[obj["rig"]]
        spans = np.array([size * p.get(name, "scale", t, 1) for t in times])
        need(min(spans) > 0, name + " invalid scale")
        lengths = np.linalg.norm(np.diff(pos[:, [0, 2]], axis=0), axis=1) / spans[:-1]
        if name in p.falls:
            lengths[times[1:] > p.falls[name]["start"]] = 0
        support = 0.355 if mode == "run" else 0.58
        period = (0.46 if mode == "run" else 0.38) / support
        speed = np.convolve(np.pad(lengths * 60, (3, 4), mode="edge"), [1 / 7] * 7, mode="valid")
        weight = np.clip(speed / 0.42, 0, 1)
        p.cycles[name] = (
            times,
            obj.get("stridePhase", 0) + np.r_[0, np.cumsum(lengths / period)],
            weight,
            support,
        )
        if p.p.get("autoSteps", False):
            # Each foot begins support half a cycle after the other.
            cumulative = p.cycles[name][1]
            for j in range(int(2 * cumulative[0]) + 1, int(2 * cumulative[-1]) + 1):
                k = np.searchsorted(cumulative, j / 2)
                at = times[k]
                if (
                    at < p.duration
                    and weight[k] > 0.45
                    and p.get(name, "visible", at, 1) >= 0.5
                    and p.get(name, "sit", at) + p.get(name, "kneel", at) < 0.1
                    and abs(pos[k, 1]) < 0.04
                ):
                    p.p.setdefault("sounds", []).append(dict(type="step", at=float(at), gain=0.78))
        if max(lengths) * 60 / period > 3.8:
            p.flags.append(name + " high cadence or position jump")
        for j in np.where(lengths > 0.004)[0][::6]:
            yaw = p.get(name, "rot", times[j], ZERO)[1]
            move = pos[j + 1] - pos[j]
            if math.cos(yaw) * move[2] + math.sin(yaw) * move[0] < 0.9 * lengths[j] * spans[j]:
                p.flags.append(f"{name} face travel direction at {times[j]:.2f}s")
                break
    for prop, key in p.bindings.items():
        p.grips.setdefault(key, []).append(prop)
    for prop, anchor in p.p.get("secondGrip", {}).items():
        need(prop in p.bindings, prop + " needs a primary grip")
        actor, side = p.bindings[prop]
        other = (actor, "left" if side == "right" else "right")
        need(
            other not in p.grips and other not in p.supports,
            actor + " second hand already occupied",
        )
        if anchor == "nock":
            need(p.objects[prop]["type"] == "frostbow", prop + " nock requires a frostbow")
        else:
            need(
                isinstance(anchor, list) and len(anchor) == 3 and np.isfinite(anchor).all(),
                prop + " needs local [x,y,z] or nock",
            )
        p.supports[other] = (prop, anchor)


def gait(p, n, t):
    if n not in p.cycles:
        return 0.0, 0.0, 0.355, 0.0, 0.0
    times, cycles, weights, support = p.cycles[n]
    phase = float(np.interp(t, times, cycles)) % 1
    w = float(np.interp(t, times, weights))
    w *= 1 - p.get(n, "sit", t) - p.get(n, "kneel", t)
    if n in p.falls and t >= p.falls[n]["start"]:
        w = 0
    a = math.tau * (phase - support / 2)
    run = support < 0.5
    return (
        phase,
        w,
        support,
        -(0.032 if run else 0.016) * w * math.cos(2 * a),
        (0.165 if run else 0.051) * w,
    )


def local(p, n, side, t):
    i = 1 if side == "right" else -1
    phase, w, support, _, _ = gait(p, n, t)
    s = i * math.sin(math.tau * (phase - support / 2))
    rest = np.array([0.338 * i, 0.49, 0.05])
    swing = (
        [0.36 * i, 0.696 + 0.107 * s, 0.14 + 0.259 * s]
        if support < 0.5
        else [0.35 * i, 0.55 + 0.05 * s, 0.05 + 0.19 * s]
    )
    q = np.array(p.get(n, side + "Local", t, rest * (1 - w) + np.array(swing) * w))
    step = p.get(n, "step", t)
    return q + [0, 0.06 * abs(step), 0.22 * i * step]


def socket(p, n, side, t, chain=()):
    from .staging import linked, body

    key = n, side
    need(key not in chain, f"cyclic hand link at {n}.{side} {t:.3f}s")
    target, weight = linked(p, n, side, t, chain + (key,))
    # A link to a secondary grip can reach back through its primary socket.
    if key in p.supports:
        primary = p.bindings[p.supports[key][0]]
        need(primary not in chain, f"cyclic hand link through a prop at {n}.{side}")
    support = support_hand(p, n, side, t, chain + (key,))
    if target is not None:
        need(
            support is None
            and not any(
                p.get(k, "visible", t, 1) >= 0.5 and t <= p.breaks.get(k, p.duration)
                for k in p.grips.get(key, [])
            ),
            f"{n}.{side} occupied during contact at {t:.3f}s",
        )
    if support is not None:
        return support
    if side in p.objects[n]:
        base = np.array(p.get(n, side, t))
    else:
        base = body(p, n, t, local(p, n, side, t))
    if key in p.reaches:
        from .clips import active, wrist
        clip = active(p.reaches[key], t)
        if clip:
            return wrist(p, clip, t, base).tolist()
    return (base if target is None else base * (1 - weight) + target * weight).tolist()


def grip(p, n, side, t):
    if (n, side) in p.reaches:
        from .clips import active
        clip = active(p.reaches[n, side], t)
        if clip and clip["grasp"] <= t < clip["release"]:
            return [1, *p.get(clip["prop"], "rot", t, ZERO)]
    held = [
        k
        for k in p.grips.get((n, side), [])
        if p.get(k, "visible", t, 1) >= 0.5 and t <= p.breaks.get(k, p.duration)
    ]
    if p.hand_carries:
        from bisect import bisect_right
        index = min(len(p.by_cut)-1, bisect_right(p.cut_ends, t))
        prop = p.hand_carries.get((index, n, side))
        if prop and p.get(prop, "visible", t, 1) >= .5:
            held.append(prop)
    need(len(held) <= 1, f"{n}.{side} holds multiple props at {t:.3f}s")
    if support_hand(p, n, side, t) is not None:
        held = [p.supports[n, side][0]]
    if not held:
        return [0, 0, 0, 0]
    return [1, *p.get(held[0], "rot", t, ZERO)]


def speech(cue, t):
    if not cue["start"] <= t * 48000 < cue["end"]:
        return 0.0, 0.0
    # Five triangular weights over 67 ms, independent of render frame rate.
    samples = [cue["shape"](t + i / 60) for i in range(-2, 3)]
    if cue["mode"] == "phonemes" and samples[2][0] == 0:
        # Preserve the instant of lip contact and exact rests through smoothing.
        return 0.0, 0.0
    jaw, rnd = np.average(samples, axis=0, weights=[1, 2, 3, 2, 1])
    if cue["mode"] == "estimated":
        jaw = max(0.0, (jaw - 0.022) / 0.978)
    return min(1.0, jaw), rnd if jaw > 0 else 0.0


def support_hand(p, n, side, t, chain=()):
    """Drive a second hand by a rigid local grip or the animated bowstring."""
    key = (n, side)
    if key not in p.supports:
        return None
    prop, anchor = p.supports[key]
    if t > p.breaks.get(prop, p.duration) or p.get(prop, "visible", t, 1) < 0.5:
        return None
    if anchor == "nock":
        if p.get(prop, "loaded", t, 1) < 0.5:
            return None
        anchor = [-0.32 - 0.34 * p.get(prop, "draw", t), 0, 0]
    offset = rotation(p.get(prop, "rot", t, ZERO)).apply(anchor)
    return (
        np.array(socket(p, *p.bindings[prop], t, chain)) + p.get(prop, "scale", t, 1) * offset
    ).tolist()


def launches(p):
    """One continuous release per bow. Launch origin and tangent follow the nock."""
    used = set()
    for event in p.p.get("flights", []):
        bow = event["bow"]
        name = label(event["id"])
        start, end, speed = event["at"], event["end"], event["speed"]
        need(0 <= start < end <= p.duration and 0 < speed <= 300, "invalid flight")
        need(
            bow not in used
            and name not in p.objects
            and bow in p.bindings
            and p.objects[bow]["type"] == "frostbow"
            and "loaded" not in p.objects[bow],
            name + " requires a unique id and an attached bow without a loaded track",
        )
        used.add(bow)
        need(p.get(bow, "visible", start, 1) >= 0.5, "cannot fire hidden bow")
        r = rotation(p.get(bow, "rot", start, ZERO))
        scale = p.get(bow, "scale", start, 1)
        nock = [-0.32 - 0.34 * p.get(bow, "draw", start), 0, 0]
        origin = np.array(p.get(bow, "pos", start)) + scale * r.apply(nock)
        velocity = r.apply([speed, 0, 0])

        # Bind each closure to this shot's values, including multi-archer scenes.
        def point(t, origin=origin, velocity=velocity, start=start):
            dt = max(0, t - start)
            return (origin + velocity * dt + [0, -4.905 * dt**2, 0]).tolist()

        def angles(t, velocity=velocity, start=start):
            x, y, z = velocity + [0, -9.81 * max(0, t - start), 0]
            return [0, math.atan2(-z, x), math.atan2(y, math.hypot(x, z))]

        p.objects[name] = {"type": "arrow"}
        p.props[name, "pos"] = point
        p.props[name, "rot"] = angles
        p.props[name, "power"] = lambda t, power=p.get(bow, "power", start, 1): [power]
        p.props[name, "scale"] = lambda t, scale=scale: [scale]
        p.props[name, "visible"] = lambda t, a=start, b=end: [int(a <= t < b)]
        p.props[bow, "loaded"] = lambda t, a=start: [int(t < a)]
