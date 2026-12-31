import unittest
import numpy as np
from core import duel, fight, rig, story
from core.sequence import compile_shot
from core.staging import Stage


def scene():
    shot = dict(
        id="bridge",
        actors=[dict(id="A"), dict(id="B")],
        frames=161,
        duel=[dict(move=m, frame=24 + 51 * i) for i, m in enumerate(duel.MOVES)],
        place="P",
        camera="orbit",
    )
    return dict(
        schema=story.SCHEMA,
        cast=dict(
            A=dict(profile="tall", look="guard"), B=dict(profile="field", look="scout")
        ),
        shots=[shot],
        places=dict(P=dict(set="platform")),
    )


class Duel(unittest.TestCase):
    def test_guardrails(self):
        d = scene()
        s = d["shots"][0]
        story.validate(d, {})
        for changes in [
            dict(camera="follow"),
            dict(duel=[]),
            dict(duel=[dict(frame=10, move="high")]),
            dict(duel=[dict(frame=t, move="high") for t in (40, 50)]),
            dict(actors=s["actors"][::-1]),
        ]:
            with self.assertRaises(ValueError):
                story.validate(dict(d, shots=[dict(s, **changes)]), {})

    def test_physics(self):
        s = scene()["shots"][0]
        touches = []
        swept = []
        previous = None
        plants = {}
        body = {}
        for frame in range(s["frames"]):
            pair = duel.poses(s["duel"], frame)
            blades = tuple(fight.blade(p) for p in pair)
            for index, p in enumerate(pair):
                self.assertLess(max(rig.contact(p)["grip"]), 0.01)
                for side in ("l", "r"):
                    k = (index, side)
                    if side in p["plants"]:
                        foot = p["plants"][side]
                        self.assertLess(
                            np.linalg.norm(foot - plants.setdefault(k, foot)), 0.01
                        )
                    else:
                        plants.pop(k, None)
                segment = (
                    blades[1 - index],
                    np.stack([p["joints"]["pelvis"], p["joints"]["head"]]),
                )
                if index in body:
                    self.assertIsNone(fight.sweep(body[index], segment, 0.33))
                body[index] = segment
            if fight.distance(*blades) <= fight.THICK + 1e-7:
                touches.append(frame)
            if previous is not None and fight.sweep(previous, blades) is not None:
                swept.append(frame)
            previous = blades
        self.assertEqual(touches, [t["frame"] + k for t in s["duel"] for k in range(3)])
        self.assertEqual(swept, [t["frame"] + k for t in s["duel"] for k in range(4)])

    def test_audio_and_seek(self):
        doc = scene()
        s = doc["shots"][0]
        raw = bytes(s["frames"] * 3200)
        fx = duel.mix(s, raw)
        self.assertEqual(fx, duel.mix(s, raw))
        self.assertEqual(len(raw), len(fx))
        rms = np.std(np.frombuffer(fx, "<i2").reshape(-1, 1600), axis=1)
        for b in s["duel"]:
            f = b["frame"]
            self.assertEqual(f, np.argmax(rms[f - 8 : f + 8]) + f - 8)
        stage = Stage(compile_shot(doc, s, {}), {}, "landscape")
        first = stage.frame(75)
        stage.frame(91)
        self.assertEqual(first, stage.frame(75))
        self.assertIn("16754229", first)
