"""No voice recording, recognition model or network needed by these tests."""

import json
import shutil
import subprocess as sp
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

import numpy as np

from core import speech
from core.acting import acting, compile_tracks, subtitles
from core.fight import stage
from core.store import ROOT, publish, stable
from v1 import run


class Speech(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="speech Ω ")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.script = self.root / "script.json"
        self.cfg = speech.load(ROOT / "controls" / "speech.json")
        self.row = self.cfg["lines"][1]
        self.cfg["lines"] = [self.row]
        self.script.write_bytes(stable(self.cfg))
        self.wav = self.root / "warning.wav"
        self.write(48000)
        self.x, self.identity, self.path = speech.take(self.root, self.row)
        self.data = dict(
            identity=self.identity,
            engine="fixture",
            words=[
                dict(
                    word="step",
                    phones=[
                        ["S", 0, 3000],
                        ["T", 3000, 4000],
                        ["EH", 4000, 12700],
                        ["P", 12700, 12850],
                    ],
                ),
                dict(
                    word="back",
                    phones=[["B", 13000, 16900], ["AE", 16900, 31000], ["K", 31000, 37500]],
                ),
            ],
        )
        publish(self.path, stable(self.data))
        self.lines = [(self.row, self.x, self.data)]

    def write(self, n, rate=48000, level=5200):
        with wave.open(str(self.wav), "wb") as w:
            w.setparams((1, 2, rate, 0, "NONE", ""))
            w.writeframes((np.sin(np.arange(n) * 0.045) * level).astype("<i2").tobytes())

    def test_jobs_without_dependencies(self):
        r = json.loads(
            sp.check_output([sys.executable, "-S", ROOT / "v1.py", "speech-plan", self.script])
        )
        self.assertTrue(r["result"]["jobs"][0]["present"])
        self.assertEqual(r["paid_calls"], 0)

    def test_reuse_does_not_require_aligner(self):
        with patch("core.speech.align", side_effect=AssertionError):
            result = run(["speech-align", str(self.script)])
        self.assertEqual(result["created"], 0)
        self.assertEqual(len(result["closures"]), 2)

    def test_reject_stale_recording_text_role(self):
        for k, v in [("text", "Step."), ("role", "narrator")]:
            with self.subTest(k=k), self.assertRaisesRegex(ValueError, "speech-align"):
                speech.prepare(self.script, dict(lines=[dict(self.row, **{k: v})]))
        self.write(48000, level=7200)
        with self.assertRaisesRegex(ValueError, "speech-align"):
            speech.prepare(self.script, self.cfg)

    def test_hash_drift(self):
        publish(
            self.path, stable(dict(self.data, identity=dict(self.identity, audio_sha256="stale")))
        )
        with self.assertRaisesRegex(ValueError, "stale"):
            speech.prepare(self.script, self.cfg)

    def test_refuse_unsafe_jobs(self):
        for change in [
            dict(id="../outside"),
            dict(id="CON"),
            dict(start=False),
            dict(end=361),
            dict(gain_db=-100),
            dict(emotion="missing"),
            dict(text="!!!"),
        ]:
            self.script.write_bytes(stable(dict(self.cfg, lines=[dict(self.row, **change)])))
            with self.subTest(change=change), self.assertRaises(ValueError):
                speech.load(self.script)

    def test_no_double_booking(self):
        self.cfg["lines"].append(dict(self.row, id="other"))
        self.script.write_bytes(stable(self.cfg))
        with self.assertRaisesRegex(ValueError, "overlap"):
            speech.load(self.script)

    def test_take_bounds(self):
        for params in [(48001,), (48000, 44100), (4000, 48000, 0)]:
            self.write(*params)
            with self.assertRaises(ValueError):
                speech.take(self.root, self.row)

    def test_bad_phones(self):
        word = self.data["words"][0]
        for p in [
            [],
            [["XX", 0, 300]],
            [["M", -1, 3]],
            [["P", 0, 48001]],
            [["AA", 0, 13100]],
            [["AH", 1, 1]],
        ]:
            word["phones"] = p
            with self.assertRaises(ValueError):
                speech.validate(self.data, self.identity)

    def test_wrong_transcript(self):
        self.data["words"][0]["word"] = "stop"
        with self.assertRaisesRegex(ValueError, "transcript"):
            speech.validate(self.data, self.identity)

    def test_bilabial_and_rest(self):
        t = compile_tracks(self.lines)
        for c in t["closures"]:
            self.assertEqual(t["faces"][c["frame"]]["guard"]["open"], 0)
            self.assertLessEqual(abs(c["frame"] + 0.5 - c["center_sample"] / 1600), 0.5)
        self.assertTrue(t["faces"][96]["guard"]["open"] > 0)
        self.assertEqual(t["faces"][120]["guard"]["open"], 0)
        self.assertFalse(t["faces"][122])

    def test_pause_and_caption_timing(self):
        self.data["words"][1]["phones"] = [["B", 32600, 34000], ["AE", 34000, 45000]]
        t = compile_tracks(self.lines)
        self.assertEqual(len(t["cues"]), 2)
        self.assertEqual(t["faces"][106]["guard"]["open"], 0)
        self.assertIn(b"00:00:03,067", subtitles(t["cues"]))
        self.assertLessEqual(t["cues"][0]["end"], t["cues"][1]["start"])

    def test_narration_and_seek(self):
        self.row["role"] = "narrator"
        t = compile_tracks(self.lines)
        self.assertFalse(any(t["faces"]))
        self.assertFalse(t["closures"])
        self.assertTrue(t["cues"])
        self.assertEqual(acting(stage, t["faces"])(96)["guard"]["face"]["open"], 0)

    def test_actor_in_wrong_shot(self):
        self.row["role"] = "scout"
        with self.assertRaisesRegex(ValueError, "outside"):
            compile_tracks(self.lines)

    def test_emotion_without_mutating_pose(self):
        t = compile_tracks(self.lines)
        poses = stage(101)
        saved = poses["guard"]["face"].copy()
        p = acting(lambda _: poses, t["faces"])(101)
        self.assertNotEqual(p["guard"]["face"]["brow"], saved["brow"])
        self.assertEqual(saved, poses["guard"]["face"])

    def test_gain_does_not_change_picture(self):
        a = compile_tracks(self.lines)
        self.row["gain_db"] = -3
        b = compile_tracks(speech.prepare(self.script, self.cfg)[0])
        self.assertEqual(a, b)

    @unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg required")
    def test_offline_mix_and_corruption(self):
        args = [
            "speech",
            str(self.script),
            "--out",
            str(self.root / "out"),
            "--audio-only",
            "--budget",
            "0",
        ]
        r = run(args)

        def samples(name):
            with wave.open(r["files"][name + ".wav"]) as w:
                return np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(int)

        self.assertEqual(r["rendered_frames"], 0)
        self.assertTrue(run(args)["cached"])
        self.assertEqual(samples("mix").size, 2 * speech.TOTAL)
        self.assertFalse(samples("narration").any())
        np.testing.assert_array_equal(
            samples("mix"),
            sum(samples(s) for s in ("ambience", "narration", "dialogue", "effects")),
        )
        Path(r["files"]["captions.srt"]).write_text("changed")
        with self.assertRaisesRegex(ValueError, "damaged"):
            run(args)
