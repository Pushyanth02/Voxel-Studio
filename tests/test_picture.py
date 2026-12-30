"""Picture budget, deterministic raster, scout integrity and review gates."""

import io
import subprocess as sp
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from core import picture, review
from core.detail import architecture
from core.direction import ASPECTS, margin, packet, stage
from core.native import pin
from core.parts import station
from core.store import digest, stable
from v1 import run


class Scheduling(unittest.TestCase):
    def setUp(self):
        m = patch("legacy.pipeline.resources.memory", return_value=1024)
        self.memory = m.start()
        self.addCleanup(m.stop)

    def test_aspects(self):
        for aspect, expected in zip(
            ("landscape", "portrait", "square"), ((1920, 1080), (1080, 1920), (1080, 1080))
        ):
            v = picture.plan(aspect, 1080, "auto", 768)
            self.assertEqual((v["width"], v["height"]), expected)
            self.assertEqual(v["coverage"], 4)

    def test_explicit_film_never_downgrades(self):
        self.assertEqual(picture.plan("portrait", 1080, "auto", 580)["mode"], "fast")
        with self.assertRaisesRegex(ValueError, "memory"):
            picture.plan("portrait", 1080, "film", 580)

    def test_host_limit_applies_before_budget(self):
        self.memory.return_value = 511
        with self.assertRaisesRegex(ValueError, "memory"):
            picture.plan("landscape", 270, "auto", 4096)

    def test_draft_and_lanes(self):
        for cpu in (1, 2, 16):
            with patch("legacy.pipeline.resources.cpus", return_value=cpu):
                v = run(["picture-plan", "--edge", "360"])
                self.assertEqual(
                    (v["lanes"], v["mode"], v["rendered_frames"]), (min(2, cpu), "fast", 0)
                )
                self.assertEqual(picture.plan("portrait", 720, "classic")["lanes"], 1)

    def test_invalid_requested_settings(self):
        for job in [
            ("other", 270, "film", None),
            ("square", 271, "film", None),
            ("portrait", 720, "4x", None),
            ("portrait", 270, "fast", True),
        ]:
            with self.assertRaises(ValueError):
                picture.plan(*job)


class Review(unittest.TestCase):
    def setUp(self):
        self.identity = dict(aspect="portrait", edge=720, quality="film", sha256="a" * 64)
        self.record = dict(
            schema="voxel.picture.decision/1",
            identity=self.identity,
            reviewer="unit test",
            decision="approved",
            silhouettes=True,
            detail=True,
            stability=True,
            readability=True,
        )

    def test_bound_to_exact_export(self):
        self.assertEqual(review.check_decision(self.record, self.identity), "approved")
        for field, value in [
            ("aspect", "square"),
            ("edge", 1080),
            ("quality", "fast"),
            ("sha256", "b" * 64),
        ]:
            with self.assertRaises(ValueError):
                review.check_decision(self.record, {**self.identity, field: value})

    def test_changes_requested(self):
        self.record.update(decision="changes_requested", detail=False)
        self.assertEqual(review.check_decision(self.record, self.identity), "changes_requested")

    def test_reject_incomplete_decision(self):
        for delta in (
            dict(stability=False),
            dict(silhouettes=1),
            dict(reviewer="  "),
            dict(detail=None),
            dict(decision="pending"),
        ):
            with self.assertRaises(ValueError):
                review.check_decision({**self.record, **delta}, self.identity)

    def test_reject_relabelled_receipt(self):
        config = dict(schema="voxel.fight/1", quality="fast")
        folder = Path(digest(stable(config)))
        review.verify_config(dict(config=config), folder, config["schema"])
        config["quality"] = "film"
        with self.assertRaisesRegex(ValueError, "configuration"):
            review.verify_config(dict(config=config), folder, config["schema"])

    def test_missing_caption_or_wrong_timebase(self):
        v = dict(
            codec_name="h264",
            width=480,
            height=270,
            start_time="0",
            duration="12",
            nb_frames="360",
            r_frame_rate="30/1",
        )
        a = dict(codec_name="aac", sample_rate="48000", start_time="0", duration="12")
        c = dict(codec_name="mov_text")
        review.check_streams([v, a, c], 480, 270)
        for bad in (
            [v, a],
            [dict(v, nb_frames="359"), a, c],
            [v, dict(a, start_time="0.01"), c],
            [dict(v, width=478), a, c],
        ):
            with self.assertRaises(ValueError):
                review.check_streams(bad, 480, 270)

    def test_short_decode(self):
        with self.assertRaisesRegex(ValueError, "short decode"):
            review.scan(io.BytesIO(b"x" * 15), 4, 4, "square", True)

    def test_transient_vs_step(self):
        a = np.zeros((10, 10), np.int16)
        b = a.copy()
        b[4, :] = 255
        self.assertAlmostEqual(review.impulse(a, b, a), 0.1)
        self.assertAlmostEqual(review.impulse(b, a, b), 0.1)
        self.assertEqual(review.impulse(a, b, b), 0)

    def test_subjects_fit_at_contact_and_cuts(self):
        for f in (*review.CUTS, *review.SHOTS, 161, 165, 359):
            poses = stage(f)
            for aspect in ASPECTS:
                self.assertGreaterEqual(margin(f, aspect, "main", poses, True), 0.02)

    def test_costume_and_station_geometry(self):
        self.assertGreater(architecture().count("\n"), 50)
        self.assertGreater(packet(160, detailed=True).count("\n"), packet(160).count("\n") + 30)


class Worker(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.env, cls.base = pin()
        cls.worker = picture.build(cls.env)

    def frames(self, level, lanes, indices=(160,)):
        inputs = (
            station(2.65, midnight=True)
            + architecture()
            + "".join(packet(i, detailed=True) for i in indices)
        )
        out = sp.check_output(
            [self.worker, "320", "180", str(level), str(lanes)], input=inputs.encode(), timeout=30
        )
        self.assertEqual(len(out), 320 * 180 * 3 * len(indices))
        return out

    def test_sampling_and_lane_determinism(self):
        film = self.frames(2, 1)
        self.assertEqual(film, self.frames(2, 2))
        self.assertNotEqual(film, self.frames(1, 2))
        self.assertGreater(len(set(film)), 160)

    def test_independent_of_previous_frame(self):
        film = self.frames(2, 2)
        multi = self.frames(2, 2, (36, 160, 335, 160))
        self.assertEqual(film, multi[len(film) : 2 * len(film)])
        self.assertEqual(film, multi[-len(film) :])

    def test_scout_budget_reuse_and_corruption(self):
        import test_speech

        fixture = test_speech.Speech()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        args = [
            "picture-scout",
            str(fixture.script),
            "--out",
            str(fixture.root / "scout"),
            "--edge",
            "270",
            "--budget",
        ]
        with patch("core.native.pin", return_value=(self.env, self.base)):
            with self.assertRaisesRegex(ValueError, "budget"):
                run(args + ["5"])
            first = run(args + ["6"])
            self.assertEqual(first["rendered_frames"], 6)
            self.assertEqual(run(args + ["0"])["rendered_frames"], 0)
            Path(first["sheet"]).write_bytes(b"bad")
            with self.assertRaisesRegex(ValueError, "damaged"):
                run(args + ["0"])
