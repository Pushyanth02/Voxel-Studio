"""A single, seekable 30 Hz clock for staging, contact and sound."""

import json
import math
from pathlib import Path

import numpy as np
from scipy.interpolate import PchipInterpolator

from .rig import CONFIG, SIDES, N, contact, ease, evaluate, dimensions
from .store import need

PLAN = json.loads(Path(__file__).with_suffix(".json").read_text())
EVENT = PLAN["events"]
CUT = PLAN["cuts"]
FPS = PLAN["fps"]
COUNT = PLAN["frames"]
SAMPLES = PLAN["sample_rate"] // FPS
BLADE = CONFIG["equipment"]
THICK = BLADE["blade_depth"]
ROLES = {"guard": ("tall", 1, -1.16), "scout": ("field", -1, 1.393)}
POINT = np.array(PLAN["contact"], float)


def blend(f, a, b):
    return ease((f - a) / (b - a))


def curves(role):
    track = np.array(PLAN["tracks"][role], float)
    sign = ROLES[role][1]
    for row in track:
        if EVENT["bind"] <= row[0] < EVENT["recoil"]:
            x = ROLES[role][2] + sign * (row[1] + row[5])
            row[7] = math.degrees(math.atan2(POINT[1] - row[6], sign * (POINT[0] - x)))
    return PchipInterpolator(track[:, 0], track[:, 1:], extrapolate=False)


TRACKS = {k: curves(k) for k in ROLES}


def performance(f, role, style="cinematic", exchange=None):
    profile, sign, x0 = ROLES[role]
    p = dimensions(profile, style)
    guard = role == "guard"
    advance, drop, lean, twist, reach, height, deg, offset = TRACKS[role](f)
    if exchange:
        point, power = exchange
        ready = blend(f, 176, 190)
        params = TRACKS[role](f) * (1 - ready) + TRACKS[role](140) * ready
        advance, drop, lean, twist, reach, height, deg, offset = params
        wind = blend(f, 140, 150) * (1 - blend(f, 151, 159))
        deg += wind * (point[1] - POINT[1]) * (61 if guard else -36)
        bind = blend(f, 153, 160) * (1 - blend(f, 162, 168))
        goal = math.degrees(math.atan2(point[1] - height, sign * (point[0] - x0) - advance - reach))
        deg += (goal - deg) * bind
    angle = math.radians(deg)
    # Keep the blade flats one thickness apart for the three-frame bind.
    center = [-THICK / 2 - offset, height, advance + reach]
    grip = dict(center=center, axis=[0.0, math.sin(angle), math.cos(angle)], lead=sign)
    if guard:
        foot = 0.152 * blend(f, 143, 154)
        air = 0.064 * math.sin(math.pi * blend(f, 143, 154))
    else:
        u = blend(f, 146, 159)
        back = blend(f, 172, 188)
        foot = 0.457 * u - 0.385 * back
        air = 0.119 * math.sin(math.pi * u) + 0.075 * math.sin(math.pi * back)
    if exchange:
        # Return the lead foot through the air so each beat can chain.
        if guard:
            back = blend(f, 171, 190)
            foot *= 1 - back
            air += 0.068 * math.sin(math.pi * back)
        else:
            foot = 0.457 * (u - back)
    feet = {}
    for side, k in SIDES.items():
        front = k == sign
        feet[side] = np.array(
            [
                k * (p["stance"] + 0.047),
                air if front else 0.0,
                (0.191 + foot if front else -0.235) * (0.78 if style == "block" else 1),
            ]
        )
    inhale = math.sin(f * 0.127 + sign) * 0.007 * (1 - blend(f, 135, 150) + blend(f, 182, 205))
    if exchange:
        inhale = 0
    start = CUT["listener"] if guard else CUT["answer"]
    response = blend(f, start + 2, start + 16)
    release = blend(f, start + 24, start + 42)
    pitch = (0.088 if guard else -0.085) + (
        0.172 * math.sin((f - start) * 0.135) if f > start else 0
    ) * response * (1 - release)
    pitch += 0.12 * blend(f, 166, 171) * (1 - blend(f, 172, 186))
    if exchange:
        shock = power * blend(f, 160, 164) * (1 - blend(f, 164, 177))
        pitch -= shock * (0.19 if guard else 0.13)
    look = -twist * 1.28 - sign * (0.375 + 0.085 * response - 0.115 * release)
    stance = dict(
        feet=feet,
        drop=drop + inhale,
        advance=advance,
        lean=lean,
        twist=twist,
        hip_yaw=0.28 * twist,
        look=look,
        pitch=pitch,
    )
    blink = max(
        max(0, 1 - abs(f - i) / 2.4) for i in ([176, 327] if guard else [132, 168, 247, 301])
    )
    face = dict(
        gaze=sign * (0.78 - 0.45 * response),
        brow=-0.76 + 0.23 * blend(f, 175, 220) + 0.95 * response - 0.44 * release,
        blink=blink,
        open=0.08 * response * (1 - release),
    )
    if exchange:
        face.update(
            blink=max(1 - abs(f - 164) / 2.6, 0), brow=-0.63 + 0.94 * shock, open=0.49 * shock
        )
    pose = evaluate(
        profile,
        style=style,
        phase=(f - 120) / 240,
        origin=(x0, 0, 0),
        heading=sign * math.pi / 2,
        grip=grip,
        stance=stance,
        face=face,
    )
    pose["weapon"]["id"] = PLAN["owners"][role]
    pose["motion"] = "exchange"
    return pose


def stage(f, style="cinematic"):
    need(0 <= f < COUNT, "frame outside pilot")
    if f < CUT["exchange"]:
        if f < 78:
            pose = evaluate(
                "tall",
                "step",
                f / 77,
                style=style,
                origin=(-1.99, 0, -0.33),
                heading=1.17,
                face={"gaze": 0.18, "brow": -0.26},
            )
        else:
            u = (f - 78) / 42
            pose = evaluate(
                "tall",
                "turn",
                u * 0.245,
                style=style,
                origin=(-1.19, 0, 0),
                heading=0.26,
                face={
                    "gaze": 0.68 * blend(f, 78, 89),
                    "brow": -0.6 * blend(f, 86, 109),
                    "blink": max(0, 1 - abs(f - 91) / 2),
                },
            )
        return {"guard": pose}
    return {name: performance(f, name, style) for name in ROLES}


def blade(pose):
    w = pose["weapon"]
    return np.stack([w["center"] + w["axis"] * BLADE[k] for k in ("blade_base", "blade_tip")])


def nearest(a, b):
    """Closest pair on finite 3D segments, including parallel/point cases."""
    u, v = a[1] - a[0], b[1] - b[0]
    w = a[0] - b[0]
    aa, bb, cc, dd, ee = u @ u, u @ v, v @ v, u @ w, v @ w

    def clamp(x):
        return min(1.0, max(0.0, x))

    denom = aa * cc - bb * bb
    s = clamp((bb * ee - cc * dd) / denom) if denom > 1e-15 else 0.0
    t = clamp((bb * s + ee) / cc) if cc > 1e-15 else 0.0
    if aa > 1e-15:
        s = clamp((bb * t - dd) / aa)
    return a[0] + u * s, b[0] + v * t


def distance(a, b):
    p, q = nearest(a, b)
    return N(p - q)


def sweep(before, after, radius=THICK, tolerance=1 / 4096):
    """Earliest possible contact for linearly moving finite capsule axes.
    Bound distance change by the maximum relative endpoint speed. Reject
    provably separated intervals, conservatively flag unresolved grazing hits.
    """
    need(0 < tolerance <= 1 and radius >= 0, "invalid sweep")
    a, b = before
    da, db = after[0] - a, after[1] - b
    speed = max(N(x - y) for x in da for y in db)

    def first(lo, hi):
        mid = (lo + hi) * 0.5
        gap = distance(a + mid * da, b + mid * db) - radius
        if gap > speed * (hi - lo) * 0.5 + 1e-10:
            return None
        if hi - lo <= tolerance:
            return lo
        hit = first(lo, mid)
        return hit if hit is not None else first(mid, hi)

    return first(0.0, 1.0)


def audit(sampler=stage):
    previous = None
    first = None
    spans = []
    hit = []
    bind_error = 0.0
    grip_error = 0.0
    drift = 0.0
    clearance = math.inf
    last_body = {}
    floor = {}
    for f in range(CUT["exchange"], COUNT):
        poses = sampler(f)
        owners = {k: p["weapon"]["id"] for k, p in poses.items()}
        need(
            owners == PLAN["owners"] and len(set(owners.values())) == 2, "weapon ownership changed"
        )
        for role, p in poses.items():
            grip_error = max(grip_error, *contact(p)["grip"])
            for side in SIDES:
                k = (role, side)
                if side in p["plants"]:
                    v = p["plants"][side]
                    drift = max(drift, N(v - floor.setdefault(k, v.copy())))
                else:
                    floor.pop(k, None)
        blades = tuple(blade(poses[k]) for k in ROLES)
        # A broad capsule from pelvis to head guards each non-owner.
        for segment, defender in zip(blades, ("scout", "guard")):
            j = poses[defender]["joints"]
            body = np.stack([j["pelvis"], j["head"]])
            radius = 0.31 + THICK / 2
            pair = (segment, body)
            clearance = min(clearance, distance(*pair) - radius)
            if defender in last_body:
                need(sweep(last_body[defender], pair, radius) is None, "blade near opposing torso")
            last_body[defender] = pair
        a, b = nearest(*blades)
        gap = N(a - b) - THICK
        need(gap >= -1e-6, "blade penetration")
        if gap <= 1e-7:
            hit.append(f)
        if EVENT["bind"] <= f < EVENT["recoil"]:
            bind_error = max(bind_error, abs(gap), N(0.5 * (a + b) - POINT))
        if previous is not None:
            fraction = sweep(previous, blades)
            if fraction is not None:
                spans.append(f - 1)
                if first is None:
                    first = f - 1 + fraction
        previous = blades
    need(hit == list(range(EVENT["bind"], EVENT["recoil"])), "missing or unexpected bind")
    need(spans == list(range(EVENT["bind"] - 1, EVENT["recoil"])), "unexpected swept blade contact")
    need(bind_error <= 0.02 and abs(first - EVENT["bind"]) <= 1, "bad bind point or event time")
    need(drift <= 0.01, "planted foot moved")
    return dict(
        frames_checked=COUNT - CUT["exchange"],
        bind_frames=hit,
        first_possible_contact=first,
        swept_intervals=spans,
        min_sampled_torso_clearance_m=clearance,
        max_bind_error_m=bind_error,
        max_grip_error_m=grip_error,
        max_plant_drift_m=drift,
        owners=PLAN["owners"],
        events={k: dict(frame=v, sample=v * SAMPLES) for k, v in EVENT.items()},
    )
