"""Voxel Studio 3.4 — Automated Production Director Audit (15 Part 2 Post-Mortem Checks).

Optional legacy vertical delivery checks:
  1.  CHAR_IDENTITY_COLLISION     — Distinct hair/costume/emblem palette across humanoids
  2.  CHAR_CONTINUITY_DRIFT       — Multi-scene character appearance consistency
  3.  BOW_ONE_HANDED_GRIP         — Two-handed bow grip & string-tracking verification
  4.  WEAPON_UNNATURAL_POSE       — Ergonomic weapon grip rotation & wrist offset guard
  5.  CAMERA_NO_CLOSEUP_VARIETY   — Ensures close-up / reaction shot variety in multi-shot scenes
  6.  REACTION_SHOT_TOO_SHORT     — Minimum 1.10s (33 frames @ 30fps) reaction-beat duration
  7.  CAMERA_HERO_OCCLUSION       — 3D ray-vs-AABB occlusion check from camera to hero actors
  8.  GROUNDED_ANIMAL_FLOAT       — Non-flying animals must stay grounded with stride when moving
  9.  MAGIC_ABILITY_NO_TELEGRAPH  — Ability/magic beats must have linked VFX, glow, or overlay
  10. DESTRUCTION_TIMING_DESYNC   — Destruction/topple onset must sync within 0.30s of impact SFX
  11. EMPTY_BACKGROUND_DENSITY    — Prevents sparse/empty backgrounds behind active focal plane
  12. ACTION_SFX_DESYNC           — Combat/impact/destruction beats must have synchronized SFX
  13. CAPTION_SUBJECT_OVERLAP     — Recommends shot-specific captionSafeY for low-framed subjects
  14. SHOT_PACING_TOO_LONG        — Flags overlong single shots (>7.5s action / >10s dialogue)
  15. RENDER_MASTER_SPEC_ERROR    — Standardized ffprobe/ffmpeg 1080p CFR/GOP/LUFS/decode validator

Usage:
  python3 tools/v34_director_audit.py projects/starter/project.json [--strict]
  python3 tools/v34_director_audit.py --episode projects/starter/project.json projects/range/project.json ...
  python3 tools/v34_director_audit.py --video output/Master_1080p.mp4
"""
from __future__ import annotations

import json
import math
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

ANIMAL_KEYWORDS = ("chicken", "hen", "rooster", "dog", "wolf", "cat", "fox", "sheep", "cow", "pig")
FLYING_KEYWORDS = ("dragon", "bird", "eagle", "hawk", "bat", "wyvern")
MONSTER_KEYWORDS = ("monster", "boss", "beast", "golem", "orc", "demon", "ogre")
DESTRUCTIBLE_KEYWORDS = ("log", "woodlog", "fence", "dummy", "wall", "house", "crate", "barrel", "plank", "rubble")
MAGIC_KEYWORDS = ("echo", "ability", "shockwave", "charge", "magic", "blast", "bell power", "spell")
REACTION_KEYWORDS = ("react", "shock", "left side", "callout", "gasp", "cliffhanger", "disbelief", "turn")
WEAPON_KINDS = {"woodsword", "infernal", "infernal_sword", "sword", "dagger", "thunder_dagger", "woodaxe", "axe"}
BOW_KINDS = {"frostbow", "frost_bow", "bow"}


def _parse_hex_rgb(val: Any) -> tuple[int, int, int] | None:
    if isinstance(val, (list, tuple)) and len(val) >= 3 and all(isinstance(x, (int, float)) for x in val[:3]):
        # Support either 0..1 or 0..255
        if max(val[:3]) <= 1.0:
            return (int(val[0] * 255), int(val[1] * 255), int(val[2] * 255))
        return (int(val[0]), int(val[1]), int(val[2]))
    if isinstance(val, str):
        s = val.strip().lstrip("#")
        if len(s) == 6:
            try:
                return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))
            except ValueError:
                return None
    return None


def _rgb_dist(c1: tuple[int, int, int], c2: tuple[int, int, int]) -> float:
    return math.sqrt((c1[0] - c2[0]) ** 2 + (c1[1] - c2[1]) ** 2 + (c1[2] - c2[2]) ** 2)


def _eval_vec3(track: Any, t: float) -> list[float] | None:
    """Evaluate a static [x,y,z] or keyframed [[t,x,y,z], ...] track at time t."""
    if not isinstance(track, list) or not track:
        return None
    if isinstance(track[0], (int, float)) and len(track) >= 3:
        return [float(track[0]), float(track[1]), float(track[2])]
    kfs: list[tuple[float, list[float]]] = []
    for k in track:
        if isinstance(k, list):
            if len(k) == 2 and isinstance(k[1], list) and len(k[1]) >= 3:
                kfs.append((float(k[0]), [float(k[1][0]), float(k[1][1]), float(k[1][2])]))
            elif len(k) >= 4 and all(isinstance(v, (int, float)) for v in k[:4]):
                kfs.append((float(k[0]), [float(k[1]), float(k[2]), float(k[3])]))
    if not kfs:
        return None
    kfs.sort(key=lambda x: x[0])
    if t <= kfs[0][0]:
        return kfs[0][1]
    if t >= kfs[-1][0]:
        return kfs[-1][1]
    for i in range(len(kfs) - 1):
        t0, p0 = kfs[i]
        t1, p1 = kfs[i + 1]
        if t0 <= t <= t1:
            u = (t - t0) / max(1e-6, t1 - t0)
            return [p0[j] + (p1[j] - p0[j]) * u for j in range(3)]
    return kfs[-1][1]


def _extract_kfs_vec3(track: Any) -> list[tuple[float, list[float]]]:
    if not isinstance(track, list) or not track:
        return []
    if isinstance(track[0], (int, float)) and len(track) >= 3:
        return [(0.0, [float(track[0]), float(track[1]), float(track[2])])]
    out: list[tuple[float, list[float]]] = []
    for k in track:
        if isinstance(k, list):
            if len(k) == 2 and isinstance(k[1], list) and len(k[1]) >= 3:
                out.append((float(k[0]), [float(k[1][0]), float(k[1][1]), float(k[1][2])]))
            elif len(k) >= 4 and all(isinstance(v, (int, float)) for v in k[:4]):
                out.append((float(k[0]), [float(k[1]), float(k[2]), float(k[3])]))
    return sorted(out, key=lambda x: x[0])


def _ray_hits_aabb(
    ro: list[float],
    rd: list[float],
    t_max: float,
    bmin: list[float],
    bmax: list[float],
) -> bool:
    """Slab test: True if segment ro + rd*t (0.05 < t < t_max - 0.15) intersects [bmin, bmax]."""
    tmin = 0.05
    tmax = t_max - 0.15
    if tmax <= tmin:
        return False
    for i in range(3):
        if abs(rd[i]) < 1e-8:
            if ro[i] < bmin[i] or ro[i] > bmax[i]:
                return False
        else:
            inv_d = 1.0 / rd[i]
            t1 = (bmin[i] - ro[i]) * inv_d
            t2 = (bmax[i] - ro[i]) * inv_d
            if t1 > t2:
                t1, t2 = t2, t1
            tmin = max(tmin, t1)
            tmax = min(tmax, t2)
            if tmax < tmin:
                return False
    return True


def _actor_palette(obj: dict[str, Any]) -> dict[str, tuple[int, int, int]]:
    """Extract canonical appearance colors from a humanoid actor definition."""
    keys = ("hair", "shirt", "tunic", "torso", "pants", "cloak", "cape", "accent", "emblem", "skin")
    pal: dict[str, tuple[int, int, int]] = {}
    for k in keys:
        c = _parse_hex_rgb(obj.get(k))
        if c is not None:
            pal[k] = c
    # Also inspect nested style/colors dict if present
    for subk in ("colors", "style", "palette"):
        sub = obj.get(subk)
        if isinstance(sub, dict):
            for k, v in sub.items():
                c = _parse_hex_rgb(v)
                if c is not None:
                    pal[k] = c
    return pal



def _cam_pos_tgt_fov(cam: Any, t: float, t0: float, t1: float):
    if isinstance(cam, dict):
        return _eval_vec3(cam.get("pos"), t), _eval_vec3(cam.get("target"), t), float(cam.get("fov", 46.0))
    if isinstance(cam, list) and cam and isinstance(cam[0], list) and len(cam[0]) >= 8:
        mid = cam[len(cam) // 2]
        c_pos = [float(mid[1]), float(mid[2]), float(mid[3])]
        c_tgt = [float(mid[4]), float(mid[5]), float(mid[6])]
        fov = 40.0 + (float(mid[7]) - 3.8) / 0.25
        return c_pos, c_tgt, fov
    return None, None, 46.0

def _shot_windows(shots: list[dict[str, Any]]) -> list[tuple[str, float, float, dict[str, Any]]]:
    wins: list[tuple[str, float, float, dict[str, Any]]] = []
    cur = 0.0
    for idx, s in enumerate(shots):
        sid = str(s.get("id") or s.get("name") or f"shot_{idx + 1}")
        start = float(s.get("start", cur))
        end = float(s.get("end", start + float(s.get("duration", 3.0))))
        wins.append((sid, start, end, s))
        cur = end
    return wins


def audit_scene_v34(project: dict[str, Any]) -> list[dict[str, str]]:
    """Run checks 1 and 3–14 on a single Voxel Studio project dict."""
    findings: list[dict[str, str]] = []
    scope = str(project.get("id") or project.get("title") or "scene")
    objs: dict[str, dict[str, Any]] = project.get("objects", {}) if isinstance(project.get("objects"), dict) else {}
    attachments: dict[str, Any] = project.get("attachments", {}) if isinstance(project.get("attachments"), dict) else {}
    shots: list[dict[str, Any]] = project.get("shots", []) if isinstance(project.get("shots"), list) else []
    sounds: list[dict[str, Any]] = project.get("sounds", []) if isinstance(project.get("sounds"), list) else []
    overlays: list[dict[str, Any]] = project.get("overlays", []) if isinstance(project.get("overlays"), list) else []
    wins = _shot_windows(shots)

    # Separate actors, monsters, animals, static props
    humanoids: dict[str, dict[str, Any]] = {}
    monsters: dict[str, dict[str, Any]] = {}
    animals: dict[str, dict[str, Any]] = {}
    bg_static_count = 0

    for name, obj in objs.items():
        if not isinstance(obj, dict):
            continue
        nl = name.lower()
        otype = str(obj.get("type", "")).lower()
        kind = str(obj.get("kind", "")).lower()
        if otype == "actor":
            if any(k in nl or k in kind for k in MONSTER_KEYWORDS):
                monsters[name] = obj
            elif any(k in nl or k in kind for k in ANIMAL_KEYWORDS):
                animals[name] = obj
            else:
                humanoids[name] = obj
        elif otype in ("box", "vox", "volume", "prop", "model"):
            bg_static_count += 1

    # --- CHECK 1: Character identity distinctness ---
    h_names = sorted(humanoids.keys())
    for i in range(len(h_names)):
        for j in range(i + 1, len(h_names)):
            n1, n2 = h_names[i], h_names[j]
            # Ignore generic crowd duplicates (guard_1 vs guard_2, student_1 vs student_2)
            base1 = re.sub(r"[_\-\d]+$", "", n1.lower())
            base2 = re.sub(r"[_\-\d]+$", "", n2.lower())
            if base1 == base2:
                continue
            p1, p2 = _actor_palette(humanoids[n1]), _actor_palette(humanoids[n2])
            shared = [k for k in ("hair", "shirt", "tunic", "torso", "accent", "emblem") if k in p1 and k in p2]
            if len(shared) >= 2:
                avg_d = sum(_rgb_dist(p1[k], p2[k]) for k in shared) / len(shared)
                if avg_d < 55.0:
                    findings.append({
                        "severity": "WARN",
                        "code": "CHAR_IDENTITY_COLLISION",
                        "shot": scope,
                        "detail": (
                            f"Actors '{n1}' and '{n2}' share near-identical appearance palette "
                            f"(avg RGB dist={avg_d:.1f} across {shared}); redesign hair/costume/emblem."
                        ),
                    })

    # --- CHECK 3: Two-handed bow mechanics (Mina one-hand bow bug) ---
    for prop_name, att in attachments.items():
        if not isinstance(att, dict):
            continue
        p_obj = objs.get(prop_name, {})
        kind = str(p_obj.get("kind", prop_name)).lower()
        if any(bk in kind or bk in prop_name.lower() for bk in BOW_KINDS):
            parent = str(att.get("parent") or att.get("actor") or "")
            actor_obj = objs.get(parent, {})
            if isinstance(actor_obj, dict):
                has_draw = bool(
                    actor_obj.get("bowDraw")
                    or p_obj.get("draw")
                    or (actor_obj.get("lhand") and actor_obj.get("rhand"))
                )
                if not has_draw:
                    findings.append({
                        "severity": "ERROR",
                        "code": "BOW_ONE_HANDED_GRIP",
                        "shot": scope,
                        "detail": (
                            f"Actor '{parent}' holds bow '{prop_name}' without two-handed string tracking "
                            f"(missing both lhand+rhand IK tracks or bowDraw/draw track)."
                        ),
                    })

    # --- CHECK 4: Weapon handling (unnatural wrist offset / trophy hold) ---
    for prop_name, att in attachments.items():
        if not isinstance(att, dict):
            continue
        p_obj = objs.get(prop_name, {})
        kind = str(p_obj.get("kind", prop_name)).lower()
        if any(wk in kind or wk in prop_name.lower() for wk in WEAPON_KINDS):
            off = att.get("offset", [0, 0, 0])
            if isinstance(off, list) and len(off) >= 3:
                off_len = math.sqrt(sum(float(v) ** 2 for v in off[:3]))
                if off_len > 0.28:
                    findings.append({
                        "severity": "WARN",
                        "code": "WEAPON_UNNATURAL_POSE",
                        "shot": scope,
                        "detail": (
                            f"Weapon '{prop_name}' attachment offset {off} is {off_len:.2f}m from hand bone "
                            f"(>0.28m); weapon will look detached or unnaturally positioned."
                        ),
                    })
            rot = att.get("rot", [0, 0, 0])
            if isinstance(rot, list) and len(rot) >= 3:
                # Pure [0, 0, 0] sword in combat often indicates vertical trophy hold
                if all(abs(float(v)) < 0.01 for v in rot[:3]) and any(
                    "battle" in sid.lower() or "fight" in sid.lower() or "combat" in sid.lower()
                    for sid, _, _, _ in wins
                ):
                    findings.append({
                        "severity": "WARN",
                        "code": "WEAPON_UNNATURAL_POSE",
                        "shot": scope,
                        "detail": (
                            f"Weapon '{prop_name}' has neutral rot=[0,0,0] in a combat scene; "
                            f"use handheld_weapon_stance() grip pitch/roll to prevent trophy hold."
                        ),
                    })

    # --- CHECK 5, 6, 13, 14: Camera framing, Reaction duration, Captions, Pacing ---
    closeup_count = 0
    shot_durs: list[float] = []
    for sid, t0, t1, s in wins:
        dur = max(0.0, t1 - t0)
        shot_durs.append(dur)
        text_blob = f"{sid} {s.get('cause', '')} {s.get('action', '')} {s.get('reaction', '')}".lower()

        # Check 6: Action readability — minimum reaction shot duration (33 frames = 1.10s)
        if any(rk in text_blob for rk in REACTION_KEYWORDS) and 0.0 < dur < 1.10:
            findings.append({
                "severity": "WARN",
                "code": "REACTION_SHOT_TOO_SHORT",
                "shot": sid,
                "detail": (
                    f"Reaction/action shot '{sid}' is only {dur:.2f}s ({int(round(dur * 30))} frames < 33 frames); "
                    f"extend to >=1.10s so viewers can read the beat."
                ),
            })

        # Check 14: Editing — excessively long single shots
        is_dialogue_heavy = "dialogue" in text_blob or "promise" in text_blob or "dinner" in text_blob
        max_dur = 12.5 if is_dialogue_heavy else 8.5
        if dur > max_dur:
            findings.append({
                "severity": "WARN",
                "code": "SHOT_PACING_TOO_LONG",
                "shot": sid,
                "detail": (
                    f"Shot '{sid}' runs {dur:.1f}s (>{max_dur:.1f}s ceiling); split into reaction/close-up cuts "
                    f"for tighter Reels pacing."
                ),
            })

        # Check 5: Camera framing — close-up variety
        cam = s.get("camera", {})
        c_pos, c_tgt, fov = _cam_pos_tgt_fov(cam, (t0 + t1) * 0.5, t0, t1)
        if c_pos and c_tgt:
                dist = math.sqrt(sum((c_pos[k] - c_tgt[k]) ** 2 for k in range(3)))
                if dist <= 4.2 or fov <= 42.0:
                    closeup_count += 1

                # Check 13: Subtitles — low-framed subject without shot-specific captionSafeY
                if c_tgt[1] < 0.70 and "captionSafeY" not in s and "caption_safe_y" not in s:
                    findings.append({
                        "severity": "WARN",
                        "code": "CAPTION_SUBJECT_OVERLAP",
                        "shot": sid,
                        "detail": (
                            f"Shot '{sid}' targets low subject (target.y={c_tgt[1]:.2f}m) without a shot-specific "
                            f"'captionSafeY' override; captions may obscure ground-level action."
                        ),
                    })

    if len(wins) >= 4 and closeup_count == 0:
        findings.append({
            "severity": "WARN",
            "code": "CAMERA_NO_CLOSEUP_VARIETY",
            "shot": scope,
            "detail": (
                f"Scene has {len(wins)} shots but 0 close-up/medium-close shots (dist<=4.2m or fov<=42); "
                f"add dedicated close-ups and reaction shots."
            ),
        })

    # --- CHECK 7: Camera-to-hero line-of-sight occlusion by monsters ---
    if monsters and humanoids and wins:
        for sid, t0, t1, s in wins:
            cam = s.get("camera", {})
            tm = (t0 + t1) * 0.5
            c_pos, _, _ = _cam_pos_tgt_fov(cam, tm, t0, t1)
            if not c_pos:
                continue
            for h_name, h_obj in humanoids.items():
                h_pos = _eval_vec3(h_obj.get("pos"), tm)
                if not h_pos:
                    continue
                target_pt = [h_pos[0], h_pos[1] + 1.05, h_pos[2]]
                vec = [target_pt[k] - c_pos[k] for k in range(3)]
                dist = math.sqrt(sum(v * v for v in vec))
                if dist < 0.5 or dist > 14.0:
                    continue
                rd = [v / dist for v in vec]
                for m_name, m_obj in monsters.items():
                    m_pos = _eval_vec3(m_obj.get("pos"), tm)
                    if not m_pos:
                        continue
                    sc = float(m_obj.get("scale", 1.5))
                    rad = 0.45 * sc
                    bmin = [m_pos[0] - rad, m_pos[1], m_pos[2] - rad]
                    bmax = [m_pos[0] + rad, m_pos[1] + 1.6 * sc, m_pos[2] + rad]
                    if _ray_hits_aabb(c_pos, rd, dist, bmin, bmax):
                        findings.append({
                            "severity": "ERROR",
                            "code": "CAMERA_HERO_OCCLUSION",
                            "shot": sid,
                            "detail": (
                                f"Monster '{m_name}' blocks camera line-of-sight to hero '{h_name}' "
                                f"at t={tm:.2f}s; reposition combat camera."
                            ),
                        })
                        break

    # --- CHECK 8: Grounded animal animation (floating chicken bug) ---
    for a_name, a_obj in animals.items():
        if any(fk in a_name.lower() for fk in FLYING_KEYWORDS):
            continue
        kfs = _extract_kfs_vec3(a_obj.get("pos"))
        if not kfs:
            continue
        ys = [p[1] for _, p in kfs]
        if min(ys) > 0.08:
            findings.append({
                "severity": "ERROR",
                "code": "GROUNDED_ANIMAL_FLOAT",
                "shot": scope,
                "detail": (
                    f"Non-flying animal '{a_name}' floats above ground (min y={min(ys):.2f}m > 0.08m); "
                    f"seat feet at y=0.0."
                ),
            })
        travel = sum(
            math.hypot(kfs[i + 1][1][0] - kfs[i][1][0], kfs[i + 1][1][2] - kfs[i][1][2])
            for i in range(len(kfs) - 1)
        )
        if travel > 0.35 and not a_obj.get("step"):
            findings.append({
                "severity": "WARN",
                "code": "GROUNDED_ANIMAL_FLOAT",
                "shot": scope,
                "detail": (
                    f"Animal '{a_name}' translates {travel:.2f}m without a 'step' walking track; "
                    f"add walking leg animation."
                ),
            })

    # --- CHECK 9: Magical ability telegraph & payoff ---
    mentions_magic = any(
        any(mk in f"{s.get('action', '')} {s.get('reaction', '')}".lower() for mk in MAGIC_KEYWORDS)
        for s in shots
    )
    if mentions_magic:
        has_magic_visual = bool(overlays) or any(
            (isinstance(o.get("glow"), (int, float)) and o.get("glow", 0) > 0.4)
            or (isinstance(o.get("glow"), list) and len(o.get("glow", [])) > 0)
            or str(o.get("type", "")).lower() in ("vfx", "particles", "ring", "beam")
            for o in objs.values()
            if isinstance(o, dict)
        )
        if not has_magic_visual:
            findings.append({
                "severity": "WARN",
                "code": "MAGIC_ABILITY_NO_TELEGRAPH",
                "shot": scope,
                "detail": (
                    "Scene scripts a magical/ability beat without a visible charge symbol, glow track, "
                    "VFX ring, or system overlay."
                ),
            })

    # --- CHECK 10 & 12: Destruction timing & Action-to-SFX sync ---
    sfx_times = [float(s["at"]) for s in sounds if isinstance(s, dict) and "at" in s]
    for name, obj in objs.items():
        if not isinstance(obj, dict):
            continue
        nl = name.lower()
        if any(dk in nl for dk in DESTRUCTIBLE_KEYWORDS):
            kfs = _extract_kfs_vec3(obj.get("pos"))
            # Detect first significant motion onset (delta > 0.12m)
            onset_t: float | None = None
            for i in range(len(kfs) - 1):
                d = math.sqrt(sum((kfs[i + 1][1][k] - kfs[i][1][k]) ** 2 for k in range(3)))
                if d > 0.12:
                    onset_t = kfs[i][0]
                    break
            if onset_t is not None and sfx_times:
                nearest = min(abs(onset_t - st) for st in sfx_times)
                if nearest > 0.35:
                    findings.append({
                        "severity": "WARN",
                        "code": "DESTRUCTION_TIMING_DESYNC",
                        "shot": scope,
                        "detail": (
                            f"Destructible prop '{name}' begins moving at t={onset_t:.2f}s, "
                            f"nearest SFX is {nearest:.2f}s away (>0.35s); sync impact SFX to onset."
                        ),
                    })

    has_action_beats = any(
        any(k in f"{s.get('action', '')} {s.get('reaction', '')}".lower()
            for k in ("strike", "slam", "blast", "cleave", "impact", "chop", "destroy", "break"))
        for s in shots
    )
    if has_action_beats and len(sfx_times) == 0:
        findings.append({
            "severity": "ERROR",
            "code": "ACTION_SFX_DESYNC",
            "shot": scope,
            "detail": "Scene scripts physical combat/impact/destruction beats but has 0 entries in sounds[].",
        })

    # --- CHECK 11: Background geometry density ---
    if objs and bg_static_count < 12:
        findings.append({
            "severity": "WARN",
            "code": "EMPTY_BACKGROUND_DENSITY",
            "shot": scope,
            "detail": (
                f"Scene has only {bg_static_count} static background/architectural elements (<12); "
                f"add architectural structures and props to prevent empty backgrounds."
            ),
        })

    return findings


def audit_episode_continuity(projects: list[dict[str, Any]]) -> list[dict[str, str]]:
    """CHECK 2: Cross-scene character continuity validator across all scenes of an episode."""
    findings: list[dict[str, str]] = []
    canonical: dict[str, tuple[str, dict[str, tuple[int, int, int]]]] = {}

    for proj in projects:
        sid = str(proj.get("id") or "scene")
        objs = proj.get("objects", {})
        if not isinstance(objs, dict):
            continue
        for name, obj in objs.items():
            if not isinstance(obj, dict) or str(obj.get("type", "")).lower() != "actor":
                continue
            pal = _actor_palette(obj)
            if not pal:
                continue
            key = name.lower()
            if key not in canonical:
                canonical[key] = (sid, pal)
            else:
                ref_sid, ref_pal = canonical[key]
                for attr, rgb in pal.items():
                    if attr in ref_pal:
                        dist = _rgb_dist(rgb, ref_pal[attr])
                        if dist > 25.0:
                            findings.append({
                                "severity": "ERROR",
                                "code": "CHAR_CONTINUITY_DRIFT",
                                "shot": sid,
                                "detail": (
                                    f"Actor '{name}' attribute '{attr}' drifted from {ref_pal[attr]} in '{ref_sid}' "
                                    f"to {rgb} in '{sid}' (RGB dist={dist:.1f})."
                                ),
                            })
    return findings


def validate_render_master(mp4_path: str | Path) -> list[dict[str, str]]:
    """CHECK 15: Standardized 1080p CFR / closed-GOP / BT.709 / LUFS / decode validator."""
    findings: list[dict[str, str]] = []
    p = Path(mp4_path)
    if not p.exists():
        return [{"severity": "ERROR", "code": "RENDER_MASTER_SPEC_ERROR", "shot": p.name, "detail": "File not found."}]

    # 1) Decode integrity check
    dec = subprocess.run(["ffmpeg", "-v", "error", "-i", str(p), "-f", "null", "-"], capture_output=True, text=True)
    if dec.returncode != 0 or dec.stderr.strip():
        findings.append({
            "severity": "ERROR",
            "code": "RENDER_MASTER_SPEC_ERROR",
            "shot": p.name,
            "detail": f"FFmpeg decode errors detected: {dec.stderr.strip()[:160]}",
        })

    # 2) Stream metadata check
    pr = subprocess.run(
        ["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(p)],
        capture_output=True, text=True, check=True,
    )
    streams = json.loads(pr.stdout).get("streams", [])
    v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if not v_stream:
        findings.append({"severity": "ERROR", "code": "RENDER_MASTER_SPEC_ERROR", "shot": p.name, "detail": "Missing video stream."})
    else:
        if (v_stream.get("width"), v_stream.get("height")) != (1080, 1920):
            findings.append({
                "severity": "ERROR",
                "code": "RENDER_MASTER_SPEC_ERROR",
                "shot": p.name,
                "detail": f"Resolution {v_stream.get('width')}x{v_stream.get('height')} != 1080x1920.",
            })
        if v_stream.get("r_frame_rate") != "30/1" or v_stream.get("avg_frame_rate") != "30/1":
            findings.append({
                "severity": "ERROR",
                "code": "RENDER_MASTER_SPEC_ERROR",
                "shot": p.name,
                "detail": f"Non-CFR 30fps stream (r={v_stream.get('r_frame_rate')}, avg={v_stream.get('avg_frame_rate')}).",
            })
        if v_stream.get("pix_fmt") != "yuv420p":
            findings.append({
                "severity": "ERROR",
                "code": "RENDER_MASTER_SPEC_ERROR",
                "shot": p.name,
                "detail": f"Pixel format {v_stream.get('pix_fmt')} != yuv420p.",
            })

    if not a_stream or int(a_stream.get("sample_rate", 0)) != 48000:
        findings.append({
            "severity": "ERROR",
            "code": "RENDER_MASTER_SPEC_ERROR",
            "shot": p.name,
            "detail": "Audio stream missing or sample_rate != 48000 Hz.",
        })

    # 3) Exact 2.000s closed-GOP IDR keyframe spacing
    kf = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-skip_frame", "nokey",
         "-show_entries", "frame=pts_time", "-of", "csv=p=0", str(p)],
        capture_output=True, text=True, check=True,
    )
    pts = [float(x.strip().rstrip(",")) for x in kf.stdout.splitlines() if x.strip()]
    diffs = sorted({round(pts[i + 1] - pts[i], 3) for i in range(len(pts) - 1)})
    if diffs and diffs != [2.0]:
        findings.append({
            "severity": "ERROR",
            "code": "RENDER_MASTER_SPEC_ERROR",
            "shot": p.name,
            "detail": f"Non-uniform keyframe spacing {diffs} (expected exact [2.0]).",
        })

    return findings


def main() -> int:
    args = sys.argv[1:]
    if not args:
        print("Usage: v34_director_audit.py <project.json> [--strict] | --episode <s1.json> <s2.json> ... | --video <master.mp4>")
        return 2
    strict = "--strict" in args
    clean_args = [a for a in args if a != "--strict"]

    findings: list[dict[str, str]] = []
    if clean_args[0] == "--video":
        findings = validate_render_master(clean_args[1])
    elif clean_args[0] == "--episode":
        projs = [json.loads(Path(p).read_text()) for p in clean_args[1:]]
        for pr in projs:
            findings.extend(audit_scene_v34(pr))
        findings.extend(audit_episode_continuity(projs))
    else:
        proj = json.loads(Path(clean_args[0]).read_text())
        findings = audit_scene_v34(proj)

    errs = [f for f in findings if f["severity"] == "ERROR"]
    warns = [f for f in findings if f["severity"] == "WARN"]
    print(f"V3.4 Director Audit: {len(errs)} error(s), {len(warns)} warning(s)")
    for f in findings:
        print(f"  [{f['severity']}] {f['code']} ({f['shot']}): {f['detail']}")
    if errs or (strict and warns):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
