"""Bounded, lossless, local VOX / GLB inventory. No conversion or playback."""

import json
import math
import re
import struct
import tempfile
from pathlib import Path

from .store import LEGACY, digest, mkdir, need, path_checked, publish, stable, sync_dir

CAP = 32 * 1024**2


def data(path, limit=CAP):
    path = path_checked(path)
    need(path.is_file() and path.stat().st_size <= limit, "missing resource or size limit")
    with path.open("rb") as stream:
        raw = stream.read(limit + 1)
    need(len(raw) <= limit, "resource too large")
    return raw


def integer(n, minimum=0):
    need(type(n) is int and n >= minimum, "invalid count or offset")
    return n


def at(seq, index):
    need(integer(index) < len(seq), "missing indexed resource")
    return seq[index]


def vox(b):
    _, version, tag, n, children = struct.unpack_from("<4sI4sII", b)
    need(
        version in (150, 200) and tag == b"MAIN" and n == 0 and children == len(b) - 20,
        "invalid VOX header",
    )
    parts = {}
    offset = 20
    count = 0
    while offset < len(b):
        kind, size, sub = struct.unpack_from("<4sII", b, offset)
        offset += 12
        count += 1
        need(not sub and offset + size <= len(b) and count <= 10000, "invalid VOX chunk")
        chunk = b[offset : offset + size]
        if kind in (b"SIZE", b"XYZI", b"RGBA"):
            need(kind not in parts, "multi-volume VOX needs explicit split")
            parts[kind] = chunk
        if kind in (b"nTRN", b"nSHP"):
            # Read attribute dictionary, then the transform frame / model count.
            pos = 8
            fields = struct.unpack_from("<I", chunk, 4)[0]
            need(fields <= 1000, "oversize VOX dictionary")
            for _ in range(fields * 2):
                pos += 4 + struct.unpack_from("<I", chunk, pos)[0]
            if kind == b"nTRN":
                pos += 12
            need(
                struct.unpack_from("<I", chunk, pos)[0] == 1,
                "animated VOX requires another adapter",
            )
        offset += size
    grid = struct.unpack("<III", parts[b"SIZE"])
    cells, pal = parts[b"XYZI"], parts[b"RGBA"]
    total = struct.unpack_from("<I", cells)[0]
    need(
        len(pal) == 1024
        and 0 < total <= 500000
        and len(cells) == 4 + 4 * total
        and 0 < min(grid)
        and max(grid) <= 256,
        "invalid VOX volume",
    )
    occupied = set()
    for x, y, z, k in struct.iter_unpack("BBBB", cells[4:]):
        need(
            x < grid[0] and y < grid[1] and z < grid[2] and k and (x, y, z) not in occupied,
            "invalid VOX cell",
        )
        occupied.add((x, y, z))
        need(pal[4 * k - 1] == 255, "non-opaque voxel")
    return dict(
        route="static-vox",
        grid=list(grid),
        opaque_cells=total,
        actions=0,
        palette_sha256=digest(pal),
        native_up="Z",
        chunks=count,
    )


def unpack(b):
    _, version, length = struct.unpack_from("<4sII", b)
    need(version == 2 and length == len(b), "invalid GLB header")
    pos = 12
    chunks = []
    for tag in (b"JSON", b"BIN\0"):
        size, kind = struct.unpack_from("<I4s", b, pos)
        pos += 8
        need(kind == tag and size % 4 == 0 and pos + size <= len(b), "missing GLB resource")
        if not chunks:
            need(size <= 8 * 1024**2, "GLB JSON limit")
        chunks.append(b[pos : pos + size])
        pos += size
    need(pos == length, "unexpected GLB chunks")
    g = json.loads(chunks[0])
    need(
        g["asset"]["version"] == "2.0"
        and not g.get("extensionsUsed")
        and not g.get("extensionsRequired"),
        "unsupported glTF version or extensions",
    )
    need(len(g["buffers"]) == 1 and "uri" not in g["buffers"][0], "external resource refused")
    length = integer(g["buffers"][0]["byteLength"], 1)
    need(0 <= len(chunks[1]) - length <= 3, "missing binary resource")
    return g, memoryview(chunks[1])[:length]


def glb(b):
    g, binary = unpack(b)
    views = g["bufferViews"]
    acc = g["accessors"]
    nodes = g["nodes"]
    meshes = g.get("meshes", [])
    skins = g.get("skins", [])
    materials = g.get("materials", [])
    images = g.get("images", [])
    textures = g.get("textures", [])
    need(0 < len(nodes) <= 10000 and len(acc) <= 100000, "scene size limit")
    for view in views:
        need(
            view["buffer"] == 0
            and integer(view.get("byteOffset", 0)) + integer(view["byteLength"], 1) <= len(binary),
            "buffer view out of bounds",
        )
    component = {5120: 1, 5121: 1, 5122: 2, 5123: 2, 5125: 4, 5126: 4}
    width = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}
    for a in acc:
        need("sparse" not in a, "sparse accessor unsupported")
        view = at(views, a["bufferView"])
        size = component[a["componentType"]] * width[a["type"]]
        step = integer(view.get("byteStride", size), size)
        end = integer(a.get("byteOffset", 0)) + (integer(a["count"], 1) - 1) * step + size
        need(end <= view["byteLength"], "accessor out of bounds")

    parents = {}
    primitive_visits = 0
    for i, node in enumerate(nodes):
        for child in node.get("children", []):
            at(nodes, child)
            need(child not in parents, "multiple parents")
            parents[child] = i
        if "mesh" in node:
            at(meshes, node["mesh"])
        if "skin" in node:
            at(skins, node["skin"])
            primitives = at(meshes, node["mesh"])["primitives"]
            primitive_visits += len(primitives)
            need(primitive_visits <= 200000, "primitive budget exceeded")
            for prim in primitives:
                need({"JOINTS_0", "WEIGHTS_0"} <= set(prim["attributes"]), "missing skin weights")
    visited = set()
    for i in range(len(nodes)):
        seen = set()
        while i in parents and i not in visited:
            need(i not in seen, "node cycle")
            seen.add(i)
            i = parents[i]
        visited.update(seen)
    for scene in g.get("scenes", []):
        for root in scene["nodes"]:
            at(nodes, root)
            need(root not in parents, "invalid scene root")
    if "scene" in g:
        at(g["scenes"], g["scene"])
    for skin in skins:
        joints = skin["joints"]
        need(joints and len(set(joints)) == len(joints), "invalid joint list")
        for joint in joints:
            at(nodes, joint)
        if "inverseBindMatrices" in skin:
            ibm = at(acc, skin["inverseBindMatrices"])
            need(
                ibm["type"] == "MAT4"
                and ibm["componentType"] == 5126
                and ibm["count"] == len(joints),
                "missing bind matrix",
            )
    for img in images:
        need("uri" not in img, "external image refused")
        v = at(views, img["bufferView"])
        off = v.get("byteOffset", 0)
        raw = binary[off : off + v["byteLength"]]
        need(
            img["mimeType"] == "image/png"
            and raw[:8] == b"\x89PNG\r\n\x1a\n"
            and raw[12:16] == b"IHDR",
            "embedded PNG expected",
        )
        w, h = struct.unpack_from(">II", raw, 16)
        need(0 < w <= 8192 and 0 < h <= 8192 and w * h <= 16777216, "texture pixel limit")
    for texture in textures:
        at(images, texture["source"])
        if "sampler" in texture:
            at(g["samplers"], texture["sampler"])
    for mat in materials:
        for obj in (mat, mat.get("pbrMetallicRoughness", {})):
            for field, spec in obj.items():
                if field.endswith("Texture"):
                    at(textures, spec["index"])
    morphs = []
    for mesh in meshes:
        counts = set()
        for prim in mesh["primitives"]:
            attrs = prim["attributes"]
            pos = at(acc, attrs["POSITION"])
            need(pos["type"] == "VEC3", "position expected")
            if "material" in prim:
                at(materials, prim["material"])
            if "indices" in prim:
                at(acc, prim["indices"])
            targets = prim.get("targets", [])
            counts.add(len(targets))
            for group in [attrs, *targets]:
                need(group, "empty attribute group")
                for index in group.values():
                    need(at(acc, index)["count"] == pos["count"], "vertex count mismatch")
        need(len(counts) == 1, "inconsistent morph count")
        morphs.append(counts.pop())
    clips = []
    interpolation = set()
    clocks = {}
    samples = 0
    for i, anim in enumerate(g.get("animations", [])):
        tracks = set()
        need(anim["channels"], "empty action")
        for ch in anim["channels"]:
            target = ch["target"]
            node = at(nodes, target["node"])
            path = target["path"]
            key = (target["node"], path)
            need(
                key not in tracks and path in ("translation", "rotation", "scale", "weights"),
                "invalid channel",
            )
            tracks.add(key)
            sampler = at(anim["samplers"], ch["sampler"])
            mode = sampler.get("interpolation", "LINEAR")
            need(mode in ("LINEAR", "STEP", "CUBICSPLINE"), "unsupported interpolation")
            interpolation.add(mode)
            ref = sampler["input"]
            t = at(acc, ref)
            values = at(acc, sampler["output"])
            need(t["type"] == "SCALAR" and t["componentType"] == 5126, "invalid time accessor")
            if ref not in clocks:
                samples += t["count"]
                need(samples <= 1000000, "animation key budget exceeded")
                view = at(views, t["bufferView"])
                start = view.get("byteOffset", 0) + t.get("byteOffset", 0)
                prev = -1
                for j in range(t["count"]):
                    sec = struct.unpack_from("<f", binary, start + j * view.get("byteStride", 4))[0]
                    need(math.isfinite(sec) and sec >= 0 and sec > prev, "invalid key times")
                    prev = sec
                clocks[ref] = prev
            count = t["count"] * (3 if mode == "CUBICSPLINE" else 1)
            shape = "VEC4" if path == "rotation" else "VEC3"
            if path == "weights":
                count *= at(morphs, node["mesh"])
                shape = "SCALAR"
            need(
                values["count"] == count
                and values["type"] == shape
                and values["componentType"] == 5126,
                "missing animation data",
            )
        clips.append(dict(id=i, name=anim.get("name", str(i)), tracks=len(tracks)))
    sockets = [
        n["name"] for n in nodes if re.search(r"slot|socket|attach", n.get("name", ""), re.I)
    ]
    route = "skinned" if any("skin" in n for n in nodes) else "rigid" if clips else "static-mesh"
    return dict(
        route=route,
        native_up="Y",
        nodes=len(nodes),
        meshes=len(meshes),
        skins=len(skins),
        joints=sum(len(s["joints"]) for s in skins),
        sockets=sockets,
        morph_targets=sum(morphs),
        textures=len(textures),
        images=len(images),
        materials=len(materials),
        actions=len(clips),
        clips=clips,
        interpolation=sorted(interpolation),
        channels=sum(c["tracks"] for c in clips),
    )


def inventory(b, policy):
    need(policy["sha256"] == digest(b), "source digest mismatch")
    need(
        policy.get("license") in ("owned", "CC0-1.0", "CC-BY-4.0", "custom")
        and policy.get("local_use") is True,
        "missing local permission",
    )
    for field in ("source", "author", "title", "evidence"):
        need(isinstance(policy.get(field), str) and policy[field].strip(), "missing " + field)
    unit = policy["metres_per_unit"]
    need(type(unit) in (int, float) and 0 < unit <= 100, "invalid unit scale")
    need(b[:4] in (b"VOX ", b"glTF"), "unsupported content")
    report = vox(b) if b[:4] == b"VOX " else glb(b)
    need(policy["up"] == report["native_up"], "invalid source axis")
    for key, expected in policy.get("require", {}).items():
        if key == "clip_names":
            need(
                isinstance(expected, list)
                and set(expected) <= {c["name"] for c in report.get("clips", [])},
                "dropped animation",
            )
        else:
            need(key in report and report[key] == expected, "coverage mismatch for " + key)
    return dict(
        schema="v1.asset/1",
        license_record=policy,
        coverage=report,
        bytes=len(b),
        preservation="verbatim",
        changes="none",
        scope="local",
    )


def intake(src, policy_path, out):
    b = data(src)
    policy = json.loads(data(policy_path, 65536))
    record = inventory(b, policy)
    raw = stable(record)
    ext = "vox" if b[:4] == b"VOX " else "glb"
    need(len(raw) <= 16 * 1024**2, "asset report size limit")
    if out:
        out = path_checked(out)
        need(not out.is_relative_to(LEGACY) and not out.exists(), "use a new folder outside legacy")
        mkdir(out.parent)
        with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
            stage = Path(tmp) / "asset"
            publish(stage / ("original." + ext), b, expected=policy["sha256"])
            publish(stage / "assets.lock.json", raw, expected=digest(raw))
            need(not out.exists(), "destination changed")
            stage.rename(out)
            sync_dir(out.parent)
    summary = {k: v for k, v in record["coverage"].items() if k not in ("clips", "sockets")}
    return dict(
        coverage=summary,
        sockets=record["coverage"].get("sockets", [])[:8],
        lock_sha256=digest(raw),
        source_sha256=policy["sha256"],
        saved=bool(out),
    )


def audit(folder, expected=None):
    """Recreate the entire inventory from the stored bytes and recorded policy."""
    raw = data(folder / "assets.lock.json", 16 * 1024**2)
    if expected is not None:
        need(digest(raw) == expected, "asset lock drift")
    record = json.loads(raw)
    need(
        set(p.name for p in folder.iterdir())
        in ({"original.vox", "assets.lock.json"}, {"original.glb", "assets.lock.json"}),
        "missing or unexpected asset files",
    )
    filename = "original.vox" if record["coverage"]["route"] == "static-vox" else "original.glb"
    payload = data(folder / filename)
    result = inventory(payload, record["license_record"])
    need(stable(result) == raw, "changed coverage or source")
    return dict(
        lock_sha256=digest(raw),
        source_sha256=digest(payload),
        route=result["coverage"]["route"],
        actions=result["coverage"]["actions"],
    )
