"""Unit and integration tests for Voxel Studio 2.6.1 upgrades."""

import json
import subprocess as sp
import tempfile
import unittest
from pathlib import Path
import numpy as np

from pipeline import jobs, sound, timeline
from pipeline.v261 import expand_project
from tools.qc_suite import run_qc_suite


class V261UpgradesTest(unittest.TestCase):
    def test_multiphase_attack_expansion_and_cpp_render(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            proj = {
                "version": 2,
                "id": "v261_atk",
                "title": "V261 Attack Test",
                "set": "forge",
                "initial": {"done": False},
                "goals": {"done": True},
                "objects": {
                    "hero": {
                        "type": "actor",
                        "rig": "nico",
                        "pos": [-0.5, 0, 0],
                        "right": [[0, -0.2, 0.9, 0.25], [1.0, 0.1, 1.0, 0.35], [2.0, -0.2, 0.9, 0.25]],
                        "shock": [[0, 0], [1.0, 0.9], [1.8, 0.1]],
                        "arch": [[0, 0], [1.2, 0.85]],
                    },
                    "blade_w": {"type": "woodsword", "pos": [[0, -0.2, 0.9, 0.25], [1.0, 0.1, 1.0, 0.35], [2.0, -0.2, 0.9, 0.25]]},
                    "foe": {"type": "actor", "rig": "felix", "pos": [0.5, 0, 0]},
                },
                "attacks": [
                    {
                        "at": 1.0,
                        "pos": [0.1, 1.0, 0.35],
                        "weapon": "blade_w",
                        "power": 1.2,
                        "material": "wood",
                        "element": "fire",
                        "targetElement": "ice",
                        "targetActor": "foe",
                        "damage": 0.65,
                        "impactFrames": 2,
                    }
                ],
                "shots": [
                    {
                        "id": "strike",
                        "end": 2.0,
                        "cause": "c",
                        "action": "a",
                        "reaction": "r",
                        "requires": {"done": False},
                        "effects": {"done": True},
                        "look": "lantern",
                        "punch": {"at": 1.0, "in": 2, "stay": 4, "out": 4, "zoom": 1.18},
                        "camera": [[0, 0, 1.4, 3.2, 0, 1.0, 0, 2.2, 0], [1, 0.1, 1.4, 3.0, 0, 1.0, 0, 2.2, 0]],
                    }
                ],
            }
            (root / "project.json").write_text(json.dumps(proj))
            p = timeline.Project(root, 12)
            # Verify multi-phase objects expanded
            for suffix in ("_charge", "_trail", "_burst", "_wave", "_sparks", "_residue"):
                self.assertIn("atk0" + suffix, p.objects)
            # Verify progressive damage applied to foe
            self.assertIn("damage", p.objects["foe"])
            # Verify C++20 worker validates & renders all new cases (25, 26, 27, 28, 29, -3)
            worker = jobs.build()
            pkt = p.packet(p.shots[0])
            self.assertIn(b"-3 1\n", pkt)  # impact frame accent
            self.assertIn(b"-3 3\n", pkt)  # lantern look
            r = sp.run([str(worker), "90", "check"], input=pkt, stdout=sp.PIPE, stderr=sp.PIPE)
            self.assertEqual(r.returncode, 0, r.stderr.decode(errors="replace"))

    def test_comedy_timing_and_serious_mode_suppression(self):
        proj = {
            "version": 2,
            "id": "v261_com",
            "set": "home",
            "objects": {
                "leo": {"type": "actor", "rig": "nico", "pos": [0, 0, 0]},
                "mom": {"type": "actor", "rig": "mother", "pos": [1, 0, 0]},
            },
            "profiles": {"mom": {"defaultArch": 0.35}},
            "comedyBeats": [
                {"at": 1.0, "actor": "leo", "witness": "mom", "sound": "pathetic_ding", "deadpan": True, "pause": 0.4},
                {"at": 3.0, "actor": "leo", "witness": "mom", "sound": "pathetic_ding", "deadpan": True},
            ],
            "shots": [
                {"id": "funny", "end": 2.0, "seriousMode": False},
                {"id": "tragic", "end": 4.0, "seriousMode": True},
            ],
        }
        exp = expand_project(proj)
        # Beat at 1.0s applied (music dip + sound + mom shock), beat at 3.0s suppressed by seriousMode
        self.assertEqual(len(exp["musicDips"]), 1)
        self.assertEqual(len(exp["sounds"]), 1)
        self.assertEqual(exp["sounds"][0]["type"], "pathetic_ding")
        self.assertIn("shock", exp["objects"]["mom"])

    def test_sound_dips_silence_and_perspective(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            proj = {
                "version": 2,
                "id": "v261_snd",
                "set": "home",
                "initial": {"done": False},
                "goals": {"done": True},
                "objects": {"a": {"type": "actor", "rig": "nico", "pos": [0, 0, 0]}},
                "music": [[0, 48, 52, 55]],
                "musicDips": [{"start": 0.5, "end": 1.0, "db": -30, "rampMs": 20}],
                "silence": [{"start": 1.2, "end": 1.6}],
                "sounds": [
                    {"at": 0.2, "type": "wood_crack"},
                    {"at": 0.4, "type": "stone_shatter"},
                    {"at": 0.6, "type": "pathetic_ding"},
                ],
                "shots": [
                    {"id": "s1", "end": 1.0, "cause": "c", "action": "a", "reaction": "r", "requires": {"done": False}, "effects": {}, "soundPerspective": "muffled", "camera": [[0, 0, 1, 3, 0, 1, 0, 2, 0], [1, 0.1, 1, 3, 0, 1, 0, 2, 0]]},
                    {"id": "s2", "end": 2.0, "cause": "c", "action": "a", "reaction": "r", "requires": {}, "effects": {"done": True}, "soundPerspective": "heartbeat", "camera": [[0, 0, 1, 3, 0, 1, 0, 2, 0], [1, 0.1, 1, 3, 0, 1, 0, 2, 0]]},
                ],
            }
            (root / "project.json").write_text(json.dumps(proj))
            p = timeline.Project(root, 12)
            out = root / "out"
            out.mkdir()
            sound.mix(p, out)
            self.assertTrue((out / "mix.wav").exists())
            self.assertTrue((out / "music.wav").exists())

    def test_qc_suite_detects_deterministic_issues_and_separates_creative(self):
        with tempfile.TemporaryDirectory() as td:
            p_path = Path(td) / "project.json"
            proj = {
                "version": 2,
                "id": "qc_test",
                "set": "forge",
                "vfxBudget": {"maxActiveVfx": 1},
                "objects": {
                    "hero": {"type": "actor", "rig": "nico", "mood": [[0.0, -0.8], [0.5, 0.8]], "gaze": [[0.0, 2.0]]},
                    "b1": {"type": "burst", "at": 1.0, "life": 0.4},
                    "b2": {"type": "wave", "at": 1.1, "life": 0.4},
                },
                "story": {
                    "setups": [{"id": "bell_rule", "mustResolveInEpisode": True}],
                    "payoffs": [],
                    "abilities": [{"id": "bell", "maxCharges": 1}],
                    "abilityUses": [{"ability": "bell", "chargesUsed": 2}],
                },
                "shots": [{"id": "long_shot", "end": 15.0}],
            }
            p_path.write_text(json.dumps(proj))
            res = run_qc_suite(p_path)
            self.assertFalse(res["deterministic_pass"])
            self.assertFalse(res["deterministic"]["vfx_visibility_budget"]["pass"])
            self.assertFalse(res["deterministic"]["expression_and_eye_audit"]["pass"])
            self.assertFalse(res["deterministic"]["emotional_continuity"]["pass"])
            self.assertFalse(res["deterministic"]["story_and_power_consistency"]["pass"])
            self.assertFalse(res["deterministic"]["retention_pacing"]["pass"])
            self.assertGreaterEqual(len(res["creative_review_prompts"]), 3)


if __name__ == "__main__":
    unittest.main()
