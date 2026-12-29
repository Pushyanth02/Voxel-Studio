"""Voxel Studio 3.1 — Procedural Multi-Layer Voxel Architecture & 360° Set Builder.

Eliminates hollow single-box backgrounds by generating detailed multi-part voxel
architecture, ground clutter, and reverse-angle (+z) backdrop silhouettes that
compile into Voxel Studio 3.0 static scene chunks (-4 opcode) at zero per-frame cost.
"""
from __future__ import annotations

import math
import random
from typing import Any


def _box(
    name: str,
    pos: list[float],
    size: list[float],
    color: str,
    rot: list[float] | None = None,
    glow: float = 0.0,
) -> dict[str, Any]:
    item: dict[str, Any] = {
        "name": name,
        "type": "box",
        "static": True,
        "pos": [round(v, 3) for v in pos],
        "size": [round(v, 3) for v in size],
        "color": color,
    }
    if rot and any(abs(r) > 1e-4 for r in rot):
        item["rot"] = [round(r, 4) for r in rot]
    if glow > 0.0:
        item["glow"] = round(glow, 3)
    return item


def build_timber_cottage(
    prefix: str,
    origin: tuple[float, float, float] = (0.0, 0.0, -5.0),
    width: float = 5.4,
    height: float = 3.2,
    depth: float = 4.0,
    warm_windows: bool = True,
) -> list[dict[str, Any]]:
    """Build a multi-layered medieval timber-framed cottage with foundation,
    half-timber beams, recessed glowing windows, wooden door, pitched shingled
    roof, eaves, and stone chimney."""
    ox, oy, oz = origin
    items: list[dict[str, Any]] = []
    hw, hd = width * 0.5, depth * 0.5

    # 1. Stepped cobblestone foundation plinth
    items.append(_box(f"{prefix}_plinth", [ox, oy + 0.22, oz], [width + 0.28, 0.44, depth + 0.28], "#525663"))
    items.append(_box(f"{prefix}_plinth_cap", [ox, oy + 0.46, oz], [width + 0.14, 0.08, depth + 0.14], "#666b7a"))

    # 2. Main plaster body
    wall_h = height - 0.48
    wall_cy = oy + 0.48 + wall_h * 0.5
    items.append(_box(f"{prefix}_plaster", [ox, wall_cy, oz], [width, wall_h, depth], "#c9bfa8"))

    # 3. Dark oak corner posts, mid-rail, top beam & vertical studs
    timber = "#4a2e1d"
    for sx in (-1, 1):
        for sz in (-1, 1):
            items.append(
                _box(
                    f"{prefix}_post_{sx}_{sz}",
                    [ox + sx * (hw - 0.04), wall_cy, oz + sz * (hd - 0.04)],
                    [0.24, wall_h + 0.06, 0.24],
                    timber,
                )
            )
    items.append(_box(f"{prefix}_beam_top_f", [ox, oy + height - 0.08, oz + hd], [width + 0.18, 0.22, 0.20], timber))
    items.append(_box(f"{prefix}_beam_mid_f", [ox, oy + 1.68, oz + hd], [width + 0.10, 0.16, 0.16], timber))
    for i, x_off in enumerate((-hw * 0.45, hw * 0.45)):
        items.append(_box(f"{prefix}_stud_{i}", [ox + x_off, wall_cy, oz + hd], [0.16, wall_h, 0.14], timber))

    # 4. Recessed plank door with lintel & iron handle
    door_x = ox - hw * 0.35
    items.append(_box(f"{prefix}_door_frame", [door_x, oy + 1.24, oz + hd + 0.03], [1.14, 1.84, 0.16], "#3b2315"))
    items.append(_box(f"{prefix}_door_panel", [door_x, oy + 1.22, oz + hd + 0.06], [0.92, 1.68, 0.10], "#6b4226"))
    items.append(_box(f"{prefix}_door_step", [door_x, oy + 0.12, oz + hd + 0.34], [1.30, 0.24, 0.58], "#636875"))
    items.append(_box(f"{prefix}_door_knob", [door_x + 0.30, oy + 1.15, oz + hd + 0.13], [0.09, 0.09, 0.08], "#2b2d38"))

    # 5. Framed window with mullions & warm interior lantern glow
    win_x = ox + hw * 0.32
    win_y = oy + 1.98
    items.append(_box(f"{prefix}_win_frame", [win_x, win_y, oz + hd + 0.04], [1.16, 0.96, 0.16], "#3b2315"))
    items.append(_box(f"{prefix}_win_sill", [win_x, win_y - 0.50, oz + hd + 0.12], [1.32, 0.12, 0.24], "#593722"))
    items.append(
        _box(
            f"{prefix}_win_glass",
            [win_x, win_y, oz + hd + 0.06],
            [0.92, 0.72, 0.08],
            "#ffbe5c" if warm_windows else "#2b384f",
            glow=0.85 if warm_windows else 0.0,
        )
    )
    items.append(_box(f"{prefix}_win_mul_v", [win_x, win_y, oz + hd + 0.10], [0.07, 0.74, 0.06], "#3b2315"))
    items.append(_box(f"{prefix}_win_mul_h", [win_x, win_y, oz + hd + 0.10], [0.94, 0.07, 0.06], "#3b2315"))

    # 6. Stepped pitched shingled gable roof (6 overlapping courses)
    shingles = ["#693228", "#783a2e", "#5e2c23"]
    tiers = 6
    for t in range(tiers):
        frac = t / max(1, tiers - 1)
        tier_w = (width + 0.85) * (1.0 - 0.78 * frac)
        tier_d = depth + 0.75
        tier_y = oy + height + 0.14 + t * 0.28
        items.append(
            _box(f"{prefix}_roof_t{t}", [ox, tier_y, oz], [max(0.55, tier_w), 0.30, tier_d], shingles[t % len(shingles)])
        )
    # Ridge beam
    items.append(_box(f"{prefix}_ridge", [ox, oy + height + 0.14 + tiers * 0.28, oz], [0.34, 0.22, depth + 0.92], "#3d2215"))

    # 7. Stone chimney on right roof slope
    chim_x = ox + hw * 0.45
    chim_y = oy + height + 1.35
    items.append(_box(f"{prefix}_chimney", [chim_x, chim_y, oz - 0.4], [0.76, 1.55, 0.76], "#5a5e6b"))
    items.append(_box(f"{prefix}_chimney_cap", [chim_x, chim_y + 0.82, oz - 0.4], [0.92, 0.16, 0.92], "#454954"))
    return items


def build_ruined_wall(
    prefix: str,
    origin: tuple[float, float, float],
    length: float = 4.6,
    height: float = 3.2,
    yaw: float = 0.0,
    seed: int = 7,
) -> list[dict[str, Any]]:
    """Build a multi-course battle-damaged castle wall with buttresses, broken
    crenellations, scorched beams, and fallen masonry rubble."""
    rng = random.Random(seed)
    ox, oy, oz = origin
    cos_y, sin_y = math.cos(yaw), math.sin(yaw)

    def _world(lx: float, ly: float, lz: float) -> list[float]:
        return [ox + lx * cos_y - lz * sin_y, oy + ly, oz + lx * sin_y + lz * cos_y]

    items: list[dict[str, Any]] = []
    stones = ["#4f5463", "#5c6170", "#434754", "#666b7a"]

    # Base plinth + stepped courses
    items.append(_box(f"{prefix}_base", _world(0, 0.25, 0), [length + 0.3, 0.50, 0.95], "#3d414d", rot=[0, yaw, 0]))
    segs = 5
    seg_w = length / segs
    for i in range(segs):
        lx = -length * 0.5 + (i + 0.5) * seg_w
        seg_h = height * rng.uniform(0.55, 1.0)
        items.append(
            _box(
                f"{prefix}_seg{i}",
                _world(lx, 0.50 + seg_h * 0.5, 0),
                [seg_w - 0.04, seg_h, 0.72],
                stones[i % len(stones)],
                rot=[0, yaw, 0],
            )
        )
        # Broken merlon tooth on taller segments
        if seg_h > height * 0.75:
            items.append(
                _box(
                    f"{prefix}_merlon{i}",
                    _world(lx, 0.50 + seg_h + 0.24, 0),
                    [seg_w * 0.55, 0.48, 0.76],
                    stones[(i + 1) % len(stones)],
                    rot=[0, yaw, 0],
                )
            )

    # Buttress pillars
    for idx, bx in enumerate((-length * 0.42, length * 0.42)):
        items.append(_box(f"{prefix}_but{idx}", _world(bx, height * 0.42, 0.42), [0.46, height * 0.84, 0.44], "#3f4350", rot=[0, yaw, 0]))

    # Fallen rubble chunks around base
    for r in range(6):
        rx = rng.uniform(-length * 0.55, length * 0.55)
        rz = rng.uniform(0.55, 1.45) * rng.choice((-1, 1))
        rs = rng.uniform(0.24, 0.52)
        items.append(
            _box(
                f"{prefix}_rubble{r}",
                _world(rx, rs * 0.45, rz),
                [rs * 1.25, rs * 0.85, rs],
                rng.choice(stones),
                rot=[rng.uniform(-0.2, 0.2), rng.uniform(0, 3.14), rng.uniform(-0.2, 0.2)],
            )
        )
    return items


def build_ground_detail(
    prefix: str,
    x_range: tuple[float, float] = (-9.0, 9.0),
    z_range: tuple[float, float] = (-9.0, 9.0),
    style: str = "village",
    count: int = 28,
    clear_radius: float = 1.8,
    seed: int = 42,
) -> list[dict[str, Any]]:
    """Scatter tactile ground detail (cobbles, grass tufts, mossy rocks, rubble,
    or glowing embers) plus a +z reverse-angle horizon treeline/skyline."""
    rng = random.Random(seed)
    items: list[dict[str, Any]] = []

    palettes = {
        "village": (["#3d6636", "#4b7a3f", "#33592d"], ["#6a6e7a", "#7b7f8c", "#585c66"]),
        "battle": (["#3d3f4a", "#4f5261", "#2e3038"], ["#5c3626", "#ff6a24", "#474a57"]),
        "forest": (["#2d4f32", "#39633d", "#244028"], ["#545963", "#474c57", "#634632"]),
    }
    primary_c, accent_c = palettes.get(style, palettes["village"])

    for i in range(count):
        x = rng.uniform(*x_range)
        z = rng.uniform(*z_range)
        if math.hypot(x, z) < clear_radius:
            continue
        is_accent = (i % 3 == 0)
        col = rng.choice(accent_c if is_accent else primary_c)
        if style == "battle" and col == "#ff6a24":
            items.append(_box(f"{prefix}_ember{i}", [x, 0.05, z], [0.22, 0.08, 0.22], col, glow=1.1))
        elif is_accent:
            s = rng.uniform(0.28, 0.62)
            items.append(_box(f"{prefix}_stone{i}", [x, s * 0.35, z], [s * 1.2, s * 0.65, s], col, rot=[0, rng.uniform(0, 3.14), 0]))
        else:
            w = rng.uniform(0.18, 0.36)
            h = rng.uniform(0.14, 0.34)
            items.append(_box(f"{prefix}_tuft{i}", [x, h * 0.5, z], [w, h, w], col))

    # Mandatory +z reverse-angle horizon silhouettes (prevents empty dark void)
    horizon_z = max(z_range[1] + 2.5, 10.5)
    for k in range(7):
        hx = -9.0 + k * 3.0 + rng.uniform(-0.5, 0.5)
        hz = horizon_z + rng.uniform(-0.8, 1.2)
        if style == "battle":
            th = rng.uniform(3.2, 6.2)
            items.append(_box(f"{prefix}_bg_tower{k}", [hx, th * 0.5, hz], [1.6, th, 1.6], "#2a2d3b"))
        else:
            trunk_h = rng.uniform(1.8, 2.8)
            items.append(_box(f"{prefix}_bg_trunk{k}", [hx, trunk_h * 0.5, hz], [0.42, trunk_h, 0.42], "#4d3222"))
            items.append(_box(f"{prefix}_bg_crown{k}", [hx, trunk_h + 0.95, hz], [1.85, 1.85, 1.85], "#29472c"))
            items.append(_box(f"{prefix}_bg_top{k}", [hx, trunk_h + 2.0, hz], [1.15, 0.95, 1.15], "#325736"))
    return items


def to_objects_dict(items: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Convert voxel_architect item list into Voxel Studio v2 project['objects'] dict,
    stripping non-schema helper keys ('name', 'static')."""
    out: dict[str, dict[str, Any]] = {}
    for it in items:
        obj = {k: v for k, v in it.items() if k not in ("name", "static")}
        out[str(it["name"])] = obj
    return out


def build_destructible_cottage(
    prefix: str,
    origin: tuple[float, float, float],
    t_hit: float,
    duration: float,
) -> dict[str, dict[str, Any]]:
    """V3.2: Multi-piece timber-framed cottage that collapses with staggered rigid-body debris at t_hit."""
    ox, oy, oz = origin
    parts: dict[str, dict[str, Any]] = {}
    # Intact stone foundation plinth (stays grounded as rubble base)
    parts[f"{prefix}_plinth"] = {
        "type": "box",
        "pos": [round(ox, 3), round(oy + 0.28, 3), round(oz, 3)],
        "size": [4.4, 0.56, 3.6],
        "color": "#524e4b",
    }
    # Multi-part structural walls, timber posts, gabled roof & chimney with staggered collapse
    specs = [
        ("wall_front", [ox, oy + 1.55, oz + 1.55], [4.1, 2.0, 0.28], "#d4c3a3", [-0.6, 0.35, 1.3], [0.85, 0.12, 0.25], 0.0),
        ("wall_left",  [ox - 1.95, oy + 1.55, oz], [0.30, 2.0, 3.1], "#cbb896", [-1.6, 0.45, 0.3], [0.18, 0.22, 1.18], 0.06),
        ("wall_right", [ox + 1.95, oy + 1.55, oz], [0.30, 2.0, 3.1], "#cbb896", [1.5, 0.42, 0.25], [-0.15, -0.20, -1.15], 0.08),
        ("beam_front", [ox, oy + 2.55, oz + 1.65], [4.3, 0.22, 0.24], "#4d311e", [-0.4, 0.22, 1.8], [0.35, 0.4, 0.52], 0.04),
        ("door_oak",   [ox, oy + 1.15, oz + 1.72], [0.95, 1.65, 0.12], "#5c3921", [0.4, 0.18, 2.3], [1.45, 0.25, 0.15], 0.02),
        ("roof_l",     [ox - 1.15, oy + 3.15, oz], [2.5, 0.26, 3.8], "#73372c", [-1.9, 0.55, 0.4], [0.12, 0.18, 0.85], 0.12),
        ("roof_r",     [ox + 1.15, oy + 3.15, oz], [2.5, 0.26, 3.8], "#662f25", [1.7, 0.52, -0.3], [-0.14, -0.15, -0.82], 0.14),
        ("chimney",    [ox + 1.45, oy + 3.85, oz - 0.9], [0.68, 1.4, 0.68], "#5d5855", [2.1, 0.38, -1.4], [0.65, 0.3, -1.25], 0.10),
        ("debris_1",   [ox - 0.7, oy + 2.2, oz + 1.2], [1.4, 0.18, 0.22], "#694127", [-1.8, 0.16, 2.5], [0.2, 0.8, 1.4], 0.05),
        ("debris_2",   [ox + 0.8, oy + 2.4, oz + 1.1], [1.2, 0.18, 0.22], "#59351e", [1.9, 0.16, 2.2], [-0.3, -0.9, -1.3], 0.07),
    ]
    for name, p0, sz, col, dpos, drot, delay in specs:
        t0 = round(t_hit + delay, 3)
        t_mid = round(t0 + 0.32, 3)
        t_end = round(t0 + 0.72, 3)
        p_mid = [round(p0[0] + dpos[0] * 0.45, 3), round(max(oy + 0.25, p0[1] * 0.72 + 0.25), 3), round(p0[2] + dpos[2] * 0.45, 3)]
        p_end = [round(p0[0] + dpos[0], 3), round(oy + max(0.18, dpos[1]), 3), round(p0[2] + dpos[2], 3)]
        r_mid = [round(c * 0.55, 3) for c in drot]
        r_end = [round(c, 3) for c in drot]
        parts[f"{prefix}_{name}"] = {
            "type": "box",
            "pos": [[0.0] + p0, [t0] + p0, [t_mid] + p_mid, [t_end] + p_end, [round(duration, 3)] + p_end],
            "rot": [[0.0, 0.0, 0.0, 0.0], [t0, 0.0, 0.0, 0.0], [t_mid] + r_mid, [t_end] + r_end, [round(duration, 3)] + r_end],
            "size": sz,
            "color": col,
        }
    return parts
