"""Extra costume and set geometry for the picture worker only."""

import math
import numpy as np
from .parts import Boxes, I, GOLD, LEATHER, RED
from .rig import CONFIG


def trim(scene, pose):
    j = pose["joints"]
    basis = pose["frames"]
    profile = CONFIG["profiles"][pose["profile"]]
    guard = pose["profile"] == "tall"
    scale = profile["height"] / 1.88
    head = scene.local(j["neck"], basis["head"], profile["head"])
    # Layered hair, jaw and brass stud. Keep all geometry clear of the mouth.
    for k in (-1, 1):
        head(k * 0.539, 0.393, 0.095, 0.081, 0.106, 0.039, 0x733C36 if guard else 0xC77A5C)
        head(k * 0.558, 0.278, 0.094, 0.054, 0.054, 0.049, GOLD, 0.13)
        for i in range(3):
            head(
                k * (0.49 - 0.054 * i),
                0.795 + 0.07 * i,
                0.431,
                0.083,
                0.172,
                0.092,
                0x342331 if guard else 0x271930,
            )
        if guard:
            for i in range(4):
                head(
                    k * (0.296 - i * 0.067),
                    0.115 - 0.008 * (i % 3),
                    0.463,
                    0.058,
                    0.05 + 0.014 * (i % 2),
                    0.018,
                    0x532831,
                )
        else:
            for i in range(3):
                head(
                    k * (0.245 + i * 0.045),
                    0.332 - 0.017 * (i % 2),
                    0.464,
                    0.016,
                    0.016,
                    0.012,
                    0xBC684C,
                )
    neck = scene.local(j["chest"], basis["chest"], scale)
    neck(0, 0.163, 0.168, 0.368, 0.018, 0.022, 0xD4A871 if guard else 0xFF7940)
    for k in (-1, 1):
        neck(0.166 * k, 0.1, 0.166, 0.03, 0.044, 0.022, GOLD)
        shoe = scene.local(
            j["ankle." + ("r" if k < 0 else "l")] - np.array([0, profile["sole"], 0]),
            basis["feet"],
            scale,
        )
        shoe(0, 0.063, 0.17, 0.18, 0.029, 0.02, 0x39242B)
        shoe(0, 0.137, 0.067, 0.18, 0.027, 0.032, 0x975237)
        shoe(0, 0.137, 0.089, 0.056, 0.038, 0.012, GOLD)
    if not guard:
        for i in range(2):
            neck(0.134, 0.157 - i * 0.043, 0.18, 0.082 - i * 0.03, 0.042, 0.025, 0xA72126)
        neck(0.134, 0.155, 0.199, 0.029, 0.03, 0.016, GOLD)


def architecture():
    scene = Boxes()
    add = scene.local(np.zeros(3), I)
    for k in (-1, 1):
        for x in (2.1, 4.2):
            x *= k
            for sign in (-1, 1):
                add(x + 0.086 * sign, 1.84, -1.951, 0.016, 0.415, 0.043, 0x995124)
                add(x + 0.065 * sign, 1.22, -2.126, 0.012, 1.73, 0.012, GOLD)
            for i in range(3):
                add(
                    x,
                    2.1 + 0.045 * i,
                    -2.022,
                    0.261 - 0.072 * i,
                    0.041,
                    0.198 - 0.053 * i,
                    0x714032,
                )
            for y in (1.54, 2.166):
                add(x, y, -2.018, 0.06, 0.092, 0.054, GOLD)
            for i in range(5):
                add(x + 0.05 * k * i, 2.49 + 0.046 * i, -2.14, 0.067, 0.15, 0.12, 0x9C5B2C)
    # Dark glazing with mullions and cool bands of light over the platform.
    for x in np.arange(-4.9, 5.0, 0.7):
        add(x, 1.95, -3.419, 0.023, 1.02, 0.022, 0x496889)
        add(x, 0.83, -3.338, 0.46, 0.76, 0.044, 0x18394D)
        add(x, 0.83, -3.303, 0.421, 0.724, 0.032, 0x244D62)
        add(x, 1.11, -3.281, 0.068, 0.042, 0.01, 0xB98048)
    for y in (1.49, 2.638):
        add(0, y, -3.247, 11.7, 0.032, 0.049, 0x183143)
        add(0, y + 0.027, -3.233, 11.7, 0.01, 0.051, 0x71C7E9, 0.34)
    add(0, 3.062, -2.32, 11.21, 0.108, 0.165, 0x152F41)
    add(0, 3.014, -2.218, 11.21, 0.024, 0.049, 0xB87545)
    for i in range(-10, 11):
        x = i * 0.53
        add(x, 2.985, -3.05, 0.076, 0.074, 1.53, 0x213442)
        add(x, 2.91, -2.996, 0.047, 0.024, 0.19, 0xFFBD64, 0.68)
    for x in (-2.08, 2.08):
        for i in range(2):
            add(x, 0.697 + 0.112 * i, -1.57, 1.43, 0.082, 0.066, 0x8A4933)
        for k in (-1, 1):
            add(x + 0.508 * k, 0.612, -1.607, 0.06, 0.531, 0.066, 0x182539)
    for i in range(-35, 36):
        x = 0.62 * i
        h = 2.75 + 1.74 * math.sin(i * 4.675) ** 2
        add(x, h / 2 - 2, -8.26, 0.585, h + 4, 0.67, 0x173B57)
        for a in range(3):
            for b in range(4):
                if (a + 5 * i + 7 * b) % 5 > 1:
                    continue
                add(
                    x + 0.142 * (a - 1),
                    h - 0.25 - b * 0.188,
                    -7.913,
                    0.073,
                    0.09,
                    0.027,
                    0x75B9DD if i % 3 else 0xFFAF4A,
                    0.32,
                )
    # Wrap the skyline past the close-up camera angles.
    for sign in (-1, 1):
        for i in range(-6, 10):
            y = 2.52 + 1.89 * math.sin(i * 2.79) ** 2
            add(8.4 * sign, y / 2 - 2, i * 0.617, 0.7, y + 4, 0.6, 0x193C5A)
            for j in range(4):
                for k in range(2):
                    if (k + 3 * j + i) % 4:
                        continue
                    add(
                        8.04 * sign,
                        y - 0.25 - j * 0.514,
                        i * 0.617 + k * 0.2,
                        0.026,
                        0.11,
                        0.076,
                        0xF9B459,
                        0.21,
                    )
    return "-4 %d\n" % len(scene.items) + scene.packet()
