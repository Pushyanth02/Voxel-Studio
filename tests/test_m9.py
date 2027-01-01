"""Regression fixtures for the M9 motion, optical effects and editorial tools."""

import math
from pathlib import Path
from types import SimpleNamespace
import subprocess
import unittest
import tempfile
import numpy as np
from core import sequence, story, storyboard
from core.staging import Stage, pose_at, impact, pickup
from core.parts import Boxes


def fixture(camera="close", yaw=0.6):
    s = dict(
        id="A1",
        frames=90,
        place="p",
        visibility="auto",
        camera=camera,
        actors=[dict(id="A", motion="step", x=-0.22, yaw=yaw)],
    )
    doc = dict(
        schema=story.SCHEMA,
        places={"p": {"set": "platform"}},
        cast={"A": {"look": "scout", "profile": "field"}},
        shots=[s],
    )
    story.validate(doc, {})
    return Stage(sequence.compile_shot(doc, s, {}), {}, "landscape")


class Motion(unittest.TestCase):
    def test_center(self):
        for preset in ("close", "medium", "follow"):
            stage = fixture(preset)
            angles = []
            for i in range(90):
                _, eye, target, _, _ = stage.layout(i)
                angles.append(math.atan2(*(eye - target)[[0, 2]]))
            self.assertLess(np.max(np.abs(np.diff(np.unwrap(angles)))), math.radians(1))

    def test_away(self):
        stage = fixture(yaw=math.pi)
        stage.frame(21)
        self.assertTrue(stage.visibility["missed_after"])
        self.assertEqual(stage.visibility["issues"][0]["reason"], "facing_away")

    def test_action(self):
        for profile in ("field", "tall"):
            for motion in (
                "walk",
                "run",
                "equip",
                "attack",
                "hold",
                "kneel",
                "rise",
                "fall",
            ):

                def at(t):
                    return pose_at(dict(motion=motion), dict(profile=profile), 0, t, {})

                samples = [at(i / 40) for i in range(41)]
                lens = [
                    np.linalg.norm(p["joints"]["palm.r"] - p["joints"]["wrist.r"])
                    for p in samples
                ]
                self.assertLess(np.ptp(lens), 1e-6)
                if motion in ("walk", "run"):
                    delta = np.diff([p["joints"]["pelvis"][2] for p in samples])
                    self.assertGreater(min(delta), 0)
                    for k, v in samples[0]["joints"].items():
                        np.testing.assert_allclose(
                            samples[-1]["joints"][k] - v, [0, 0, sum(delta)], atol=1e-6
                        )

    def test_events(self):
        pos, age = impact(1, 1, 0.3, [1, 4, 1], [2, 0, 3], 0.15)
        np.testing.assert_allclose(pos, [2, 0, 3])
        self.assertEqual(age, 0)
        for t, want in [(0, 0), (1.5, 0.5), (2, 1)]:
            self.assertAlmostEqual(pickup(t, 1, 1, [0], [1])[0], want)


class Editing(unittest.TestCase):
    def test_caption(self):
        shot = dict(id="S", frames=90, offset=89, text="X" * 100)
        self.assertEqual(
            [w["reason"] for w in sequence.dialogue_report([shot], {})["warnings"]],
            ["missing_take", "short_caption"],
        )
        shot.update(offset=0, text="A", caption_only=True)
        self.assertFalse(sequence.dialogue_report([shot], {})["warnings"])

    def test_local_edit(self):
        for mode, changed in [("off", 1), ("auto", 60)]:
            spec = dict(visibility=mode, frames=1800, mouth=[0.0] * 1800, visemes=[])
            seq = SimpleNamespace(specs=[spec], view={}, runtime={})
            first = list(sequence.Sequence.spans(seq))
            spec["mouth"][-1] = 0.9
            self.assertEqual(
                sum(a != b for a, b in zip(first, sequence.Sequence.spans(seq))),
                changed,
            )

    def test_pages(self):
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as folder:
            for count in (49, 78):
                seq = SimpleNamespace(
                    root=Path(folder),
                    specs=[{}] * count,
                    shots=[dict(frames=90)] * count,
                    args=SimpleNamespace(page=2, sample="end"),
                    view={},
                    runtime={},
                )
                with patch.object(storyboard, "cached", return_value=[]):
                    result = storyboard.scout(seq)
                    self.assertEqual(result["pages"], 2)
                    self.assertEqual(result["sample"], "end")


class Picture(unittest.TestCase):
    def test_thresholds_and_material(self):
        from core.checkpoints import context

        worker, _ = context()
        stage = fixture()
        pack = stage.frame(45).splitlines(True)

        def sample(distance, fade=1):
            fields = pack[1].split()
            eye, look = np.array(fields[3:9], float).reshape(2, 3)
            fields[3:6] = map(
                str, look + distance * (eye - look) / np.linalg.norm(eye - look)
            )
            fields[-2] = str(fade)
            pack[1] = " ".join(fields) + "\n"
            return "".join(pack)

        frames = sample(2.9999) + sample(3.0001) + sample(3, 0)
        boxes = Boxes()
        boxes.box([0, 0, 0], [0.5, 0.5, 0.5], 0xFFB843, material="metal")
        self.assertTrue(boxes.packet().startswith("-9 1 4 "))
        # Add a typed box to the existing scenery batch.
        header, rest = stage.header.split("\n", 1)
        header = f"-4 {int(header.split()[1]) + 1}\n" + boxes.packet() + rest
        raw = subprocess.check_output(
            [worker, "320", "180", "1", "2"], input=(header + frames).encode()
        )
        a, b, c = np.frombuffer(raw, np.uint8).reshape(3, 180, 320, 3).astype(int)
        self.assertLess((abs(a - b).max(axis=2) > 10).mean(), 0.01)
        self.assertGreater(a.max(), 100)
        self.assertEqual(c.max(), 0)
