"""Unit tests for Voxel Studio 3.1 architecture, motion physics, and quality gate upgrades."""
import unittest

from tools.motion_physics import (
    compute_stride_track,
    enforce_hand_clearance,
    frame_combat_camera,
    parabolic_knockback,
    three_beat_swing,
)
from tools.quality_gate import audit_project
from tools.voxel_architect import build_ground_detail, build_ruined_wall, build_timber_cottage


class TestVoxelStudioV31Upgrades(unittest.TestCase):
    def test_timber_cottage_multi_layer_geometry(self):
        items = build_timber_cottage("leo_home", origin=(0, 0, -5))
        self.assertGreaterEqual(len(items), 20)
        names = {it["name"] for it in items}
        self.assertIn("leo_home_plinth", names)
        self.assertIn("leo_home_win_glass", names)
        self.assertIn("leo_home_chimney", names)
        self.assertTrue(all(it.get("static") is True for it in items))

    def test_ruined_wall_and_ground_reverse_backdrop(self):
        wall = build_ruined_wall("ruin", (0, 0, -4), seed=3)
        ground = build_ground_detail("yard", style="village", seed=11)
        self.assertGreaterEqual(len(wall), 12)
        self.assertTrue(any(it["pos"][2] >= 8.0 for it in ground))

    def test_parabolic_knockback_bounces_on_floor(self):
        tracks = parabolic_knockback((0, 0.5, 0), (3.0, 5.5, -2.0), t_start=1.0, duration=1.4, steps=10)
        ys = [pt[1][1] for pt in tracks["pos"]]
        self.assertGreater(max(ys), 1.5)
        self.assertGreaterEqual(min(ys), 0.0)

    def test_stride_track_and_three_beat_swing(self):
        step = compute_stride_track([[0.0, [0, 0, 0]], [1.0, [0, 0, -1.44]]])
        self.assertTrue(all(-1.0 <= k[1] <= 1.0 for k in step) and max(abs(k[1]) for k in step) > 0.5)
        swing = three_beat_swing((0.4, 0.9, 0.3), (0.5, 1.3, -0.2), (0.3, 1.0, 0.7), (0.2, 0.8, 0.5), t_impact=2.0)
        self.assertEqual(len(swing), 5)
        self.assertEqual(swing[2][1], swing[3][1])  # Hitstop hold frame

    def test_hand_clearance_and_combat_camera(self):
        safe = enforce_hand_clearance((0.25, 1.32, 0.15), side="right")
        self.assertGreaterEqual(abs(safe[0]), 0.38)
        cam = frame_combat_camera((0, 0, 0), (0, 0, -4))
        self.assertGreater(abs(cam["pos"][0]), 2.5)  # 3/4 lateral offset

    def test_quality_gate_catches_all_antipatterns(self):
        bad_project = {
            "shots": [
                {
                    "name": "bad_shot",
                    "items": [
                        {"name": "cottage_wall", "type": "box", "pos": [0, 2, -5], "size": [5, 4, 1], "color": "#888888"},
                        {"name": "shockwave_blast", "type": "box", "pos": [0, 1, 0], "size": [2, 0.4, 2], "color": "#ffff00", "glow": 2.0},
                        {"name": "leo", "type": "hero", "pos": [[0, [0, 0, 0]], [1, [0, 0, -2.5]]], "rh": [0.22, 1.35, 0.10]},
                    ],
                }
            ]
        }
        codes = {f["code"] for f in audit_project(bad_project)}
        self.assertIn("HOLLOW_PRIMITIVE_BOX", codes)
        self.assertIn("BOX_VFX_ABUSE", codes)
        self.assertIn("OVEREXPOSED_BLOOM", codes)
        self.assertIn("SLIDING_ACTOR", codes)
        self.assertIn("HAND_HEAD_CLIP", codes)
        self.assertIn("MISSING_REVERSE_BACKDROP", codes)


if __name__ == "__main__":
    unittest.main()
