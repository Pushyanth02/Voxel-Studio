import unittest
import subprocess
import numpy as np
from core import lighting, checkpoints
from core.sequence import compile_shot
from core.staging import Stage


class Atmosphere(unittest.TestCase):
    def test_controls(self):
        for k, v in [("volume", 1.001), ("sun_angle", -76), ("shadow_strength", 1.26)]:
            with self.assertRaises(ValueError):
                lighting.check({k: [0, v]})
        self.assertEqual(lighting.packet(lighting.BASE, 0), "-7 0 1 1 1 1 1 1 0.2 1 1 ")
        config = dict(lighting.BASE, sun_angle=[-40, 60])
        self.assertEqual(lighting.packet(config, 0.5).split()[-2], "10")

    def test_scattering_and_shadow_map(self):
        worker, _ = checkpoints.context()
        doc = dict(
            places={"P": {"set": "garden"}},
            cast={"A": dict(profile="tall", look="guard")},
        )
        shot = dict(
            place="P",
            frames=120,
            actors=[dict(id="A", motion="step")],
            props=[dict(id="lamp", x=1.1, z=-0.4)],
        )
        spec = compile_shot(doc, shot, {})
        stage = Stage(spec, {}, "landscape")
        frames = []
        for settings in [
            dict(),
            dict(volume=0.65),
            dict(volume=0.65, lamps=0, key=0),
            dict(lamps=0, key=0),
            dict(shadow_strength=0),
            dict(sun_angle=55),
            dict(sun_angle=55, shadow_strength=0),
            dict(volume=0.65),
            dict(),
        ]:
            spec["lighting"] = dict(lighting.BASE, bloom=0, **settings)
            frames.append(stage.frame(55))

        def render(packets, lanes):
            return subprocess.check_output(
                [worker, "480", "270", "1", str(lanes)],
                input=(stage.header + "".join(packets)).encode(),
                timeout=60,
            )

        data = render(frames, 2)
        self.assertEqual(data, render(frames, 1))
        rgb = np.frombuffer(data, dtype=np.uint8).reshape(len(frames), 270, 480, 3)
        base, air, dark, off, flat, rotate, flat2, reprise, reset = rgb
        self.assertGreater(air.mean(), base.mean() + 2)
        self.assertTrue(np.array_equal(dark, off))
        self.assertTrue(np.array_equal(base, reset))
        self.assertTrue(np.array_equal(air, reprise))
        self.assertEqual(rotate.tobytes(), render(frames[5:6], 1))
        a, b = flat.astype(float) - base, flat2.astype(float) - rotate
        self.assertGreater(a.mean(), 0.05)
        self.assertGreater(np.count_nonzero(abs(a - b) > 5), 100)
