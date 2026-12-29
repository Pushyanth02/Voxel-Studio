"""Studio-wide motion, delivery and native stream contracts."""

import json
import subprocess
import tempfile
import unittest
from pathlib import Path
import numpy as np
from pipeline import jobs, staging, performance as perf
from pipeline.format import bitrate, shutter
from pipeline.timeline import Project, read


class Stage(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.d = read(jobs.ROOT / "projects/catch/project.json")

    def load(self, fps=30):
        (self.root / "project.json").write_text(json.dumps(self.d))
        return Project(self.root, fps)

    def test_trajectory(self):
        for fps in (12, 30, 60):
            p = self.load(fps)
            for t, xyz in (
                (0.3, [0, 0, 1.5]),
                (0.65, [0, 0.45, 0.75]),
                (1, [0, 0, 0]),
                (1.5, [0, 0, 0]),
            ):
                np.testing.assert_allclose(p.get("mason", "pos", t), xyz, atol=1e-8)
            self.assertAlmostEqual(p.get("mason", "lean", 0.66), -np.pi / 6)
            self.assertGreater(p.get("mason", "sit", 1.05), 0.1)
            self.assertLess(p.get("mason", "sit", 1.2), p.get("mason", "sit", 1.3))
            self.assertEqual(p.get("mason", "sit", 1.5), 1)
            self.assertEqual(p.objects["puff_mason"]["at"], 1)
            self.assertEqual(
                perf.socket(p, "mason", "left", 1.5), perf.socket(p, "mason", "left", 3.9)
            )
            self.assertEqual(p.get("mason", "pos", 1), p.get("mason", "pos", 3.9))

    def test_wear(self):
        a, b = self.load(12), self.load(60)
        self.assertEqual(staging.layers(a, "mason", 0.99), [0])
        self.assertEqual(staging.layers(a, "mason", 1)[0], 4)
        self.assertEqual(staging.layers(a, "mason", 2), staging.layers(b, "mason", 3))
        self.assertEqual(staging.layers(a, "mason", 2)[0], 6)
        self.assertNotEqual(staging.layers(a, "mason", 2)[3], staging.layers(a, "partner", 2)[3])
        self.d["objects"]["partner"]["wear"][0]["until"] = 1
        self.assertEqual(staging.layers(self.load(), "partner", 1), [0])

    def test_contact_across_cuts(self):
        p = self.load()
        for t in [2.75, 3.15, 3.2, 3.4]:
            for link in p.p["handLinks"]:
                np.testing.assert_allclose(
                    perf.socket(p, link["actor"], link["hand"], t),
                    staging.anchor_position(p, link, t, ()),
                )
        self.assertGreater(p.metrics["partner.left.maxReach"], 0.1)
        self.assertTrue(any("hold" in row["fact"].get("action", "") for row in p.evidence))
        self.assertLess(p.metrics["partner.left.maxReach"], 0.492)

    def test_cyclic(self):
        self.d["handLinks"][0]["anchor"] = "rightWrist"
        with self.assertRaisesRegex(ValueError, "cyclic"):
            self.load()

    def test_occupied(self):
        self.d["objects"]["prop"] = dict(type="hammer")
        self.d["objects"]["partner"]["leftLocal"] = [-0.32, 0.8, 0.22]
        self.d["attachments"] = {"prop": ["partner", "left"]}
        with self.assertRaisesRegex(ValueError, "occupied"):
            self.load()

    def test_unreachable(self):
        self.d["handLinks"][0]["offset"] = [0, 7, 0]
        with self.assertRaisesRegex(ValueError, "unreachable hand"):
            self.load()

    def test_bad_keys(self):
        self.d["objects"]["mason"]["wear"][0]["marks"] = ["wrong"]
        with self.assertRaisesRegex(ValueError, "mark"):
            self.load()
        self.d["objects"]["mason"]["wear"] = []
        self.d["knockbacks"][0]["recoil"] = 0.9
        with self.assertRaisesRegex(ValueError, "invalid knockback"):
            self.load()

    def test_shutter(self):
        p = self.load()
        self.assertEqual(shutter(p, p.p["shots"][0], 720), (3, 0.5))
        self.assertEqual(shutter(p, p.p["shots"][0], 540), (1, 0))
        self.assertEqual(p.packet(p.shots[1], 720), p.packet(p.shots[1], 270))
        self.d["shutter"] = {"samples": 10}
        with self.assertRaisesRegex(ValueError, "shutter"):
            self.load()

    def test_native_samples(self):
        p = self.load()
        args = [jobs.build(), "160", "render", "90"]

        def image(edge):
            return subprocess.check_output(args, input=p.packet(p.shots[0], edge))

        a, b = image(270), image(720)
        self.assertEqual(len(b), 48 * 160 * 90 * 3)
        self.assertEqual(a[:43200], b[:43200])
        self.assertNotEqual(a, b)
        self.assertEqual(image(720), b)
        packet = p.packet(p.shots[0], 720).splitlines()
        r = subprocess.run(args, input=b"\n".join(packet[:-1]), capture_output=True)
        self.assertIn(b"incomplete exposure", r.stderr)

    def test_size_limit(self):
        p = self.load()
        self.assertIsNone(bitrate(p, 540))
        self.assertLess(bitrate(p, 720) * 4000 / 8, 1250000)
        self.d["maxMB"] = 0.03
        with self.assertRaisesRegex(ValueError, "maxMB"):
            self.load()

    def test_tool_rotation(self):
        self.d["objects"]["club"] = dict(
            type="hammer", rot=[[0, 0, 0, 0], [1, 0, 0, 1.57]], scale=2
        )
        self.d["objects"]["trail"] = dict(
            type="trail", target="club", tip=[0, 1, 0], color="#FF7755", start=0, end=1
        )
        p = self.load()
        row = p.object("trail", p.objects["trail"], 1)
        self.assertGreater(np.linalg.norm(np.subtract(row[8:11], row[11:14])), 0.1)
        self.assertAlmostEqual(np.linalg.norm(row[11:14]), 2)

    def test_all_marks(self):
        self.d["objects"]["partner"]["wear"][0]["marks"] = staging.MARKS
        p = self.load()
        self.assertEqual(staging.layers(p, "partner", 1)[0], 15)
        self.assertEqual(len(jobs.plan(p, jobs.build())), 3)

    def test_isolation(self):
        self.d = read(jobs.ROOT / "templates/default.json")
        p = self.load()
        self.assertFalse(p.actions or p.falls or p.links or p.wear)
        self.assertIsNone(bitrate(p, 1080))
        self.d["objects"]["hero"]["stridePhase"] = 0.33
        other = self.load()
        self.assertAlmostEqual(
            (perf.gait(other, "hero", 0.8)[0] - perf.gait(p, "hero", 0.8)[0]) % 1, 0.33
        )
