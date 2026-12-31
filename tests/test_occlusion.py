import unittest
import numpy as np
from core import occlusion, story
from core.staging import Stage
from core.sequence import compile_shot
from core.rig import yaw


def stage(mode, props=(), aspect="landscape"):
    s = dict(
        id="talk",
        actors=[dict(id="A", x=0.49, yaw=-0.32, motion="reaction")],
        camera="medium",
        frames=42,
        place="place",
        visibility=mode,
        props=list(props),
    )
    doc = dict(
        schema=story.SCHEMA,
        cast={"A": dict(profile="tall", look="guard")},
        shots=[s],
        places={"place": {"set": "platform"}},
    )
    story.validate(doc, {})
    return Stage(compile_shot(doc, s, {}), {}, aspect)


class Visibility(unittest.TestCase):
    def test_segment(self):
        def hit(x, z, angle=0):
            return occlusion.blocked(
                np.array([0.0, 0.0, 2.0]),
                np.zeros(3),
                occlusion.solids([([x, 0, z], [1, 1, 0.1], 0, yaw(angle), 0)]),
            )

        self.assertTrue(hit(0.35, 1))
        self.assertFalse(hit(0.35, 1, 1.57))
        self.assertFalse(hit(0, 3))
        self.assertFalse(hit(0, -0.5))

    def test_clear(self):
        with self.assertRaises(ValueError):
            stage(True)
        a = stage("auto")
        self.assertEqual(a.frame(5), stage("off").frame(5))
        self.assertEqual(a.visibility["missed_before"], 0)

    def test_correction(self):
        props = [dict(id="lamp", x=0.22, y=-0.35, z=1.42)]
        check = stage("check", props)
        self.assertEqual(check.frame(21), stage("off", props).frame(21))
        self.assertGreater(check.visibility["missed_after"], 0)
        for aspect in ["portrait", "landscape", "square"]:
            a = stage("auto", props, aspect)
            a.frame(41)
            b = stage("auto", props, aspect)
            self.assertEqual(a.frame(3), b.frame(3))
            self.assertEqual(a.visibility["missed_after"], 0)
            self.assertEqual(a.visibility, b.visibility)

    def test_trapped(self):
        a = stage("auto", [dict(id="crate", x=0.49, y=1, z=0.22, scale=2)])
        a.frame(13)
        self.assertGreater(a.visibility["missed_after"], 0)
