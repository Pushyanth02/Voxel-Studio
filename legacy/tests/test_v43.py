"""Contact, gesture, eye, timing and backward-compatibility contracts."""
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
from scipy.io.wavfile import write
from pipeline import jobs, performance, clips
from pipeline.timeline import Project, read
from tools.check_motion import check, trace


class Performance43(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.data = self.example("relay")

    def example(self, name):
        return read(jobs.ROOT / "projects" / name / "project.json")

    def scene(self, fps=30):
        (self.root/"project.json").write_text(json.dumps(self.data))
        return Project(self.root, fps)

    def test_native_contacts_and_feet(self):
        result = check()
        self.assertEqual(result["marked_grips"], 20)
        self.assertLess(result["max_plant_error_m"], .02)

    def test_handoff_half_open(self):
        p = self.scene()
        self.assertEqual(clips.owner(p, "ember", 1.999), ("scout","right"))
        self.assertEqual(clips.owner(p, "ember", 2), ("guide","left"))
        self.assertIsNone(clips.owner(p, "ember", 4))
        for n, side in (("scout","right"), ("guide","left")):
            palm = lambda t: performance.socket(p, n, side, t)
            np.testing.assert_allclose(palm(2-.00001), palm(2+.00001), atol=1e-5)

    def test_interaction_timing(self):
        self.data["interactions"][1]["grasp"] = 1.9999
        with self.assertRaisesRegex(ValueError, "overlapping clips"):
            self.scene()

    def test_hand_conflict(self):
        self.data["objects"]["second"] = dict(type="hammer")
        self.data["interactions"].append(dict(self.data["interactions"][0], prop="second"))
        with self.assertRaisesRegex(ValueError, "overlapping"):
            self.scene()

    def test_conflicting_attachment(self):
        self.data["objects"]["scout"]["rightLocal"] = [.34,.56,.06]
        self.data["objects"]["second"] = dict(type="hammer")
        self.data["attachments"] = {"second":["scout","right"]}
        with self.assertRaisesRegex(ValueError, "already reserved"):
            self.scene()

    def test_hidden_prop(self):
        self.data["shots"][1]["hide"] = ["ember"]
        with self.assertRaisesRegex(ValueError, "hidden during grip"):
            self.scene()

    def test_far_grab(self):
        self.data["interactions"][0]["anchor"]=[10,0,0]
        with self.assertRaisesRegex(ValueError, "unreachable grip"):
            self.scene()

    def test_marker_shutter_and_scope(self):
        self.data["shots"][1]["shutter"] = dict(samples=3)
        p = self.scene()
        all_shots = jobs.plan(p, jobs.build(), 720)
        one = jobs.plan(p, jobs.build(), 720, only="cross")
        self.assertEqual(all_shots[1],one[0])
        self.assertEqual(p.profile["cross"]["temporal_samples"], 3)

    def test_hinge_axis_constant(self):
        self.data = self.example("door")
        p = self.scene()
        for t in np.linspace(0,2,41):
            pivot = clips.target(p,dict(prop="door",anchor=[.32,0,0]),t)
            np.testing.assert_allclose(pivot,[.985,.77,.36],atol=1e-8)
        rows = trace(p)
        for i in range(19,46):
            goal = clips.target(p,p.p["interactions"][0],i/30)
            np.testing.assert_allclose(rows[i,24:27],goal,atol=1e-5)

    def test_plant_timing_independent(self):
        self.data = self.example("phone")
        a,b = self.scene(12),self.scene(60)
        for t in np.linspace(0,1,31):
            np.testing.assert_allclose(list(clips.ankles(a,"reader",t)),list(clips.ankles(b,"reader",t)))
        self.assertEqual(len([x for x in a.p["sounds"] if x["type"]=="step"]),3)

    def test_step_lift_and_reach(self):
        self.data = self.example("phone")
        self.data["steps"][0]["to"] = [1,0,1]
        p = self.scene()
        with self.assertRaisesRegex(ValueError,"unreachable foot plant"):
            p.packet(p.shots[0])

    def test_step_conflict(self):
        self.data = self.example("phone")
        self.data["objects"]["reader"]["locomotion"]="walk"
        with self.assertRaisesRegex(ValueError,"standing rig"):
            self.scene()

    def test_swing_overlap(self):
        self.data = self.example("phone")
        self.data["steps"][1]["start"] = .28
        with self.assertRaisesRegex(ValueError,"overlap"):
            self.scene()

    def test_eye_target_and_return(self):
        self.data = self.example("door")
        self.data["objects"]["keeper"]["gaze"] = -.3
        self.data["attention"][0]["end"] = 1.9  # sample several frames after the blend
        rows = trace(self.scene())
        self.assertAlmostEqual(rows[0,27],-.3,places=5)
        self.assertGreater(rows[15,27],.2)
        self.assertLess(rows[15,28],0)
        self.assertAlmostEqual(rows[-1,27],-.3,places=5)

    def test_listener_manual_override(self):
        self.data["objects"]["guide"]["tilt"] = .2
        p = self.scene()
        self.assertEqual(p.get("guide","tilt",.44),.2)
        self.assertEqual(p.get("guide","arch",.44),-.93)

    def test_attention_conflict(self):
        self.data["attention"].append(self.data["attention"][0])
        with self.assertRaisesRegex(ValueError,"overlapping"):
            self.scene()

    def speech(self, **edits):
        self.data = self.example("door")
        self.data["dialogue"]=[dict(line="word",take=1,at=.25)]
        (self.root/"lines.json").write_text(json.dumps([["word","keeper","slt",1,1,"Map","soft"]]))
        (self.root/"takes").mkdir()
        path = self.root/"takes/word1.wav"
        write(path,48000,np.int16(3500*np.sin(np.arange(24000)*.1)))
        cues=[dict(start=0,end=.2,value="AE1"),dict(start=.2,end=.23,value="m"),
              dict(start=.23,end=.5,value="UW")]
        side=dict(audio_sha256=jobs.digest(path),phonemes=cues)
        side.update(edits)
        path.with_suffix(".json").write_text(json.dumps(side))

    def test_closure_smoothing(self):
        self.speech()
        c = self.scene().cues[0]
        self.assertEqual(c["mode"],"phonemes")
        self.assertEqual(performance.speech(c,.45),(0.,0.))
        self.assertGreater(performance.speech(c,.6)[1],.9)

    def test_pause_and_offset(self):
        self.speech()
        self.data["dialogue"][0]["pause"]=[.15,.2]
        c = self.scene().cues[0]
        for t in (.5,.66):
            self.assertEqual(performance.speech(c,t),(0.,0.))
        self.assertGreater(performance.speech(c,.765)[1],.9)

    def test_offscreen_phonemes(self):
        self.speech()
        self.data["dialogue"][0]["offscreen"]=True
        self.assertEqual(performance.speech(self.scene().cues[0],.3),(0.,0.))

    def test_unknown_phone(self):
        self.speech(phonemes=[dict(start=0,end=.1,value="BAD")])
        with self.assertRaisesRegex(ValueError,"unknown phoneme"):
            self.scene()

    def test_invalid_alignment(self):
        self.speech(phonemes=[dict(start=.1,end=.7,value="B")])
        with self.assertRaisesRegex(ValueError,"invalid phoneme"):
            self.scene()

    def test_stale_alignment(self):
        self.speech(audio_sha256="stale")
        with self.assertRaisesRegex(ValueError,"stale visemes"):
            self.scene()

    def test_alignment_requires_audio_hash(self):
        self.speech()
        path = self.root/"takes/word1.json"
        data = read(path)
        data.pop("audio_sha256")
        path.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError,"require audio_sha256"):
            self.scene()

    def test_competing_tracks(self):
        self.speech(mouthCues=[])
        with self.assertRaisesRegex(ValueError,"competing"):
            self.scene()
