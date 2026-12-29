import json
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from test_intake import document, pack, policy

from core.intake import intake
from core.motion import Clip, sample, slerp
from core.parts import Boxes, actor
from core.preview import preview
from core.rig import (
    CONFIG,
    MOTIONS,
    SIDES,
    N,
    Y,
    check,
    contact,
    evaluate,
    limb,
    serial,
    validate,
)
from core.store import ROOT, stable


class Rig(unittest.TestCase):
    def test_anatomy(self):
        for name, p in CONFIG["profiles"].items():
            pose = evaluate(name)
            j = pose["joints"]
            self.assertAlmostEqual(j["head"][1] + p["head"] / 2, p["height"])
            self.assertAlmostEqual(j["shoulder.l"][1], p["shoulder"])
            for motion in MOTIONS:
                for u in (0, 0.24, 0.5, 0.75, 1):
                    pose = evaluate(name, motion, u)
                    j = pose["joints"]
                    for side in (".l", ".r"):
                        for k, a, b in (
                            ("thigh", "hip", "knee"),
                            ("shin", "knee", "ankle"),
                            ("upper_arm", "shoulder", "elbow"),
                            ("forearm", "elbow", "wrist"),
                            ("palm", "wrist", "palm"),
                        ):
                            self.assertAlmostEqual(N(j[a + side] - j[b + side]), p[k])
                    for frame in pose["frames"].values():
                        self.assertAlmostEqual(np.linalg.det(frame), 1)

    def test_contact_sweep(self):
        result = check(33)
        self.assertEqual(result["poses"], 396)
        for name in CONFIG["profiles"]:
            self.assertEqual(result["contacts"][name + ".block"]["grip"]["count"], 66)
            self.assertLess(result["contacts"][name + ".step"]["stance_drift"]["max_m"], 0.01)

    def test_platform_coordinates(self):
        for t in (0.1, 0.25, 0.4, 0.78):
            a = evaluate("field", "step", t, heading=0.9)
            floor = np.array([t, 0.12, -t])
            b = evaluate("field", "step", t, heading=0.9, platform=floor)
            self.assertTrue(a["plants"])
            for k, v in a["plants"].items():
                np.testing.assert_allclose(b["plants"][k] - v, floor, atol=1e-8)
            self.assertEqual(a["plants"].keys(), b["plants"].keys())

    def test_unreachable_or_ambiguous(self):
        for dist in (0.01, 0.05, 0.59, 1):
            with self.assertRaisesRegex(ValueError, "unreachable"):
                limb(0.32, 0.27, Y * dist, np.array([0, 0, 1]), "elbow")
        with self.assertRaisesRegex(ValueError, "direction"):
            limb(0.3, 0.29, 0.52 * Y, Y, "elbow")
        for name in CONFIG["profiles"]:
            with self.assertRaisesRegex(ValueError, "unreachable"):
                evaluate(name, grip=dict(center=[5, 1.4, 1], axis=[0, 1, 0]))

    def test_inverted_knee_and_overflex(self):
        axis = np.array([0, 0, 1.0])
        pole = -axis
        j, t = limb(0.4, 0.4, -Y * 0.73, pole, "knee")
        with self.assertRaisesRegex(ValueError, "flipped"):
            validate(0.4, 0.4, j, t, axis, "knee")
        with self.assertRaisesRegex(ValueError, "flexion"):
            limb(0.4, 0.4, -Y * 0.05, pole, "knee")

    def test_error_injection(self):
        for name in CONFIG["profiles"]:
            for key in ("ankle.r", "palm.l"):
                pose = evaluate(name, "block", 0.5)
                pose["joints"][key] += Y * 0.011
                with self.assertRaisesRegex(ValueError, "drift"):
                    contact(pose)

    def test_visible_soles_and_palms(self):
        for name in CONFIG["profiles"]:
            for motion in ("step", "turn", "sit", "block"):
                for u in (0, 0.12, 0.35, 0.5, 0.648, 1):
                    pose = evaluate(name, motion, u, heading=0.41)
                    parts = Boxes()
                    actor(parts, pose)
                    for side, v in pose["plants"].items():
                        # Look for a sole box with the correct support plane.
                        self.assertTrue(
                            any(
                                abs(c[1] - size[1] * 0.5 - v[1]) < 1e-6
                                and N(c - v) < 0.09
                                and color == 0x261C24
                                for c, size, color, _, _ in parts.items
                            )
                        )
                    if pose["weapon"]:
                        for k in SIDES:
                            palm = pose["joints"]["palm." + k]
                            self.assertTrue(
                                any(
                                    N(c - palm) < 1e-7
                                    and N(frame[:, 1] - pose["weapon"]["axis"]) < 1e-6
                                    for c, _, _, frame, _ in parts.items
                                )
                            )

    def test_seek_and_face(self):
        initial = serial(evaluate("field", "reaction", 0.3))
        evaluate("tall", "step", 0.9)
        self.assertEqual(initial, serial(evaluate("field", "reaction", 0.3)))
        for face in ({"blink": -1}, {"open": 2}, {"round": float("nan")}, {"bad": 1}):
            with self.assertRaises(ValueError):
                evaluate(face=face)

    def test_interface(self):
        result = subprocess.check_output(
            [
                sys.executable,
                ROOT / "v1.py",
                "pose",
                "--profile",
                "field",
                "--motion",
                "block",
                "--phase",
                ".5",
            ]
        )
        self.assertIn("palm.l", json.loads(result)["result"]["joints"])
        bad = subprocess.run(
            [sys.executable, ROOT / "v1.py", "pose", "--phase", "2"], capture_output=True
        )
        self.assertEqual(bad.returncode, 1)
        self.assertFalse(json.loads(bad.stdout)["ok"])

    def test_clip_interpolation(self):
        q = np.array([0.0, 0.0, 0.0, 1.0])
        np.testing.assert_allclose(slerp(q, -q, 0.6), q)
        t = np.array([0.0, 1.0])
        v = np.array([[1], [3.0]])
        self.assertEqual(sample(t, v, "STEP", False, 0.8)[0], 1)
        self.assertEqual(sample(t, v, "LINEAR", False, 0.5)[0], 2)
        self.assertEqual(
            sample(t, np.array([[0], [1], [0], [0], [3], [0]]), "CUBICSPLINE", False, 0.5)[0], 2
        )

    def test_synthetic_retarget(self):
        g = document()
        nodes = g["nodes"]
        nodes[0]["name"] = "chest"
        nodes[1]["name"] = "head"
        for side in (".l", ".r"):
            for j, key in enumerate(("upperarm", "lowerarm", "wrist", "handslot")):
                i = len(nodes)
                nodes.append(dict(name=key + side, translation=[0, -0.18, 0]))
                nodes[i - 1 if j else 0].setdefault("children", []).append(i)
        g["animations"][0]["channels"][0]["target"]["node"] = 3
        b = bytearray(pack(g))
        # The translation fixture originally placed the elbow on its shoulder.
        struct.pack_into("<6f", b, len(b) - 32, 0, -0.18, 0, 0.15, -0.13, 0)
        b = bytes(b)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "x").write_bytes(b)
            (root / "policy").write_bytes(stable(policy(b)))
            lock = intake(root / "x", root / "policy", root / "out")["lock_sha256"]
            clip = Clip(root / "out", lock, "Turn")
            pose1 = evaluate("field", phase=0, clip=clip)
            pose2 = evaluate("field", phase=1, clip=clip)
            self.assertGreater(N(pose2["joints"]["elbow.l"] - pose1["joints"]["elbow.l"]), 0.05)
            with self.assertRaisesRegex(ValueError, "drift"):
                Clip(root / "out", "wrong", "Turn")
            with self.assertRaisesRegex(ValueError, "unknown"):
                Clip(root / "out", lock, "Missing")

    def test_budget_cache_and_damage(self):
        with tempfile.TemporaryDirectory() as folder:

            def run(limit):
                return preview(Path(folder), "block", "both", 0, 270, 12, 4, limit)

            with self.assertRaisesRegex(ValueError, "budget"):
                run(0)
            result = run(4)
            self.assertEqual(result["rendered_frames"], 4)
            self.assertTrue(run(0)["cached"])
            Path(result["movie"]).write_bytes(b"corrupt")
            with self.assertRaisesRegex(ValueError, "budget"):
                run(0)
