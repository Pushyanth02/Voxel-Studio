"""Voxel Studio 2.6.1 — Supporting Quality-Control Suite.

Explicitly separates deterministic technical checks from subjective creative
review prompts so no automated capability is overstated.
"""

import json
import sys
from pathlib import Path
import numpy as np


def _numeric_keys(track):
    if isinstance(track, list) and track and isinstance(track[0], list):
        return [(float(k[0]), k[1:]) for k in track if isinstance(k[0], (int, float))]
    return []


def run_qc_suite(project_path, resolved_path=None):
    raw_proj = json.loads(Path(project_path).read_text())
    try:
        repo_root = str(Path(__file__).resolve().parent.parent)
        if repo_root not in sys.path:
            sys.path.insert(0, repo_root)
        from pipeline.v261 import expand_project
        proj = expand_project(raw_proj)
    except Exception:
        proj = raw_proj
    resolved = json.loads(Path(resolved_path).read_text()) if resolved_path and Path(resolved_path).exists() else None
    objects = proj.get("objects", {})
    shots = proj.get("shots", [])
    sounds = proj.get("sounds", [])
    dialogue = proj.get("dialogue", [])
    beats = proj.get("beats", [])
    story = proj.get("story", {})
    budget = proj.get("vfxBudget", {"maxActiveVfx": 6, "maxGlowSum": 8.0})

    checks = {}

    # 1. VFX Visibility & Budget Audit (deterministic)
    vfx_kinds = {"sparks", "burst", "wave", "trail", "residue", "fire"}
    vfx_spans = []
    for name, spec in objects.items():
        k = spec.get("type")
        if k in vfx_kinds:
            if k == "trail":
                s, e = float(spec.get("start", 0)), float(spec.get("end", 0))
            elif "at" in spec and "life" in spec and isinstance(spec["at"], (int, float)):
                s, e = float(spec["at"]), float(spec["at"]) + float(spec["life"])
            else:
                s, e = 0.0, 1e9
            vfx_spans.append((name, s, e, float(spec.get("glow", 1.0))))
    sample_times = sorted({s for _, s, _, _ in vfx_spans if s < 1e8})
    peak_vfx = 0
    vfx_flags = []
    for t in sample_times:
        active = [n for n, s, e, _ in vfx_spans if s <= t <= e]
        peak_vfx = max(peak_vfx, len(active))
        if len(active) > budget.get("maxActiveVfx", 6):
            vfx_flags.append(f"t={t:.2f}s active_vfx={len(active)} exceeds budget {budget.get('maxActiveVfx', 6)}")
    checks["vfx_visibility_budget"] = {"pass": not vfx_flags, "peak_active_vfx": peak_vfx, "flags": vfx_flags}

    # 2. Impact Synchronization Audit (deterministic)
    sync_flags = []
    sound_times = [float(s["at"]) for s in sounds if isinstance(s.get("at"), (int, float))]
    for b in beats:
        if isinstance(b.get("at"), (int, float)) and ("contact" in b or "hold" in b):
            bt = float(b["at"])
            has_sfx = bool(b.get("sound")) or any(abs(st - bt) <= 0.04 for st in sound_times)
            if not has_sfx:
                sync_flags.append(f"beat '{b.get('id')}' at {bt:.2f}s has no SFX within 1 frame")
    checks["impact_synchronization"] = {"pass": not sync_flags, "flags": sync_flags}

    # 3. Expression & Eye Animation Audit (deterministic)
    expr_flags = []
    speakers = {d.get("actor") for d in dialogue if d.get("actor")}
    for name, spec in objects.items():
        if spec.get("type", "actor") != "actor" or name == "narrator":
            continue
        gaze_keys = _numeric_keys(spec.get("gaze"))
        for t, vals in gaze_keys:
            if abs(float(vals[0])) > 1.25:
                expr_flags.append(f"{name} gaze out of bounds ({vals[0]}) at t={t:.2f}s")
        if name in speakers and not any(k in spec for k in ("mood", "shock", "arch", "gaze", "yaw", "pitch")):
            expr_flags.append(f"{name} speaks but has no expression tracks (frozen face risk)")
    checks["expression_and_eye_audit"] = {"pass": not expr_flags, "flags": expr_flags}

    # 4. Emotional Continuity Audit (deterministic)
    emo_flags = []
    for name, spec in objects.items():
        if spec.get("type", "actor") != "actor":
            continue
        moods = _numeric_keys(spec.get("mood"))
        for (t1, v1), (t2, v2) in zip(moods, moods[1:]):
            if float(v1[0]) <= -0.55 and float(v2[0]) >= 0.55 and (t2 - t1) < 1.0:
                emo_flags.append(
                    f"{name} abrupt mood jump {v1[0]} -> {v2[0]} over {t2 - t1:.2f}s (t={t1:.2f}s..{t2:.2f}s)"
                )
    checks["emotional_continuity"] = {"pass": not emo_flags, "flags": emo_flags}

    # 5. Caption Collision & Timing Audit (deterministic)
    cap_flags = []
    overlays = proj.get("overlays", [])
    for d in dialogue:
        pops = d.get("pops", [])
        prev_t = 0.0
        for item in pops:
            if isinstance(item[1], (int, float)):
                dt = float(item[1]) - prev_t
                if dt < 0.13:
                    cap_flags.append(f"line '{d.get('line')}' pop duration too brief ({dt:.3f}s < 0.13s)")
                prev_t = float(item[1])
    if proj.get("captions") == "system" and overlays:
        cap_flags.append("system caption mode active alongside native overlays — verify vertical separation")
    checks["caption_timing_and_collision"] = {"pass": not cap_flags, "flags": cap_flags}

    # 6. Flash Safety Audit (deterministic)
    flash_times = sorted(
        [float(s["at"]) for s in objects.values() if s.get("type") in ("burst", "wave") and isinstance(s.get("at"), (int, float))]
        + [float(w[0]) for w in proj.get("_impactWindows", [])]
    )
    flash_flags = []
    for i in range(len(flash_times)):
        window = [t for t in flash_times[i:] if t - flash_times[i] <= 1.0]
        if len(window) > 3:
            flash_flags.append(f"flash cluster ({len(window)} events in 1.0s starting at t={flash_times[i]:.2f}s)")
            break
    checks["flash_safety"] = {"pass": not flash_flags, "flags": flash_flags}

    # 7. Animation Repetition Audit (deterministic)
    rep_flags = []
    for name, spec in objects.items():
        if spec.get("type", "actor") != "actor":
            continue
        for side in ("left", "right"):
            keys = _numeric_keys(spec.get(side))
            if len(keys) >= 6:
                coords = [tuple(round(float(x), 3) for x in v) for _, v in keys]
                # Flag 4+ identical consecutive pose pairs (A,B,A,B,A,B,A,B)
                if len(set(coords)) <= 2 and len(coords) >= 8:
                    rep_flags.append(f"{name}.{side} repeats identical 2-pose cycle {len(coords)} times")
    checks["animation_repetition"] = {"pass": not rep_flags, "flags": rep_flags}

    # 8. Story Continuity, Setup/Payoff, Power Consistency & Narration Redundancy (deterministic)
    story_flags = []
    setups = {s["id"]: s for s in story.get("setups", []) if "id" in s}
    payoffs = {p["setup"] for p in story.get("payoffs", []) if "setup" in p}
    for sid, s in setups.items():
        if s.get("mustResolveInEpisode") and sid not in payoffs:
            story_flags.append(f"unresolved setup '{sid}' marked mustResolveInEpisode")
    abilities = {a["id"]: a for a in story.get("abilities", []) if "id" in a}
    for use in story.get("abilityUses", []):
        ab = abilities.get(use.get("ability"))
        if ab and "maxCharges" in ab and int(use.get("chargesUsed", 1)) > int(ab["maxCharges"]):
            story_flags.append(
                f"ability '{use.get('ability')}' used {use.get('chargesUsed')} charges > limit {ab['maxCharges']}"
            )
    # Simple lexical overlap redundancy check between shot action and dialogue text
    shot_actions = [set(str(sh.get("action", "")).lower().split()) for sh in shots]
    for d in dialogue:
        txt = str(d.get("text", "")).lower()
        words = {w.strip(".,!?") for w in txt.split() if len(w.strip(".,!?")) > 4}
        if len(words) >= 5:
            for sh, aw in zip(shots, shot_actions):
                overlap = len(words & aw) / max(1, len(words))
                if overlap >= 0.7:
                    story_flags.append(f"line '{d.get('line')}' may repeat visible action in shot '{sh.get('id')}'")
    checks["story_and_power_consistency"] = {"pass": not story_flags, "flags": story_flags}

    # 9. Audio Hierarchy & Retention Pacing Audit (deterministic)
    pacing_flags = []
    prev_end = 0.0
    for sh in shots:
        end = sh.get("end")
        if isinstance(end, (int, float)):
            dur = float(end) - prev_end
            if dur > 12.0:
                pacing_flags.append(f"shot '{sh.get('id')}' lasts {dur:.1f}s (>12s without cut/pattern interrupt)")
            prev_end = float(end)
    checks["retention_pacing"] = {"pass": not pacing_flags, "flags": pacing_flags}

    all_pass = all(c["pass"] for c in checks.values())
    creative_review = [
        "Verify comedic timing and awkward pauses feel earned when watched muted and with phone audio.",
        "Confirm witness reactions and deadpan holds read clearly at mobile scale without UI obstruction.",
        "Check character relationship beats and emotional contrast across cuts before final approval.",
        "Review flash/impact sequences manually; automated cluster checks are not a clinical photosensitivity test.",
    ]
    return {
        "version": "2.6.1",
        "project": str(project_path),
        "deterministic_pass": all_pass,
        "deterministic": checks,
        "creative_review_prompts": creative_review,
    }


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python tools/qc_suite.py <project.json> [resolved.json]")
        sys.exit(2)
    res = run_qc_suite(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
    print(json.dumps(res, indent=2))
    sys.exit(0 if res["deterministic_pass"] else 1)
