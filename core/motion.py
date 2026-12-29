"""Read one verified GLB action. Retarget upper-body directions to rigid limbs."""

import json

import numpy as np
from scipy.spatial.transform import Rotation

from .intake import data, inventory, unpack
from .rig import CONFIG, unit
from .store import digest, need, stable


def slerp(q, r, u):
    q, r = unit(q), unit(r)
    dot = q @ r
    if dot < 0:
        r, dot = -r, -dot
    if dot > 0.9995:
        return unit(q * (1 - u) + r * u)
    theta = np.arccos(np.clip(dot, -1, 1))
    return unit(q * np.sin((1 - u) * theta) + r * np.sin(u * theta))


def sample(times, values, mode, rotation, t):
    i = max(0, int(np.searchsorted(times, t, side="right")) - 1)
    if i == len(times) - 1 or mode == "STEP":
        v = values[3 * i + 1 if mode == "CUBICSPLINE" else i]
    else:
        dt = times[i + 1] - times[i]
        u = np.clip((t - times[i]) / dt, 0, 1)
        if mode == "CUBICSPLINE":
            a, b, c, d = values[3 * i + 1 : 3 * i + 5]
            v = (1 - u) ** 2 * ((1 + 2 * u) * a + u * dt * b) + u * u * (
                (3 - 2 * u) * d + (u - 1) * dt * c
            )
        elif rotation:
            return slerp(values[i], values[i + 1], u)
        else:
            v = (1 - u) * values[i] + u * values[i + 1]
    return unit(v) if rotation else v


class Clip:
    def __init__(self, folder, expected, name, mapping=None):
        lock = data(folder / "assets.lock.json", 16 * 1024**2)
        need(expected == digest(lock), "asset lock drift")
        b = data(folder / "original.glb")
        need(stable(inventory(b, json.loads(lock)["license_record"])) == lock, "asset changed")
        g, binary = unpack(b)
        matches = [a for a in g["animations"] if a.get("name") == name]
        need(len(matches) == 1, "unknown or ambiguous action")
        anim = matches[0]
        self.name = name
        self.sha = expected
        self.nodes = g["nodes"]
        self.index = {}
        names = [n.get("name") for n in self.nodes]
        for label, base in (mapping or CONFIG["mapping"]).items():
            for suffix in [""] if label in ("chest", "head") else [".r", ".l"]:
                key = base + suffix
                need(names.count(key) == 1, "missing or ambiguous joint " + key)
                self.index[label + suffix] = names.index(key)
        self.parents = {
            child: i for i, n in enumerate(self.nodes) for child in n.get("children", [])
        }
        self.order = []
        for i in self.index.values():
            stack = []
            while i not in self.order:
                need(
                    "matrix" not in self.nodes[i] and len(stack) < 128,
                    "unsupported transform chain",
                )
                stack.append(i)
                if i not in self.parents:
                    break
                i = self.parents[i]
            self.order += stack[::-1]

        def array(idx):
            a = g["accessors"][idx]
            v = g["bufferViews"][a["bufferView"]]
            w = {"SCALAR": 1, "VEC3": 3, "VEC4": 4}[a["type"]]
            need(a["componentType"] == 5126 and a["count"] <= 100000, "unsupported motion data")
            val = np.ndarray(
                (a["count"], w),
                "<f",
                binary,
                v.get("byteOffset", 0) + a.get("byteOffset", 0),
                strides=(v.get("byteStride", 4 * w), 4),
            )
            need(np.isfinite(val).all(), "nonfinite keyframe")
            return val.astype(float)

        self.tracks = {}
        self.duration = 0
        for ch in anim["channels"]:
            node, key = ch["target"]["node"], ch["target"]["path"]
            if node not in self.order or key == "weights":
                continue
            sampler = anim["samplers"][ch["sampler"]]
            times = array(sampler["input"]).ravel()
            self.duration = max(self.duration, float(times[-1]))
            self.tracks[node, key] = (
                times,
                array(sampler["output"]),
                sampler.get("interpolation", "LINEAR"),
            )
        need(self.tracks, "no mapped motion")
        self.rest = self.world(None)

    def world(self, t):
        poses = {}
        for i in self.order:

            def channel(key, default):
                if t is not None and (i, key) in self.tracks:
                    return sample(*self.tracks[i, key], key == "rotation", t)
                return np.asarray(self.nodes[i].get(key, default), float)

            r = Rotation.from_quat(unit(channel("rotation", [0, 0, 0, 1]))).as_matrix()
            tr = channel("translation", [0, 0, 0])
            scale = channel("scale", [1, 1, 1])
            need(
                np.all(scale > 0) and np.isfinite(tr).all() and np.isfinite(scale).all(),
                "invalid transform",
            )
            mat = np.eye(4)
            mat[:3, :3] = r * scale
            mat[:3, 3] = tr
            if i in self.parents:
                mat = poses[self.parents[i]] @ mat
            poses[i] = mat
        return {k: poses[i] for k, i in self.index.items()}

    def sample(self, u):
        need(0 <= u <= 1, "clip phase out of range")
        current = self.world(u * self.duration)
        out = {}
        for k in ("chest", "head"):
            delta = current[k][:3, :3] @ np.linalg.inv(self.rest[k][:3, :3])
            out[k] = Rotation.from_matrix(delta).as_matrix()
        for side in ("l", "r"):
            points = [
                current[k + "." + side][:3, 3] for k in ("shoulder", "elbow", "wrist", "slot")
            ]
            out[side] = [unit(b - a) for a, b in zip(points, points[1:])]
        return out
