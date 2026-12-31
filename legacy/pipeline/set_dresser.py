"""Voxel Studio 3.0 — Deterministic 3-Zone Biome Set-Dresser.

Populates background zones with scene-appropriate voxel props using seeded
Poisson-disk scattering and perimeter anchors while strictly protecting:
  - Zone 1: Every shot's camera-to-target frustum corridor (no lens blockage)
  - Zone 2: Actor movement cylinders and existing focal props
  - Zone 3: Background biome layers with automatic value desaturation
"""
import json
import math
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BIOMES_DIR = ROOT / "assets" / "biomes"


def _desaturate_hex(color_hex: str, amount: float = 0.25, darken: float = 0.08) -> str:
    s = str(color_hex).lstrip("#")
    if len(s) != 6:
        return color_hex
    r, g, b = int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)
    lum = 0.299 * r + 0.587 * g + 0.114 * b
    r = int(max(0, min(255, (r + (lum - r) * amount) * (1.0 - darken))))
    g = int(max(0, min(255, (g + (lum - g) * amount) * (1.0 - darken))))
    b = int(max(0, min(255, (b + (lum - b) * amount) * (1.0 - darken))))
    return f"#{r:02x}{g:02x}{b:02x}"


def _extract_points(val):
    if isinstance(val, list) and val:
        if isinstance(val[0], (int, float)) and len(val) >= 3:
            return [tuple(float(x) for x in val[:3])]
        if isinstance(val[0], list):
            pts = []
            for row in val:
                if len(row) >= 4 and isinstance(row[1], (int, float)):
                    pts.append((float(row[1]), float(row[2]), float(row[3])))
            return pts
    return []


def _camera_segments(p):
    segs = []
    for sh in p.get("shots", []):
        cam = sh.get("camera")
        if isinstance(cam, list):
            for row in cam:
                if isinstance(row, list) and len(row) >= 7:
                    c = (float(row[1]), float(row[2]), float(row[3]))
                    t = (float(row[4]), float(row[5]), float(row[6]))
                    segs.append((c, t))
    return segs


def _point_to_seg_xz_dist(px, pz, ax, az, bx, bz):
    vx, vz = bx - ax, bz - az
    l2 = vx * vx + vz * vz
    if l2 < 1e-6:
        return math.hypot(px - ax, pz - az), 0.0
    frac = max(0.0, min(1.0, ((px - ax) * vx + (pz - az) * vz) / l2))
    dx = px - (ax + frac * vx)
    dz = pz - (az + frac * vz)
    return math.hypot(dx, dz), frac


def _emit_prop_boxes(objects, prefix, kind, x, y, z, yaw, scale, desat=0.22):
    """Emit a multi-box voxel prop as static box objects (compiled via -4 static chunk)."""
    def col(c):
        return _desaturate_hex(c, amount=desat, darken=0.06)

    def add_b(suffix, dx, dy, dz, sx, sy, sz, c, glow=0.0):
        # Rotate local (dx, dz) around Y by yaw
        cy, syaw = math.cos(yaw), math.sin(yaw)
        wx = x + (dx * cy - dz * syaw) * scale
        wz = z + (dx * syaw + dz * cy) * scale
        wy = y + dy * scale
        spec = {
            "type": "box",
            "pos": [round(wx, 3), round(wy, 3), round(wz, 3)],
            "rot": [0, round(yaw, 3), 0],
            "size": [round(sx * scale, 3), round(sy * scale, 3), round(sz * scale, 3)],
            "color": col(c) if glow == 0 else c,
        }
        if glow > 0:
            spec["glow"] = glow
        objects[f"{prefix}_{suffix}"] = spec

    if kind == "pine_tree":
        add_b("trk", 0, 0.55, 0, 0.24, 1.1, 0.24, "#5c3b28")
        add_b("f1", 0, 1.35, 0, 1.15, 0.72, 1.15, "#28573a")
        add_b("f2", 0, 1.95, 0, 0.85, 0.62, 0.85, "#346e48")
        add_b("f3", 0, 2.45, 0, 0.50, 0.48, 0.50, "#3e8054")
    elif kind == "boulder":
        add_b("base", 0, 0.28, 0, 0.88, 0.56, 0.76, "#5d6272")
        add_b("top", 0.08, 0.62, -0.05, 0.58, 0.30, 0.52, "#747b8c")
    elif kind == "ruined_pillar":
        add_b("plinth", 0, 0.22, 0, 0.72, 0.44, 0.72, "#565a6c")
        add_b("shaft", 0, 1.25, 0, 0.48, 1.75, 0.48, "#6e7386")
        add_b("cap", -0.06, 2.22, 0.04, 0.36, 0.28, 0.46, "#888ea2")
    elif kind == "weapon_rack":
        add_b("base", 0, 0.08, 0, 1.15, 0.16, 0.34, "#5d3b27")
        add_b("postl", -0.50, 0.62, 0, 0.10, 1.10, 0.14, "#5d3b27")
        add_b("postr", 0.50, 0.62, 0, 0.10, 1.10, 0.14, "#5d3b27")
        add_b("bar", 0, 0.86, 0, 1.08, 0.10, 0.10, "#7c5236")
        for idx_s, sx in enumerate((-0.30, 0.0, 0.30)):
            add_b(f"sw{idx_s}", sx, 0.68, 0.08, 0.07, 0.96, 0.05, "#a6b0c0")
    elif kind == "barrel":
        add_b("body", 0, 0.36, 0, 0.52, 0.72, 0.52, "#7c5236")
        add_b("rim1", 0, 0.20, 0, 0.55, 0.06, 0.55, "#4d5360")
        add_b("rim2", 0, 0.54, 0, 0.55, 0.06, 0.55, "#4d5360")
    elif kind == "crate":
        add_b("box", 0, 0.32, 0, 0.64, 0.64, 0.64, "#8a5d3b")
        add_b("trim", 0, 0.64, 0, 0.68, 0.07, 0.68, "#5d3b27")
    elif kind == "bookshelf":
        add_b("frame", 0, 0.95, 0, 1.18, 1.90, 0.38, "#5c3926")
        add_b("b1", -0.25, 0.55, 0.06, 0.42, 0.28, 0.26, "#8c2f39")
        add_b("b2", 0.24, 0.55, 0.06, 0.38, 0.28, 0.26, "#3a506b")
        add_b("b3", 0.0, 1.15, 0.06, 0.86, 0.28, 0.26, "#b08968")
        add_b("b4", -0.15, 1.55, 0.06, 0.64, 0.24, 0.26, "#4d3664")
    elif kind == "banner_tall":
        add_b("rod", 0, 2.35, 0, 0.78, 0.08, 0.08, "#d4a842")
        add_b("cloth", 0, 1.48, 0, 0.62, 1.65, 0.06, "#8f2238")
        add_b("emblem", 0, 1.65, 0.04, 0.22, 0.32, 0.04, "#d4a842")
    elif kind == "bench":
        add_b("seat", 0, 0.38, 0, 1.35, 0.10, 0.42, "#7c5236")
        add_b("legl", -0.52, 0.19, 0, 0.14, 0.38, 0.36, "#5c3b28")
        add_b("legr", 0.52, 0.19, 0, 0.14, 0.38, 0.36, "#5c3b28")
    elif kind == "lantern_post":
        add_b("pole", 0, 1.10, 0, 0.12, 2.20, 0.12, "#404554")
        add_b("arm", 0.22, 2.12, 0, 0.48, 0.09, 0.10, "#404554")
        add_b("lamp", 0.42, 1.92, 0, 0.22, 0.28, 0.22, "#ffbb55", glow=0.85)
    elif kind == "crowd_silhouette":
        add_b("torso", 0, 0.72, 0, 0.44, 0.72, 0.26, "#3b3854")
        add_b("head", 0, 1.28, 0, 0.34, 0.34, 0.34, "#7a6664")
    elif kind == "stone_balustrade":
        add_b("rail", 0, 0.85, 0, 1.60, 0.14, 0.26, "#666b80")
        for idx_p, px in enumerate((-0.62, 0.0, 0.62)):
            add_b(f"bal{idx_p}", px, 0.42, 0, 0.18, 0.76, 0.20, "#54586c")


def dress_scene(p: dict) -> dict:
    """Populate background biome props in place while protecting cameras & actors."""
    cfg = p.get("setDressing")
    biome_name = p.get("biome") or (cfg.get("biome") if isinstance(cfg, dict) else None)
    if not biome_name:
        return p
    from .timeline import label
    label(biome_name)
    recipe_path = BIOMES_DIR / f"{biome_name}.json"
    if not recipe_path.exists():
        raise ValueError("unknown biome "+biome_name)
    recipe = json.loads(recipe_path.read_text(encoding="utf8"))
    if isinstance(cfg, dict):
        recipe.update({k: v for k, v in cfg.items() if k != "biome"})

    objects = p.setdefault("objects", {})
    seed = int(p.get("seed", 0)) + sum(ord(ch) for ch in biome_name) * 131
    rng = random.Random(seed)

    # Build exclusion zones: actors (0.95m), existing props (0.55m), camera rays (0.68m)
    actor_pts = []
    prop_pts = []
    for name, spec in objects.items():
        if name.startswith("sd_"):
            continue
        k = spec.get("type")
        pts = _extract_points(spec.get("pos"))
        if k == "actor":
            actor_pts.extend(pts)
        elif k not in ("light", "fire", "motes", "sparks", "burst", "wave"):
            # Skip huge ground planes (> 4m wide) from point-exclusion
            sz = spec.get("size")
            if isinstance(sz, list) and len(sz) >= 3 and max(sz[0], sz[2]) > 3.5:
                continue
            prop_pts.extend(pts)

    cam_segs = _camera_segments(p)
    hero_radius = float(recipe.get("heroClearRadius", 1.8))
    hero_center = recipe.get("heroCenter", [0.0, 0.0])
    cam_margin = float(recipe.get("cameraCorridorRadius", 0.72))
    desat = float(recipe.get("desaturate", 0.24))

    placed = []

    def is_clear(x, z, min_sep):
        if math.hypot(x - hero_center[0], z - hero_center[1]) < hero_radius:
            return False
        for ax, _, az in actor_pts:
            if math.hypot(x - ax, z - az) < 0.95:
                return False
        for px, _, pz in prop_pts:
            if math.hypot(x - px, z - pz) < 0.55:
                return False
        for ox, oz, orad in placed:
            if math.hypot(x - ox, z - oz) < max(min_sep, orad):
                return False
        for (cx, _, cz), (tx, _, tz) in cam_segs:
            d, frac = _point_to_seg_xz_dist(x, z, cx, cz, tx, tz)
            if 0.02 <= frac <= 0.88 and d < cam_margin:
                return False
            if math.hypot(x - cx, z - cz) < 1.1:
                return False
        return True

    idx = 0
    # 1. Structured perimeter anchors
    for anc in recipe.get("anchors", []):
        x, y, z = float(anc["pos"][0]), float(anc["pos"][1]), float(anc["pos"][2])
        if not is_clear(x, z, 0.5):
            continue
        _emit_prop_boxes(
            objects,
            f"sd_{idx}",
            anc["kind"],
            x, y, z,
            float(anc.get("yaw", 0.0)),
            float(anc.get("scale", 1.0)),
            desat=desat,
        )
        placed.append((x, z, 0.65))
        idx += 1

    # 2. Seeded Poisson-disk scattered biome props
    for sc in recipe.get("scatter", []):
        kind = sc["kind"]
        count = int(sc.get("count", 8))
        x0, x1 = float(sc["x"][0]), float(sc["x"][1])
        z0, z1 = float(sc["z"][0]), float(sc["z"][1])
        y_base = float(sc.get("y", 0.0))
        min_sep = float(sc.get("minSep", 1.1))
        s_lo, s_hi = float(sc.get("scale", [0.85, 1.15])[0]), float(sc.get("scale", [0.85, 1.15])[1])
        added = 0
        for _ in range(count * 18):
            if added >= count:
                break
            x = rng.uniform(x0, x1)
            z = rng.uniform(z0, z1)
            if not is_clear(x, z, min_sep):
                continue
            yaw = rng.uniform(-math.pi, math.pi)
            scale = rng.uniform(s_lo, s_hi)
            _emit_prop_boxes(objects, f"sd_{idx}", kind, x, y_base, z, yaw, scale, desat=desat)
            placed.append((x, z, min_sep * 0.85))
            idx += 1
            added += 1

    p["_setDressingPlaced"] = idx
    return p
