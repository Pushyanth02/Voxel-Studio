"""Original rigid costume pieces. Box packets in the 5.0 CPU worker's YXZ format."""

import math
import warnings

import numpy as np
from scipy.spatial.transform import Rotation

from .rig import CONFIG, N, X, Y, Z, unit

I = np.eye(3)
GOLD = 0xEDAC4C
RUST = 0x995124
INK = 0x171526
LEATHER = 0x542D2A
RED = 0xE73515
WHITE = 0xFFF2CD


def axis_y(y, front=Z):
    y = unit(y)
    if abs(y @ front) > 0.985:
        front = X if abs(y @ X) < 0.97 else Z
    x = unit(np.cross(y, front))
    return np.column_stack((x, y, np.cross(x, y)))


MATERIALS = ("default", "metal", "wood", "skin", "cloth", "water")


class Boxes:
    def __init__(self):
        self.items = []
        self.materials = {}

    def box(self, pos, size, color, frame=I, glow=0, *, material=None):
        if material is not None:
            self.materials[len(self.items)] = MATERIALS.index(material)
        self.items.append((np.asarray(pos), size, color, frame, glow))

    def local(self, pos, frame, scale=1, *, material=None):
        def add(x, y, z, w, h, d, color, g=0):
            self.box(
                pos + frame @ np.array([x, y, z]) * scale,
                (w * scale, h * scale, d * scale),
                color,
                frame,
                g,
                material=material,
            )

        return add

    def packet(self):
        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", "Gimbal lock detected")
            rot = Rotation.from_matrix(np.array([i[3] for i in self.items])).as_euler(
                "YXZ"
            )
        return "".join(
            (f"-9 {self.materials[i]} " if i in self.materials else "")
            + "4 %.6f %.6f %.6f %.7f %.7f %.7f 1 %.6f %.6f %.6f %d %.3f\n"
            % (*pos, r[1], r[0], r[2], *size, color, glow)
            for i, ((pos, size, color, _, glow), r) in enumerate(zip(self.items, rot))
        )


def actor(scene, pose, look=None):
    if pose.get("style") == "block":
        from .block import draw

        draw(scene, pose, look)
        weapon(scene, pose)
        return
    if look is not None:
        raise ValueError("wardrobes require block style")
    j, f = pose["joints"], pose["frames"]
    p = CONFIG["profiles"][pose["profile"]]
    tall = pose["profile"] == "tall"
    s = p["height"] / 1.88
    coat, trim, skin, scarf = (
        (0x135056, 0x0A3039, 0x995138, 0xEFD5A6)
        if tall
        else (0x205CC9, 0x192D7B, 0xECA470, RED)
    )
    pant = 0x282539 if tall else 0x332742
    bright = 0xFFC967 if tall else 0x598FFF
    hair = 0x1C1722
    add = scene.local(j["chest"], f["chest"], s)
    add(0, -0.068, 0, 0.419, 0.456, 0.235, coat)
    add(0, 0.025, 0, 0.463, 0.23, 0.247, coat)
    add(0, -0.052, 0.119, 0.118, 0.38, 0.024, trim if tall else 0xECD6B7)
    for k in (-1, 1):
        add(k * 0.081, -0.051, 0.137, 0.023, 0.374, 0.018, GOLD if tall else bright)
        add(k * 0.19, -0.066, 0.118, 0.027, 0.32, 0.014, trim)
        for m in range(3):
            add(k * 0.044, 0.013 - m * 0.071, 0.139, 0.022, 0.024, 0.015, GOLD)
    # Split coat tails and belt ride the pelvis, never the foot pivots.
    belt = scene.local(j["pelvis"], f["hips"], s)
    belt(0, 0.065, 0, 0.396, 0.22, 0.23, pant)
    belt(0, 0.124, 0, 0.458, 0.095, 0.286, LEATHER)
    belt(0, 0.124, 0.15, 0.116, 0.084, 0.035, GOLD)
    belt(0, 0.124, 0.171, 0.076, 0.049, 0.015, LEATHER)
    for k in (-1, 1):
        belt(k * 0.19, 0.086, 0.145, 0.1, 0.117, 0.062, 0x80412B)
        belt(k * 0.19, 0.11, 0.18, 0.108, 0.055, 0.018, 0xAD6242)
        belt(k * 0.19, 0.1, 0.194, 0.023, 0.025, 0.015, GOLD)
        if tall:
            for a in range(4):
                belt(
                    k * (0.154 + 0.016 * a),
                    -0.015 - a * 0.115,
                    -0.137 - 0.034 * a,
                    0.188,
                    0.126,
                    0.068,
                    trim,
                )
                belt(
                    k * (0.23 + 0.016 * a),
                    -0.015 - a * 0.115,
                    -0.10 - 0.034 * a,
                    0.024,
                    0.126,
                    0.022,
                    GOLD,
                )
    add(0, 0.151, 0, 0.376, 0.093, 0.329, scarf)
    add(0.043, 0.106, 0.032, 0.343, 0.064, 0.315, scarf)
    if tall:
        add(-0.139, -0.049, 0.168, 0.081, 0.315, 0.051, scarf)
        for a in range(3):
            add(-0.166 + a * 0.028, -0.221, 0.17, 0.019, 0.046, 0.035, scarf)
        add(0.142, 0.028, 0.155, 0.082, 0.085, 0.024, GOLD)
        add(0.142, 0.028, 0.17, 0.043, 0.045, 0.012, WHITE)
        for d in range(8):
            add(
                0.142 + 0.052 * math.cos(d * math.pi / 4),
                0.028 + 0.052 * math.sin(d * math.pi / 4),
                0.171,
                0.014,
                0.014,
                0.013,
                GOLD,
            )
    else:
        for a in range(9):
            add(
                0.138 + a * 0.037,
                0.146 + 0.028 * math.sin(a * 0.62 + pose["phase"] * 7),
                -0.156 - a * 0.056,
                0.078,
                0.081,
                0.075,
                scarf,
            )
    # Head local units are fractions of the measured skull height.
    head = scene.local(j["neck"], f["head"], p["head"])
    head(0, 0.548, 0, 1.032, 0.904, 0.922, skin)
    head(0, 0.158, 0.039, 0.888, 0.316, 0.826, skin)
    head(0, 0.368, 0.475, 0.108, 0.132, 0.096, 0x925136 if tall else 0xD28B5D)
    head(0, 0.893, -0.058, 1.104, 0.294, 1.022, hair)
    head(0, 0.525, -0.415, 1.07, 0.785, 0.243, hair)
    for k in (-1, 1):
        head(k * 0.541, 0.375, 0.016, 0.1, 0.225, 0.164, skin)
        head(k * 0.477, 0.684, 0.008, 0.134, 0.378, 0.85, hair)
        if tall:
            head(k * 0.4, 0.157, 0.401, 0.116, 0.217, 0.121, 0x321F22)
            head(k * 0.4, 0.182, 0.233, 0.124, 0.179, 0.348, 0x321F22)
        else:
            head(k * 0.466, 0.535, 0.399, 0.137, 0.404, 0.147, hair)
    for row in range(3):
        for col in range(-3, 4):
            h = ((col * 19 + row * 13) % 5) * 0.021
            head(
                col * 0.147,
                1.037 + h,
                -0.311 + 0.294 * row,
                0.164,
                0.18,
                0.326,
                (hair, 0x292132, 0x241B29)[(row + col) % 3],
            )
    if tall:
        head(0, 0.038, 0.393, 0.818, 0.113, 0.145, 0x341D20)
        for k in range(-3, 4):
            head(
                k * 0.144,
                0.853 + (k % 3) * 0.038,
                0.408,
                0.148,
                0.192,
                0.17,
                hair if k % 2 else 0x302331,
            )
    else:
        for a in range(6):
            head(0.127 + 0.065 * a, 0.975 - 0.048 * a, 0.483, 0.155, 0.213, 0.157, hair)
        head(0.15, 1.155, -0.424, 0.389, 0.315, 0.372, RED)
        for a in range(6):
            head(
                0.151 + 0.046 * a,
                1.325 - 0.024 * a * a,
                -0.541 - 0.119 * a,
                0.384 - 0.027 * a,
                0.267,
                0.236,
                hair,
            )
    face = pose["face"]
    for k, side in [(-1, "r"), (1, "l")]:
        eye = scene.local(j["eye." + side], f["head"], p["head"])
        h = 1 - face["blink"]
        eye(0, 0, 0.006, 0.218, 0.153 * h + 0.018, 0.021, WHITE if h > 0.14 else INK)
        if h > 0.14:
            x = 0.041 * face["gaze"] - 0.017 * k
            eye(x, 0, 0.023, 0.117, 0.159 * h, 0.024, 0x643721)
            eye(x, 0.012, 0.039, 0.075, 0.125 * h, 0.011, INK)
            eye(x - 0.024, 0.044 * h, 0.051, 0.034, 0.033 * h, 0.015, 0xFFFFFF)
        for a in range(3):
            eye(
                k * (a - 1) * 0.083,
                0.144 + face["brow"] * (0.086 - 0.048 * a),
                0.043,
                0.092,
                0.053,
                0.042,
                INK,
            )
    mouth = scene.local(j["mouth"], f["head"], p["head"])
    if "teeth" in face:
        jaw = face["open"]
        width = 0.275 + 0.055 * face["cheek"] - 0.143 * face["round"]
        height = 0.026 + 0.129 * jaw
        mouth(0, -0.022 * jaw, 0.011, width, height, 0.019, 0x3D1923)
        if jaw > 0.08 and face["teeth"] > 0.04:
            tooth = min(0.032 * face["teeth"], height * 0.52)
            mouth(
                0,
                height * 0.42 - 0.022 * jaw - tooth / 2,
                0.024,
                width * 0.83,
                tooth,
                0.011,
                0xFFECCD,
            )
        if jaw > 0.32:
            mouth(
                0,
                -0.022 * jaw - height * 0.29,
                0.023,
                width * 0.62,
                0.033 * jaw,
                0.011,
                0xDC6562,
            )
    else:
        mouth(
            0,
            0,
            0.01,
            0.263 - 0.108 * face["round"],
            0.029 + 0.107 * face["open"],
            0.017,
            0x4E2527,
        )
        if face["open"] > 0.3:
            mouth(0, -0.037, 0.022, 0.128, 0.032 * face["open"], 0.01, 0xDF7772)

    for side in ("r", "l"):

        def point(k):
            return j[k + "." + side]

        for bone, start, end, col in (
            ("thigh", "hip", "knee", pant),
            ("shin", "knee", "ankle", pant),
            ("upper_arm", "shoulder", "elbow", coat),
            ("forearm", "elbow", "wrist", LEATHER if tall else skin),
        ):
            a, b = point(start), point(end)
            length = N(b - a) / s
            frame = axis_y(
                a - b, f["chest" if bone in ("upper_arm", "forearm") else "feet"][:, 2]
            )
            part = scene.local((a + b) / 2, frame, s)
            w = 2 * CONFIG["clearance_radii"][bone]
            part(0, 0, 0, w, length + 0.035, w, col)
            if bone == "shin":
                part(0, -0.051, 0, 0.17, 0.314, 0.187, LEATHER)
                for y in (0.077, -0.138):
                    part(0, y, 0, 0.188, 0.043, 0.197, 0x934328)
                    part(0.043, y, 0.107, 0.039, 0.03, 0.015, GOLD)
                part(0, length * 0.5, 0.023, 0.166, 0.137, 0.151, 0x3C3346)
            if bone == "upper_arm":
                for m in range(3):
                    part(
                        0,
                        length * 0.48 - 0.053 * m,
                        0,
                        0.215 - 0.011 * m,
                        0.055,
                        0.232 - 0.012 * m,
                        (GOLD, RUST, 0xD28732)[m] if tall else (bright, coat, trim)[m],
                    )
                part(
                    0,
                    -length * 0.42,
                    0,
                    0.156,
                    0.043,
                    0.154,
                    trim if tall else 0xE9E1D2,
                )
            if bone == "forearm":
                part(0, -0.016, 0, 0.135, 0.15, 0.137, 0x995321 if tall else skin)
                for y in (0.054, -0.092):
                    part(0, y, 0, 0.145, 0.039, 0.146, GOLD if tall else LEATHER)
                part(0, length * 0.49, 0, 0.129, 0.118, 0.136, trim if tall else skin)
        boot = scene.local(point("ankle") - Y * p["sole"], f["feet"], s)
        boot(0, 0.026, 0.046, 0.184, 0.052, 0.318, 0x261C24)
        boot(0, 0.089, 0.035, 0.179, 0.081, 0.29, LEATHER)
        boot(0, 0.127, -0.024, 0.166, 0.095, 0.174, LEATHER)
        hand = scene.local(
            point("palm"),
            axis_y(pose["weapon"]["axis"]) if pose["weapon"] else f["chest"],
            s,
        )
        hand(0, 0, 0, 0.135, 0.132, 0.14, LEATHER)
        for a in (-1, 0, 1):
            hand(0, a * 0.041, 0.061, 0.115, 0.034, 0.042, 0x874329 if tall else skin)
    weapon(scene, pose)


def weapon(scene, pose):
    if pose["weapon"]:
        w = pose["weapon"]
        blade = scene.local(w["center"], axis_y(w["axis"]))
        tip, base = CONFIG["equipment"]["blade_tip"], CONFIG["equipment"]["blade_base"]
        blade(0, 0, 0, 0.043, 0.36, 0.044, LEATHER)
        blade(0, -0.183, 0, 0.072, 0.061, 0.069, GOLD)
        blade(0, base, 0, 0.303, 0.042, 0.082, GOLD)
        blade(0, base, 0.041, 0.066, 0.062, 0.02, 0x42CADA, 0.24)
        blade(
            0,
            (tip + base) / 2,
            0,
            0.063,
            tip - base,
            CONFIG["equipment"]["blade_depth"],
            0xC3DDFA,
        )
        blade(-0.023, (tip + base) / 2, 0.018, 0.015, tip - base, 0.004, 0xF6F8FD, 0.18)
        blade(0.019, (tip + base) / 2, 0.018, 0.023, tip - base, 0.004, 0x6886AA)


def station(clock_height=2.117, midnight=False):
    stage = Boxes()
    add = stage.local(np.zeros(3), I)
    for x in range(-10, 11):
        for z in range(-9, 7):
            add(
                0.57 * x,
                -0.068,
                z * 0.58,
                0.564,
                0.136,
                0.575,
                (0x314054, 0x42546A, 0x35475D)[(x * x + z) % 3],
            )
    for z in (-0.92, 1.28):
        for offset in (0, 0.059):
            add(0, 0.001, z + offset, 11, 0.004, 0.024, 0xDAA25A)
    for b in range(-18, 19):
        height = 1.48 + (((b + 10) * 17) % 23) * 0.077
        x = b * 0.514
        add(x, height * 0.5, -5.82, 0.48, height, 0.39, 0x172E40)
        add(x, height + 0.087, -5.82, 0.263, 0.177, 0.22, 0x132838)
        for w in range(2):
            for l in range(6):
                if (b + 3 * w + 5 * l) % 7 < 3 and 1.28 + l * 0.29 < height:
                    add(
                        x + (w - 0.5) * 0.156,
                        1.28 + l * 0.285,
                        -5.612,
                        0.066,
                        0.121,
                        0.012,
                        0xF6A542,
                        0.38,
                    )
    for x in range(-7, 8):
        add(x * 0.7, 0.62, -3.52, 0.684, 1.55, 0.085, 0x244F67)
        add(x * 0.7, 1.994, -3.49, 0.048, 1.49, 0.064, 0x183144)
        add(x * 0.7, 0.83, -3.41, 0.592, 1.011, 0.063, 0x1C4159)
        add(x * 0.7, 0.836, -3.37, 0.525, 0.91, 0.03, 0x275770)
    for y in (0.12, 1.415, 2.71):
        add(0, y, -3.295, 12, 0.067, 0.175, RUST)
        add(0, y + 0.037, -3.216, 12, 0.017, 0.019, GOLD)
    for x in (-4.2, -2.1, 0, 2.1, 4.2):
        if not x and clock_height > 2.5:
            continue
        add(x, 1.68, -2.32, 0.194, 3.42, 0.24, 0x152F41)
        add(x, 1.68, -2.18, 0.091, 3.42, 0.084, 0x2C4C5F)
        for y in (0.18, 0.35, 2.21, 2.69):
            add(x, y, -2.32, 0.29, 0.093, 0.31, 0x89613F)
            add(x, y + 0.055, -2.32, 0.277, 0.031, 0.303, 0xF4B45C)
        if x:
            add(x, 1.842, -2.037, 0.21, 0.397, 0.151, 0xFFA14F, 0.85)
            add(x, 1.842, -1.956, 0.115, 0.314, 0.024, 0xFFE5A2, 1.25)
            for y in (1.628, 2.055):
                add(x, y, -2.026, 0.278, 0.062, 0.218, 0xA85A2B)
    for x in (-2.08, 2.08):
        for k in range(4):
            add(x, 0.547, -1.55 + 0.082 * k, 1.43, 0.073, 0.078, 0x835043)
        for j in (-1, 1):
            add(x + j * 0.508, 0.254, -1.423, 0.089, 0.512, 0.204, 0x182539)
    for k in range(36):
        ang = k * math.pi / 18
        for r, c, d in (
            (0.468, 0x263649, 0.115),
            (0.409, GOLD, 0.061),
            (0.36, 0xC18F47, 0.07),
        ):
            add(
                r * math.cos(ang),
                clock_height + r * math.sin(ang),
                -2.026 + ((0.468 - r) * 0.16 if midnight else 0),
                d,
                d,
                0.14,
                c,
                0.18,
            )
    add(0, clock_height, -2.02, 0.64, 0.64, 0.11, 0xDB8938, 0.21)
    for k in range(12):
        ang = k * math.pi / 6
        add(
            0.31 * math.cos(ang),
            clock_height + 0.31 * math.sin(ang),
            -1.921,
            0.034,
            0.034,
            0.031,
            INK,
        )
    hands = (([0.53, 0.92, 0], 0.27), ([-0.85, 0.51, 0], 0.19))
    if midnight:
        hands = (([0, 1, 0], 0.278), ([0, 1, 0], 0.193))
        add(0, clock_height + 0.09, -1.898, 0.056, 0.18, 0.036, INK)
    for v, l in hands:
        stage.box(
            [0, clock_height, -1.903] + unit(np.array(v)) * l / 2,
            (0.032, l, 0.031),
            INK,
            axis_y(np.array(v)),
        )
    add(0, clock_height, -1.879, 0.071, 0.071, 0.034, LEATHER)
    return "-4 %d\n" % len(stage.items) + stage.packet()
