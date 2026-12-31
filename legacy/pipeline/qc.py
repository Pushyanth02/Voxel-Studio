"""Frame and audio checks before mux. Test attachment envelopes using the sampled rig."""

import subprocess as sp
import numpy as np
from scipy.spatial.transform import Rotation
from .timeline import need
from .performance import socket
from tools.collision_audit import PROP_INTERIOR_BOXES


def blocking(p):
    flags = set()
    actors = [n for n, o in p.objects.items() if o["type"] == "actor"]
    for i in range(p.frames):
        t = i / p.fps
        for name in actors:
            for k, limit in [("pitch", 0.85), ("yaw", 1.35)]:
                if abs(p.get(name, k, t)) > limit:
                    flags.add(name + " joint limit " + k)
        for name, (n, side) in p.bindings.items():
            spec = PROP_INTERIOR_BOXES.get(p.objects[name]["type"])
            if p.objects[name]["type"] == "volume" and t <= p.breaks.get(name, p.duration):
                model = p.catalog[p.objects[name]["model"]]
                half = np.array(model["size"]) * 0.5
                spec = {
                    "offset": (half - model["pivot"]) * model["unit"],
                    "half": half * model["unit"],
                }
            other = "left" if side == "right" else "right"
            if (
                not spec
                or (n, other) in p.supports
                or t > p.breaks.get(name, p.duration)
                or p.get(name, "visible", t, 1) < 0.5
            ):
                continue
            x, y, z = p.get(name, "rot", t, [0, 0, 0])
            scale = p.get(name, "scale", t, 1)
            delta = np.subtract(socket(p, n, other, t), p.get(name, "pos", t))
            local = Rotation.from_euler("YXZ", [y, x, z]).inv().apply(delta)
            if np.all(
                np.abs(local - np.multiply(scale, spec["offset"]))
                < np.multiply(scale, spec["half"]) + 0.03
            ):
                flags.add(n + " hand intersects " + name)
    return sorted(flags)


def scan(p, out):
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-nostdin",
        "-xerror",
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        "edit.txt",
        "-an",
        "-vf",
        "scale=90:160,format=gray",
        "-fps_mode",
        "passthrough",
        "-f",
        "rawvideo",
        "pipe:1",
    ]
    failures = []
    with sp.Popen(cmd, cwd=out, stdout=sp.PIPE) as proc:
        for sid, a, b, _, _ in p.shots:
            for i in range(a, b):
                buf = proc.stdout.read(14400)
                need(len(buf) == 14400, "incomplete premux decode")
                img = np.frombuffer(buf, np.uint8)
                if i >= p.frames - round(p.p.get("fadeOut", 0.2) * p.fps):
                    continue
                if (img < 5).mean() > 0.998 or (img > 250).mean() > 0.998:
                    if not any(lo <= i / p.fps < hi for lo, hi in p.p.get("intentionalBlank", [])):
                        failures.append((sid, i))
        need(not proc.stdout.read(1) and proc.wait() == 0, "premux count or decode failed")
    need(not failures, "blank or clipped frames " + str(failures[:10]))
