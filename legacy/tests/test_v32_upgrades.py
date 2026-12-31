"""Unit & integration tests for Voxel Studio 3.2 upgrades."""
import json
import unittest
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tools.motion_physics import (
    snap_at_cut,
    handheld_weapon_stance,
    chopping_cycle_ik,
    rigid_body_topple_track,
)
from tools.voxel_architect import build_destructible_cottage
from tools.audio_director import expected_voice_for_actor
from tools.quality_gate import audit_project
from pipeline.timeline import Project, KINDS


class TestV32Upgrades(unittest.TestCase):
    def test_new_kinds_registered(self):
        self.assertEqual(KINDS.index("woodaxe"), 30)
        self.assertEqual(KINDS.index("woodlog"), 31)

    def test_snap_at_cut_no_slide(self):
        kfs = snap_at_cut([(0.0, [0, 0, 0]), (10.0, [5, 0, 0])], 20.0)
        self.assertEqual(len(kfs), 4)
        self.assertAlmostEqual(kfs[1][0], 9.998, places=3)
        self.assertEqual(kfs[1][1:], [0, 0, 0])
        self.assertEqual(kfs[2][1:], [5, 0, 0])

    def test_handheld_weapon_stance_not_trophy(self):
        for kind in ("infernal", "dagger"):
            rots = handheld_weapon_stance(kind, 0.0, 10.0)
            mean_rx = sum(abs(r[1]) for r in rots) / len(rots)
            self.assertGreaterEqual(mean_rx, 0.6)
        bow_rots = handheld_weapon_stance("frostbow", 0.0, 10.0)
        self.assertGreater(abs(bow_rots[0][2]), 1.4)

    def test_chopping_cycle_ik_active_from_start(self):
        hand_kfs, axe_kfs = chopping_cycle_ik(16.0, 21.2, period=1.35, rest_after=36.5)
        self.assertGreaterEqual(len(hand_kfs), 12)
        self.assertEqual(len(hand_kfs), len(axe_kfs))
        self.assertEqual(hand_kfs[0][0], 16.0)

    def test_rigid_body_topple_settles_on_floor(self):
        pos_kfs, rot_kfs = rigid_body_topple_track(
            t_hit=2.0, pos0=[0.0, 1.0, 0.0], vel0=[2.0, 1.5, 0.0],
            ang_vel=[1.0, 0.5, -2.0], floor_y=0.2, duration=5.0,
        )
        self.assertEqual(len(pos_kfs), len(rot_kfs))
        self.assertAlmostEqual(pos_kfs[-1][2], 0.2, places=3)

    def test_destructible_cottage_multi_piece(self):
        parts = build_destructible_cottage("house", (10.0, 0.0, -2.0), t_hit=5.0, duration=12.0)
        self.assertGreaterEqual(len(parts), 10)
        self.assertIn("house_plinth", parts)
        self.assertIn("house_roof_l", parts)

    def test_project_specific_voices(self):
        a={"narrator":{"voice":"alto"},"pilot":{"voice":"tenor"}}
        b={"pilot":{"voice":"alto"}}
        self.assertNotEqual(expected_voice_for_actor("narrator",a),expected_voice_for_actor("pilot",a))
        self.assertNotEqual(expected_voice_for_actor("pilot",a),expected_voice_for_actor("pilot",b))
        with self.assertRaisesRegex(ValueError,"no voice"):
            expected_voice_for_actor("copilot",a)

    @unittest.skipUnless(all((ROOT/"projects"/f"p2_s{i}"/"project.json").exists() for i in range(1,5)),
                         "optional external legacy Part 2 projects")
    def test_all_four_p2_projects_compile_and_pass_v32_gate(self):
        for s in ("p2_s1", "p2_s2", "p2_s3", "p2_s4"):
            pjson = ROOT / "projects" / s / "project.json"
            data = json.loads(pjson.read_text(encoding="utf8"))
            findings = audit_project(data)
            self.assertEqual(findings, [], f"{s} failed V3.2 quality gate: {findings}")
            # Verify timeline compiler accepts all new V3.2 rigs & SFX
            proj = Project(ROOT / "projects" / s, 30)
            self.assertGreater(proj.duration, 30.0)


if __name__ == "__main__":
    unittest.main()
