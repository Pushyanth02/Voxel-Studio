"""Integration, contract, and V2.1 upgrade tests using isolated synthetic project copies."""

from pathlib import Path
import json, math, unittest, shutil, tempfile, wave, subprocess as sp
from unittest.mock import patch
import numpy as np
from pipeline import delivery, history, jobs, sound
from pipeline.timeline import Project, read, curve, RIGS, KINDS


def _write_wav(path, seconds=0.45, hz=220.0, sr=24000):
    t = np.arange(int(seconds * sr), dtype=np.float32) / sr
    sig = (0.35 * np.sin(2 * math.pi * hz * t) * np.hanning(len(t)) * 32767).astype("<i2")
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(sr)
        f.writeframes(sig.tobytes())


def _make_synthetic_project(root):
    root.mkdir(parents=True, exist_ok=True)
    _write_wav(root / "takes" / "line11.wav", 0.45, 220.0)
    _write_wav(root / "takes" / "line21.wav", 0.45, 260.0)
    proj = {
        "version": 2,
        "id": "demo",
        "title": "Synthetic Contract Test",
        "set": "forge",
        "duration": 3.0,
        "initial": {"iron": "bent", "trust": "calm"},
        "goals": {"iron": "straight", "trust": "calm"},
        "objects": {
            "hero": {
                "type": "actor",
                "rig": "guard",
                "pos": [0.0, 0.0, 0.3],
                "rot": [0.0, 0.0, 0.0],
                "right": [[0.0, 0.15, 0.88, 0.35], [1.5, 0.0, 0.72, 0.05], [3.0, 0.15, 0.88, 0.35]],
            },
            "hammer": {
                "type": "hammer",
                "rot": [0.0, 0.0, 0.0],
                "scale": 1.0,
            },
            "blank": {
                "type": "blade",
                "pos": [-0.2075, 1.03, 0.05],
                "bend": [[0.0, 0.12], [1.5, 0.0], [3.0, 0.0]],
            },
            "bell": {
                "type": "bell",
                "pos": [0.4, 0.8, 0.2],
                "glow": 0.4,
            },
        },
        "attachments": {"hammer": ["hero", "right"]},
        "holds": [
            {"a": ["hero", "right"], "b": ["hammer", "pos"], "range": [0.0, 3.0], "offset": [0, 0, 0]}
        ],
        "contacts": [{"tool": "hammer", "target": "blank", "at": 1.5}],

        "dialogue": [
            {"line": "line1", "take": 1, "at": 0.2},
            {"line": "line2", "take": 1, "at": 1.8},
        ],
        "sounds": [
            {"type": "strike", "at": 1.5},
            {"type": "ui", "at": 1.6},
            {"type": "magic", "at": 0.3},
        ],
        "music": [[0.0, 48, 55, 60]],
        "overlays": [
            {
                "start": 1.5,
                "end": 2.6,
                "title": "INFERNAL GREATSWORD",
                "subtitle": "LEGENDARY",
                "style": "system",
                "accent": "#FF6A00",
                "y": 0.22,
            }
        ],
        "shots": [
            {
                "id": "open",
                "start": 0.0,
                "end": 1.5,
                "cause": "forge begins",
                "action": "hero lifts hammer",
                "reaction": "steel glows",
                "camera": [[0.0, 0.0, 1.2, 2.4, 0.0, 0.9, 0.0, 2.1, 0.0], [1.0, 0.0, 1.2, 2.2, 0.0, 0.9, 0.0, 2.1, 0.0]],
                "requires": {"iron": "bent"},
                "effects": {},
                "evidence": [
                    {
                        "at": 0.5,
                        "fact": {"iron": "bent"},
                        "object": "blank",
                        "channel": "bend",
                        "range": [0.05, 0.2],
                    }
                ],
            },
            {
                "id": "finish",
                "start": 1.5,
                "end": 3.0,
                "cause": "strike lands",
                "action": "hammer flattens blade",
                "reaction": "hero inspects straight edge",
                "camera": [[0.0, 0.0, 1.2, 2.2, 0.0, 0.9, 0.0, 2.1, 0.0], [1.0, 0.0, 1.2, 2.0, 0.0, 0.9, 0.0, 2.1, 0.0]],
                "requires": {"iron": "bent"},
                "effects": {"iron": "straight"},
                "evidence": [
                    {
                        "at": 2.0,
                        "fact": {"iron": "straight"},
                        "object": "blank",
                        "channel": "bend",
                        "range": [-0.01, 0.01],
                    }
                ],
            },
        ],
    }
    lines_data = [
        ["line1", "hero", "af_heart", 1.0, 1.0, "Strike true.", "firm"],
        ["line2", "hero", "af_heart", 1.0, 1.0, "It holds.", "calm"],
    ]
    (root / "lines.json").write_text(json.dumps(lines_data), encoding="utf8")
    (root / "project.json").write_text(json.dumps(proj), encoding="utf8")
    return proj


class Contracts(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.root = self.base / "demo"
        self.p = _make_synthetic_project(self.root)

    def load(self):
        (self.root / "project.json").write_text(json.dumps(self.p), encoding="utf8")
        return Project(self.root, 30)

    def test_master(self):
        p = self.load()
        self.assertEqual((p.frames, len(p.shots), len(p.cues)), (90, 2, 2))
        self.assertLess(max(p.metrics.values()), 0.015)
        self.assertEqual(p.samples, 144000)

    def test_continuity(self):
        self.p["shots"][1]["requires"]["iron"] = "straight"
        self.assertRaisesRegex(ValueError, "need iron", self.load)

    def test_false_story_fact(self):
        self.p["objects"]["blank"]["bend"] = 0
        self.assertRaisesRegex(ValueError, "visual evidence mismatch", self.load)

    def test_offscreen_payoff(self):
        self.p["shots"][1]["evidence"][0]["worldOffset"] = [4.0, 0, 0]
        self.assertRaisesRegex(ValueError, "evidence out of frame", self.load)

    def test_goal(self):
        self.p["goals"]["trust"] = "doubt"
        self.assertRaisesRegex(ValueError, "ending", self.load)

    def test_causality(self):
        self.p["shots"][1]["cause"] = " "
        self.assertRaisesRegex(ValueError, "missing cause", self.load)

    def test_tracking(self):
        self.p["holds"][0]["offset"][0] += 0.1
        self.assertRaisesRegex(ValueError, "drift", self.load)

    def test_strike(self):
        self.p["objects"]["blank"]["pos"] = [2, 3, 4]
        self.assertRaisesRegex(ValueError, "misses", self.load)

    def test_foley(self):
        self.p["sounds"] = []
        self.assertRaisesRegex(ValueError, "synchronized", self.load)

    def test_overlap(self):
        self.p["dialogue"][1]["at"] = self.p["dialogue"][0]["at"]
        self.assertRaisesRegex(ValueError, "overlap", self.load)

    def test_bad_keys(self):
        self.assertRaisesRegex(ValueError, "bad keyframes", curve, [[0, 0], [0, 1]], 1, 1)

    def test_cache_isolation(self):
        old = self.load()
        self.p["shots"][0]["camera"][0][1] += 0.1
        new = self.load()
        self.assertNotEqual(old.packet(old.shots[0]), new.packet(new.shots[0]))
        self.assertEqual(old.packet(old.shots[1]), new.packet(new.shots[1]))

    def test_cpp_reach(self):
        root = self.base / "starter"
        shutil.copytree(jobs.ROOT / "projects/starter", root)
        d = read(root / "project.json")
        d["objects"]["hero"]["left"] = [4, 8, 4]
        (root / "project.json").write_text(json.dumps(d), encoding="utf8")
        p = Project(root, 12)
        r = sp.run([jobs.build(), "90", "check"], input=p.packet(p.shots[0]), capture_output=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn(b"unreachable hand", r.stderr)

    def test_budget(self):
        p = self.load()
        worker = jobs.build()
        with patch.object(jobs, "ROOT", self.base):
            self.assertRaisesRegex(
                ValueError,
                "exceed budget",
                jobs.render,
                p,
                worker,
                [("miss", 45, p.packet(p.shots[0]))],
                270,
                1,
                0,
            )

    def test_feedback(self):
        with patch.object(history, "ROOT", self.base):
            history.note("demo", "finish", "Check the smile")
            history.record(
                "demo",
                "final",
                dict(
                    flags=["open possible freeze"],
                    motion=[dict(id="open")],
                    cache=[dict(cached=False, frames=10, seconds=5)],
                ),
            )
            r = history.learn("demo", "final")
            self.assertEqual(r["priority"], ["finish", "open"])
            self.assertEqual(r["seconds_per_frame"], 0.5)
            self.assertFalse(history.learn("starter", "final")["priority"])

    def test_bounded_tuning(self):
        with patch.object(history, "ROOT", self.base):
            for loudness in (-16.2, -15.5, -15.6):
                history.record(
                    "demo", "final", dict(flags=[], motion=[], expected_lufs=-15, lufs=loudness)
                )
            self.assertEqual(history.learn("demo", "final")["gain_trim_db"], 0.6)
            self.assertEqual(history.learn("demo", "preview")["gain_trim_db"], 0)

    def test_caption(self):
        self.assertEqual(
            delivery.wrap("Neither could I, when I started."),
            ("Neither could I,", "when I started."),
        )
        self.assertEqual(delivery.stamp(48000 * 61), "00:01:01,000")

    def test_v21_rigs_and_assets_check(self):
        self.assertGreaterEqual(len(RIGS), 11)
        self.assertGreaterEqual(len(KINDS), 24)
        for kind in ("bell", "woodsword", "infernal", "dagger", "frostbow", "book", "dragon", "statue", "monster"):
            self.assertIn(kind, KINDS)
        p = self.load()
        worker = jobs.build()
        r = sp.run([worker, "90", "check"], input=p.packet(p.shots[0]), capture_output=True)
        self.assertEqual(r.returncode, 0, r.stderr.decode("utf8", "ignore"))

    def test_v21_sound_types_and_mix(self):
        self.p["sounds"] = [
            {"type": t, "at": 0.25 * i + 0.1}
            for i, t in enumerate(["strike", "cloth", "bell", "step", "whoosh", "impact", "ui", "magic", "horn"])
        ]
        self.p["sounds"][0]["at"] = 1.5
        p = self.load()
        out = self.base / "audio_out"
        out.mkdir()
        sound.mix(p, out)
        for stem in ("dialogue.wav", "music.wav", "effects.wav", "mix.wav"):
            self.assertTrue((out / stem).exists())
            self.assertGreater((out / stem).stat().st_size, 1000)

    def test_v21_overlays_safe_zone_and_render(self):
        p = self.load()
        out = self.base / "ov_out"
        out.mkdir()
        cards = delivery.render_overlays(p, 540, out)
        self.assertEqual(len(cards), 1)
        self.assertTrue(cards[0][0].exists())
        # Out-of-safe-zone overlay should fail validation
        self.p["overlays"][0]["y"] = 0.92
        self.assertRaisesRegex(ValueError, "safe zone", self.load)



    def test_v24_frame_audit_detects_blockage_and_passes_clean(self):
        import importlib.util, subprocess, tempfile
        fa_path = Path(__file__).resolve().parent.parent / "tools" / "frame_audit.py"
        spec = importlib.util.spec_from_file_location("frame_audit", fa_path)
        fa = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(fa)

        with tempfile.TemporaryDirectory() as td:
            tdp = Path(td)
            blocked_mp4 = tdp / "blocked.mp4"
            subprocess.check_call([
                "ffmpeg", "-y", "-f", "lavfi", "-i", "color=c=0x882222:s=270x480:d=2:r=10",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", str(blocked_mp4), "-loglevel", "error"
            ])
            rep = fa.audit_video(blocked_mp4, step=1.0)
            self.assertEqual(rep["status"], "WARN")
            self.assertTrue(any("CAMERA_BLOCKAGE" in ";".join(i["flags"]) for i in rep["issues"]))

            clean_mp4 = tdp / "clean.mp4"
            subprocess.check_call([
                "ffmpeg", "-y", "-f", "lavfi", "-i", "nullsrc=s=270x480:d=2:r=10,geq=r='128+100*sin(X/15+T*4)':g='128+100*cos(Y/18+T*3)':b='128+100*sin((X+Y)/22+T*5)'",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", str(clean_mp4), "-loglevel", "error"
            ])
            rep2 = fa.audit_video(clean_mp4, step=1.0)
            self.assertEqual(rep2["status"], "PASS")
            self.assertEqual(rep2["flagged_count"], 0)


    def test_v25_collision_audit_catches_hand_book_clipping(self):
        import importlib.util, json, tempfile
        ca_path = Path(__file__).resolve().parent.parent / "tools" / "collision_audit.py"
        spec = importlib.util.spec_from_file_location("collision_audit", ca_path)
        ca = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ca)

        with tempfile.TemporaryDirectory() as td:
            p_clip = Path(td) / "clip.json"
            p_clip.write_text(json.dumps({
                "shots": [{"id": "s1", "end": 1.0}],
                "attachments": {"book": ["priest", "left"]},
                "objects": {
                    "priest": {"type": "actor", "left": [0.0, 0.80, 0.30], "right": [0.05, 0.94, 0.33]},
                    "book": {"type": "book"}
                }
            }))
            rep = ca.audit_project_collisions(p_clip, step=0.5)
            self.assertEqual(rep["status"], "WARN")
            self.assertTrue(any("HAND_PROP_COLLISION" in w for w in rep["warnings"]))

            p_clean = Path(td) / "clean.json"
            p_clean.write_text(json.dumps({
                "shots": [{"id": "s1", "end": 1.0}],
                "attachments": {"book": ["priest", "left"]},
                "objects": {
                    "priest": {"type": "actor", "left": [0.0, 0.80, 0.30], "right": [0.34, 1.08, 0.38]},
                    "book": {"type": "book"}
                }
            }))
            rep2 = ca.audit_project_collisions(p_clean, step=0.5)
            self.assertEqual(rep2["status"], "PASS")

if __name__ == "__main__":
    unittest.main()
