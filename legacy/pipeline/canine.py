"""Distance-driven canine poses. The same state drives the renderer and the mouth socket."""
import math
import numpy as np
from .performance import rotation, ZERO
from .timeline import need, color

COLORS = dict(coat="#d97735", bib="#fff0cc", collar="#167678", earColor="#9e4328")


def prepare(p):
    p.dogs = {}
    for name, obj in p.objects.items():
        if obj["type"] != "dog":
            continue
        gait = obj.get("gait", "walk")
        need(gait in ("walk", "trot"), name + " needs walk or trot")
        angles, scale = obj.get("rot", ZERO), obj.get("scale", 1)
        need(type(scale) in (int, float) and scale > 0 and len(angles) == 3
             and angles[0] == angles[2] == 0, name + " needs fixed yaw and scale")
        root = rotation(angles)
        path = np.atleast_2d(obj.get("pos", ZERO))[:, -3:]
        local = root.inv().apply(path - path[0]) / scale
        need(np.abs(local[:, :2]).max() < 1e-6 and (np.diff(local[:, 2]) >= -1e-7).all(),
             name + " needs a level forward path")
        total = max(0., local[-1, 2])
        stride, support, offsets = ((.46, .62, (0, .5, .75, .25)) if gait == "walk"
                                    else (.57, .50, (0, .5, .5, 0)))
        # Whole cycles leave the last stance planted, even for short paths.
        stride = total / max(1, math.ceil(total / stride)) if total else stride
        p.dogs[name] = root, scale, path[0], total, stride, support, offsets


def pose(p, n, t):
    root, scale, start, total, stride, support, offsets = p.dogs[n]
    pos = p.get(n, "pos", t, ZERO)
    d = min(total, max(0., root.inv().apply(pos - start)[2] / scale))
    cycle = d / stride
    taper = min(1., d / .08, (total - d) / .08)
    bob = .005 * math.sin(t * 4) - .011 * taper * math.cos(4 * math.pi * cycle)
    sway = .012 * taper * math.sin(2 * math.pi * cycle)
    feet = []
    for i, shift in enumerate(offsets):
        phase = cycle + shift
        base = (math.floor(phase) - shift + support / 2) * stride
        u = max(0., (phase % 1 - support) / (1 - support))
        a, b = (min(total, max(0., x)) for x in (base, base + stride))
        anchor = a + (b - a) * u*u*(3 - 2*u)
        lift = .085 * taper * math.sin(math.pi * u)**2
        feet.extend([.119 if i % 2 else -.119, lift,
                     (.221 if i < 2 else -.221) + .022 + anchor - d])
    turn = [p.get(n, k, t) for k in ("pitch", "yaw", "tilt")]
    return bob, sway, turn, feet


def payload(p, n, obj, t):
    bob, sway, turn, feet = pose(p, n, t)
    layers = [p.get(n, k, t, v) for k, v in (("wag", .55), ("perk", .8), ("blink", 0))]
    need(all(-1e-9 <= x <= 1 + 1e-9 for x in layers), n + " wag, perk and blink must be in [0,1]")
    return [*[color(obj.get(k, v)) for k, v in COLORS.items()], bob, sway, *(min(1, max(0, x)) for x in layers), *turn, *feet]


def mouth(p, n, t):
    bob, sway, turn, _ = pose(p, n, t)
    root, scale = p.dogs[n][:2]
    bite = [sway, .647 + bob, .347] + rotation(turn).apply([0, -.133, .348])
    return p.get(n, "pos", t, ZERO) + root.apply(scale * bite)
