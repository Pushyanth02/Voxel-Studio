"""Bake verified local static props to bottom-centred metric cuboids."""

import json
import math
import struct

from .intake import at, data, inventory, unpack
from .store import LEGACY, digest, guard, need, path_checked, publish, stable


def volume(b):
    offset = 20
    chunks = {}
    while offset < len(b):
        kind, n, _ = struct.unpack_from("<4sII", b, offset)
        offset += 12
        need(
            kind not in (b"nTRN", b"nGRP", b"nSHP"),
            "flatten VOX scene nodes before baking",
        )
        chunks[kind] = b[offset : offset + n]
        offset += n
    palette = chunks[b"RGBA"]
    need(len(chunks[b"XYZI"]) <= 4 + 4 * 65536, "prop exceeds 65536 cells")
    return {
        (x, z, -y): int.from_bytes(palette[(k - 1) * 4 : k * 4 - 1], "big")
        for x, y, z, k in struct.iter_unpack("4B", chunks[b"XYZI"][4:])
    }


def surface(raw, resolution):
    """Rasterize a bounded static GLB surface in a shared cubic grid."""
    import numpy as np
    from scipy.spatial.transform import Rotation

    info, buf = unpack(raw)
    nodes = info["nodes"]
    need(
        not any(info.get(k) for k in ("animations", "skins", "textures", "images")),
        "bake requires untextured static geometry",
    )

    def accessor(i, position):
        a = at(info["accessors"], i)
        v = at(info["bufferViews"], a["bufferView"])
        t = a["componentType"]
        need(
            (t == 5126 and a["type"] == "VEC3")
            if position
            else (t in (5121, 5123, 5125) and a["type"] == "SCALAR"),
            "unsupported position or index format",
        )
        need(not a.get("normalized") and a["count"] <= 120000, "unsupported accessor")
        dtype = np.dtype({5126: "<f4", 5121: "u1", 5123: "<u2", 5125: "<u4"}[t])
        w = 3 if position else 1
        return np.ndarray(
            (a["count"], w),
            dtype,
            buf,
            v.get("byteOffset", 0) + a.get("byteOffset", 0),
            strides=(v.get("byteStride", w * dtype.itemsize), dtype.itemsize),
        )

    children = {i for n in nodes for i in n.get("children", [])}
    roots = (
        at(info["scenes"], info.get("scene", 0))["nodes"]
        if info.get("scenes")
        else [i for i in range(len(nodes)) if i not in children]
    )
    stack = [(i, np.eye(4)) for i in roots]
    seen = set()
    faces = []
    colors = []
    work = 0
    while stack:
        i, parent = stack.pop()
        need(i not in seen, "duplicate scene node")
        seen.add(i)
        n = at(nodes, i)
        if "matrix" in n:
            need(
                not set(n) & {"rotation", "translation", "scale"}, "ambiguous transform"
            )
            m = np.array(n["matrix"], float).reshape(4, 4).T
            need(np.array_equal(m[3], [0, 0, 0, 1]), "non-affine node")
        else:
            m = np.eye(4)
            m[:3, :3] = Rotation.from_quat(
                n.get("rotation", [0, 0, 0, 1])
            ).as_matrix() @ np.diag(n.get("scale", [1, 1, 1]))
            m[:3, 3] = n.get("translation", [0, 0, 0])
        m = parent @ m
        need(np.isfinite(m).all() and abs(m).max() < 1e6, "invalid transform")
        stack.extend((j, m) for j in n.get("children", []))
        if "mesh" not in n:
            continue
        for prim in info["meshes"][n["mesh"]]["primitives"]:
            need(
                prim.get("mode", 4) == 4
                and not prim.get("targets")
                and "COLOR_0" not in prim["attributes"],
                "static triangles with flat material required",
            )
            pts = accessor(prim["attributes"]["POSITION"], True)
            idx = (
                accessor(prim["indices"], False).ravel()
                if "indices" in prim
                else np.arange(len(pts))
            )
            work += len(idx) + len(pts)
            need(
                work <= 240000 and len(idx) % 3 == 0 and idx.max() < len(pts),
                "invalid or excessive triangles",
            )
            tris = (pts[idx] @ m[:3, :3].T + m[:3, 3]).reshape(-1, 3, 3)
            mat = info["materials"][prim["material"]] if "material" in prim else {}
            rgba = mat.get("pbrMetallicRoughness", {}).get(
                "baseColorFactor", [1, 1, 1, 1]
            )
            need(
                len(rgba) == 4
                and rgba[3] == 1
                and all(0 <= v <= 1 for v in rgba)
                and mat.get("alphaMode", "OPAQUE") == "OPAQUE",
                "opaque material required",
            )
            c = int.from_bytes(
                bytes(
                    round(
                        255
                        * (
                            12.92 * v
                            if v <= 0.0031308
                            else 1.055 * v ** (1 / 2.4) - 0.055
                        )
                    )
                    for v in rgba[:3]
                ),
                "big",
            )
            faces.extend(tris)
            colors.extend([c] * len(tris))
    need(faces, "empty scene")
    low = np.min(faces, axis=(0, 1))
    size = (np.max(faces, axis=(0, 1)) - low).max()
    need(math.isfinite(size) and 1e-6 < size < 1e6, "invalid mesh bounds")
    pitch = size / resolution
    cells = {}
    samples = 0
    for (a, b, c), color in zip((np.asarray(faces) - low) / pitch, colors):
        steps = max(
            1, math.ceil(2 * max(abs(b - a).max(), abs(c - a).max(), abs(c - b).max()))
        )
        samples += (steps + 1) * (steps + 2) // 2
        need(samples <= 2000000, "reduce triangle count or resolution")
        r, s = np.triu_indices(steps + 1)
        points = a + ((b - a) * r[:, None] + (c - a) * (steps - s[:, None])) / steps
        for point in np.unique(
            np.clip(points, 0, resolution - 1).astype(int), axis=0
        ).tolist():
            cells[tuple(point)] = color
    return cells, float(pitch)


def merge(cells, pitch):
    low = [min(v) for v in zip(*cells)]
    high = [max(v) + 1 for v in zip(*cells)]
    origin = [(a + b) / 2 for a, b in zip(low, high)]
    origin[1] = low[1]
    rows = []
    for a in sorted(cells):
        if a not in cells:
            continue
        color = cells[a]
        d = [1, 1, 1]
        for axis in range(3):
            while True:
                i, j = (axis + 1) % 3, (axis + 2) % 3

                def match(u, v, a=a, d=d, axis=axis, i=i, j=j, color=color):
                    b = list(a)
                    b[axis] += d[axis]
                    b[i] += u
                    b[j] += v
                    return cells.get(tuple(b)) == color

                if not all(match(u, v) for u in range(d[i]) for v in range(d[j])):
                    break
                d[axis] += 1
        for x in range(d[0]):
            for y in range(d[1]):
                for z in range(d[2]):
                    del cells[a[0] + x, a[1] + y, a[2] + z]
        rows.append(
            [
                *[round((a[i] + d[i] / 2 - origin[i]) * pitch, 7) for i in range(3)],
                *[round(k * pitch, 7) for k in d],
                color,
            ]
        )
        need(len(rows) <= 4096, "prop exceeds 4096 boxes")
    return rows


def bake(folder, expected, out, resolution):
    folder = path_checked(folder)
    out = path_checked(out)
    need(
        4 <= resolution <= 48 and not out.is_relative_to(LEGACY),
        "invalid bake settings",
    )
    lock = data(folder / "assets.lock.json", 16 * 1024**2)
    need(digest(lock) == expected, "asset lock changed")
    info = json.loads(lock)
    policy = info["license_record"]
    vox = info["coverage"]["route"] == "static-vox"
    raw = data(folder / ("original.vox" if vox else "original.glb"))
    need(stable(inventory(raw, policy)) == lock, "asset inventory changed")
    cells, unit = (volume(raw), 1) if vox else surface(raw, resolution)
    count = len(cells)
    boxes = merge(cells, unit * policy["metres_per_unit"])
    model = dict(
        schema="voxel.prop/1",
        boxes=boxes,
        source_sha256=digest(raw),
        lock_sha256=expected,
        license_record=policy,
        method="cells" if vox else "surface",
        pitch=unit * policy["metres_per_unit"],
    )
    validate(model)
    result = stable(model)
    need(len(result) <= 1024**2, "prop document too large")
    with guard(out.parent):
        need(not out.exists(), "fresh output required")
        publish(out, result)
    return dict(
        path=str(out),
        sha256=digest(result),
        cells=count,
        boxes=len(boxes),
        method=model["method"],
        rendered_frames=0,
    )


def validate(model):
    need(
        model["schema"] == "voxel.prop/1" and 0 < len(model["boxes"]) <= 4096,
        "invalid prop",
    )
    credit = model["license_record"]
    need(
        credit["local_use"] is True
        and credit["sha256"] == model["source_sha256"]
        and credit["license"]
        and credit["author"],
        "missing prop rights",
    )
    for row in model["boxes"]:
        need(
            len(row) == 7
            and all(type(v) in (float, int) and -100 <= v <= 100 for v in row[:6])
            and min(row[3:6]) > 0
            and type(row[6]) == int
            and 0 <= row[6] <= 0xFFFFFF,
            "invalid prop cuboid",
        )
