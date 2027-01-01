"""Stateless, metre-space rigid pose evaluation. Rendering and QA share the result."""

import json
import math
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation

from .store import digest, need, stable

CONFIG = json.loads(Path(__file__).with_suffix(".json").read_bytes())
LIMIT = CONFIG["limits"]
SIDES = CONFIG["sides"]
X, Y, Z = np.eye(3)
N = np.linalg.norm
MOTIONS = ("idle", "step", "turn", "sit", "block", "reaction")
FACE = {
    "blink": (0, 1),
    "open": (0, 1),
    "round": (0, 1),
    "brow": (-1, 1),
    "gaze": (-1, 1),
}


def dimensions(profile, style):
    need(
        style in ("block", "cinematic") and profile in CONFIG["profiles"], "unknown rig"
    )
    original = CONFIG["profiles"][profile]
    if style == "cinematic":
        return original
    grid = CONFIG["block"]
    u = original["height"] / grid["units"]
    spec = {key: grid[key] * u for key in original if key in grid}
    width = grid["arm_width"][profile] * u
    return dict(
        spec,
        height=original["height"],
        half_width=4 * u + width / 2,
        arm_width=width,
        unit=u,
    )


def unit(v):
    n = N(v)
    need(math.isfinite(n) and n > 1e-8, "zero or nonfinite direction")
    return v / n


def yaw(a):
    return Rotation.from_rotvec(Y * a).as_matrix()


def ease(x):
    x = min(1, max(0, x))
    return x * x * (3 - 2 * x)


def limb(a, b, end, pole, kind):
    """Two-bone IK in local coordinates. Return joint and reconstructed end."""
    length = N(end)
    need(
        abs(a - b) + LIMIT["margin"] <= length <= a + b - LIMIT["margin"],
        "unreachable " + kind + " target",
    )
    axis = end / length
    bend = unit(pole - axis * (axis @ pole))
    along = (a * a - b * b + length * length) / (2 * length)
    joint = along * axis + math.sqrt(max(0, a * a - along * along)) * bend
    tip = joint + b * unit(end - joint)
    validate(a, b, joint, tip, pole, kind)
    return joint, tip


def validate(a, b, joint, tip, pole, kind):
    need(
        abs(N(joint) - a) < 1e-6 and abs(N(tip - joint) - b) < 1e-6,
        kind + " length drift",
    )
    axis = unit(tip)
    need((joint - axis * (axis @ joint)) @ pole > 1e-8, "flipped " + kind)
    angle = math.degrees(math.acos(np.clip(unit(joint) @ unit(tip - joint), -1, 1)))
    need(angle <= LIMIT[kind + "_deg"], kind + " flexion limit")


def contact(pose):
    """Use resolved geometry, independent of the requested end point."""
    p = dimensions(pose["profile"], pose.get("style", "cinematic"))
    j = pose["joints"]
    errors = {"sole": [], "grip": []}
    for side in SIDES:
        ankle = j["ankle." + side]
        if side in pose["plants"]:
            sole = ankle - Y * p["sole"]
            errors["sole"].append(N(sole - pose["plants"][side]))
        if pose["weapon"] is not None:
            wanted = (
                pose["weapon"]["center"]
                + pose["weapon"]["axis"]
                * CONFIG["equipment"]["grip_spacing"]
                * SIDES[side]
                * pose["weapon"]["lead"]
                / 2
            )
            errors["grip"].append(N(j["palm." + side] - wanted))
    for key, values in errors.items():
        need(all(x <= LIMIT["contact"] for x in values), key + " contact drift")
    return errors


def evaluate(
    profile="tall",
    motion="idle",
    phase=0,
    face=None,
    origin=(0, 0, 0),
    heading=0,
    grip=None,
    clip=None,
    platform=(0, 0, 0),
    stance=None,
    style="cinematic",
):
    need(
        profile in CONFIG["profiles"] and motion in MOTIONS + ("walk", "run"),
        "unknown profile or motion",
    )
    need(0 <= phase <= 1 and math.isfinite(heading), "phase must be in [0,1]")
    p = dimensions(profile, style)
    square = style == "block"
    face_spec = CONFIG["block"]["face"] if square else CONFIG["face"]
    straight = (
        square and motion in ("idle", "reaction") and grip is None and clip is None
    )
    scale = p["height"] / 1.88
    t = phase
    sit = math.sin(math.pi * t) ** 2 if motion == "sit" else 0
    cycle = motion in ("walk", "run")
    run = motion == "run"
    step = cycle or motion == "step"
    lead = 1 if profile == "field" else -1
    block = motion == "block" or grip is not None
    need(
        clip is None or (not block and motion == "idle"),
        "clip controls upper body exclusively",
    )
    turn = math.sin(2 * math.pi * t) if motion == "turn" else 0
    raise_blade = (
        ease((t - 0.12) / 0.36) - 0.72 * ease((t - 0.68) / 0.3) if block else 0
    )
    squat = 0.042 * raise_blade + 0.012 * math.sin(math.pi * t) ** 2 if block else 0
    gait = math.sin(4 * math.pi * t)
    feet = {}
    plants = {}
    for side, sign in SIDES.items():
        travel = lift = 0
        if cycle:
            # Two complete cycles. A sole stays fixed during support, then
            # advances smoothly to the next plant. Running adds a flight phase.
            support = 0.37 if run else 0.56
            period = 1.18 if run else 0.79
            phase = 2 * t + (0.5 if sign > 0 else 0)
            progress = (phase % 1 - support) / (1 - support)
            distance = math.floor(phase) + support / 2 - (0.5 if sign > 0 else 0)
            travel = period * (distance + ease(progress))
            lift = (0.17 if run else 0.092) * math.sin(math.pi * max(0, progress)) ** 2
        elif step:
            # Three alternating steps then bring the trailing foot alongside.
            for k in range(4):
                if k % 2 == int(sign > 0):
                    u = ease((4 * t - k - 0.06) / 0.88)
                    travel += (min(k + 1, 3) - max(0, k - 1)) * 0.29 * u
                    lift += 0.094 * math.sin(math.pi * u)
        z = travel + 0.085 * sign if block else travel
        spread = (0 if straight else 0.018) if square else 0.029
        x = sign * (p["stance"] + scale * (spread + 0.055 * block))
        feet[side] = np.array([x, lift * scale, z * scale])
        if lift <= 1e-8:
            plants[side] = feet[side].copy()
    stride = 0.5 * sum(foot[2] for foot in feet.values())
    if cycle:
        stride = 2 * t * period * scale
    sway = 0.04 * gait if step else 0.026 * turn
    drop = (
        0.38 * sit + squat + (0.013 * (1 - math.cos(8 * math.pi * t)) if step else 0)
    ) * scale
    pelvis = np.array(
        [
            sway * scale,
            p["hip"] - drop,
            stride - (0.395 * sit + 0.036 * raise_blade) * scale,
        ]
    )
    hips = yaw(0.22 * turn + (0.09 * gait if step else 0))
    if stance is not None:
        need(block and not step, "paired stance requires a weapon")
        feet = stance["feet"]
        plants = {key: v for key, v in feet.items() if abs(v[1]) < 1e-8}
        pelvis = np.array([0.0, p["hip"] - stance["drop"], stance["advance"]])
        hips = yaw(stance["hip_yaw"])
    # Keep planted soles in floor coordinates. Lower the pelvis to make both
    # legs reachable before asking the knee solver to reject an impossible step.
    for side, sign in SIDES.items():
        h = pelvis + hips[:, 0] * p["stance"] * sign
        ankle = feet[side] + p["sole"] * Y
        if straight:
            continue
        r = p["thigh"] + p["shin"] - 0.006
        d2 = r * r - np.sum((h - ankle)[[0, 2]] ** 2)
        need(d2 > 0, "unreachable stance")
        pelvis[1] = min(pelvis[1], ankle[1] + math.sqrt(d2))
    twist = 0.52 * turn + (-0.13 * gait if step else 0.13 * lead * raise_blade)
    lean = 0.22 * sit + 0.07 * raise_blade + (0.055 if step else 0)
    if run:
        lean = 0.24
    look = (
        0.53 * turn
        + 0.24 * math.sin(2 * math.pi * t) * (motion == "reaction")
        - 0.14 * lead * raise_blade
    )
    if stance is not None:
        lean, twist, look = stance["lean"], stance["twist"], stance["look"]
    need(
        abs(math.degrees(twist)) <= LIMIT["chest_twist_deg"]
        and abs(math.degrees(look)) <= LIMIT["neck_twist_deg"],
        "twist limit",
    )
    chest = hips @ yaw(twist) @ Rotation.from_rotvec(X * lean).as_matrix()
    head = (
        chest
        @ yaw(look)
        @ Rotation.from_rotvec(
            X * (-lean + 0.045 * math.sin(2 * math.pi * t))
        ).as_matrix()
    )
    if stance is not None:
        head = (
            hips
            @ yaw(twist + look)
            @ Rotation.from_rotvec(X * stance["pitch"]).as_matrix()
        )
    mapped = None
    if clip is not None:
        mapped = clip.sample(t)
        chest, head = mapped["chest"], mapped["head"]
    spine = p["shoulder"] - p["hip"]
    lumbar = pelvis + Y * spine * 0.32
    shoulder = lumbar + chest[:, 1] * spine * 0.68
    neck = shoulder + chest[:, 1] * (p["height"] - p["head"] - p["shoulder"])
    j = {
        "pelvis": pelvis,
        "lumbar": lumbar,
        "chest": shoulder - 0.14 * scale * chest[:, 1],
        "neck": neck,
        "head": neck + head[:, 1] * p["head"] * 0.5,
    }
    weapon = None
    if block:
        axis = unit(
            chest
            @ np.array(
                [
                    lead * (0.93 - 0.455 * raise_blade),
                    0.365 + 0.635 * raise_blade,
                    0.685 - 0.55 * raise_blade,
                ]
            )
        )
        center = (
            shoulder
            + chest
            @ np.array(
                [
                    lead * (0.112 + 0.026 * raise_blade),
                    -0.26 + 0.173 * raise_blade,
                    0.393 - 0.012 * raise_blade,
                ]
            )
            * scale
        )
        if grip is not None:
            lead = grip.get("lead", 1)
            need(lead in (-1, 1), "invalid lead hand")
            center = np.asarray(grip["center"], float)
            axis = unit(np.asarray(grip["axis"], float))
            need(
                center.shape == axis.shape == (3,) and np.isfinite(center).all(),
                "invalid grip transform",
            )
        weapon = {"axis": axis, "center": center}
    for side, sign in SIDES.items():
        hip = pelvis + hips[:, 0] * sign * p["stance"]
        pole = hips @ np.array(CONFIG["poles"]["knee"])
        if straight:
            knee, end = -p["thigh"] * Y, -(p["thigh"] + p["shin"]) * Y
        else:
            knee, end = limb(
                p["thigh"], p["shin"], feet[side] + Y * p["sole"] - hip, pole, "knee"
            )
        ankle = hip + end
        clavicle = shoulder + chest[:, 0] * sign * 0.055 * scale
        arm = shoulder + chest[:, 0] * sign * p["half_width"]
        if square and not block and mapped is None:
            # One straight column at rest. Swing from the inset shoulder pivot.
            angle = -2.24 * (feet[side][2] - stride) if step else 1.19 * sit
            direction = chest @ np.array([0.0, -math.cos(angle), math.sin(angle)])
            elbow = arm + direction * p["upper_arm"]
            if run:
                angle += 1.04
                direction = chest @ np.array([0.0, -math.cos(angle), math.sin(angle)])
            wrist = elbow + direction * p["forearm"]
            palm = wrist + direction * p["palm"]
        elif mapped is not None:
            dirs = mapped[side]
            elbow = arm + dirs[0] * p["upper_arm"]
            wrist = elbow + dirs[1] * p["forearm"]
            palm = wrist + dirs[2] * p["palm"]
        else:
            if block:
                target = (
                    center
                    + axis * sign * lead * CONFIG["equipment"]["grip_spacing"] / 2
                )
                # Protract the clavicle within its anatomical travel.
                delta = target - arm
                arm = arm + unit(delta) * min(
                    (0.076 if square else 0.036) * scale,
                    max(
                        0, N(delta) - p["upper_arm"] - p["forearm"] - p["palm"] + 0.015
                    ),
                )
                hand = unit(target - arm)
                target_wrist = target - hand * p["palm"]
            else:
                swing = (feet[side][2] - stride) if step else 0
                angle = -swing * 2.15 + sit * 1.06 + 0.14
                reach = (p["upper_arm"] + p["forearm"]) * (0.956 - 0.19 * sit)
                target_wrist = (
                    arm
                    + chest
                    @ unit(np.array([0.147 * sign, -math.cos(angle), math.sin(angle)]))
                    * reach
                )
                hand = chest @ unit(np.array([0.0, -math.cos(angle), math.sin(angle)]))
            pole = chest @ (np.array(CONFIG["poles"]["elbow"]) * [sign, 1, 1])
            bend, tip = limb(
                p["upper_arm"], p["forearm"], target_wrist - arm, pole, "elbow"
            )
            elbow, wrist = arm + bend, arm + tip
            palm = wrist + hand * p["palm"]
        for label, point in dict(
            hip=hip,
            knee=hip + knee,
            ankle=ankle,
            toe=ankle
            + Z * (2 * p["unit"] if square else 0.146 * scale)
            - Y * p["sole"],
            clavicle=clavicle,
            shoulder=arm,
            elbow=elbow,
            wrist=wrist,
            palm=palm,
            eye=neck + head @ (np.array(face_spec["eye"]) * [sign, 1, 1]) * p["head"],
        ).items():
            j[label + "." + side] = point
    j["mouth"] = neck + head @ np.array(face_spec["mouth"]) * p["head"]
    expr = dict(
        blink=max(0, 1 - abs(t - 0.34) * 30),
        open=0.0,
        round=0.0,
        brow=-0.45 * raise_blade,
        gaze=0.55 * turn,
    )
    if motion == "reaction":
        expr.update(
            gaze=0.66 * math.sin(2 * math.pi * (t + 0.085)),
            brow=0.78 * math.sin(math.pi * t),
            open=math.sin(math.pi * t) ** 2 * (0.65 + 0.33 * math.cos(6 * math.pi * t)),
            round=ease(2 * t),
        )
    expr.update(face or {})
    need(
        all(k in FACE and FACE[k][0] <= v <= FACE[k][1] for k, v in expr.items()),
        "invalid face control",
    )
    basis = yaw(heading)
    origin = np.asarray(origin, float)
    floor = np.asarray(platform, float)
    need(
        origin.shape == floor.shape == (3,) and np.isfinite(origin + floor).all(),
        "invalid root",
    )
    if weapon:
        weapon = {
            "lead": lead,
            "center": origin + floor + basis @ center,
            "axis": basis @ axis,
        }
    pose = dict(
        style=style,
        profile=profile,
        phase=t,
        motion=motion if clip is None else clip.name,
        face=expr,
        joints={k: origin + floor + basis @ v for k, v in j.items()},
        frames=dict(
            hips=basis @ hips, chest=basis @ chest, head=basis @ head, feet=basis
        ),
        weapon=weapon,
        plants={k: origin + floor + basis @ v for k, v in plants.items()},
    )
    contact(pose)
    return pose


def serial(pose):
    return json.loads(json.dumps(pose, default=lambda x: x.tolist(), allow_nan=False))


def check(samples=61, style="cinematic"):
    need(9 <= samples <= 601, "choose 9 to 601 samples")
    results = {}
    for profile in CONFIG["profiles"]:
        p = dimensions(profile, style)
        for motion in MOTIONS:
            errors = {"sole": [], "grip": []}
            planted = {}
            drift = []
            for i in range(samples):
                pose = evaluate(profile, motion, i / (samples - 1), style=style)
                for side in SIDES:
                    if side not in pose["plants"]:
                        planted.pop(side, None)
                        continue
                    actual = pose["joints"]["ankle." + side] - Y * p["sole"]
                    planted.setdefault(side, actual)
                    drift.append(N(actual - planted[side]))
                    need(drift[-1] <= LIMIT["contact"], "stance slip")
                for k, values in contact(pose).items():
                    errors[k].extend(values)
            errors["stance_drift"] = drift
            results[profile + "." + motion] = {
                k: dict(count=len(v), max_m=max(v, default=0.0))
                for k, v in errors.items()
            }
    return dict(
        style=style,
        dimensions={k: dimensions(k, style) for k in CONFIG["profiles"]},
        rig_sha256=digest(stable([CONFIG, style])),
        poses=len(results) * samples,
        contacts=results,
    )
