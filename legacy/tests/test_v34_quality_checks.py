"""Unit tests verifying all 15 Voxel Studio 3.4 Part 2 post-mortem quality checks."""
from __future__ import annotations

import unittest
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.v34_director_audit import (
    audit_scene_v34,
    audit_episode_continuity,
    validate_render_master,
)


def _bg_props(n: int = 16) -> dict:
    return {f"pillar_{i}": {"type": "box", "pos": [float(i), 0.0, 10.0], "size": [1, 3, 1]} for i in range(n)}


class TestV34QualityChecks(unittest.TestCase):
    def _codes(self, findings: list[dict]) -> set[str]:
        return {f["code"] for f in findings}

    def test_01_character_identity_collision(self):
        proj = {
            "id": "t1",
            "objects": {
                **_bg_props(),
                "leo": {"type": "actor", "hair": "#1A1E2E", "shirt": "#2A6B84", "pants": "#22243A"},
                "kai": {"type": "actor", "hair": "#1C2030", "shirt": "#2C6D86", "pants": "#24263C"},
            },
        }
        self.assertIn("CHAR_IDENTITY_COLLISION", self._codes(audit_scene_v34(proj)))
        proj["objects"]["kai"]["hair"] = "#F2C138"
        proj["objects"]["kai"]["shirt"] = "#1E8E68"
        self.assertNotIn("CHAR_IDENTITY_COLLISION", self._codes(audit_scene_v34(proj)))

    def test_02_character_continuity_drift(self):
        s1 = {"id": "s1", "objects": {"kai": {"type": "actor", "hair": "#F2C138", "shirt": "#1E8E68"}}}
        s2 = {"id": "s2", "objects": {"kai": {"type": "actor", "hair": "#111111", "shirt": "#1E8E68"}}}
        self.assertIn("CHAR_CONTINUITY_DRIFT", self._codes(audit_episode_continuity([s1, s2])))
        s2["objects"]["kai"]["hair"] = "#F2C138"
        self.assertNotIn("CHAR_CONTINUITY_DRIFT", self._codes(audit_episode_continuity([s1, s2])))

    def test_03_bow_one_handed_grip(self):
        proj = {
            "id": "t3",
            "objects": {
                **_bg_props(),
                "mina": {"type": "actor", "pos": [0, 0, 0]},
                "frost_bow": {"type": "prop", "kind": "frostbow"},
            },
            "attachments": {"frost_bow": {"parent": "mina", "bone": "lhand", "offset": [0, 0, 0]}},
        }
        self.assertIn("BOW_ONE_HANDED_GRIP", self._codes(audit_scene_v34(proj)))
        proj["objects"]["mina"]["lhand"] = [[0.0, -0.2, 1.1, 0.3]]
        proj["objects"]["mina"]["rhand"] = [[0.0, 0.1, 1.1, 0.1]]
        self.assertNotIn("BOW_ONE_HANDED_GRIP", self._codes(audit_scene_v34(proj)))

    def test_04_weapon_unnatural_pose(self):
        proj = {
            "id": "t4",
            "objects": {
                **_bg_props(),
                "rex": {"type": "actor", "pos": [0, 0, 0]},
                "infernal_sword": {"type": "prop", "kind": "infernal"},
            },
            "attachments": {"infernal_sword": {"parent": "rex", "bone": "rhand", "offset": [0.5, 0.0, 0.0], "rot": [0, 0, 0]}},
            "shots": [{"id": "city_battle", "start": 0.0, "end": 3.0}],
        }
        self.assertIn("WEAPON_UNNATURAL_POSE", self._codes(audit_scene_v34(proj)))
        proj["attachments"]["infernal_sword"]["offset"] = [0.02, 0.0, 0.04]
        proj["attachments"]["infernal_sword"]["rot"] = [0.45, -0.2, 0.1]
        self.assertNotIn("WEAPON_UNNATURAL_POSE", self._codes(audit_scene_v34(proj)))

    def test_05_camera_no_closeup_variety(self):
        shots = [
            {"id": f"wide_{i}", "start": i * 2.0, "end": (i + 1) * 2.0,
             "camera": {"pos": [0, 3, 12], "target": [0, 1.2, 0], "fov": 52}}
            for i in range(4)
        ]
        proj = {"id": "t5", "objects": _bg_props(), "shots": shots}
        self.assertIn("CAMERA_NO_CLOSEUP_VARIETY", self._codes(audit_scene_v34(proj)))
        shots[2]["camera"] = {"pos": [0, 1.5, 2.5], "target": [0, 1.3, 0], "fov": 40}
        self.assertNotIn("CAMERA_NO_CLOSEUP_VARIETY", self._codes(audit_scene_v34(proj)))

    def test_06_reaction_shot_too_short(self):
        proj = {
            "id": "t6",
            "objects": _bg_props(),
            "shots": [{"id": "kai_left_side_reaction", "start": 0.0, "end": 0.67, "action": "Kai reaction callout"}],
        }
        self.assertIn("REACTION_SHOT_TOO_SHORT", self._codes(audit_scene_v34(proj)))
        proj["shots"][0]["end"] = 1.15
        self.assertNotIn("REACTION_SHOT_TOO_SHORT", self._codes(audit_scene_v34(proj)))

    def test_07_camera_hero_occlusion(self):
        proj = {
            "id": "t7",
            "objects": {
                **_bg_props(),
                "leo": {"type": "actor", "pos": [0.0, 0.0, 0.0]},
                "dungeon_boss": {"type": "actor", "pos": [0.0, 0.0, 2.5], "scale": 1.6},
            },
            "shots": [{"id": "combat", "start": 0.0, "end": 3.0, "camera": {"pos": [0.0, 1.5, 6.0], "target": [0.0, 1.1, 0.0]}}],
        }
        self.assertIn("CAMERA_HERO_OCCLUSION", self._codes(audit_scene_v34(proj)))
        # Reposition camera laterally so monster no longer blocks Leo
        proj["shots"][0]["camera"]["pos"] = [4.0, 1.6, 5.0]
        self.assertNotIn("CAMERA_HERO_OCCLUSION", self._codes(audit_scene_v34(proj)))

    def test_08_grounded_animal_float(self):
        proj = {
            "id": "t8",
            "objects": {
                **_bg_props(),
                "chicken": {"type": "actor", "pos": [[0.0, -2.0, 0.35, 0.0], [2.0, 2.0, 0.35, 0.0]]},
            },
        }
        self.assertIn("GROUNDED_ANIMAL_FLOAT", self._codes(audit_scene_v34(proj)))
        proj["objects"]["chicken"]["pos"] = [[0.0, -2.0, 0.0, 0.0], [2.0, 2.0, 0.0, 0.0]]
        proj["objects"]["chicken"]["step"] = [[0.0, 0.0], [0.5, 0.8], [1.0, -0.8]]
        self.assertNotIn("GROUNDED_ANIMAL_FLOAT", self._codes(audit_scene_v34(proj)))

    def test_09_magic_ability_no_telegraph(self):
        proj = {
            "id": "t9",
            "objects": _bg_props(),
            "shots": [{"id": "echo_blast", "start": 0.0, "end": 3.0, "action": "Leo unleashes bell echo shockwave"}],
        }
        self.assertIn("MAGIC_ABILITY_NO_TELEGRAPH", self._codes(audit_scene_v34(proj)))
        proj["overlays"] = [{"start": 0.5, "end": 2.5, "title": "ECHO RECORDED"}]
        self.assertNotIn("MAGIC_ABILITY_NO_TELEGRAPH", self._codes(audit_scene_v34(proj)))

    def test_10_destruction_timing_desync(self):
        proj = {
            "id": "t10",
            "objects": {
                **_bg_props(),
                "woodlog_1": {"type": "prop", "pos": [[0.0, 0, 0, 0], [3.0, 0, 0, 0], [3.3, 1.2, 0.4, 0]]},
            },
            "sounds": [{"at": 1.0, "type": "impact"}],
        }
        self.assertIn("DESTRUCTION_TIMING_DESYNC", self._codes(audit_scene_v34(proj)))
        proj["sounds"].append({"at": 2.95, "type": "strike"})
        self.assertNotIn("DESTRUCTION_TIMING_DESYNC", self._codes(audit_scene_v34(proj)))

    def test_11_empty_background_density(self):
        proj = {"id": "t11", "objects": {"leo": {"type": "actor", "pos": [0, 0, 0]}, "ground": {"type": "box", "pos": [0, 0, 0]}}}
        self.assertIn("EMPTY_BACKGROUND_DENSITY", self._codes(audit_scene_v34(proj)))
        proj["objects"].update(_bg_props(15))
        self.assertNotIn("EMPTY_BACKGROUND_DENSITY", self._codes(audit_scene_v34(proj)))

    def test_12_action_sfx_desync(self):
        proj = {
            "id": "t12",
            "objects": _bg_props(),
            "shots": [{"id": "chop", "start": 0.0, "end": 3.0, "action": "Mom chops log with axe strike"}],
            "sounds": [],
        }
        self.assertIn("ACTION_SFX_DESYNC", self._codes(audit_scene_v34(proj)))
        proj["sounds"] = [{"at": 1.2, "type": "strike"}]
        self.assertNotIn("ACTION_SFX_DESYNC", self._codes(audit_scene_v34(proj)))

    def test_13_caption_subject_overlap(self):
        proj = {
            "id": "t13",
            "objects": _bg_props(),
            "shots": [{"id": "chicken_walk", "start": 0.0, "end": 3.0, "camera": {"pos": [0, 1.0, 4.0], "target": [0, 0.35, 0]}}],
        }
        self.assertIn("CAPTION_SUBJECT_OVERLAP", self._codes(audit_scene_v34(proj)))
        proj["shots"][0]["captionSafeY"] = 24
        self.assertNotIn("CAPTION_SUBJECT_OVERLAP", self._codes(audit_scene_v34(proj)))

    def test_14_shot_pacing_too_long(self):
        proj = {
            "id": "t14",
            "objects": _bg_props(),
            "shots": [{"id": "long_fight", "start": 0.0, "end": 14.0, "action": "Fight sequence"}],
        }
        self.assertIn("SHOT_PACING_TOO_LONG", self._codes(audit_scene_v34(proj)))
        proj["shots"][0]["end"] = 4.5
        self.assertNotIn("SHOT_PACING_TOO_LONG", self._codes(audit_scene_v34(proj)))

    def test_15_render_master_validator_missing_file(self):
        findings = validate_render_master("/tmp/nonexistent_master_v34.mp4")
        self.assertIn("RENDER_MASTER_SPEC_ERROR", self._codes(findings))


if __name__ == "__main__":
    unittest.main()
