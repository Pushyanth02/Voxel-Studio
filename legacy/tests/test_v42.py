"""4.2 regressions with isolated projects, media and caches."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image
from scipy.io.wavfile import write
from pipeline import jobs, continuity, voices
from pipeline.timeline import Project, read
from tools import frame_audit


class Upgrade(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.data = read(jobs.ROOT / "templates/default.json")
        self.hero = self.data["objects"]["hero"]
        self.shots = self.data["shots"]

    def load(self, fps=30):
        (self.root / "project.json").write_text(json.dumps(self.data))
        return Project(self.root, fps)

    def dialogue(self):
        (self.root / "takes").mkdir()
        wav = self.root / "takes/a1.wav"
        write(wav, 48000, np.int16(2800*np.sin(np.arange(12000)*.093)))
        (self.root / "lines.json").write_text(json.dumps([["a", "hero", "v", 1, 1, "Go", "soft"]]))
        self.data.update(requiredLines=["a"], dialogue=[dict(line="a", take=1, at=.25)])
        return wav

    def test_cast_lock_allows_motion_but_blocks_appearance(self):
        continuity.lock(self.load())
        self.hero.update(yaw=.02)
        with self.assertRaises(FileExistsError):
            continuity.lock(self.load())
        self.hero.update(shirt="#FF0033")
        with self.assertRaisesRegex(ValueError, "appearance"):
            self.load()

    def test_supplied_take_swap(self):
        wav = self.dialogue()
        continuity.lock(self.load())
        self.load(12)
        write(wav, 48000, np.int16(3500*np.sin(np.arange(12000)*.093)))
        with self.assertRaisesRegex(ValueError, "dialogue"):
            self.load()

    def test_cast_lock_detects_voice(self):
        self.dialogue()
        continuity.lock(self.load())
        (self.root / "lines.json").write_text(json.dumps([["a","hero","other",1,1,"Go","soft"]]))
        with self.assertRaisesRegex(ValueError, "voices"):
            self.load()

    def test_missing_narration_even_without_any_cues(self):
        self.data["requiredLines"] = ["ending"]
        with self.assertRaisesRegex(ValueError, "unscheduled required lines ending"):
            self.load()
        with self.assertRaisesRegex(ValueError, "unscheduled"):
            voices.make(self.root)

    def test_muted_dialogue(self):
        self.dialogue()
        self.data["dialogue"][0]["gain"] = 0
        with self.assertRaisesRegex(ValueError, "positive dialogue gain"):
            self.load()

    def test_acting_across_cuts_and_override(self):
        self.hero["acting"] = [dict(at=1.4, pose="alarm", blend=.4), dict(at=2.2, pose="neutral")]
        a, b = self.load(), self.load(12)
        self.assertGreater(a.get("hero", "shock", 1.5), 0)
        self.assertEqual(a.get("hero", "lean", 1.5), 0)
        self.assertAlmostEqual(a.get("hero", "shock", 1.6), .5)
        self.assertEqual(a.get("hero", "shock", 2), b.get("hero", "shock", 2))
        self.assertEqual(a.get("hero", "shock", 2.8), 0)
        self.assertAlmostEqual(a.get("hero", "mood", 2.3), .6)

    def test_marker_and_determinism(self):
        a = Project(jobs.ROOT / "projects/afterglow", 30)
        self.assertEqual(a.get("keeper", "shock", 1.95), 1)
        self.assertEqual(a.packet(a.shots[1]), a.packet(a.shots[1]))

    def test_reject_overlap(self):
        self.hero["acting"] = [dict(at=1, pose="hope"), dict(at=1.1, pose="relief")]
        with self.assertRaisesRegex(ValueError, "overlapping"):
            self.load()

    def test_cuts_and_attachment(self):
        self.shots[0]["hide"] = ["hero"]
        a = self.load()
        self.assertEqual(a.get("lamp", "visible", 1.59, 1), 0)
        self.assertEqual(a.get("lamp", "visible", 1.6, 1), 1)
        self.hero["shirt"] = "#445566"
        b = self.load()
        self.assertEqual(a.packet(a.shots[0]), b.packet(b.shots[0]))
        self.assertNotEqual(a.packet(a.shots[1]), b.packet(b.shots[1]))

    def test_static_hide_and_restore(self):
        self.data["objects"]["wall"] = dict(type="box", size=[1,1,1], color="#654321")
        self.shots[0]["hide"] = ["wall"]
        p = self.load()
        self.assertNotIn(b"-4 1 ", p.packet(p.shots[0]))
        self.assertIn(b"-4 1 ", p.packet(p.shots[1]))

    def test_protected_and_offscreen(self):
        self.shots[1]["hide"] = ["hero"]
        with self.assertRaisesRegex(ValueError, "hidden protected"):
            self.load()
        self.shots[1].pop("hide")
        self.shots[0]["hide"] = ["hero"]
        self.dialogue()
        with self.assertRaisesRegex(ValueError, "hidden speaker"):
            self.load()
        self.data["dialogue"][0]["offscreen"] = True
        self.load()

    def test_scope_cache_and_change(self):
        p, worker = self.load(12), jobs.build()
        with patch.object(jobs, "ROOT", self.root):
            result = jobs.plan(p, worker, 270, only="resolve")
            self.assertEqual([x[0] for x in result], ["resolve"])
            self.assertFalse(p.profile["resolve"]["check_cached"])
            jobs.plan(p, worker, 270)
            self.assertTrue(p.profile["resolve"]["check_cached"])
            self.shots[1]["look"] = "midnight"
            p = self.load(12)
            jobs.plan(p, worker, 270)
            self.assertFalse(p.profile["resolve"]["check_cached"])
            self.assertTrue(p.profile["approach"]["check_cached"])
            next((self.root/"build/checked").rglob("resolve*.json")).write_text("{}")
            jobs.plan(p, worker, 270, only="resolve")
            self.assertFalse(p.profile["resolve"]["check_cached"])

    def test_cache_integrity_and_zero_budget(self):
        p, worker = self.load(12), jobs.build()
        with patch.object(jobs, "ROOT", self.root):
            packets = jobs.plan(p, worker, 90, only="approach")
            frames = packets[0][1]
            self.assertEqual(jobs.estimate(p, worker, packets, 90)["uncached_frames"], frames)
            item = jobs.render(p, worker, packets, 90, 1, frames)[0]
            self.assertFalse(item["cached"])
            self.assertTrue(jobs.render(p, worker, packets, 90, 1, 0)[0]["cached"])
            file = self.root/"cache"/(item["key"] + ".mp4")
            file.with_suffix(".verified").write_bytes(b"bad")
            with patch.object(jobs, "verify_video", wraps=jobs.verify_video) as verify:
                jobs.render(p, worker, packets, 90, 1, 0)
                verify.assert_called_once()
            file.write_bytes(b"bad")
            with self.assertRaisesRegex(ValueError, "exceed budget"):
                jobs.render(p, worker, packets, 90, 1, 0)

    def test_audit_short_cut(self):
        video = self.root/"clip.mp4"
        subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","color=black:s=160x90:r=12:d=1",
                        "-c:v","libx264",video], check=True)
        proj = self.root/"timeline.json"
        proj.write_text(json.dumps(dict(shots=[dict(id="short",end=.25),dict(id="long",end=1)])))
        board = dict.fromkeys([0,1,2,3,7,11])
        report = frame_audit.audit_video(video, proj, grid=(12,12,board))
        self.assertTrue(all(board.values()))
        self.assertEqual(report["frames_checked"], 6)
        self.assertEqual([x["shot"] for x in report["issues"]], ["short"]*3 + ["long"]*3)

    def test_odd_image_edges_and_luma(self):
        a = Image.new("RGB", (9, 7), "white")
        b = Image.new("RGB", (9, 7), "black")
        self.assertEqual(frame_audit._frame_diff(a,b), 255)
        self.assertEqual(frame_audit._frame_metrics(a)["mean_edge"], 0)
        self.assertEqual(frame_audit._frame_metrics(b)["dark_frac"], 1)
