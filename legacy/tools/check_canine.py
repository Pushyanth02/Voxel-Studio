"""Measure both demo gaits using the actual native socket and paw traces."""
import json
import subprocess
import numpy as np
from pipeline import jobs
from pipeline.timeline import Project, need


def measure(p):
    worker = jobs.build()
    rows = []
    carried = []
    pivots = []
    for shot in p.shots:
        sid, a, b = shot[:3]
        data = p.packet(shot, 270)
        raw = subprocess.check_output([worker, "320", "joints", "180"], input=data)
        rows.extend(np.fromstring(line, sep=" ") for line in raw.splitlines())
        if p.states[sid].get("gift", {}).get("owner"):
            # In these fixtures Pip is the first dynamic item and gift is the only
            # dynamic volume. Read the actual serialized transform, after the dog.
            for line in data.splitlines():
                if line.startswith(b"-"):
                    continue
                vals = np.fromstring(line, sep=" ")
                need(vals[13] == 36, "expected canine first")
                i = 13 + 8 + 4 + 5 + 3 + 12
                for _ in range(int(vals[12])-1):
                    if vals[i] == 24:
                        break
                    need(vals[i] in (5, 28), "unexpected fixture object")
                    i += 11
                need(vals[i] == 24, "missing parcel")
                carried.append(int(vals[0]))
                pivots.append(vals[i+1:i+4])
    rows = np.array(rows)
    need(rows.shape == (p.frames, 17) and (rows[:, 1] == 36).all(), "native dog trace count")
    need(len(carried) > 0, "no carry samples")
    mismatch = np.linalg.norm(rows[carried, 2:5] - pivots, axis=1).max()
    feet = rows[:, 5:].reshape(-1, 4, 3)
    floor = np.array([p.get("pip", "pos", i / p.fps)[1] for i in range(p.frames)])
    lift = feet[:, :, 1] - floor[:, None]
    need(lift.min() >= -1e-6 and (lift.max(axis=0) > .05).all(), "paw height")
    planted = lift < 1e-7
    need((planted.sum(axis=1) >= 2).all(), "unstable support")
    runs = []
    for limb in range(4):
        starts = np.flatnonzero(np.diff(np.r_[0, planted[:, limb], 0]))
        for a, b in starts.reshape(-1, 2):
            if b-a >= 2:
                pts = feet[a:b, limb]
                runs.append(float(np.linalg.norm(pts - pts[0], axis=1).max()))
    need(runs and max(runs) < .00001 and mismatch < .00001, "contact drift")
    return dict(frames=p.frames, gait=p.objects["pip"]["gait"], stance_intervals=len(runs),
                max_drift=max(runs), carried_frames=len(carried), max_socket_error=float(mismatch),
                obstacle_gap=min(v for k, v in p.metrics.items() if k.endswith(".obstacles")),
                minimum_clearance=min(v for k, v in p.metrics.items() if k.endswith(".floor")))


if __name__ == "__main__":
    print(json.dumps({n: measure(Project(jobs.ROOT/"projects"/n, 30))
                      for n in ("fetch", "return")}, indent=2))
