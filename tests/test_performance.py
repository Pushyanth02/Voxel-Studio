"""Phase 8.1 checks exercise the story path without an alignment model."""

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
import wave
from pathlib import Path

import numpy as np

from core import performance, story
from core.sequence import compile_shot
from core.staging import Stage, direct, pose_at
from core.store import ROOT, stable
from legacy.pipeline.phonemes import SHAPES


class Performance(unittest.TestCase):
    def setUp(self):
        wav = io.BytesIO()
        with wave.open(wav, "wb") as f:
            f.setparams((1, 2, 48000, 0, "NONE", "pcm"))
            f.writeframes(b"\x01\x10" * 16000)
        self.files = {"line.wav": wav.getvalue()}
        self.entry = dict(id="Ann", motion="idle")
        self.shot = dict(
            id="One",
            actors=[self.entry],
            speaker="Ann",
            frames=15,
            offset=2,
            place="Hall",
            camera="follow",
            text="Bye!",
            take="line.wav",
            timing="line.json",
            spoken="Bye!",
        )
        self.doc = dict(
            schema=story.SCHEMA,
            cast={"Ann": dict(look="plum")},
            places={"Hall": dict(set="vault")},
            shots=[self.shot],
        )
        self.timing = dict(
            identity=performance.identity(self.shot, self.files),
            engine="test",
            words=[dict(word="bye", phones=[["B", 0, 2600], ["AY", 2600, 9000]])],
        )
        self.files["line.json"] = stable(self.timing)

    def test_inventory_matches_pinned_rig(self):
        self.assertEqual(
            performance.SHAPES, {k: s for k, s in SHAPES.items() if s != "X"}
        )

    def test_closures_and_pause(self):
        track = performance.track(self.shot, self.files)
        self.assertEqual(len(track), 15)
        self.assertEqual(track[:4], [[0] * 4] * 4)
        self.assertEqual(track[5], list(performance.SHAPE["C"]))
        self.assertTrue(all(not any(row) for row in track[9:]))

    def test_timing_is_bound(self):
        for k, val in (
            ("spoken", "Bye now!"),
            ("speaker", "Lee"),
            ("take", "swap.wav"),
        ):
            files = dict(
                self.files, **{"swap.wav": self.files["line.wav"][:-2] + b"\0\0"}
            )
            with self.assertRaises(ValueError):
                performance.track(dict(self.shot, **{k: val}), files)

    def test_capture_caption_only_change(self):
        a = compile_shot(self.doc, self.shot, self.files)
        self.shot["text"] = "See you later."
        self.assertEqual(a, compile_shot(self.doc, self.shot, self.files))
        self.shot.pop("timing")
        b = compile_shot(self.doc, self.shot, self.files)
        self.assertFalse(b["visemes"])
        self.assertGreater(max(b["mouth"]), 0)

    def test_bad_phone_times(self):
        for phones in [
            [["QQ", 0, 300]],
            [["B", 0, 200], ["AY", 199, 400]],
            [["B", 0, 16001]],
            [],
        ]:
            self.timing["words"][0]["phones"] = phones
            self.files["line.json"] = stable(self.timing)
            with self.assertRaises(ValueError):
                story.validate(self.doc, self.files)

    def test_reuse_without_packages(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(story.write_source(self.doc, self.files, Path(tmp) / "src"))
            dest = Path(tmp) / "out"
            p = subprocess.run(
                [
                    sys.executable,
                    "-S",
                    "v1.py",
                    "story",
                    "align",
                    src / "story.json",
                    "--out",
                    dest,
                ],
                cwd=ROOT,
                capture_output=True,
                env=dict(os.environ, PATH=""),
            )
            self.assertEqual(p.returncode, 0, p.stdout)
            self.assertEqual(json.loads(p.stdout)["result"]["reused"], 1)
            self.assertEqual(
                story.snapshot(dest / "story.json"), (self.doc, self.files)
            )

    def test_invalid_gestures(self):
        for row in [
            dict(look_at="Ann"),
            dict(look_at="Bob"),
            dict(gesture="fly"),
            dict(gesture="offer", motion="block"),
            dict(gesture="halt", hand="bad"),
        ]:
            self.shot["actors"] = [dict(self.entry, **row)]
            with self.assertRaises(ValueError):
                story.validate(self.doc, self.files)

    def test_arm_geometry_and_contacts(self):
        for profile in ("tall", "field"):
            for gesture in ("offer", "halt"):
                for hand, suffix in [("left", ".l"), ("right", ".r")]:
                    for t in np.linspace(0, 1, 21):
                        entry = dict(id="Ann", hand=hand, gesture=gesture)
                        pose = pose_at(entry, dict(profile=profile), 0.42, t, {})
                        j = pose["joints"]
                        before = j.copy()
                        direct(pose, entry, t)
                        for a, b in [
                            ("shoulder", "elbow"),
                            ("elbow", "wrist"),
                            ("wrist", "palm"),
                        ]:
                            a += suffix
                            b += suffix
                            self.assertAlmostEqual(
                                np.linalg.norm(j[a] - j[b]),
                                np.linalg.norm(before[a] - before[b]),
                                places=11,
                            )
                        for a in ["ankle.l", "ankle.r", "toe.l", "toe.r"]:
                            np.testing.assert_array_equal(j[a], before[a])
                        if t == 0.5:
                            self.assertGreater(
                                j["palm" + suffix][1], before["palm" + suffix][1] + 0.20
                            )

    def test_gaze_and_face_anchors(self):
        for gesture in ["nod", "shake"]:
            p = pose_at({}, dict(profile="field"), 0, 0.4, {})
            j = p["joints"]
            old = p["frames"]["head"].copy()
            offset = old.T @ (j["eye.l"] - j["mouth"])
            direct(p, dict(gesture=gesture), 0.4, np.array([2, 0.1, 1]))
            self.assertGreater(p["frames"]["head"][0, 2], 0.25)
            np.testing.assert_allclose(
                p["frames"]["head"].T @ (j["eye.l"] - j["mouth"]), offset, atol=1e-12
            )

    def test_follow_seek_and_center_crossing(self):
        self.entry.update(motion="step", yaw=1.2, x=-0.4)
        for aspect in ("landscape", "portrait", "square"):
            stage = Stage(compile_shot(self.doc, self.shot, self.files), {}, aspect)

            def lens(i):
                return np.array(stage.frame(i).splitlines()[1].split()[3:10], float)

            old = lens(6)
            cams = np.array([lens(i) for i in range(15)])
            np.testing.assert_array_equal(lens(6), old)
            self.assertGreater(cams[-1, 3] - cams[0, 3], 0.7)
            self.assertLess(np.max(np.abs(np.diff(cams[:, 4]))), 1e-7)
            self.assertLess(np.max(np.abs(np.diff(cams[:, 0]))), 0.4)
