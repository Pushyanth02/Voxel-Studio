import json
import tempfile
import unittest
from pathlib import Path
import numpy as np
from scipy.io import wavfile

from pipeline.set_dresser import dress_scene
from pipeline.timeline import Project
from tools.collision_audit import audit_project_collisions
from tools.rhubarb_sync import extract_visemes, rhubarb_cues_to_tracks
from tools.blenderproc_export import export_blenderproc_script


class VoxelStudio30Test(unittest.TestCase):
    def test_biome_set_dresser_populates_without_camera_occlusion(self):
        with tempfile.TemporaryDirectory() as td:
            p_path = Path(td) / "project.json"
            proj = {
                "version": 2,
                "id": "v3_dress",
                "set": "guild",
                "biome": "academy_guild",
                "seed": 42,
                "initial": {},
                "shots": [{
                    "id": "s1",
                    "end": 2.0,
                    "cause": "setup",
                    "action": "stand",
                    "reaction": "hold",
                    "requires": {},
                    "effects": {},
                    "camera": [[0, 0, 1.5, 4.0, 0, 1.2, 0.0, 2.2, 0.0], [1, 0, 1.5, 4.0, 0, 1.2, 0.0, 2.2, 0.0]],
                }],
                "objects": {
                    "hero": {"type": "actor", "rig": "nico", "pos": [0.0, 0.0, 0.0]},
                },
            }
            dressed = dress_scene(proj)
            self.assertGreaterEqual(dressed["_setDressingPlaced"], 5)
            self.assertGreater(len(dressed["objects"]), 15)
            p_path.write_text(json.dumps(dressed), encoding="utf8")
            rep = audit_project_collisions(p_path)
            self.assertEqual(rep["warnings_count"], 0, rep["warnings"])

    def test_static_box_chunking_emits_minus4_opcode(self):
        with tempfile.TemporaryDirectory() as td:
            p_dir = Path(td)
            (p_dir / "project.json").write_text(json.dumps({
                "version": 2,
                "id": "v3_chunk",
                "set": "guild",
                "biome": "academy_guild",
                "seed": 7,
                "initial": {},
                "shots": [{
                    "id": "s1",
                    "end": 1.0,
                    "cause": "a",
                    "action": "b",
                    "reaction": "c",
                    "requires": {},
                    "effects": {},
                    "camera": [[0, 0, 1.5, 4.0, 0, 1.2, 0.0, 2.2, 0.0], [1, 0, 1.5, 4.0, 0, 1.2, 0.0, 2.2, 0.0]],
                }],
                "objects": {
                    "hero": {"type": "actor", "rig": "nico", "pos": [0, 0, 0]},
                },
            }), encoding="utf8")
            pr = Project(p_dir, 12)
            pkt = pr.packet(pr.shots[0])
            self.assertIn(b"\n-4 ", b"\n" + pkt)

    def test_starter_vox_library_exists_and_valid(self):
        lib = Path(__file__).resolve().parents[1] / "assets" / "library"
        manifest = json.loads((lib / "manifest.json").read_text(encoding="utf8"))
        self.assertGreaterEqual(len(manifest), 12)
        for item in manifest:
            raw = (lib / item["file"]).read_bytes()
            self.assertTrue(raw.startswith(b"VOX "))

    def test_rhubarb_sync_and_blenderproc_export(self):
        cues = [{"start": 0.0, "end": 0.2, "value": "D"}, {"start": 0.2, "end": 0.4, "value": "F"}]
        tracks = rhubarb_cues_to_tracks(cues, offset_sec=1.0)
        self.assertEqual(tracks["talk"][0], [1.0, 0.92])
        self.assertEqual(tracks["round"][1], [1.2, 0.95])
        with tempfile.TemporaryDirectory() as td:
            wav_p = Path(td) / "t.wav"
            t = np.linspace(0, 0.4, 19200, dtype=np.float32)
            sig = (np.sin(2 * np.pi * 300 * t) * 16000).astype(np.int16)
            wavfile.write(wav_p, 48000, sig)
            res = extract_visemes(wav_p)
            self.assertGreater(len(res["talk"]), 4)

            proj_p = Path(td) / "project.json"
            proj_p.write_text(json.dumps({
                "version": 2, "id": "bp_t", "set": "guild", "biome": "academy_guild",
                "initial": {}, "shots": [], "objects": {"l1": {"type": "light", "pos": [0, 2, 0], "color": "#ffffff"}},
            }), encoding="utf8")
            out_py = Path(td) / "scene_cycles.py"
            meta = export_blenderproc_script(proj_p, out_py)
            self.assertGreater(meta["boxes"], 10)
            self.assertIn("blenderproc as bproc", out_py.read_text(encoding="utf8"))


if __name__ == "__main__":
    unittest.main()
