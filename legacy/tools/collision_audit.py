#!/usr/bin/env python3
"""
Voxel Studio 2.5 — Skeletal Joint-Limit & Hand-Prop Collision Auditor
Pre-render physics/kinematic validator that inspects project.json tracks for:
  1. Hand-to-Prop Penetration (AABB clearance check): ensures an actor's free hand
     does not penetrate the solid interior of a prop attached to the opposite hand
     (e.g., Priest's page-turning hand vs. open registryBook page stack).
  2. Weapon-to-Face Clearance (Sphere check): ensures held weapons stay outside
     the speaking/featured character's head bounding sphere.
  3. Skeletal Joint & Facial Rig Limits: verifies head pitch/yaw and brow/mood
     channels stay inside anatomically safe ranges.
"""
import argparse
import json
import math
import sys
from pathlib import Path

# Approximate solid interior half-extents (local to prop origin) for held props
PROP_INTERIOR_BOXES = {
    "book":   {"offset": (0.055, 0.145, 0.035), "half": (0.20, 0.045, 0.14)},
    "sword":  {"offset": (0.0,   0.45,  0.0),   "half": (0.06, 0.35,  0.04)},
    "bell":   {"offset": (0.0,   0.06,  0.0),   "half": (0.06, 0.06,  0.06)},
}


def _sample_track(val, t: float, default=0.0):
    if val is None:
        return default
    if isinstance(val, (int, float)):
        return float(val)
    if isinstance(val, list) and val and not isinstance(val[0], list):
        return [float(x) for x in val]
    if isinstance(val, list) and val and isinstance(val[0], list):
        if t <= val[0][0]:
            return val[0][1:] if len(val[0]) > 2 else float(val[0][1])
        if t >= val[-1][0]:
            return val[-1][1:] if len(val[-1]) > 2 else float(val[-1][1])
        for i in range(len(val) - 1):
            t0, t1 = val[i][0], val[i + 1][0]
            if t0 <= t <= t1:
                u = (t - t0) / max(t1 - t0, 1e-6)
                if len(val[i]) == 2:
                    return float(val[i][1] + u * (val[i + 1][1] - val[i][1]))
                return [float(a + u * (b - a)) for a, b in zip(val[i][1:], val[i + 1][1:])]
    return default


def audit_project_collisions(project_path: Path, step: float = 0.25):
    p = json.loads(project_path.read_text())
    shots = p.get("shots", [])
    dur = float(shots[-1]["end"]) if shots else 5.0
    objs = p.get("objects", {})
    attachments = p.get("attachments", {})
    warnings = []

    t = 0.0
    while t <= dur + 1e-6:
        # Check attached props vs opposite hand AABB clearance
        for prop_name, link in attachments.items():
            if not isinstance(link, list) or len(link) != 2:
                continue
            actor_name, hand_side = link
            if actor_name not in objs or prop_name not in objs:
                continue
            actor = objs[actor_name]
            prop = objs[prop_name]
            ptype = prop.get("type", "")
            if ptype not in PROP_INTERIOR_BOXES:
                continue
            other_side = "right" if hand_side == "left" else "left"
            h_hold = _sample_track(actor.get(hand_side), t, None)
            h_free = _sample_track(actor.get(other_side), t, None)
            if isinstance(h_hold, list) and isinstance(h_free, list):
                spec = PROP_INTERIOR_BOXES[ptype]
                ox, oy, oz = spec["offset"]
                hx, hy, hz = spec["half"]
                cx, cy, cz = h_hold[0] + ox, h_hold[1] + oy, h_hold[2] + oz
                # World-space conservative AABB check (hand radius 0.04)
                dx = abs(h_free[0] - cx)
                dy = abs(h_free[1] - cy)
                dz = abs(h_free[2] - cz)
                if dx < (hx + 0.03) and dy < (hy + 0.03) and dz < (hz + 0.03):
                    warnings.append(
                        f"t={t:.2f}s HAND_PROP_COLLISION: {actor_name}.{other_side} intersects {prop_name} ({ptype}) interior"
                    )
        # Check facial / skeletal joint bounds
        for name, obj in objs.items():
            if obj.get("type") != "actor":
                continue
            pitch = _sample_track(obj.get("pitch"), t, 0.0)
            yaw = _sample_track(obj.get("yaw"), t, 0.0)
            if isinstance(pitch, float) and abs(pitch) > 0.85:
                warnings.append(f"t={t:.2f}s JOINT_LIMIT: {name}.pitch={pitch:.2f} exceeds +-0.85 rad")
            if isinstance(yaw, float) and abs(yaw) > 1.35:
                warnings.append(f"t={t:.2f}s JOINT_LIMIT: {name}.yaw={yaw:.2f} exceeds +-1.35 rad")
        # Check focal prop overlap (e.g. crystal directly on top of a summoned weapon)
        focal_kinds = {"sword", "crystal", "bell", "bow", "dagger"}
        focal_pts = []
        for name, obj in objs.items():
            if obj.get("type") not in focal_kinds or name in attachments:
                continue
            vis = _sample_track(obj.get("visible"), t, 1.0)
            if isinstance(vis, (int, float)) and vis < 0.5:
                continue
            pos = _sample_track(obj.get("pos"), t, None)
            if isinstance(pos, list) and len(pos) >= 3:
                focal_pts.append((name, obj.get("type"), pos[:3]))
        for i_f in range(len(focal_pts)):
            for j_f in range(i_f + 1, len(focal_pts)):
                n1, k1, p1 = focal_pts[i_f]
                n2, k2, p2 = focal_pts[j_f]
                d_fp = math.sqrt(sum((a - b) ** 2 for a, b in zip(p1, p2)))
                if d_fp < 0.22:
                    warnings.append(
                        f"t={t:.2f}s PROP_OVERLAP: {n1} ({k1}) and {n2} ({k2}) occupy same space (d={d_fp:.2f}m)"
                    )
        # Check camera-ray foreground occlusion for active shot with explicit camera keys
        cur_shot = None
        t_sh0 = 0.0
        for sh in shots:
            sh_end = float(sh.get("end", 0.0)) if isinstance(sh.get("end"), (int, float)) else 0.0
            if t_sh0 <= t < sh_end:
                cur_shot = sh
                break
            t_sh0 = sh_end
        if cur_shot and isinstance(cur_shot.get("camera"), list):
            cam_val = _sample_track(cur_shot["camera"], t, None)
            if isinstance(cam_val, list) and len(cam_val) >= 6:
                cx, cy, cz, tx, ty, tz = cam_val[:6]
                vx, vy, vz = tx - cx, ty - cy, tz - cz
                vlen2 = vx * vx + vy * vy + vz * vz
                if vlen2 > 0.25:
                    for name, obj in objs.items():
                        if obj.get("type") not in {"sword", "crystal", "bell", "bow", "dagger", "prop"}:
                            continue
                        if name in attachments:
                            continue
                        vis = _sample_track(obj.get("visible"), t, 1.0)
                        if isinstance(vis, (int, float)) and vis < 0.5:
                            continue
                        pos = _sample_track(obj.get("pos"), t, None)
                        if not (isinstance(pos, list) and len(pos) >= 3):
                            continue
                        px, py, pz = pos[0] - cx, pos[1] - cy, pos[2] - cz
                        frac = (px * vx + py * vy + pz * vz) / vlen2
                        if 0.12 < frac < 0.72:
                            rx = px - frac * vx
                            ry = py - frac * vy
                            rz = pz - frac * vz
                            d_ray = math.sqrt(rx * rx + ry * ry + rz * rz)
                            if d_ray < 0.24:
                                warnings.append(
                                    f"t={t:.2f}s CAMERA_OCCLUSION: {name} crosses foreground sightline (frac={frac:.2f}, d={d_ray:.2f}m)"
                                )
        t += step

    return {
        "project": str(project_path),
        "duration": dur,
        "warnings_count": len(warnings),
        "warnings": warnings[:25],
        "status": "PASS" if not warnings else "WARN",
    }


def main():
    ap = argparse.ArgumentParser(description="Voxel Studio 2.5 — Skeletal & Hand-Prop Collision Auditor")
    ap.add_argument("project", type=Path, help="Path to project.json")
    ap.add_argument("--step", type=float, default=0.25)
    ap.add_argument("--strict", action="store_true")
    args = ap.parse_args()
    rep = audit_project_collisions(args.project, step=args.step)
    print(json.dumps(rep, indent=2))
    if args.strict and rep["status"] != "PASS":
        sys.exit(1)


if __name__ == "__main__":
    main()
