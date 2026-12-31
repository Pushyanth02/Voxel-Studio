"""Functional contracts for 2.6. No remote models, approvals or original story assets."""

import json, os, shutil, tempfile, unittest, wave
from pathlib import Path
from unittest.mock import patch
import numpy as np
from pipeline import jobs, delivery, assets, voices, release
from pipeline.timeline import Project, read


def put(path, data):
    path.write_text(json.dumps(data))


class Workflow(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.tmp = Path(t.name)
        self.root = self.tmp / "study"
        shutil.copytree(
            jobs.ROOT / "projects" / "duel", self.root, ignore=shutil.ignore_patterns("generated")
        )
        self.script = self.root / "project.json"
        self.assets = self.root / "assets.json"

    def sound(self, d):
        (self.root / "takes").mkdir(exist_ok=True)
        f = self.root / "takes" / "test1.wav"
        with wave.open(str(f), "wb") as w:
            w.setparams((1, 2, 48000, 0, "NONE", "NONE"))
            w.writeframes(
                (np.sin(0.03 * np.arange(round(48000 * d))) * 6000).astype("<i2").tobytes()
            )
        return f

    def test_lock_retime(self):
        put(self.root / "lines.json", [["test", "challenger", "rms", 1, 1, "A", "quiet"]])
        data = read(self.script)
        data["dialogue"] = [dict(line="test", at=0.1, take=1)]
        data["beats"][0]["at"] = "@test.end+1"
        put(self.script, data)
        for duration in [0.5, 0.6]:
            self.sound(duration)
            p = Project(self.root, 30)
            self.assertAlmostEqual(p.markers["breach"], 1.1 + duration)
            self.assertAlmostEqual(p.p["sounds"][-1]["at"], 1.1 + duration)
            self.assertEqual(p.shots[1][2], round((1 + duration) * 30))

    def test_hold_handoff(self):
        p = Project(self.root, 30)
        self.assertEqual(p.metrics["breach"], 0)
        for n, k in [("challenger", "left"), ("sabre", "rot"), ("defender", "right")]:
            np.testing.assert_allclose(p.get(n, k, 1.6), p.get(n, k, 1.65))
        self.assertNotEqual(p.get("defender", "right", 2.3), p.get("shield", "pos", 2.3))
        self.assertEqual(p.get("shield", "pos", 2.3), p.get("shield", "pos", 50 / 30))
        jobs.plan(p, jobs.build())
        self.assertEqual(
            p.profile["break"]["peak_boxes"] - p.profile["distance"]["peak_boxes"], 561
        )

    def test_missed_contact(self):
        data = read(self.script)
        data["beats"][0]["contact"]["tip"][1] = 1.5
        put(self.script, data)
        with self.assertRaisesRegex(ValueError, "misses"):
            Project(self.root, 30)

    def test_bad_marker(self):
        data = read(self.script)
        data["beats"][0]["at"] = "@unrecorded.end"
        put(self.script, data)
        with self.assertRaisesRegex(ValueError, "marker"):
            Project(self.root, 30)

    def test_same_packet(self):
        a = Project(self.root, 30)
        b = Project(self.root, 30)
        self.assertEqual(a.packet(a.shots[2]), b.packet(b.shots[2]))
        d = read(self.script)
        d["seed"] += 1
        put(self.script, d)
        c = Project(self.root, 30)
        self.assertNotEqual(c.packet(c.shots[2]), a.packet(a.shots[2]))

    def test_palette_pivot_size_and_snapshot(self):
        d = read(self.assets)
        for k, v, msg in [
            ("palette", ["#FFFFFF"], "palette"),
            ("size", [2, 18, 14], "extent"),
            ("pivot", [4, 0, 0], "pivot"),
            ("snapshots", ["bad", "bad"], "snapshot"),
        ]:
            with self.subTest(k=k):
                d = read(jobs.ROOT / "projects/duel/assets.json")
                d["models"]["buckler"][k] = v
                put(self.assets, d)
                with self.assertRaisesRegex(ValueError, msg):
                    Project(self.root, 30)

    def test_vox_roundtrip(self):
        p = Project(self.root, 30)
        shutil.copy(self.root / "generated/buckler.vox", self.root / "copy.vox")
        d = read(self.assets)
        m = d["models"]["buckler"]
        del m["recipe"]
        m["file"] = "copy.vox"
        put(self.assets, d)
        self.assertEqual(p.catalog, Project(self.root, 30).catalog)

    @unittest.skipUnless(
        shutil.which("vengi-voxconvert") and shutil.which("vengi-thumbnailer"),
        "optional vengi binaries",
    )
    def test_real_vengi(self):
        import subprocess

        p = Project(self.root, 30)
        subprocess.run(
            [
                "vengi-voxconvert",
                "--input",
                self.root / "generated/buckler.vox",
                "--output",
                self.root / "copy.qb",
            ],
            check=True,
        )
        d = read(self.assets)
        m = d["models"]["buckler"]
        del m["recipe"]
        m.update(file="copy.qb", vengiThumb=True)
        put(self.assets, d)
        self.assertEqual(p.catalog, Project(self.root, 30).catalog)
        self.assertTrue((self.root / "generated/buckler.vengi.png").exists())

    def test_dense_batch(self):
        d = dict(
            version=2,
            id="crowd",
            objects={},
            initial={},
            set="custom",
            shots=[
                dict(
                    id="wide",
                    cause="a",
                    action="b",
                    reaction="c",
                    requires={},
                    effects={},
                    end=0.2,
                    camera=[[0, 0, 1, 3, 0, 1, 0, 2, 0], [1, 0, 1, 3, 0, 1, 0, 2, 0]],
                )
            ],
        )
        put(self.script, d)
        put(
            self.assets,
            dict(
                models=dict(
                    tile=dict(unit=0.05, recipe=dict(op="box", size=[1, 1, 1], color="#FFCC00"))
                ),
                arrays=dict(
                    field=dict(model="tile", at=[-3, 0, -4], count=[160, 128], step=[0.05, 0.05])
                ),
            ),
        )
        p = Project(self.root, 30)
        packets = jobs.plan(p, jobs.build())
        self.assertEqual(p.profile["wide"]["static_boxes"], 20480)
        self.assertLess(len(packets[0][2].splitlines()[-1]), 100)

    def test_approval_stale_and_modified(self):
        with patch.object(release, "ROOT", self.tmp):
            title = release.location("fixture", "animatic", False)
            title.parent.mkdir(parents=True)
            title.write_bytes(b"one")
            put(title.with_suffix(".json"), dict(revision="a", master_sha256=jobs.digest(title)))
            with self.assertRaises(ValueError):
                release.gate("fixture", "preview", False, "a")
            release.approve(title, "a", "test receipt")
            release.gate("fixture", "preview", False, "a")
            with self.assertRaises(ValueError):
                release.gate("fixture", "final", False, "a")
            self.assertFalse(release.approved(title, "b"))
            title.write_bytes(b"two")
            self.assertFalse(release.approved(title, "a"))

    def test_cache_guard(self):
        with patch.object(release, "ROOT", self.tmp):
            folder = self.tmp / "cache"
            folder.mkdir()
            protected = jobs.sha(b"x")
            active = self.tmp / "output" / "fixture"
            active.mkdir(parents=True)
            put(active / "r.json", dict(cache=[dict(key=protected)]))
            for key in [protected, jobs.sha(b"y")]:
                f = folder / (key + ".mp4")
                f.write_bytes(b"fixture")
                r = f.with_suffix(".sha256")
                r.write_text(jobs.digest(f))
                for q in [f, r]:
                    os.utime(q, (1, 1))
            release.prune(1)
            self.assertTrue(f.exists())
            release.prune(1, True)
            self.assertFalse(f.exists())
            self.assertTrue((folder / (protected + ".mp4")).exists())

    def test_clone_consent(self):
        with patch.object(voices, "request") as request:
            with self.assertRaisesRegex(ValueError, "consent"):
                voices.synth("voicestudio", "line", "profile", {}, self.tmp)
            request.assert_not_called()

    def test_service_contracts(self):
        put(self.root / "lines.json", [["test", "challenger", "fixture", 1, 1, "Ready.", "low"]])
        put(
            self.root / "voices.json",
            dict(challenger=dict(model="engine", authorization="fixture only")),
        )
        d = read(self.script)
        d["dialogue"] = [dict(line="test", at=0.1, take=1)]
        put(self.script, d)
        src = self.sound(0.5)
        payload = src.read_bytes()
        src.unlink()
        with patch.object(
            voices, "request", side_effect=[payload, b'{"text":"ready"}', payload]
        ) as req:
            self.assertTrue(voices.make(self.root, "voicestudio", True)[0]["match"])
            voices.synth("coqui", "Ready.", "fixture", {}, self.tmp)
            self.assertEqual(
                [c.args[:2] for c in req.call_args_list],
                [(3900, "/v1/audio/speech"), (8000, "/transcribe"), (8001, "/synthesize")],
            )
            put(
                self.root / "lines.json",
                [["test", "challenger", "fixture", 1, 1, "Revised", "low"]],
            )
            with self.assertRaisesRegex(ValueError, "stale"):
                voices.make(self.root)

    def test_caption_boundaries(self):
        text = delivery.caption_text([dict(start=0, end=96000, words="Move quickly. " * 8)])
        chunks = text.strip().split("\n\n")
        self.assertTrue(all(3 <= len(c.splitlines()) <= 4 for c in chunks))
        self.assertIn("00:00:02,000", chunks[-1])

    def test_contact_must_be_framed(self):
        d = read(self.script)
        for k in d["shots"][2]["direct"]["path"]:
            k[6] += 1.1
        put(self.script, d)
        with self.assertRaisesRegex(ValueError, "out of frame"):
            Project(self.root, 30)

    def test_cast_choices(self):
        d = read(self.assets)
        d["cast"]["challenger"]["choices"] = {"scale": [0.99, 1, 1.01]}
        put(self.assets, d)
        first = Project(self.root, 30)
        self.assertEqual(
            first.objects["challenger"]["scale"],
            read(self.root / "generated/cast.json")["challenger"]["scale"],
        )
        self.assertEqual(first.objects["challenger"], Project(self.root, 30).objects["challenger"])

    def test_dataset_plan(self):
        from tools.prepare_dataset import plan

        (self.tmp / "preprocess.py").touch()
        commands = plan(self.tmp, self.tmp, "speech", self.tmp / "out")
        self.assertEqual(
            [c[-1] for c in commands],
            ["split_audio", "track_separation", "denoising", "diarization", "speaker_embedding"],
        )
        with self.assertRaises(ValueError):
            plan(self.tmp, self.tmp, "../x", self.tmp / "out")
