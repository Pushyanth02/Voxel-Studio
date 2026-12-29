"""Resolve recorded sound first. Camera and action use the same contact markers."""

import math, re
import numpy as np
from scipy.spatial.transform import Rotation
from .timeline import need, label, read, curve, performance
from .assets import seed


def lock(project):
    p = project.p
    markers = {}

    def resolve(v):
        if isinstance(v, list):
            return [resolve(x) for x in v]
        if isinstance(v, dict):
            return {k: resolve(x) for k, x in v.items()}
        if not isinstance(v, str) or not v.startswith("@"):
            return v
        m = re.fullmatch(r"@([a-zA-Z][\w-]*?(?:\.(?:start|end|release))?)([+-]\d+(?:\.\d+)?)?", v)
        need(m and m[1] in markers, "unknown time marker " + v)
        return round(markers[m[1]] + float(m[2] or 0), 9)

    project.lines = {}
    project.cues = []
    if p.get("dialogue"):
        entries = read(project.root / "lines.json")
        project.lines = {label(l[0]): l[1:] for l in entries}
        need(len(entries) == len(project.lines), "duplicate voice line")
        casting = project.root / "casting.json"
        if casting.exists():
            from tools.audio_director import expected_voice_for_actor

            cast = read(casting)
            for key, (actor, voice, *_) in project.lines.items():
                need(
                    expected_voice_for_actor(actor, cast) == voice.casefold(),
                    key + " voice mismatch for " + actor,
                )
        last = 0
        for entry in p["dialogue"]:
            entry["at"] = resolve(entry.get("at", last + entry.get("gap", 0.12)))
            cue = performance(project.root, project.lines, entry)
            project.cues.append(cue)
            key = label(entry.get("id", cue["key"]))
            cue["id"] = key
            need(key + ".start" not in markers, "use distinct dialogue ids")
            markers[key + ".start"] = cue["start"] / 48000
            last = markers[key + ".end"] = cue["end"] / 48000
    for beat in p.get("beats", []):
        key = label(beat["id"])
        need(key not in markers, "duplicate marker")
        # Quantize only once to the 30 fps delivery grid.
        at = markers[key] = round(30 * resolve(beat["at"])) / 30
        hold = beat.get("hold", 0)
        need(
            type(hold) == int and 0 <= hold <= 6 and 0 <= beat.get("shake", 0) <= 0.08,
            "invalid accent",
        )
        markers[key + ".release"] = (round(30 * at) + hold) / 30
        p.setdefault("sounds", []).append(dict(beat["sound"], at=at))
    project.markers = markers
    for field in (
        "interactions",
        "steps",
        "attention",
        "handLinks",
        "knockbacks",
        "flights",
        "shots",
        "objects",
        "sounds",
        "beats",
        "overlays",
        "music",
        "contacts",
        "holds",
        "attacks",
        "comedyBeats",
        "reactions",
        "lighting",
        "musicDips",
        "silence",
    ):
        if field in p:
            p[field] = resolve(p[field])
    from .v261 import expand_project
    from .set_dresser import dress_scene

    expanded = dress_scene(expand_project(p))
    p.clear()
    p.update(expanded)
    project.seeds = {s["id"]: seed(p.get("seed", 0), s["id"]) for s in p["shots"]}
    for b in p.get("beats", []):
        # Insert a plateau only on named pose channels. Audio, face and camera continue.
        for ref in b.get("freeze", []):
            name, channel = ref.split(".")
            track = p["objects"][name][channel]
            a = markers[b["id"]]
            end = markers[b["id"] + ".release"]
            index = next((i for i, row in enumerate(track) if abs(row[0] - a) < 1e-6), None)
            need(
                index is not None
                and end > a
                and (index + 1 == len(track) or track[index + 1][0] > end),
                ref + " needs a contact key and room for hold",
            )
            track.insert(index + 1, [end, *track[index][1:]])
    for name, o in p["objects"].items():
        if "fracture" in o:
            hit = next((b for b in p.get("beats", []) if b["id"] == o["fracture"]), None)
            need(hit is not None, name + " needs a valid fracture beat")
            need(
                hit["sound"]["type"] in ("impact", "strike", "stone_shatter","metal_clang","wood_crack")
                and hit.get("contact", {}).get("target") == name,
                "fracture needs verified impact",
            )
    project.breaks = {
        n: markers[s["fracture"] + ".release"] for n, s in p["objects"].items() if "fracture" in s
    }


def camera(project, shot, start, end):
    d = shot.get("direct")
    if not d:
        keys = shot["camera"]
        path = curve(keys, 8, 1)
        need(
            isinstance(keys[0], list) and keys[0][0] == 0 and keys[-1][0] == 1,
            shot["id"] + " camera needs endpoints 0 and 1",
        )
    else:
        need("camera" not in shot, "choose one camera mode")
        keys = d["path"]
        need(keys[0][0] == 0 and keys[-1][0] == 1, "path needs endpoints")
        path = curve(keys, 8, 1)

    def sample(u):
        t = (start + u * max(1, end - start - 1)) / project.fps
        k = path(u)
        if d:
            az, el, r, h, bank, x, y, z = k
            need(abs(el) <= 88 and r > 0.1 and h >= 0.1, "degenerate orbit")
            a, b = map(math.radians, (az, el))
            target = np.array([x, y, z], dtype=float)
            if "follow" in d:
                need(d["follow"] in project.objects, "missing follow target")
                target += project.get(d["follow"], "pos", t, [0, 0, 0])
            eye = target + r * np.array(
                [math.sin(a) * math.cos(b), math.sin(b), math.cos(a) * math.cos(b)]
            )
            k = [*eye, *target, h, math.radians(bank)]
        for beat in project.p.get("beats", []):
            dt = (t - project.markers[beat["id"]]) * 30
            if -0.0001 <= dt < 7 and beat.get("shake"):
                mag = beat["shake"] * (1 - dt / 7) ** 2
                phase = project.seeds[shot["id"]] % 31
                k[3] += mag * math.cos(dt * 2.6 + phase)
                k[4] += mag * math.sin(dt * 2.3 + phase)
        scale = getattr(project, "framing", {}).get(shot["id"], 1)
        if scale != 1:
            k[6] *= scale
        return k

    return sample


def check(project):
    for b in project.p.get("beats", []):
        at = project.markers[b["id"]]
        b["at"] = at
        need(
            round(at * project.fps) < project.frames
            and project.markers[b["id"] + ".release"] < project.duration,
            "beat outside cut",
        )
        if "contact" not in b:
            continue
        need(b["sound"].get("gain", 1) > 0, "silent impact")
        c = b["contact"]

        def point(n, local):
            need(
                n in project.objects and project.get(n, "visible", at, 1) >= 0.5,
                "missing contact object",
            )
            x, y, z = project.get(n, "rot", at, [0] * 3)
            return np.array(project.get(n, "pos", at, [0] * 3)) + Rotation.from_euler(
                "YXZ", [y, x, z]
            ).apply(local) * project.get(n, "scale", at, 1)

        err = float(np.linalg.norm(point(c["tool"], c["tip"]) - point(c["target"], c["surface"])))
        project.metrics[b["id"]] = round(err, 6)
        need(err <= 0.015, f"{b['id']} misses by {err:.3f} m")

        frame = round(at * project.fps)
        project.marked.append((frame, b["id"], point(c["target"], c["surface"])))
        shot = next(sh for sh in project.shots if sh[1] <= frame < sh[2])
        uv = project.project_point(shot, frame, point(c["target"], c["surface"]))
        project.evidence.append(
            dict(
                shot=shot[0],
                frame=frame,
                fact={"impact": b["id"]},
                object=c["target"],
                channel="distance_m",
                value=round(err, 6),
                screen_uv=uv.round(4).tolist(),
            )
        )
