"""Two views of the same performance, including aspect-specific camera moves."""

import math

import numpy as np

from .fight import COUNT, CUT, EVENT, FPS, POINT, blade, blend, stage
from .parts import Boxes, actor, axis_y
from .store import need

ASPECTS = {"landscape": (16, 9), "square": (1, 1), "portrait": (9, 16)}
ANGLES = ("main", "oblique")


def camera(f, aspect, angle, poses, detailed=False):
    need(aspect in ASPECTS and angle in ANGLES, "unknown camera or aspect")
    vertical = aspect == "portrait"
    alt = angle == "oblique"
    bank = 0.0
    if f < 78:
        u = blend(f, 0, 78)
        x = poses["guard"]["joints"]["pelvis"][0]
        target = [x + (0.205 if vertical else 0.44), 1.005, 0.0]
        dist = 4.45
        az = 0.43 - 0.36 * u + 0.31 * alt
        h = 2.64 - 0.23 * u
        rise = -0.29 + 0.37 * u
    elif f < CUT["exchange"]:
        u = blend(f, 78, 120)
        target = [-1.14, 1.59, 0.0]
        az = 0.91 + 0.31 * alt
        dist = 2.15
        h = (1.28 if vertical else 1.02) - 0.18 * u
        rise = -0.11
    elif f < CUT["answer"]:
        u = blend(f, 120, 224)
        drive = blend(f, 151, 160) - blend(f, 165, 178)
        hit = math.exp(-max(0, f - 160) / 3.0) * math.sin((f - 160) * 1.62) if f >= 160 else 0
        az = 0.35 - 0.19 * u if alt else -0.14 + 0.276 * u
        dist = 5.72
        target = [0.095 - 0.085 * u, 1.104 + 0.015 * drive + 0.026 * hit, 0.0]
        h = {"landscape": 2.96, "portrait": 7.18, "square": 4.05}[aspect]
        h -= drive * {"landscape": 0.395, "portrait": 0.42, "square": 0.21}[aspect]
        h += 0.033 * hit
        if detailed and aspect == "landscape":
            h = 3.24 - 0.18 * drive
            target[1] += 0.165
        if vertical:
            rise = 0.31 - 0.44 * drive
        else:
            rise = -0.28 - 0.22 * drive
        bank = 0.017 * hit
    else:
        guard = f >= CUT["listener"]
        key = "guard" if guard else "scout"
        u = blend(f, 312, 359) if guard else blend(f, 240, 312)
        head = poses[key]["joints"]["head"]
        sign = 1 if guard else -1
        target = [head[0] + sign * (0.06 if vertical else 0.142), head[1] - 0.072, 0.02]
        dist = 2.15
        h = (1.48 if vertical else 1.12) - 0.259 * u
        az = sign * (0.57 + 0.21 * alt + 0.122 * u)
        rise = 0.08 if guard else -0.064
    eye = [target[0] + dist * math.sin(az), target[1] + rise, target[2] + dist * math.cos(az)]
    return eye, target, h, bank


def sparks(scene, f, detailed=False, point=POINT):
    elapsed = f - EVENT["bind"]
    if not 0 <= elapsed < 13:
        return ""
    rng = np.random.default_rng(201)
    for i in range(36):
        a = rng.uniform(0, 2 * math.pi)
        v = rng.uniform(0.62, 2.6) * np.array([math.cos(a), math.sin(a), rng.uniform(-0.35, 0.45)])
        life = rng.uniform(0.125, 0.415)
        t = (elapsed + 1.15) / FPS
        flare = rng.uniform(0.22, 1)
        if t >= life:
            continue
        g = np.array([0, -6.5, 0])
        origin = point + t * v + 0.5 * g * t * t + [0, 0, 0.059]
        scale = 1 - t / life
        scene.box(
            origin,
            [0.018 * scale, 0.024 + 0.105 * scale * flare, 0.018 * scale],
            0xFFCB4A if i % 3 else 0xFF731A,
            axis_y(v + t * g),
            1.5 * scale,
        )
    return "5 %.5f %.5f %.5f 0 0 0 1 16754229 1.65 %.6f\n" % (
        *point,
        (2.15 if detailed else 3.30) * math.exp(-elapsed * 0.52),
    )


def packet(f, aspect="landscape", angle="main", sampler=stage, detailed=False, looks=None):
    poses = sampler(f)
    scene = Boxes()
    for name, p in poses.items():
        if f >= CUT["answer"] and name != ("scout" if f < CUT["listener"] else "guard"):
            continue
        actor(scene, p, (looks or {}).get(name))
        if detailed and p.get("style") != "block":
            from .detail import trim

            trim(scene, p)
    impact = sparks(scene, f, detailed)
    eye, target, h, bank = camera(f, aspect, angle, poses, detailed)
    lighting = "-6 -.73 .49 .63 1.06 .797 .585 .46 .54 .76 .74 1.36 1.59 23 55 83 15 40 65 .067 0\n"
    if detailed:
        lighting = (
            "-6 -.68 .59 .66 .81 .659 .545 .46 .56 .76 .83 1.42 1.79 32 61 91 17 34 64 .108 0\n"
        )
    head = " ".join(
        map(
            str,
            [
                f,
                round(f / FPS, 7),
                5,
                *eye,
                *target,
                h,
                bank,
                1,
                len(scene.items) + 4 + bool(impact),
            ],
        )
    )
    return (
        lighting
        + head
        + "\n"
        + impact
        + (
            "5 -1.87 1.78 -1.75 0 0 0 1 16750652 2.36 1.39\n"
            "5 1.87 1.78 -1.75 0 0 0 1 16750652 2.36 1.39\n"
            "37 0 .25 -3.32 0 0 0 1 9 3.5 1.44 1 235 47 6911167 3.2 1\n"
            "37 0 .25 -1.77 0 0 0 1 8 3.78 .65 1 88 233 5734319 3.6 .74\n"
        )
        + scene.packet()
    )


def margin(f, aspect, angle, poses, detailed=False):
    """Return the smallest normalized frame margin of the important anchors."""
    eye, target, h, bank = camera(f, aspect, angle, poses, detailed)
    eye = np.array(eye)
    forward = np.array(target) - eye
    focal = np.linalg.norm(forward) / h
    forward /= np.linalg.norm(forward)
    right = np.cross(forward, [0, 1, 0])
    right /= np.linalg.norm(right)
    down = np.cross(forward, right)
    axes = np.stack(
        (
            right * math.cos(bank) + down * math.sin(bank),
            down * math.cos(bank) - right * math.sin(bank),
        )
    )
    points = []
    for name, p in poses.items():
        if f >= CUT["answer"] and name != ("scout" if f < CUT["listener"] else "guard"):
            continue
        j = p["joints"]
        for key in ("eye.r", "eye.l", "mouth"):
            points.append(j[key])
        if CUT["exchange"] <= f < CUT["answer"]:
            points.extend(blade(p))
            for side in ("l", "r"):
                points.extend(
                    [
                        j["palm." + side],
                        j["toe." + side],
                        j["toe." + side] - p["frames"]["feet"][:, 2] * 0.25,
                    ]
                )
    delta = np.array(points) - eye
    depth = delta @ forward
    need(np.all(depth > 0), "subject behind camera")
    a, b = ASPECTS[aspect]
    uv = (delta @ axes.T) * [b / a, 1] * focal / depth[:, None]
    return 0.5 - float(np.max(abs(uv)))


def audit_views(sampler=stage, detailed=False):
    cases = [(aspect, angle) for aspect in ASPECTS for angle in ANGLES]
    report = {a + "." + b: {"min_margin": 1.0, "frame": 0} for a, b in cases}
    for f in range(COUNT):
        poses = sampler(f)
        for a, b in cases:
            score = margin(f, a, b, poses, detailed)
            view = report[a + "." + b]
            if score < view["min_margin"]:
                view.update(min_margin=score, frame=f)
    return report
