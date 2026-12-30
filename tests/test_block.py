"""Block proportions, shared pivots, wardrobe routing, stance and production view checks."""

import tempfile
import unittest
from functools import lru_cache
from pathlib import Path

import numpy as np

from core.block import LOOKS
from core.direction import packet
from core.fight import stage
from core.lineup import CAST
from core.parts import Boxes, actor
from core.pilot import verify
from core.rig import CONFIG, MOTIONS, SIDES, N, Y, contact, dimensions, evaluate, serial
from v1 import run


class BlockTest(unittest.TestCase):
    def test_rest_dimensions(self):
        for name in CONFIG["profiles"]:
            pose = run(["pose", "--profile", name])
            self.assertEqual(pose["style"], "block")
            p = dimensions(name, "block")
            u = p["unit"]
            j = {k: np.array(v) / u for k, v in pose["joints"].items()}
            self.assertAlmostEqual(j["neck"][1], 24)
            self.assertAlmostEqual(j["head"][1], 28)
            self.assertAlmostEqual(j["pelvis"][1], 12)
            self.assertAlmostEqual(j["mouth"][2], 4)
            self.assertAlmostEqual(j["eye.l"][0] - j["eye.r"][0], 4)
            for side, sign in SIDES.items():
                self.assertAlmostEqual(j["palm." + side][1], 12)
                self.assertAlmostEqual(j["shoulder." + side][0] * sign - p["arm_width"] / u / 2, 4)
                for bone in ("hip", "knee", "ankle"):
                    self.assertAlmostEqual(j[bone + "." + side][0], sign * 2)
                for bone in ("elbow", "wrist", "palm"):
                    self.assertAlmostEqual(j[bone + "." + side][0], j["shoulder." + side][0])

    def test_actual_boxes(self):
        for name in CONFIG["profiles"]:
            u = dimensions(name, "block")["unit"]
            mesh = Boxes()
            actor(mesh, evaluate(name, style="block"))
            sizes = np.array([size for _, size, *_ in mesh.items]) / u
            self.assertTrue(np.any(np.all(np.isclose(sizes, [8, 8, 8]), axis=1)))
            self.assertTrue(np.any(np.all(np.isclose(sizes, [8, 12, 4]), axis=1)))
            self.assertAlmostEqual(min(c[1] - size[1] / 2 for c, size, *_ in mesh.items), 0)
            self.assertLess(max(c[1] + size[1] / 2 for c, size, *_ in mesh.items) / u, 32.02)

    def test_motion_and_contacts(self):
        for name in CONFIG["profiles"]:
            p = dimensions(name, "block")
            for motion in MOTIONS:
                for t in (0, 0.16, 0.34, 0.5, 0.73, 1):
                    pose = evaluate(name, motion, t, style="block")
                    contact(pose)
                    j = pose["joints"]
                    for side in (".r", ".l"):
                        for a, b, length in [
                            ("hip", "knee", "thigh"),
                            ("knee", "ankle", "shin"),
                            ("shoulder", "elbow", "upper_arm"),
                            ("elbow", "wrist", "forearm"),
                            ("wrist", "palm", "palm"),
                        ]:
                            self.assertAlmostEqual(N(j[a + side] - j[b + side]), p[length])
                    mesh = Boxes()
                    actor(mesh, pose)
                    for side, plant in pose["plants"].items():
                        self.assertTrue(
                            any(
                                c == 0x261C24 and N(pos - Y * size[1] * 0.5 - plant) < 1e-6
                                for pos, size, c, *_ in mesh.items
                            )
                        )
                    if pose["weapon"]:
                        for side in SIDES:
                            self.assertTrue(
                                any(N(pos - j["palm." + side]) < 1e-7 for pos, *_ in mesh.items)
                            )

    def test_cast_swap_preserves_pose(self):
        self.assertEqual(len(set(row[0] for row in CAST)), 9)
        pose = evaluate("field", "reaction", 0.37, style="block")
        original = serial(pose)
        packets = set()
        for name in LOOKS:
            mesh = Boxes()
            actor(mesh, pose, name)
            self.assertEqual(serial(pose), original)
            self.assertTrue(all(min(size) > 0 for _, size, *_ in mesh.items))
            packets.add(mesh.packet())
        self.assertEqual(len(packets), len(LOOKS))

    def test_legacy_style_is_explicit(self):
        self.assertEqual(run(["pose", "--style", "cinematic"]), serial(evaluate()))
        self.assertNotEqual(run(["pose"])["joints"], serial(evaluate())["joints"])

    def test_pilot_uses_requested_look(self):
        def sample(i):
            return stage(i, "block")

        a = packet(160, sampler=sample, detailed=True)
        self.assertNotEqual(a, packet(160, sampler=sample, detailed=True, looks={"guard": "honey"}))
        self.assertNotEqual(a, packet(160, sampler=sample, detailed=True, looks={"scout": "poppy"}))
        self.assertEqual(a, packet(160, sampler=sample, detailed=True))
        self.assertEqual(run(["fight-pose", "160"])["cast"], serial(sample(160)))

    def test_both_actors_reach_and_fit(self):
        sample = lru_cache(360)(lambda i: stage(i, "block"))
        r = verify(sample, True)
        self.assertEqual(r["bind_frames"], [160, 161, 162])
        self.assertLess(r["max_grip_error_m"], 1e-6)
        self.assertEqual(r["max_plant_drift_m"], 0)
        self.assertEqual(len(r["views"]), 6)
        self.assertTrue(all(v["min_margin"] >= 0.02 for v in r["views"].values()))

    def test_invalid_style_mix(self):
        for argv in (
            ["fight", "--out", "unused", "--guard-look", "bad"],
            ["fight", "--out", "unused", "--style", "cinematic", "--guard-look", "honey"],
            ["lineup", "--out", "unused", "--look", "bad"],
            ["preview", "--studio", "--out", "unused", "--style", "cinematic"],
        ):
            with self.assertRaises(ValueError):
                run(argv)

    def test_lineup_budget_and_integrity(self):
        with tempfile.TemporaryDirectory(prefix="block cast Ω ") as root:
            args = ["lineup", "--out", root, "--edge", "270", "--budget"]
            r = run(args + ["1"])
            self.assertEqual(r["rendered_frames"], 1)
            self.assertEqual(run(args + ["0"])["rendered_frames"], 0)
            with self.assertRaisesRegex(ValueError, "one frame"):
                run(args + ["0", "--look", "plum"])
            Path(r["image"]).write_bytes(b"damaged")
            with self.assertRaisesRegex(ValueError, "damaged"):
                run(args + ["0"])
