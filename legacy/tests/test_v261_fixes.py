import json, tempfile, unittest
from pathlib import Path
import numpy as np
from scipy.io import wavfile

from pipeline.delivery import srt_time
from tools.qc_suite import run_qc_suite
from tools.collision_audit import audit_project_collisions


class V261WorkflowFixesTest(unittest.TestCase):
    def test_srt_time_defined(self):
        self.assertEqual(srt_time(0.0), "00:00:00,000")
        self.assertEqual(srt_time(65.432), "00:01:05,432")

    def test_qc_suite_expands_attacks(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "project.json"
            p.write_text(json.dumps({
                "version": 2,
                "id": "t_qc",
                "set": "guild",
                "initial": {},
                "shots": [{"id": "s1", "end": 3.0, "cause": "a", "action": "b", "reaction": "c", "requires": {}, "effects": {}, "camera": [[0, 0, 1.5, 4, 0, 1, 0, 1]]}],
                "objects": {},
                "attacks": [{"at": 1.0, "pos": [0, 1, 0], "element": "fire", "material": "metal", "power": 1.2}],
            }))
            rep = run_qc_suite(p)
            self.assertGreater(rep["deterministic"]["vfx_visibility_budget"]["peak_active_vfx"], 0)

    def test_collision_audit_catches_prop_overlap_and_camera_occlusion(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "project.json"
            p.write_text(json.dumps({
                "version": 2,
                "id": "t_col",
                "set": "vault",
                "initial": {},
                "shots": [{"id": "s1", "end": 2.0, "cause": "a", "action": "b", "reaction": "c", "requires": {}, "effects": {}, "camera": [[0, 0, 1.5, 4.0, 0, 1.5, 0.0, 1]]}],
                "objects": {
                    "crys": {"type": "crystal", "pos": [0, 1.5, 0.0]},
                    "swd": {"type": "sword", "pos": [0, 1.5, 0.05]},
                    "blocker": {"type": "sword", "pos": [0, 1.5, 2.0]},
                },
            }))
            rep = audit_project_collisions(p)
            joined = " ".join(rep["warnings"])
            self.assertIn("PROP_OVERLAP", joined)
            self.assertIn("CAMERA_OCCLUSION", joined)


if __name__ == "__main__":
    unittest.main()
