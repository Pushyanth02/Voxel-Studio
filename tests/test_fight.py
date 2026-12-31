"""Paired-action, seek, synchronization and recovery tests."""

import json
import subprocess
import sys
import tempfile
import unittest
import wave
from io import BytesIO
from pathlib import Path

import numpy as np

from core.direction import packet, sparks
from core.fight import (
    POINT,
    SAMPLES,
    THICK,
    audit,
    blade,
    distance,
    nearest,
    stage,
    sweep,
)
from core.foley import effects, wav
from core.parts import Boxes
from core.pilot import render, verify
from core.store import ROOT


class ContactTests(unittest.TestCase):
    def test_fast_crossing_both_endpoints_clear(self):
        a = np.array([[-1.0, 0, 0], [1.0, 0, 0]])
        b = np.array([[0.0, -1, -2], [0.0, 1, -2]])
        c = b + [0, 0, 5]
        self.assertGreater(distance(a, b), 1.0)
        self.assertGreater(distance(a, c), 1.0)
        hit = sweep((a, b), (a, c))
        self.assertAlmostEqual(hit, (2 - THICK) / 5, delta=1 / 4096)

    def test_parallel_and_degenerate(self):
        a = np.array([[0.0, 0, 0], [1.0, 0, 0]])
        b = np.array([[1.1, 0, 0], [1.2, 0, 0]])
        point = np.array([[0.6, 0.3, 0], [0.6, 0.3, 0]])
        self.assertAlmostEqual(distance(a, b), 0.1)
        self.assertAlmostEqual(distance(a, point), 0.3)
        self.assertAlmostEqual(distance(point, a), 0.3)
        self.assertAlmostEqual(distance(a, a[::-1]), 0)
        self.assertIsNone(sweep((a, b), (a + 12, b + 12)))
        self.assertIsNone(sweep((a, b), (a, b + [0, 1, 0])))

    def test_random_crossing_endpoints(self):
        rng = np.random.default_rng(31)
        for _ in range(64):
            a, b, c, d = rng.normal(size=(4, 2, 3))
            t = rng.uniform(0.08, 0.92)
            offset = ((1 - t) * (a - b) + t * (c - d)).mean(axis=0)
            self.assertIsNotNone(sweep((a, b + offset), (c, d + offset)))

    def test_contact_is_geometric(self):
        for f in [160, 161, 162]:
            p = stage(f)
            a, b = nearest(blade(p["guard"]), blade(p["scout"]))
            np.testing.assert_allclose((a + b) * 0.5, POINT, atol=0.00001)
            self.assertAlmostEqual(np.linalg.norm(a - b), THICK)
        for f in [159, 163]:
            p = stage(f)
            self.assertGreater(distance(blade(p["guard"]), blade(p["scout"])), THICK + 0.0001)

    def test_dropped_contact(self):
        with self.assertRaisesRegex(ValueError, "missing or unexpected bind"):
            audit(lambda f: stage(159 if f == 160 else f))

    def test_swap_refused(self):
        def swap(f):
            p = stage(f)
            p["guard"]["weapon"]["id"] = "cobalt"
            return p

        with self.assertRaisesRegex(ValueError, "ownership"):
            audit(swap)

    def test_nonowner_clearance(self):
        def invalid(f):
            p = stage(f)
            if f == 121:
                p["scout"]["joints"]["head"] = blade(p["guard"])[1]
            return p

        with self.assertRaisesRegex(ValueError, "opposing torso"):
            audit(invalid)

    def test_cameras_and_anchors(self):
        report = verify()
        self.assertEqual(report["bind_frames"], [160, 161, 162])
        self.assertEqual(report["swept_intervals"], [159, 160, 161, 162])
        self.assertEqual(report["events"]["bind"]["sample"], 256000)
        self.assertLessEqual(report["max_grip_error_m"], 0.01)
        self.assertLessEqual(report["max_plant_drift_m"], 0.01)
        self.assertEqual(len(report["views"]), 6)
        for score in report["views"].values():
            self.assertGreaterEqual(score["min_margin"], 0.02)

    def test_step_and_listener(self):
        self.assertNotIn("r", stage(152)["scout"]["plants"])
        self.assertEqual(len(stage(160)["scout"]["plants"]), 2)
        self.assertGreater(stage(336)["guard"]["face"]["brow"], stage(312)["guard"]["face"]["brow"])
        self.assertTrue(
            np.any(stage(312)["guard"]["frames"]["head"] != stage(336)["guard"]["frames"]["head"])
        )

    def test_seek_and_flash(self):
        initial = packet(160)
        packet(165, "portrait", "oblique")
        self.assertEqual(initial, packet(160))
        self.assertNotEqual(initial, packet(160, "portrait", "oblique"))
        self.assertFalse(sparks(Boxes(), 159))
        self.assertTrue(sparks(Boxes(), 160))
        self.assertFalse(sparks(Boxes(), 173))


class ExportTests(unittest.TestCase):
    def test_deterministic_audio_seek(self):
        raw = effects()
        self.assertEqual(raw.shape, (360 * SAMPLES, 2))
        # The loudest transient must be in the impact frame, not on a footfall.
        self.assertEqual(np.argmax(abs(raw).max(axis=1)) // SAMPLES, 160)
        with wave.open(BytesIO(wav(155, 170))) as part:
            self.assertEqual(part.getframerate(), 48000)
            self.assertEqual(part.getnframes(), 15 * SAMPLES)
            self.assertEqual(
                part.readframes(15 * SAMPLES), raw[155 * SAMPLES : 170 * SAMPLES].tobytes()
            )

    def test_seek_cli(self):
        p = json.loads(
            subprocess.check_output([sys.executable, ROOT / "v1.py", "fight-pose", "160"])
        )
        self.assertEqual(p["result"]["tick"], 256000)
        self.assertEqual(p["result"]["cast"]["guard"]["weapon"]["id"], "brass")
        for f in (-1, 360):
            with self.assertRaises(ValueError):
                stage(f)

    def test_budget_reuse_and_corrupt_receipt(self):
        with tempfile.TemporaryDirectory(prefix="fight Ω ") as tmp:

            def shot(limit):
                return render(Path(tmp), "portrait", "main", 270, 156, 166, limit)

            with self.assertRaisesRegex(ValueError, "budget"):
                shot(9)
            result = shot(10)
            self.assertEqual(result["rendered_frames"], 10)
            self.assertEqual(result["bind_sample"], 4 * SAMPLES)
            self.assertTrue(shot(0)["cached"])
            Path(result["effects"]).write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "damaged"):
                shot(0)
            self.assertTrue(Path(result["movie"]).exists())

    def test_invalid_ranges(self):
        for a, b in ((10, 10), (-1, 2), (30, 370)):
            with self.assertRaisesRegex(ValueError, "range"):
                render(ROOT, "landscape", "main", 270, a, b, 360)
