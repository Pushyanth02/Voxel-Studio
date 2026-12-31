"""Opt-in production constraints shared by CLI validation and renders."""
import json
import math
from .timeline import label, need, read


def coverage(script):
    required = script.get("requiredLines", [])
    need(isinstance(required, list), "requiredLines must be a list")
    expected = {label(key) for key in required}
    actual = {label(item["line"]) for item in script.get("dialogue", [])}
    missing = sorted(expected - actual)
    need(not missing, "unscheduled required lines " + ", ".join(missing))
    for entry in script.get("dialogue", []):
        gain = entry.get("gain", 1)
        need(type(gain) in (int, float) and math.isfinite(gain) and gain > 0,
             entry["line"] + " needs positive dialogue gain")
        need(type(entry["take"]) is int and entry["take"] in (1, 2), "choose take 1 or 2")


def snapshot(p):
    from .jobs import digest
    actors = {n: {k: obj.get(k) for k in ("rig", "skin", "hair", "shirt", "scale")}
              for n, obj in p.objects.items() if obj["type"] == "actor"}
    actors.update({n: {k: obj.get(k) for k in ("coat", "bib", "earColor", "collar", "scale")}
                   for n, obj in p.objects.items() if obj["type"] == "dog"})
    voices = {}
    performances = []
    for c in p.cues:
        actor, voice = c["actor"], c["voice"]
        key = c["key"]
        wav = p.root / "takes" / f"{key}{c['take']}.wav"
        side = wav.with_suffix(".source.json")
        provider = read(side)["provider"] if side.exists() else "supplied"
        identity = [voice, provider]
        need(voices.setdefault(actor, identity) == identity, actor + " inconsistent voice or provider")
        performances.append(dict(line=key, actor=actor, text=c["words"], take=c["take"],
                                 sha256=digest(wav), source=digest(side) if side.exists() else None))
    settings = {f: digest(p.root / f) for f in ("voices.json", "casting.json")
                if (p.root / f).exists()}
    variants = {sid: {n: row["costume"] for n, row in state.items() if "costume" in row}
                for sid, state in p.states.items() if any("costume" in row for row in state.values())}
    if variants:
        settings.update(costumes=p.costumes, wardrobe=variants)
    return dict(project=p.id, appearance=actors, voices=voices,
                settings=settings, dialogue=performances)


def lock(p):
    path = p.root / "identity.lock.json"
    data = snapshot(p)
    with path.open("x", encoding="utf8") as stream:
        json.dump(data, stream, indent=2, ensure_ascii=False)
    return path


def check(p):
    path = p.root / "identity.lock.json"
    if path.exists():
        frozen = read(path)
        for field, current in snapshot(p).items():
            need(frozen.get(field) == current, f"identity lock mismatch in {field}, review {path}")


def visibility(p):
    """Apply hard cuts on the same integer frame grid as the shot packets."""
    p.hidden = {}
    for spec, (sid, a, b, *_) in zip(p.p["shots"], p.shots):
        names = spec.get("hide", [])
        need(isinstance(names, list) and all(n in p.objects for n in names),
             sid + " hide needs existing object names")
        from .world import hidden as world_hidden
        hidden = set(names)
        world_hidden(p, sid, hidden)
        hidden.update(prop for prop, (actor, _) in p.bindings.items() if actor in hidden)
        hidden.update(n for n, obj in p.objects.items()
                      if obj["type"] == "trail" and obj["target"] in hidden)
        need(not hidden.intersection(spec.get("protectFaces", [])), sid + " hidden protected face")
        for cue in p.cues:
            if cue["actor"] in hidden and cue["mode"] != "offscreen":
                need(cue["end"] * p.fps <= a * 48000 or cue["start"] * p.fps >= b * 48000,
                     sid + " hidden speaker " + cue["actor"] + " requires offscreen")
        p.hidden[sid] = hidden
    p.cut_ends = [s[2] / p.fps for s in p.shots]
    p.masked = {}
    for n in set().union(*p.hidden.values()):
        p.masked[n] = [n in p.hidden[s[0]] for s in p.shots]
