"""Voxel Studio 3.1 — Automated Pre-Render Quality Gate.

Audits any Voxel Studio project.json (both v2 `objects` dict and `shots[].items`)
BEFORE rendering to catch the visual, prop, environment, and animation anti-patterns
diagnosed in Part 2:
  1. Hollow flat hero boxes without architectural trim or .vox assets
  2. Unattached handheld props floating as standalone items
  3. Raised IK hand coordinates clipping into head/ear volume
  4. Ice-skating actors (pos travel > 0.35m without step track)
  5. Rectangular box VFX abuse (shockwaves/beams/flames built as boxes)
  6. Overexposed foreground bloom (glow > 1.35 on hero props)
  7. Missing +z reverse-angle backdrop dressing
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any

HANDHELD_PROPS = {
    "rusty_bell",
    "wood_sword",
    "infernal_sword",
    "thunder_dagger",
    "frost_bow",
    "bell",
    "woodsword",
    "infernal",
    "dagger",
    "frostbow",
}
VFX_BOX_KEYWORDS = ("shockwave", "blast", "echo_wave", "red_beam", "square_fire", "distant_fire")
ARCH_KEYWORDS = ("plinth", "beam", "shingle", "roof_t", "merlon", "rubble", "win_frame", "stud_", "post_")


def _extract_pos_points(pos: Any) -> list[list[float]]:
    if not isinstance(pos, list) or not pos:
        return []
    if isinstance(pos[0], (int, float)) and len(pos) >= 3:
        return [[float(pos[0]), float(pos[1]), float(pos[2])]]
    pts: list[list[float]] = []
    for k in pos:
        if isinstance(k, list):
            if len(k) == 2 and isinstance(k[1], list) and len(k[1]) >= 3:
                pts.append([float(k[1][0]), float(k[1][1]), float(k[1][2])])
            elif len(k) >= 4 and all(isinstance(v, (int, float)) for v in k[:4]):
                pts.append([float(k[1]), float(k[2]), float(k[3])])
    return pts


def _max_glow(glow: Any) -> float:
    if isinstance(glow, (int, float)):
        return float(glow)
    if isinstance(glow, list):
        vals = [float(k[1]) for k in glow if isinstance(k, list) and len(k) >= 2 and isinstance(k[1], (int, float))]
        return max(vals) if vals else 0.0
    return 0.0


def _audit_item_collection(
    scope: str,
    items: list[dict[str, Any]],
    attachments: dict[str, Any],
) -> list[dict[str, str]]:
    findings: list[dict[str, str]] = []
    vox_count = sum(1 for it in items if it.get("type") in ("vox", "volume"))
    arch_parts = sum(1 for it in items if any(k in str(it.get("name", "")).lower() for k in ARCH_KEYWORDS))
    has_pos_z_bg = any(
        any(p[2] >= 8.0 for p in _extract_pos_points(it.get("pos")))
        for it in items
    )
    if items and not has_pos_z_bg:
        findings.append({
            "severity": "WARN",
            "code": "MISSING_REVERSE_BACKDROP",
            "shot": scope,
            "detail": "No static background/horizon dressing at z >= +8.0; reverse angles risk empty void.",
        })

    for it in items:
        name = str(it.get("name", "unnamed"))
        itype = str(it.get("type", ""))
        lname = name.lower()

        # 1. Hollow large primitive boxes
        if itype == "box" and vox_count == 0 and arch_parts < 4:
            size = it.get("size", [0, 0, 0])
            if isinstance(size, list) and len(size) == 3:
                vol_xy = max(float(size[0]), float(size[2])) * float(size[1])
                if vol_xy >= 9.0 and "ground" not in lname and "floor" not in lname and "blackout" not in lname:
                    findings.append({
                        "severity": "ERROR",
                        "code": "HOLLOW_PRIMITIVE_BOX",
                        "shot": scope,
                        "detail": f"Large flat box '{name}' ({size}) without voxel_architect trim or .vox assets.",
                    })

        # 2. Unattached handheld prop
        if itype in HANDHELD_PROPS and name not in attachments and not it.get("grounded_prop", False):
            findings.append({
                "severity": "WARN",
                "code": "UNATTACHED_HANDHELD_PROP",
                "shot": scope,
                "detail": f"Handheld prop '{name}' ({itype}) is not bound in attachments.",
            })

        # 3. Rectangular box VFX abuse
        if itype == "box" and any(k in lname for k in VFX_BOX_KEYWORDS):
            findings.append({
                "severity": "ERROR",
                "code": "BOX_VFX_ABUSE",
                "shot": scope,
                "detail": f"VFX item '{name}' uses primitive 'box'; use native 'wave', 'fire', 'sparks', 'burst', or 'crystal'.",
            })

        # 4. Overexposed foreground bloom
        mg = _max_glow(it.get("glow", 0.0))
        if mg > 1.35 and itype in ("box", "wave", "rusty_bell", "bell") and "blackout" not in lname:
            findings.append({
                "severity": "WARN",
                "code": "OVEREXPOSED_BLOOM",
                "shot": scope,
                "detail": f"Item '{name}' max glow={mg:.2f} exceeds 1.35 safe cap and can blow out hands/faces.",
            })

        # 5. Sliding actor (pos delta > 0.35m without step track)
        if itype in ("hero", "actor", "knight", "shadow_monster"):
            pts = _extract_pos_points(it.get("pos"))
            if len(pts) >= 2:
                travel = sum(math.hypot(b[0] - a[0], b[2] - a[2]) for a, b in zip(pts, pts[1:]))
                step_track = it.get("step")
                has_step = bool(step_track) and step_track != 0
                if travel > 0.35 and not has_step:
                    findings.append({
                        "severity": "ERROR",
                        "code": "SLIDING_ACTOR",
                        "shot": scope,
                        "detail": f"Actor '{name}' travels {travel:.2f}m horizontally with no 'step' stride track.",
                    })

        # 6. Raised IK hand clipping head/ear volume (local tracks)
        for hand_key in ("rh", "lh", "right_hand", "left_hand", "rightLocal", "leftLocal"):
            htrack = it.get(hand_key)
            if not htrack:
                continue
            pts = _extract_pos_points(htrack)
            for hx, hy, hz in pts:
                if hy >= 1.15 and abs(hx) < 0.36 and hz < 0.28:
                    findings.append({
                        "severity": "ERROR",
                        "code": "HAND_HEAD_CLIP",
                        "shot": scope,
                        "detail": f"Actor '{name}' {hand_key}={[hx, hy, hz]} clips head/ear volume (require |x|>=0.38 or z>=0.28 when y>=1.15).",
                    })
                    break


    # --- Voxel Studio 3.2 Automated Guards ---
    def _rot_samples(rot_val):
        if isinstance(rot_val, list) and len(rot_val) == 3 and all(isinstance(v, (int, float)) for v in rot_val):
            return [rot_val]
        if isinstance(rot_val, list) and rot_val and isinstance(rot_val[0], list):
            return [kf[1:4] for kf in rot_val if len(kf) >= 4]
        return [[0.0, 0.0, 0.0]]

    # 6. Trophy-Lift Weapon Guard & Bow Sideways Aim Guard
    for it in items:
        itype = it.get("type", "")
        name = it.get("name", itype)
        if itype in ("infernal", "dagger"):
            rots = _rot_samples(it.get("rot", [0, 0, 0]))
            mean_rx = sum(abs(r[0]) for r in rots) / max(1, len(rots))
            if mean_rx < 0.35:
                findings.append({
                    "severity": "ERROR",
                    "code": "TROPHY_LIFT_WEAPON",
                    "shot": scope,
                    "detail": f"Weapon '{name}' ({itype}) has mean |rx|={mean_rx:.2f} < 0.35 (vertical trophy lift); use handheld_weapon_stance().",
                })
        elif itype == "frostbow":
            rots = _rot_samples(it.get("rot", [0, 0, 0]))
            mean_ry = sum(abs(r[1]) for r in rots) / max(1, len(rots))
            if mean_ry < 0.8:
                findings.append({
                    "severity": "ERROR",
                    "code": "BOW_SIDEWAYS_AIM",
                    "shot": scope,
                    "detail": f"Bow '{name}' has mean |ry|={mean_ry:.2f} < 0.8 (arrow points sideways); rotate ry≈-1.57 along aim axis.",
                })

    # 7. Supersonic Mid-Cut Slide Guard (> 5.5 m/s over dt > 0.05s)
    for it in items:
        if it.get("type") != "actor":
            continue
        name = it.get("name", "actor")
        pos = it.get("pos")
        if isinstance(pos, list) and len(pos) >= 2 and isinstance(pos[0], list):
            for k in range(len(pos) - 1):
                if len(pos[k]) >= 4 and len(pos[k + 1]) >= 4:
                    dt = pos[k + 1][0] - pos[k][0]
                    if dt > 0.05:
                        dist = math.hypot(pos[k + 1][1] - pos[k][1], pos[k + 1][3] - pos[k][3])
                        speed = dist / dt
                        if speed > 5.5:
                            findings.append({
                                "severity": "ERROR",
                                "code": "SUPERSONIC_SLIDE",
                                "shot": scope,
                                "detail": f"Actor '{name}' slides {dist:.2f}m in {dt:.2f}s ({speed:.1f} m/s > 5.5 m/s) at t={pos[k][0]}s; use snap_at_cut().",
                            })
                            break

    # 8. Actor-to-Statue & Monster-to-Archway/Lintel Clipping Guards
    statues = [it for it in items if it.get("type") == "statue"]
    for st in statues:
        sp = _extract_pos_points(st.get("pos", [0, 0, 0]))[0]
        for it in items:
            if it.get("type") != "actor" or it.get("visible") == 0:
                continue
            for ax, ay, az in _extract_pos_points(it.get("pos", [0, 0, 0])):
                if ay < -2.0:
                    continue
                if abs(ax - sp[0]) < 1.6 and (sp[2] - 1.5) <= az <= (sp[2] + 2.8):
                    findings.append({
                        "severity": "ERROR",
                        "code": "STATUE_CLIP",
                        "shot": scope,
                        "detail": f"Actor '{it.get('name')}' at ({ax:.2f},{az:.2f}) clips statue '{st.get('name')}' footprint at ({sp[0]:.2f},{sp[2]:.2f}).",
                    })
                    break

    arches = [it for it in items if it.get("type") == "volume" and it.get("model") == "stone_arch"]
    for mon in [it for it in items if it.get("type") == "monster"]:
        m_scale = float(mon.get("scale", 1.0)) if isinstance(mon.get("scale", 1.0), (int, float)) else 1.0
        m_h = m_scale * 3.1
        m_pts = _extract_pos_points(mon.get("pos", [0, 0, 0]))
        for ar in arches:
            ap = _extract_pos_points(ar.get("pos", [0, 0, 0]))[0]
            if m_h > 2.85:
                for mx, my, mz in m_pts:
                    if abs(mx - ap[0]) < 1.8 and abs(mz - ap[2]) < 1.4:
                        findings.append({
                            "severity": "ERROR",
                            "code": "LINTEL_EYE_CLIP",
                            "shot": scope,
                            "detail": f"Monster '{mon.get('name')}' (h={m_h:.2f}m) clips low stone_arch '{ar.get('name')}' lintel at ({ap[0]:.2f},{ap[2]:.2f}).",
                        })
                        break

    # 9. Unintended Crying / Tear Track Check
    for it in items:
        if it.get("type") != "actor":
            continue
        tear = it.get("tear", 0.0)
        max_tear = 0.0
        if isinstance(tear, (int, float)):
            max_tear = float(tear)
        elif isinstance(tear, list):
            for kf in tear:
                if isinstance(kf, list) and len(kf) >= 2:
                    max_tear = max(max_tear, float(kf[1]))
        if max_tear > 0.05:
            findings.append({
                "severity": "WARN",
                "code": "UNINTENDED_TEAR",
                "shot": scope,
                "detail": f"Actor '{it.get('name')}' has tear={max_tear:.2f}; remove crying streaks unless explicitly requested.",
            })

    return findings


def audit_project(project: dict[str, Any]) -> list[dict[str, str]]:
    """Run all V3.1 quality gate checks and return structured findings."""
    attachments = project.get("attachments", {})
    # Real Voxel Studio v2 schema: top-level `objects` dict
    if isinstance(project.get("objects"), dict):
        items = [{"name": k, **v} for k, v in project["objects"].items() if isinstance(v, dict)]
        return _audit_item_collection(str(project.get("id", "project")), items, attachments)

    findings: list[dict[str, str]] = []
    shots = project.get("shots", [])
    if not shots and "items" in project:
        shots = [{"name": project.get("name", "scene"), "items": project["items"]}]
    for s_idx, shot in enumerate(shots):
        sname = shot.get("name", f"shot_{s_idx + 1}")
        findings.extend(_audit_item_collection(sname, shot.get("items", []), attachments))
    return findings


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: python3 tools/quality_gate.py <project.json> [--strict] [--v34]")
        return 2
    path = Path(sys.argv[1])
    strict = "--strict" in sys.argv[2:]
    run_v34 = "--v34" in sys.argv[2:]
    data = json.loads(path.read_text())
    findings = audit_project(data)
    if run_v34:
        from tools.v34_director_audit import audit_scene_v34
        findings.extend(audit_scene_v34(data))
    errors = [f for f in findings if f["severity"] == "ERROR"]
    warns = [f for f in findings if f["severity"] == "WARN"]
    print(f"Quality Gate: {len(errors)} error(s), {len(warns)} warning(s) in {path.name}")
    for f in findings:
        print(f"  [{f['severity']}] {f['code']} ({f['shot']}): {f['detail']}")
    if errors or (strict and warns):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
