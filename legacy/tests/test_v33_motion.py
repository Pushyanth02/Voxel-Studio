import math
import unittest

from tools.motion_physics import (
    camera_shake_track,
    clamp_arm_reach,
    dialogue_ots_camera,
    handheld_drift,
    idle_life_tracks,
    look_at_actor,
    parabolic_knockback,
    rigid_body_topple_sim,
    spring_settle,
    three_beat_swing,
    two_hand_prop_ik,
    walk_path_tracks,
)


class TestV33MotionPhysics(unittest.TestCase):
    def test_idle_life_blinks_and_shock_suppression(self):
        tracks = idle_life_tracks(0.0, 10.0, speech_windows=[(1.0, 4.0)], shock_windows=[(4.5, 8.0)], seed=7)
        for key in ("closed", "lean", "tilt", "pitch", "yaw"):
            self.assertGreater(len(tracks[key]), 2)
        # Ensure no blink peak occurs inside shock window
        for t, val in tracks["closed"]:
            if val > 0.5:
                self.assertFalse(4.5 <= t <= 8.0, f"Unexpected blink during shock at t={t}")

    def test_look_at_actor_head_eye_split(self):
        # Target 90 deg to the right of observer facing +Z (ry=0)
        res = look_at_actor((0.0, 0.0, 0.0), 0.0, (2.0, 0.0, 0.0))
        self.assertAlmostEqual(res["yaw"], 0.65, places=2)
        self.assertGreater(res["gaze"], 0.5)
        self.assertAlmostEqual(res["pitch"], 0.0, places=3)

    def test_walk_path_unwrapped_no_helicopter_spin(self):
        # Turn across the +-pi boundary (heading -Z -> slightly left/right of -Z)
        wps = [(0.0, 0.0, 0.0), (1.0, 0.1, -1.5), (2.0, -0.2, -3.0), (3.0, -0.2, -3.0)]
        res = walk_path_tracks(wps)
        rys = [k[1][1] for k in res["rot"]]
        for a, b in zip(rys, rys[1:]):
            self.assertLess(abs(b - a), math.pi * 0.75, f"Rotation jump too large: {a} -> {b}")
        # Step increases during motion, holds steady on stop
        self.assertTrue(all(-1.0 <= k[1] <= 1.0 for k in res["step"]) and max(abs(k[1]) for k in res["step"]) > 0.5)
        self.assertEqual(res["step"][-1][1], 0.0)
        self.assertEqual(res["lean"][-1][1], 0.0)

    def test_two_hand_ik_and_reach_clamp(self):
        clamped = clamp_arm_reach((5.0, 0.98, 0.0), side="right", max_reach=0.62)
        dist = math.hypot(clamped[0] - 0.28, clamped[2])
        self.assertLessEqual(dist, 0.621)
        off = two_hand_prop_ik((0.30, 1.15, 0.35), (0.85, 0.2, -0.3))
        dist_l = math.sqrt((off[0] + 0.28) ** 2 + (off[1] - 0.98) ** 2 + off[2] ** 2)
        self.assertLessEqual(dist_l, 0.45)

    def test_curved_swing_and_spring_settle(self):
        kfs = three_beat_swing(
            (0.32, 1.0, 0.25),
            (0.42, 1.55, -0.15),
            (0.18, 0.95, 0.52),
            (-0.12, 0.88, 0.35),
            t_impact=1.2,
            arc_samples=4,
            spring_overshoot=0.18,
        )
        # 2 (rest,wind) + 4 (arc) + 3 (hit,hold,follow) + 4 (spring) = 13 keyframes
        self.assertEqual(len(kfs), 13)
        self.assertEqual(kfs[-1][1], [-0.12, 0.88, 0.35])
        sc = spring_settle(1.0, 0.5, 0.0, duration=0.4, steps=6)
        self.assertEqual(sc[-1][1], 0.0)

    def test_wall_ricochet_and_bounce_times(self):
        wall = [{"min": [1.2, 0.0, -2.0], "max": [1.8, 3.0, 2.0]}]
        kb = parabolic_knockback(
            (0.0, 1.0, 0.0), (4.5, 2.0, 0.0), t_start=0.5, duration=1.2, steps=16, obstacles=wall
        )
        self.assertGreater(len(kb["bounce_times"]), 0)
        # Never penetrates past the wall face (1.2 - radius)
        for _, pos in kb["pos"]:
            self.assertLessEqual(pos[0], 1.25)
        sim = rigid_body_topple_sim(
            0.4, [0.0, 1.2, 0.0], [3.5, 1.5, 0.0], [2.0, 1.0, 0.5], 0.0, 2.5, rot0=[0.2, 0.5, 0.0], obstacles=wall
        )
        self.assertGreater(len(sim["bounce_times"]), 0)
        self.assertEqual(sim["rot"][0][1:], [0.2, 0.5, 0.0])

    def test_camera_helpers(self):
        ots = dialogue_ots_camera((0.0, 0.0, 1.5), (0.0, 0.0, -1.5))
        self.assertEqual(len(ots["pos"]), 3)
        sh = camera_shake_track(1.0, (0.0, 1.8, -4.0), (0.0, 1.2, 0.0))
        self.assertGreater(len(sh["pos"]), 8)
        dr = handheld_drift(0.0, 2.0, (0.0, 1.8, -4.0), (0.0, 1.2, 0.0))
        self.assertGreater(len(dr["pos"]), 6)


if __name__ == "__main__":
    unittest.main()
