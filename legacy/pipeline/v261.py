"""Voxel Studio 2.6.1 — Configurable VFX sequencing, comedic timing & personality profiles.

All features are opt-in and backward-compatible with schema version 2 projects.
"""

from copy import deepcopy

MATERIAL_PRESETS = {
    "wood": {"color": "#D9A05B", "residue": 2, "sound": "wood_crack", "scale": 0.85},
    "stone": {"color": "#B8C4CC", "residue": 2, "sound": "stone_shatter", "scale": 1.0},
    "metal": {"color": "#FFD970", "residue": 0, "sound": "metal_clang", "scale": 0.95},
    "armor": {"color": "#FFAE42", "residue": 0, "sound": "armor_thud", "scale": 1.0},
    "magic": {"color": "#6EE7FF", "residue": 1, "sound": "magic_burst", "scale": 1.15},
}

ELEMENT_PRESETS = {
    "fire": {"burst": "#FF6224", "wave": "#FFAE24", "residue": 0},
    "ice": {"burst": "#9BE8FF", "wave": "#58D4FF", "residue": 2},
    "lightning": {"burst": "#37E5EA", "wave": "#E0FFFF", "residue": 1},
    "brass": {"burst": "#FFD740", "wave": "#FFF0A0", "residue": 0},
    "shadow": {"burst": "#A855F7", "wave": "#6B21A8", "residue": 2},
}

ELEMENT_INTERACTIONS = {
    ("fire", "ice"): {"color": "#D8F3FF", "residue": 2, "note": "steam_melt"},
    ("ice", "fire"): {"color": "#D8F3FF", "residue": 2, "note": "steam_melt"},
    ("lightning", "water"): {"color": "#58F3FF", "residue": 1, "note": "arc_conduction"},
    ("fire", "stone"): {"color": "#FF8C42", "residue": 2, "note": "dust_scorch"},
}

LOOK_CODES = {
    "base": 0,
    "impact": 1,
    "flashback": 2,
    "lantern": 3,
    "midnight": 4,
    "spark": 5,
}


def _merge_track(obj, channel, keys):
    existing = obj.get(channel)
    if isinstance(existing, list) and existing and isinstance(existing[0], list):
        merged = list(existing) + list(keys)
    elif existing is not None:
        merged = [[0.0, existing]] + list(keys)
    else:
        merged = [[0.0, 0.0]] + list(keys)
    # Sort by numeric timestamp where possible; keep symbolic keys in order
    numeric = [k for k in merged if isinstance(k[0], (int, float))]
    symbolic = [k for k in merged if not isinstance(k[0], (int, float))]
    numeric.sort(key=lambda x: x[0])
    # Deduplicate identical numeric timestamps (last wins)
    dedup = {}
    for k in numeric:
        dedup[round(float(k[0]), 4)] = k
    obj[channel] = [dedup[t] for t in sorted(dedup)] + symbolic


def expand_project(raw_project):
    """Return a normalized copy of project.json with V2.6.1 opt-in expansions applied."""
    p = deepcopy(raw_project)
    objects = p.setdefault("objects", {})
    sounds = p.setdefault("sounds", [])
    music_dips = p.setdefault("musicDips", [])
    impact_windows = p.setdefault("_impactWindows", [])

    # 1. Multi-phase attack sequencer ("attacks")
    for idx, atk in enumerate(p.get("attacks", [])):
        at = float(atk["at"])
        pos = atk.get("pos", [0.0, 1.0, 0.0])
        power = float(atk.get("power", 1.0))
        mat = MATERIAL_PRESETS.get(atk.get("material", "metal"), MATERIAL_PRESETS["metal"])
        elem = ELEMENT_PRESETS.get(atk.get("element", "fire"), ELEMENT_PRESETS["fire"])
        prefix = f"atk{idx}"
        charge_dur = float(atk.get("charge", 0.35))
        scale = max(0.35, min(2.5, power * mat["scale"]))

        # Phase 1-2: Anticipation & charge light
        if f"{prefix}_charge" not in objects:
            objects[f"{prefix}_charge"] = {
                "type": "light",
                "pos": list(pos),
                "color": elem["burst"],
                "radius": round(0.9 * scale, 3),
                "gain": [
                    [max(0.0, at - charge_dur - 0.05), 0.0],
                    [max(0.0, at - charge_dur), 0.2],
                    [max(0.0, at - 0.04), round(1.1 * scale, 3)],
                    [at + 0.18, 0.0],
                ],
            }

        # Phase 3: Velocity-dependent weapon trail if source object named
        weapon = atk.get("weapon")
        if weapon and weapon in objects and f"{prefix}_trail" not in objects:
            objects[f"{prefix}_trail"] = {
                "type": "trail",
                "target": weapon,
                "tip": atk.get(
                    "tip",
                    {
                        "hammer": [-0.208, 0.36, 0],
                        "woodsword": [0, 1.15, 0],
                        "sword": [0, 2, 0],
                        "infernal": [0, 2.17, 0],
                        "dagger": [-0.05, 0.71, 0],
                    }.get(objects[weapon]["type"], [0, 0, 0]),
                ),
                "color": elem["burst"],
                "start": max(0.0, at - charge_dur * 0.65),
                "end": at + 0.14,
                "width": round(0.055 * scale, 4),
            }

        # Phase 4: Impact frame window (1-3 stylized frames)
        imp_frames = int(atk.get("impactFrames", 2))
        if imp_frames > 0:
            impact_windows.append([at, at + imp_frames / 30.0])

        # Phase 5: Contact burst + expansion wave + material sparks
        objects.setdefault(
            f"{prefix}_burst",
            {
                "type": "burst",
                "pos": list(pos),
                "color": elem["burst"],
                "at": at,
                "life": round(0.28 + 0.08 * scale, 3),
                "scale": round(0.75 * scale, 3),
            },
        )
        objects.setdefault(
            f"{prefix}_wave",
            {
                "type": "wave",
                "pos": list(pos),
                "rot": [-1.5708, 0.0, 0.0],
                "color": elem["wave"],
                "at": at + 0.04,
                "life": round(0.45 + 0.12 * scale, 3),
                "scale": round(0.9 * scale, 3),
            },
        )
        objects.setdefault(
            f"{prefix}_sparks",
            {
                "type": "sparks",
                "pos": list(pos),
                "color": mat["color"],
                "at": at,
                "life": round(0.45 + 0.1 * scale, 3),
            },
        )

        # Elemental interaction bonus residue
        env_elem = atk.get("targetElement")
        inter = ELEMENT_INTERACTIONS.get((atk.get("element"), env_elem))
        res_color = inter["color"] if inter else elem["burst"]
        res_style = inter["residue"] if inter else elem["residue"]

        # Phase 6: Aftermath / persistent energy residue
        objects.setdefault(
            f"{prefix}_residue",
            {
                "type": "residue",
                "pos": list(pos),
                "color": res_color,
                "style": res_style,
                "at": at + 0.08,
                "life": round(0.9 + 0.4 * scale, 3),
                "scale": round(0.85 * scale, 3),
            },
        )

        # Material-matched impact sound
        sounds.append(
            {
                "at": at,
                "type": mat["sound"],
                "gain": round(min(1.6, 0.9 * power), 3),
            }
        )

        # Optional character progressive damage on target actor
        target_actor = atk.get("targetActor")
        dmg_add = float(atk.get("damage", 0.0))
        if target_actor and target_actor in objects and dmg_add > 0:
            _merge_track(objects[target_actor], "damage", [[at, min(1.0, dmg_add)]])

    # 2. Personality profiles ("profiles")
    profiles = p.get("profiles", {})
    for actor, prof in profiles.items():
        if actor not in objects or objects[actor].get("type", "actor") != "actor":
            continue
        if "defaultArch" in prof and "arch" not in objects[actor]:
            objects[actor]["arch"] = float(prof["defaultArch"])

    # 3. Comedic timing engine ("comedyBeats") with seriousMode suppression
    serious_spans = []
    t_cursor = 0.0
    for sh in p.get("shots", []):
        end = sh.get("end")
        if isinstance(end, (int, float)):
            if sh.get("seriousMode"):
                serious_spans.append((t_cursor, float(end)))
            t_cursor = float(end)

    for cb in p.get("comedyBeats", []):
        at = float(cb["at"])
        if any(lo <= at <= hi for lo, hi in serious_spans):
            # Context-aware suppression during serious emotional scenes
            continue
        pause = float(cb.get("pause", 0.35))
        actor = cb.get("actor")
        witness = cb.get("witness")
        # Abrupt comedic music cut / dip right before the punchline
        if cb.get("cutMusic", True):
            music_dips.append(
                {
                    "start": max(0.0, at - 0.08),
                    "end": at + pause + float(cb.get("hold", 0.55)),
                    "db": float(cb.get("dipDb", -36.0)),
                    "rampMs": int(cb.get("rampMs", 25)),
                }
            )
        if cb.get("sound"):
            sounds.append({"at": at, "type": cb["sound"], "gain": float(cb.get("gain", 0.9))})
        # Delayed witness reaction (shock + asymmetric brow)
        if witness and witness in objects:
            delay = float(cb.get("reactionDelay", 0.18))
            _merge_track(
                objects[witness],
                "shock",
                [[at + delay, 0.0], [at + delay + 0.1, 0.9], [at + delay + 0.55, 0.15]],
            )
            _merge_track(
                objects[witness],
                "arch",
                [[at + delay + 0.05, 0.0], [at + delay + 0.22, float(cb.get("arch", 0.9))]],
            )
        # Deadpan hold on lead actor (neutral mood, steady gaze)
        if actor and actor in objects and cb.get("deadpan"):
            _merge_track(objects[actor], "mood", [[at, 0.0], [at + pause + 0.5, 0.0]])

    return p
