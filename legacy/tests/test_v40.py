"""Project-isolation, motion and output regressions. No story files required."""

import json, subprocess, tempfile, unittest
from pathlib import Path
import numpy as np
from scipy.io import wavfile
from pipeline import jobs, performance as perf, release
from pipeline.timeline import Project, read
from pipeline.format import dimensions, sampling


class Studio4(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.data = read(jobs.ROOT / "templates/default.json")

    def load(self, fps=30):
        (self.root / "project.json").write_text(json.dumps(self.data))
        return Project(self.root, fps)

    def test_stride_clock(self):
        a, b = self.load(12), self.load(30)
        np.testing.assert_allclose(perf.gait(a, "hero", 0.5), perf.gait(b, "hero", 0.5))
        self.assertEqual(perf.gait(a, "hero", 2)[1], 0)
        self.assertTrue(any(x["type"] == "step" for x in b.p["sounds"]))
        self.assertEqual(a.p["sounds"], b.p["sounds"])

    def test_stance(self):
        actor = self.data["objects"]["hero"]
        for mode in ["walk", "run"]:
            actor.update(locomotion=mode, pos=[[0, 0, 0, 0], [3, 0, 0, 3]])
            p = self.load()
            z = []
            for t in (0, 0.05, 0.1, 0.15):
                phase, weight, support, *_ = perf.gait(p, "hero", t)
                self.assertLess(phase, support)
                z.append(t + (0.46 if mode == "run" else 0.38) * weight * (0.5 - phase / support))
            self.assertAlmostEqual(max(z) - min(z), 0, places=5)

    def test_reach(self):
        self.data["objects"]["hero"]["rightLocal"] = [3, 0.86, 0.16]
        with self.assertRaisesRegex(ValueError, "unreachable hand"):
            jobs.plan(self.load(), jobs.build())

    def test_occlusion(self):
        self.data["objects"]["block"] = dict(
            type="box", pos=[0, 1, 1], size=[2, 2, 0.15], color="#335577"
        )
        with self.assertRaisesRegex(ValueError, "protected face occluded"):
            jobs.plan(self.load(), jobs.build())

    def test_socket_rotation_and_scale(self):
        self.data["objects"]["hero"].update(
            rot=[0, np.pi / 2, 0], scale=2, rightLocal=[0.3, 0.9, 0.35]
        )
        p = self.load()
        q = p.get("lamp", "pos", 2)
        np.testing.assert_allclose(q, [0.7, 1.8 + 0.016 * np.sin(7.4), -0.6], atol=1e-6)

    def test_conflicting_props(self):
        self.data["objects"]["second"] = {"type": "hammer"}
        self.data["attachments"]["second"] = ["hero", "right"]
        p = self.load()
        with self.assertRaisesRegex(ValueError, "multiple props"):
            p.packet(p.shots[0])

    def test_release(self):
        self.data = read(jobs.ROOT / "projects/range/project.json")
        p = self.load()
        self.assertEqual(p.get("bow", "loaded", 0.74), 1)
        self.assertEqual(p.get("bow", "loaded", 0.75), 0)
        self.assertIsNone(perf.support_hand(p, "archer", "left", 0.75))
        np.testing.assert_allclose(
            perf.support_hand(p, "archer", "left", 0.74999999),
            p.get("bolt", "pos", 0.75),
            atol=0.00001,
        )
        v = np.subtract(p.get("bolt", "pos", 0.85), p.get("bolt", "pos", 0.75))
        np.testing.assert_allclose(v, [0.84, -0.04905, 0])
        self.assertEqual(p.get("bolt", "visible", 1.12), 0)
        jobs.plan(p, jobs.build())

    def test_speech(self):
        self.data["dialogue"] = [dict(line="words", at=0.25, take=1)]
        (self.root / "lines.json").write_text(
            json.dumps([["words", "hero", "a", 1, 1, "Go", "firm"]])
        )
        (self.root / "takes").mkdir()
        wav = self.root / "takes/words1.wav"
        wavfile.write(wav, 48000, np.int16(3000 * np.sin(np.arange(24000) * 0.04)))
        cues = dict(
            audio_sha256=jobs.digest(wav),
            mouthCues=[dict(start=0, end=0.25, value="D"), dict(start=0.25, end=0.5, value="X")],
        )
        wav.with_suffix(".json").write_text(json.dumps(cues))
        c = self.load().cues[0]
        self.assertEqual(perf.speech(c, 0.249), (0.0, 0.0))
        self.assertTrue(0 < perf.speech(c, 0.5)[0] < 1)
        self.assertEqual(perf.speech(c, 0.63)[0], 0)
        self.data["dialogue"][0]["offscreen"] = True
        self.assertEqual(perf.speech(self.load().cues[0], 0.36)[0], 0)
        (self.root / "casting.json").write_text('{"hero":{"voice":"b"}}')
        with self.assertRaisesRegex(ValueError, "voice mismatch"):
            self.load()
        (self.root / "casting.json").unlink()
        wavfile.write(wav, 48000, np.int16(3000 * np.cos(np.arange(24000) * 0.04)))
        with self.assertRaisesRegex(ValueError, "stale visemes"):
            self.load()

    def test_project_music_path(self):
        self.data["musicFile"] = "../other/sound.wav"
        with self.assertRaisesRegex(ValueError, "musicFile"):
            self.load()

    def test_aspects(self):
        for aspect, target in [
            ("square", (720, 720)),
            ("landscape", (1280, 720)),
            ("portrait", (720, 1280)),
        ]:
            self.data.update(aspect=aspect, supersample=2)
            p = self.load()
            self.assertEqual(dimensions(p, 720), target)
            self.assertEqual(sampling(p, 540), 1)
            self.assertEqual(sampling(p, 720), 2)
        self.data["supersample"] = 4
        with self.assertRaisesRegex(ValueError, "supersample"):
            self.load()

    def test_square_render(self):
        self.data["aspect"] = "square"
        p = self.load(12)
        raw = subprocess.check_output(
            [jobs.build(), "90", "render", "90"], input=p.packet(p.shots[0])
        )
        self.assertEqual(len(raw), p.shots[0][2] * 90 * 90 * 3)

    def test_approval_required_for_compact(self):
        with self.assertRaisesRegex(ValueError, "animatic"):
            release.gate("fixture", "compact", False, "missing")
