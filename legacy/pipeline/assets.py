"""Editable voxel recipes, strict single-volume intake and native prototype packets."""

import hashlib, json, random, struct, subprocess, tempfile
from pathlib import Path
from PIL import Image, ImageDraw
from tools.vox_import import parse_vox, greedy_runs_x
from .timeline import color, label, need, read


def seed(base, key):
    return int(hashlib.sha256(f"{base}/{key}".encode()).hexdigest()[:7], 16) % 10000000


def generate(spec, key):
    """Compose children in integer Y-up grids. Later operations overwrite earlier ones."""
    vox = {}
    rng = random.Random(key)
    budget = 2000000

    def draw(node, origin=(0, 0, 0)):
        nonlocal budget
        x, y, z = [a + b for a, b in zip(origin, node.get("at", [0, 0, 0]), strict=True)]

        def fill(i, j, k, w, h, d, c):
            nonlocal budget
            budget -= w * h * d
            need(min(w, h, d) > 0 and budget >= 0, "invalid or oversized recipe")
            for a in range(x + i, x + i + w):
                for b in range(y + j, y + j + h):
                    for f in range(z + k, z + k + d):
                        if c is None:
                            vox.pop((a, b, f), None)
                        else:
                            vox[a, b, f] = c

        kind = node.get("op", "group")
        if kind == "box":
            fill(0, 0, 0, *node["size"], node["color"])
        elif kind == "hall":
            w, h, d = node["size"]
            need(5 <= min(w, h, d) and max(w, h, d) <= 256, "hall size")
            c, t = node["colors"]
            fill(0, 0, 0, w, h, d, c)
            fill(1, 1, 1, w - 2, h - 1, d - 2, None)
            fill(w // 2 - 1, 1, d - 1, 3, h - 3, 1, None)
            for a in range(0, w, 2):
                for f in (0, d - 1):
                    fill(a, h, f, 1, 1, 1, t)
            for a in (0, w - 1):
                for f in range(1, d - 1, 2):
                    fill(a, h, f, 1, 1, 1, t)
        elif kind == "land":
            w, h, d = node["size"]
            need(1 <= min(w, h, d) and max(w, h, d) <= 256, "land size")
            for a in range(w):
                height = rng.randint(1, h)
                for f in range(d):
                    height = max(1, min(h, height + rng.choice([-1, 0, 0, 1])))
                    fill(a, 0, f, 1, height, 1, node["colors"][0])
                    fill(a, height - 1, f, 1, 1, 1, node["colors"][1])
        elif kind == "tree":
            # Bounded branching grammar, incremental turtle directions.
            n = node.get("depth", 2)
            need(0 <= n <= 4, "tree depth")
            word = "F"
            for _ in range(n):
                word = word.replace("F", "FF[+F][-F]")
            a = b = f = dx = dz = 0
            stack = []
            for ch in word:
                if ch == "F":
                    fill(a, b, f, 1, 1, 1, node["colors"][0])
                    b += 1
                    if dx or dz:
                        fill(a, b, f, 1, 1, 1, node["colors"][0])
                    a += dx
                    f += dz
                if ch == "[":
                    stack.append((a, b, f, dx, dz))
                if ch in "+-":
                    s = 1 if ch == "+" else -1
                    dx, dz = (s, 0) if len(stack) % 2 else (0, s)
                if ch == "]":
                    fill(a - 1, b, f - 1, 3, 2, 3, node["colors"][1])
                    a, b, f, dx, dz = stack.pop()
        else:
            need(kind == "group", "unknown recipe op")
        for child in node.get("children", []):
            draw(child, (x, y, z))

    draw(spec)
    return vox


def intake(root, spec, tmp):
    src = (root / spec["file"]).resolve()
    need(src.is_relative_to(root.resolve()) and src.is_file(), "asset must be local")
    if src.suffix.lower() != ".vox" or spec.get("convert"):
        need(
            src.suffix.lower()
            in (".vox", ".obj", ".ply", ".stl", ".qb", ".glb", ".gltf", ".schematic"),
            "unsupported source",
        )
        dst = tmp / "single.vox"
        subprocess.run(
            ["vengi-voxconvert", "--input", src, "--output", dst], check=True, timeout=180
        )
        src = dst
    need(src.stat().st_size <= 32 * 1024**2, "split large VOX assets first")
    model = parse_vox(src)
    need(model["models"] == 1 and model["rgba"], "export one flattened model with explicit RGBA")
    w, d, h = model["size"]
    vox = {}
    for x, y, z, k in model["voxels"]:
        r, g, b, a = model["palette"][k]
        need(
            x < w and y < h and z < d and k and a == 255 and (x, y, z) not in vox,
            "invalid, transparent or duplicate cell",
        )
        vox[x, y, z] = f"#{r:02X}{g:02X}{b:02X}"
    return vox


def export(path, size, points, palette):
    def chunk(tag, b, child=b""):
        return tag + struct.pack("<II", len(b), len(child)) + b + child

    w, h, d = size
    data = chunk(b"SIZE", struct.pack("<III", w, d, h))
    data += chunk(
        b"XYZI",
        struct.pack("<I", len(points)) + b"".join(bytes([x, z, y, k]) for x, y, z, k in points),
    )
    data += chunk(
        b"RGBA", b"".join(bytes.fromhex(c[1:] + "ff") for c in palette).ljust(1024, b"\0")
    )
    path.write_bytes(b"VOX " + struct.pack("<I", 150) + chunk(b"MAIN", b"", data))


def snapshot(points, size, pal, path):
    w, h, d = size
    section = Image.new("RGB", (w, d), "#101425")
    img = Image.new("RGB", (2 * (w + d) + 6, w + d + 2 * h + 6), "#101425")
    draw = ImageDraw.Draw(img)
    for x, y, z, k in sorted(points, key=lambda p: sum(p[:3])):
        c = pal[k - 1]
        if y == h // 2:
            section.putpixel((x, z), tuple(bytes.fromhex(c[1:])))
        u, v = 2 * (d + x - z) + 2, x + z + 2 * (h - y) + 1
        for vertices, f in [
            ([(0, 0), (2, 1), (0, 2), (-2, 1)], 1),
            ([(-2, 1), (0, 2), (0, 4), (-2, 3)], 0.8),
            ([(0, 2), (2, 1), (2, 3), (0, 4)], 0.6),
        ]:
            draw.polygon(
                [(u + a, v + b) for a, b in vertices],
                fill=tuple(int(i * f) for i in bytes.fromhex(c[1:])),
            )
    section.save(path.with_suffix(".slice.png"))
    img.resize((320, max(1, round(img.height * 320 / img.width))), Image.Resampling.NEAREST).save(
        path.with_suffix(".png")
    )
    return [hashlib.sha256(i.tobytes()).hexdigest() for i in (section, img)]


def instantiate(spec, templates):
    """Substitute whole scalar tokens in recipe values only."""
    if "template" not in spec:
        need("params" not in spec, "params require a template")
        return spec
    name = label(spec["template"])
    need(name in templates and not {"recipe", "file"} & spec.keys(), name + " invalid template source")
    source = templates[name]
    defaults, params = source.get("params", {}), spec.get("params", {})
    need(isinstance(defaults, dict) and isinstance(params, dict) and params.keys() <= defaults.keys()
         and "recipe" in source, name + " invalid template parameters")
    values = {**defaults, **params}
    for k, v in values.items():
        label(k)
        need(type(v) in (int, str) and type(v) is type(defaults[k]), name + " invalid parameter " + k)

    def expand(x):
        if isinstance(x, list):
            return [expand(v) for v in x]
        if isinstance(x, dict):
            return {k: expand(v) for k, v in x.items()}
        if isinstance(x, str) and x.startswith("$"):
            need(x[1:] in values, name + " unknown parameter " + x)
            return values[x[1:]]
        return x

    return dict(spec, recipe=expand(source["recipe"]))


def cuboids(runs):
    """Coalesce exact, contiguous Y then Z spans in integer space."""
    boxes = [(a, y, z, b+1, y+1, z+1, k) for a, b, y, z, k in runs]
    for axis in (1, 2):
        def key(row):
            return tuple(row[i] for i in range(7) if i not in (axis, axis+3))
        merged = []
        for row in sorted(boxes, key=lambda x: (key(x), x[axis])):
            if merged and key(merged[-1]) == key(row) and merged[-1][axis+3] == row[axis]:
                merged[-1][axis+3] = row[axis+3]
            else:
                merged.append(list(row))
        boxes = merged
    return boxes


def catalog(root, p):
    cfg = read(root / "assets.json") if (root / "assets.json").exists() else {}
    out = root / "generated"
    models = {}
    entries = {}
    for name, s in sorted(cfg.get("models", {}).items()):
        s = instantiate(s, cfg.get("templates", {}))
        path = out / label(name)
        need(name != "index", "reserved catalog name")
        out.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory() as folder:
            vox = (
                intake(root, s, Path(folder))
                if "file" in s
                else generate(s["recipe"], seed(p.get("seed", 0), name))
            )
        need(0 < len(vox) <= 500000, name + " empty or oversized")
        bounds = [(min(col), max(col)) for col in zip(*vox)]
        size = [b - a + 1 for a, b in bounds]
        unit = s["unit"]
        need(max(size) <= 256 and 0.0001 <= unit <= 2, name + " scale or grid invalid")
        if "size" in s:
            need(size == s["size"], name + " extent drift")
        pivot = s.get("pivot", [size[0] / 2, 0, size[2] / 2])
        need(
            len(pivot) == 3 and all(0 <= v <= n for v, n in zip(pivot, size)),
            name + " pivot outside bounds",
        )
        pal = sorted({v.upper() for v in vox.values()})
        need(len(pal) <= 255 and all(color(c) >= 0 for c in pal), name + " invalid palette")
        if "palette" in s:
            need(set(pal) <= set(c.upper() for c in s["palette"]), name + " palette drift")
        idx = {c: i + 1 for i, c in enumerate(pal)}
        points = sorted(
            (*[a - b[0] for a, b in zip(x, bounds)], idx[c.upper()]) for x, c in vox.items()
        )
        runs = greedy_runs_x(points)
        need(len(runs) <= 100000, name + " too many runs")
        rows = [
            [
                (0.5 * (a + b + 1) - pivot[0]) * unit,
                (y + 0.5 - pivot[1]) * unit,
                (z + 0.5 - pivot[2]) * unit,
                (b - a + 1) * unit,
                unit,
                unit,
                color(pal[k - 1]),
            ]
            for a, b, y, z, k in runs
        ]
        # Fracture simulation needs the original single-voxel-height strips.
        if "template" in s and not any(o.get("model") == name and "fracture" in o
                                       for o in p.get("objects", {}).values()):
            rows = [[*((.5*(r[i]+r[i+3])-pivot[i])*unit for i in range(3)),
                     *((r[i+3]-r[i])*unit for i in range(3)), color(pal[r[6]-1])]
                    for r in cuboids(runs)]
        export(path.with_suffix(".vox"), size, points, pal)
        hashes = snapshot(points, size, pal, path)
        if "snapshots" in s:
            need(s["snapshots"] == hashes, name + " snapshot drift")
        if s.get("vengiThumb"):
            thumb = path.with_suffix(".vengi.png")
            with tempfile.TemporaryDirectory() as td:
                png = Path(td) / "check.png"
                subprocess.run(
                    [
                        "vengi-thumbnailer",
                        "--input",
                        path.with_suffix(".vox"),
                        "--output",
                        png,
                        "--size",
                        "256",
                    ],
                    check=True,
                    timeout=120,
                )
                with Image.open(png) as image:
                    image.verify()
                thumb.write_bytes(png.read_bytes())
        entries[name] = dict(
            size=size,
            unit=unit,
            pivot=pivot,
            palette=pal,
            voxels=len(points),
            boxes=len(rows),
            snapshots=hashes,
            thumb=name + ".png",
            sha256=hashlib.sha256(path.with_suffix(".vox").read_bytes()).hexdigest(),
        )
        models[name] = rows
    if entries:
        (out / "index.json").write_text(json.dumps(entries, indent=2))
    cast = {}
    for name, actor in cfg.get("cast", {}).items():
        actor = actor.copy()
        for field, options in actor.pop("choices", {}).items():
            need(
                field in ("rig", "shirt", "hair", "skin", "scale")
                and isinstance(options, list)
                and options
                and field not in actor,
                "invalid cast options",
            )
            actor[field] = random.Random(seed(p.get("seed", 0), name + "/" + field)).choice(options)
        cast[name] = actor
        obj = p["objects"][name]
        need(
            actor["type"] == "actor" and not set(actor) & set(obj),
            name + " cast overrides must be unique",
        )
        obj.update(actor)
    if cast:
        out.mkdir(exist_ok=True)
        (out / "cast.json").write_text(json.dumps(cast, indent=2))
    for name, arr in cfg.get("arrays", {}).items():
        need(arr["model"] in models, "missing array model")
        nx, nz = arr["count"]
        need(0 < nx * nz <= 60000 and min(nx, nz) > 0, "invalid array")
        for i in range(nx):
            for j in range(nz):
                key = label(f"{name}_{i}_{j}")
                need(key not in p["objects"], "duplicate instance")
                x, y, z = arr["at"]
                p["objects"][key] = dict(
                    type="volume",
                    model=arr["model"],
                    pos=[x + i * arr["step"][0], y, z + j * arr["step"][1]],
                )
    return models, entries
