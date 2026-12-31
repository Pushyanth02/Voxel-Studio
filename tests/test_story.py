"""Small stories, real worker pixels and cache boundaries."""

import io
import json
import os
import subprocess as sp
import sys
import tempfile
import unittest
import wave
from pathlib import Path

import numpy as np
from PIL import Image

from core import checkpoints, lighting, models, story
from core.intake import intake
from core.sequence import Sequence, compile_shot, meter, mux, stamp
from core.staging import Stage
from core.store import ROOT, stable
from v1 import run


class ProjectTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(prefix="scene Ω ")
        self.addCleanup(d.cleanup)
        self.work = Path(d.name)
        self.file = self.work / "story.json"
        story.draft(ROOT / "examples/short.txt", self.file)
        self.doc = json.loads(self.file.read_bytes())

    def cmd(self, action, *args, rev=None, name="Book"):
        return run(
            [
                "--store",
                str(self.work / "local"),
                "story",
                action,
                name,
                *map(str, args),
            ]
            + (["--expect", rev] if rev else [])
        )

    def save(self, rev=None):
        self.file.write_bytes(stable(self.doc))
        return self.cmd("import", self.file, rev=rev)["revision"]

    def test_cli_stdlib(self):
        for action, args in [("import", [str(self.file)]), ("plan", [])]:
            p = sp.run(
                [
                    sys.executable,
                    "-S",
                    "v1.py",
                    "--store",
                    str(self.work / "no modules"),
                    "story",
                    action,
                    "Book",
                    *args,
                ],
                cwd=ROOT,
                env=dict(os.environ, PATH="", PYTHONDONTWRITEBYTECODE="1"),
                capture_output=True,
            )
            self.assertEqual(p.returncode, 0, p.stdout)
            self.assertEqual(json.loads(p.stdout)["result"]["rendered_frames"], 0)

    def test_export_rollback_isolation(self):
        rev = self.save()
        self.assertEqual(self.save(rev), rev)
        (self.work / "private.key").write_text("ignore")
        clean = self.work / "transfer"
        self.cmd("export", "--out", clean, rev=rev)
        self.assertEqual(list(clean.iterdir()), [clean / "story.json"])
        self.cmd("import", clean / "story.json", name="Other")
        self.doc["shots"][1]["lighting"] = {"bloom": 0.17}
        second = self.save(rev)
        with self.assertRaises(ValueError):
            self.save(rev)
        back = self.cmd("rollback", rev=second)
        self.assertNotEqual(back["revision"], rev)
        self.assertEqual(self.cmd("status", name="Other")["parent"], None)

    def test_traversal_and_unknown(self):
        self.doc["shots"][0]["take"] = "../no.wav"
        with self.assertRaises(ValueError):
            self.save()
        with self.assertRaises(ValueError):
            story.decode('{"a":1,"a":2}')
        with self.assertRaises(ValueError):
            self.cmd("status", name="../oops")

    def test_cast_and_frames(self):
        rev = self.save()
        for k, v in [
            ("frames", 0),
            ("camera", "unknown"),
            ("speaker", "absent"),
            ("actors", [{"id": "Uma"}, {"id": "Uma"}]),
            ("props", [{"id": "missing"}]),
        ]:
            raw = json.loads(stable(self.doc))
            raw["shots"][0][k] = v
            with self.assertRaises(ValueError):
                story.validate(raw, {})
        self.assertEqual(self.cmd("status")["revision"], rev)

    def test_scout_reuse(self):
        from unittest.mock import patch

        self.doc["shots"] = self.doc["shots"][:2]
        self.doc["shots"].append(dict(self.doc["shots"][0], id="reprise"))
        rev = self.save()
        with self.assertRaises(ValueError):
            self.cmd("scout", "--budget", 0, rev=rev)
        with patch("core.checkpoints.context", return_value=checkpoints.context()):
            a = self.cmd("scout", "--budget", 2, rev=rev)
            self.assertEqual(a["rendered_frames"], 2)
            self.assertEqual([m["index"] for m in a["metering"]], [0, 1, 2])
            with patch("core.checkpoints.context", side_effect=AssertionError):
                b = self.cmd("scout", "--budget", 0, rev=rev)
                self.assertFalse(b["runtime_rechecked"])
                self.assertEqual(b["metering"], a["metering"])
                path = Path(b["sheet"])
                path.write_bytes(b"broken")
                with self.assertRaises(ValueError):
                    self.cmd("scout", "--budget", 0, rev=rev)
            b = self.cmd("scout", "--budget", 1, rev=rev)
            self.assertEqual(b["rendered_frames"], 0)
            self.doc["shots"][1]["lighting"] = dict(volume=0.42)
            rev = self.save(rev)
            with self.assertRaises(ValueError):
                self.cmd("scout", "--budget", 0, rev=rev)
            c = self.cmd("scout", "--budget", 1, rev=rev)
            self.assertEqual(c["rendered_frames"], 1)
            self.assertNotEqual(c["sheet"], a["sheet"])

    def test_repeated_shots(self):
        shots = self.doc["shots"]
        shots.append(dict(shots[0], id="copy", text="New caption"))
        self.save()
        p = self.cmd("plan")
        self.assertEqual(p["frames"] - p["pending_frames"], shots[0]["frames"])
        self.assertEqual(p["next_budget"], 30)
        self.assertNotIn("copy", p["pending_by_shot"])

    def test_light_validation(self):
        for value in (
            dict(intensity=True),
            dict(bloom=-1),
            dict(radius=4),
            dict(threshold=[]),
            dict(exposure=[2, 4]),
            dict(fill=float("nan")),
            dict(typo=1),
        ):
            with self.assertRaises(ValueError):
                lighting.check(value)

    def test_lighting_priority_and_ease(self):
        config = lighting.resolve(
            {"set": "platform", "lighting": {"bloom": 0, "fill": 0.2}},
            {"lighting": {"exposure": [-1, 1], "fill": 0.4}},
        )
        self.assertEqual(config["bloom"], 0)
        self.assertEqual(config["fill"], 0.4)
        self.assertEqual(
            [float(lighting.packet(config, t).split()[1]) for t in (0, 0.25, 0.5, 1)],
            [-1, -0.6875, 0, 1],
        )

    def test_dependency_scope(self):
        def specs():
            return [stable(compile_shot(self.doc, s, {})) for s in self.doc["shots"]]

        before = specs()
        self.doc["shots"][0]["text"] = "Another line"
        self.assertEqual(before, specs())
        self.doc["cast"]["Teo"]["gear"] = ["cap", "pack"]
        changed = specs()
        self.assertEqual(before[0], changed[0])
        self.assertNotEqual(before[1:], changed[1:])
        self.doc["places"]["platform"]["lighting"] = {"key": 0.24}
        self.assertNotEqual(changed[0], specs()[0])
        self.assertEqual(changed[1:], specs()[1:])

    def test_take_and_offset(self):
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setparams((1, 2, 48000, 0, "NONE", "pcm"))
            w.writeframes(b"\x00\x12" * 3200)
        files = {"demo.wav": buf.getvalue()}
        shot = self.doc["shots"][0]
        shot.update(take="demo.wav", offset=3)
        story.validate(self.doc, files)
        spec = compile_shot(self.doc, shot, files)
        self.assertEqual(spec["mouth"][0], 0)
        self.assertGreater(spec["mouth"][3], 0.5)
        shot["offset"] = shot["frames"] - 1
        with self.assertRaises(ValueError):
            story.validate(self.doc, files)

    def test_time_and_limits(self):
        self.assertEqual(stamp(48000 * 78 + 24000), "00:01:18,500")
        self.doc["shots"] = [
            dict(self.doc["shots"][0], id=f"s{i}", frames=1800) for i in range(30)
        ]
        self.assertEqual(story.validate(self.doc, {}), 54000)
        self.doc["shots"].append(dict(self.doc["shots"][0], id="one_more", frames=1))
        with self.assertRaises(ValueError):
            story.validate(self.doc, {})

    def test_merged_volume(self):
        rows = models.merge(
            {(x, y, z): 17 for x in range(3) for y in range(2) for z in range(2)}, 0.1
        )
        self.assertEqual(rows, [[0, 0.1, 0, 0.3, 0.2, 0.2, 17]])

    def test_bake_both_formats(self):
        assets = ROOT / "examples/props"
        for stem, fmt, mode in [("key", "vox", "cells"), ("prism", "glb", "surface")]:
            lock = self.work / stem
            r = intake(
                assets / (stem + "." + fmt), assets / (stem + ".policy.json"), lock
            )
            out = self.work / (stem + ".json")
            with self.assertRaises(ValueError):
                models.bake(lock, "0" * 64, out, 18)
            b = models.bake(lock, r["lock_sha256"], out, 18)
            self.assertEqual(b["method"], mode)
            self.assertLess(b["boxes"], b["cells"])
            models.validate(json.loads(out.read_bytes()))

    def test_meter(self):
        self.assertIn(
            "broad_highlights", meter(Image.new("RGB", (8, 8), "white"))["review"]
        )
        self.assertIn(
            "deep_shadows", meter(Image.new("RGB", (8, 8), "black"))["review"]
        )

    def test_corrupt_part_rejected(self):
        rev = self.save()
        from types import SimpleNamespace

        seq = Sequence(
            story.Story(self.work / "local", "Book"),
            rev,
            self.doc,
            {},
            SimpleNamespace(edge=270, aspect="portrait", quality="fast"),
        )
        k = next(seq.spans())[-1]
        seq.parts.mkdir()
        part = seq.part(k)
        part.write_bytes(b"bad")
        part.with_suffix(".sha256").write_text("0" * 64)
        self.assertFalse(seq.valid(k))

    def test_native_photometry(self):
        worker, _ = checkpoints.context()
        shot = self.doc["shots"][0]
        shot["props"] = [dict(id="lamp", x=1.24, z=-1.4)]
        spec = compile_shot(self.doc, shot, {})
        stage = Stage(spec, {}, "landscape")
        frames = []
        for setting in (
            {"bloom": 0},
            {"bloom": 1},
            {"bloom": 0, "intensity": 0.35},
            {"bloom": 0, "exposure": 1},
            {"bloom": 1, "threshold": 2},
            {"bloom": 0, "lamps": 0},
        ):
            spec["lighting"] = dict(lighting.BASE, **setting)
            frames.append(stage.frame(22))

        def raw(lanes):
            return sp.check_output(
                [worker, "480", "270", "1", str(lanes)],
                input=(stage.header + "".join(frames)).encode(),
                timeout=60,
            )

        buf = raw(1)
        self.assertEqual(buf, raw(2))
        neutral, halo, dim, bright, cut, no_lamp = np.frombuffer(buf, np.uint8).reshape(
            len(frames), 270, 480, 3
        )
        self.assertGreater(halo.mean(), neutral.mean())
        self.assertGreater(halo.mean(), cut.mean())
        self.assertGreater(bright.mean(), neutral.mean())
        self.assertLess(dim.mean(), neutral.mean())
        self.assertLess(no_lamp.mean(), neutral.mean())

    def test_sparse_caption_mux_is_stable(self):
        part = self.work / "second.h264"
        sp.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "color=s=480x270:r=30:d=1",
                "-c:v",
                "libx264",
                "-threads",
                "1",
                "-bf",
                "0",
                "-f",
                "h264",
                part,
            ],
            check=True,
        )
        shots = [
            dict(frames=30, text="One"),
            dict(frames=360),
            dict(frames=60, text="Two"),
        ]
        movies = []
        for i in range(2):
            dest = self.work / str(i)
            dest.mkdir()
            movie, streams = mux(
                dest, [part] * 15, shots, {}, dict(width=480, height=270), 450
            )
            self.assertEqual(streams[-1]["codec_name"], "mov_text")
            movies.append(movie.read_bytes())
        self.assertEqual(*movies)

    def test_short_render_resume_and_replay(self):
        self.doc["shots"] = self.doc["shots"][:2]
        for s in self.doc["shots"]:
            s.update(frames=3)
        rev = self.save()
        self.assertEqual(self.cmd("render", "--budget", 3, rev=rev)["stage"], "paused")
        self.assertEqual(self.cmd("plan")["pending_frames"], 3)
        a = self.cmd("render", "--budget", 3, rev=rev)
        self.assertEqual(a["reused_frames"], 3)
        self.assertEqual(a["sha256"], self.cmd("result", rev=rev)["sha256"])
        self.doc["shots"][1]["lighting"] = {"bloom": 0}
        rev = self.save(rev)
        self.assertEqual(self.cmd("plan")["pending_by_shot"], {"cut2": [[0, 3]]})
        self.assertNotEqual(
            a["sha256"], self.cmd("render", "--budget", 3, rev=rev)["sha256"]
        )
