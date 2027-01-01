"""Sample face visibility against oriented scene solids, independent of seek order."""

import math
import numpy as np

# One choice per shot, in order of increasing intervention. Degrees and metres.
OFFSETS = [
    (0, 0),
    (0, 0.35),
    (-13, 0),
    (13, 0),
    (0, 0.85),
    (-27, 0.28),
    (27, 0.28),
    (-40, 0.5),
    (40, 0.5),
]


def adjust(eye, target, offset):
    angle, lift = offset
    if not angle and not lift:
        return eye
    x, y, z = eye - target
    c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    return target + np.array([x * c + z * s, y + lift, z * c - x * s])


def solids(items):
    return (
        np.array([v[0] for v in items]),
        np.array([v[1] for v in items]) * 0.5,
        np.array([v[3] for v in items]),
    )


def blocked(eye, point, boxes):
    centers, radii, axes = boxes
    if not len(centers):
        return False
    o = np.einsum("ni,nij->nj", eye - centers, axes)
    d = np.einsum("i,nij->nj", point - eye, axes)
    parallel = np.abs(d) < 1e-10
    valid = ~(parallel & (np.abs(o) > radii)).any(axis=1)
    inv = 1 / np.where(parallel, 1, d)
    mid = -o * inv
    half = radii * np.abs(inv)
    near = np.maximum(0.001, np.where(parallel, -np.inf, mid - half).max(axis=1))
    far = np.minimum(0.999, np.where(parallel, np.inf, mid + half).min(axis=1))
    return bool((valid & (near <= far)).any())


def score(eye, target, height, ratio, points, boxes):
    forward = target - eye
    dist = np.linalg.norm(forward)
    forward /= dist
    right = np.cross(forward, [0, 1, 0])
    right /= np.linalg.norm(right)
    up = np.cross(right, forward)
    missed = 0
    for point in points:
        ray = point - eye
        limit = 0.47 * height * (ray @ forward) / dist
        if (
            abs(ray @ right) >= limit * ratio
            or abs(ray @ up) >= limit
            or blocked(eye, point, boxes)
        ):
            missed += 1
    return missed


def choose(stage):
    spec = stage.spec
    last = spec["frames"] - 1
    frames = sorted(
        {round(i * last / 4) for i in range(5)}
        | {b["frame"] for b in spec.get("duel") or []}
    )
    candidates = OFFSETS if spec["visibility"] == "auto" else OFFSETS[:1]
    if any(
        e.get("gesture") or e.get("motion") in ("attack", "equip", "run")
        for e in spec["actors"]
    ):
        frames = sorted(
            set(frames)
            | {round(last * t) for t in (0.125, 0.32, 0.375, 0.56, 0.625, 0.875)}
        )
    scores = [0] * len(candidates)
    issues = [[] for _ in candidates]
    total = 0

    def sample(i, options):
        nonlocal total
        scene, eye, target, height, faces = stage.layout(i, True)
        for start, end, points, normal, name in faces:
            # Include the actor's own equipment but exclude face tiles and
            # head geometry in the immediate neighbourhood of the probes.
            own = [
                item
                for item in scene.items[start:end]
                if (item[0] - points[2]) @ normal > 0.045
            ]
            boxes = solids(
                stage.background + scene.items[:start] + scene.items[end:] + own
            )
            if 0 in options:
                total += len(points)
            for j in options:
                offset = candidates[j]
                camera = adjust(eye, target, offset)
                rear = (camera - points[2]) @ normal <= 0
                misses = (
                    len(points)
                    if rear
                    else score(
                        camera,
                        target,
                        height,
                        stage.ratio,
                        points,
                        boxes,
                    )
                )
                scores[j] += misses
                if misses:
                    issues[j].append(
                        dict(
                            frame=i,
                            actor=name,
                            reason="facing_away" if rear else "blocked_or_cropped",
                        )
                    )

    # A clear camera is already optimal. Only search alternatives after a miss.
    for i in frames:
        sample(i, range(1))
    if scores[0] and len(candidates) > 1:
        for i in frames:
            sample(i, range(1, len(candidates)))
    else:
        scores = scores[:1]
    best = scores.index(min(scores))
    angle, lift = candidates[best]
    return dict(
        frames=frames,
        probes=total,
        issues=issues[best],
        missed_before=scores[0],
        missed_after=scores[best],
        yaw_degrees=angle,
        lift_m=lift,
    )
