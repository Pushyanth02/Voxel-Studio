"""Compile persistent cut edits once. Seeking never replays or mutates earlier shots."""
from bisect import bisect_right
import hashlib
import json
import math
import numpy as np
from .timeline import SETS, label, need, read, color
from .performance import rotation, socket, ZERO
from . import canine


def expand(p):
    path = p.root / "world.json"
    cfg = read(path) if path.exists() else {}
    need(isinstance(cfg, dict) and not set(cfg) - {"rooms", "costumes", "obstacles", "interiors"},
         "invalid world fields")
    p.obstacles = cfg.get("obstacles", [])
    p.rooms = cfg.get("rooms", {})
    p.costumes = cfg.get("costumes", {})
    need(isinstance(p.rooms, dict) and isinstance(p.costumes, dict), "rooms and costumes need named entries")
    from .environment import interiors
    interiors(cfg)
    p.home = {}
    for name, room in p.rooms.items():
        label(name)
        need(isinstance(room, dict) and isinstance(room.get("objects", {}), dict)
             and not set(room) - {"set", "objects"} and room.get("set") in SETS, name + " invalid room")
        for n, spec in room.get("objects", {}).items():
            need(label(n) not in p.p["objects"], "duplicate world object " + n)
            p.p["objects"][n] = spec
            p.home[n] = name
    for key, outfit in p.costumes.items():
        label(key)
        need(isinstance(outfit, dict) and outfit and set(outfit) <= {"shirt", "hair", "collar"},
             key + " invalid costume")
        for v in outfit.values():
            need(isinstance(v, str), "costume requires colors")
            color(v)


def layout(p, name, room):
    objects = {n: p.objects[n] for n in room.get("objects", {})}
    models = {o["model"] for o in objects.values() if o["type"] == "volume"}
    data = [room["set"], objects, {k: [p.catalog[k][f] for f in ("sha256", "unit", "pivot")]
                                 for k in models}]
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def constant(obj, k):
    value = obj.get(k)
    return not (isinstance(value, list) and value and isinstance(value[0], list))


def patch(p, n, old, delta):
    need(n in p.objects and isinstance(delta, dict) and delta, "invalid world change " + n)
    obj = p.objects[n]
    kind = obj["type"]
    allowed = {"visible", "room"}
    if kind in ("box", "volume"):
        allowed.update(("owner", "pos", "rot"))
    if kind == "actor":
        allowed.update(("damage", "costume"))
    if kind == "dog":
        allowed.add("costume")
    need(set(delta) <= allowed, n + " unsupported world change")
    result = {**old, **delta}
    if "room" in delta:
        need(label(delta["room"]) in p.rooms, n + " unknown room")
    if "visible" in delta:
        need(type(delta["visible"]) is bool and "visible" not in obj,
             n + " use a boolean visibility change or a track")
    if "damage" in delta:
        d = delta["damage"]
        need(type(d) in (float, int) and 0 <= d <= 1 and constant(obj, "damage"), n + " bad damage")
    if "costume" in delta and delta["costume"] is not None:
        c = label(delta["costume"])
        need(c in p.costumes and set(p.costumes[c]) <= ({"collar"} if kind == "dog"
             else {"shirt", "hair"}), n + " incompatible costume")
    if {"pos", "rot", "owner"} & delta.keys():
        need(n not in p.bindings and n not in p.breaks and n not in p.p.get("hinges", {})
             and all(i["prop"] != n for i in p.p.get("interactions", []))
             and constant(obj, "pos") and constant(obj, "rot"), n + " conflicting prop control")
    for k in ("pos", "rot"):
        if k in delta:
            v = delta[k]
            need(isinstance(v, list) and len(v) == 3
                 and all(type(x) in (int, float) and math.isfinite(x) for x in v), n + " invalid " + k)
    if result.get("owner") is not None:
        link = result["owner"]
        need(isinstance(link, list) and len(link) == 2 and label(link[0]) in p.objects
             and "pos" not in delta and "room" not in delta, n + " owner needs one socket and no placement")
        host, side = link
        need((p.objects[host]["type"], side) in (("dog","mouth"),("actor","left"),("actor","right"))
             and "visible" not in p.objects[host], n + " invalid owner socket or animated visibility")
        result.pop("pos", None)
        result.pop("room", None)
    elif "owner" in delta:
        need(old.get("owner") and "pos" in delta, n + " release needs an owner and position")
    return result


def prepare(p):
    canine.prepare(p)
    p.world, p.states, p.by_cut, p.scenes = {}, {}, [], {}
    p.changed = set()
    p.hand_carries = {}
    hashes = {n: layout(p, n, v) for n, v in p.rooms.items()}
    current = None
    state = {}
    for shot in p.p["shots"]:
        sid = shot["id"]
        current = shot.get("room", current)
        need((not p.rooms and current is None) or (isinstance(current, str) and current in p.rooms),
             sid + " unknown room")
        p.scenes[sid] = SETS.index(p.rooms[current]["set"]) if current else p.scene
        changes = shot.get("changes", {})
        need(isinstance(changes, dict), sid + " changes must be keyed by object")
        if changes:
            state = state.copy()
            for n, delta in changes.items():
                state[n] = patch(p, n, state.get(n, {}), delta)
                p.changed.add(n)
                if delta.get("owner") is None and "owner" in delta and current:
                    state[n].setdefault("room", current)
        for n, row in state.items():
            if row.get("owner") and row["owner"][1] != "mouth":
                p.hand_carries[(len(p.by_cut), *row["owner"])] = n
        p.states[sid] = state
        p.by_cut.append(state)
        if p.rooms or state:
            p.world[sid] = dict(room=current, layout=hashes.get(current), changes=changes, state=state)


def hidden(p, sid, mask):
    if sid not in p.world:
        return
    room = p.world[sid]["room"]
    state = p.states[sid]
    for n in p.home.keys() | state.keys():
        row = state.get(n, {})
        if row.get("visible") is False or (not row.get("owner")
                and row.get("room", p.home.get(n, room)) != room):
            mask.add(n)
    occupied = set(p.bindings.values())
    for n, row in state.items():
        if row.get("owner"):
            key = tuple(row["owner"])
            need(key not in occupied, sid + " occupied socket " + str(key))
            occupied.add(key)
            if key[0] in mask:
                mask.add(n)


def resolve(p, n, k, t):
    i = min(len(p.by_cut)-1, bisect_right(p.cut_ends, t))
    row = p.by_cut[i].get(n, {})
    if k == "pos" and row.get("owner"):
        host, side = row["owner"]
        return canine.mouth(p, host, t) if side == "mouth" else socket(p, host, side, t)
    return row.get(k)


def bounds(p, name, t):
    obj = p.objects[name]
    if obj["type"] == "volume":
        m = p.catalog[obj["model"]]
        half = np.array(m["size"]) * m["unit"] / 2
        offset = half - np.array(m["pivot"]) * m["unit"]
    else:
        half = np.array(p.get(name, "size", t, ZERO)) / 2
        need((half > 0).all(), name + " needs a positive box size")
        offset = np.zeros(3)
    scale = p.get(name, "scale", t, 1)
    axes = rotation(p.get(name, "rot", t, ZERO)).as_matrix()
    center = p.get(name, "pos", t, ZERO) + axes @ (offset * scale)
    return center, axes, half * scale


def gap(first, second):
    """Maximum separating-axis gap is a conservative lower bound on clearance."""
    a, u, h = first
    b, v, k = second
    edges = np.cross(u.T[:, None, :], v.T[None, :, :]).reshape(-1, 3)
    length = np.linalg.norm(edges, axis=1)
    keep = length > 1e-8
    axes = np.vstack((u.T, v.T, edges[keep] / length[keep, None]))
    return float(np.max(abs(axes @ (a-b)) - abs(axes @ u) @ h - abs(axes @ v) @ k))


def check(p):
    """Check oriented bounds at each carried output frame."""
    need(isinstance(p.obstacles, list) and all(isinstance(k, str) and k in p.objects
         and p.objects[k]["type"] in ("box", "volume") and k not in p.breaks
         for k in p.obstacles), "obstacles must name intact boxes or volumes")
    for sid, a, b, *_ in p.shots:
        for n, row in p.states[sid].items():
            if not row.get("owner"):
                continue
            key = tuple(row["owner"])
            need(key not in p.links and key not in p.supports and key not in p.reaches,
                 sid + " competing hand control " + n)
            if n in p.hidden[sid]:
                continue
            nearby = [k for k in p.obstacles if k != n and k not in p.hidden[sid]]
            minimum = separation = math.inf
            for frame in range(a, b):
                t = frame / p.fps
                if p.get(n, "visible", t, 1) < .5:
                    continue
                item = bounds(p, n, t)
                center, axes, half = item
                bottom = center[1] - abs(axes[1]) @ half
                for obstacle in nearby:
                    if p.get(obstacle, "visible", t, 1) >= .5:
                        distance = gap(item, bounds(p, obstacle, t))
                        need(distance >= -1e-6, f"{sid} {n} intersects {obstacle} at frame {frame}")
                        separation = min(separation, distance)
                need(bottom >= -1e-6, f"{sid} {n} carried below floor at frame {frame}")
                minimum = min(minimum, bottom)
            if math.isfinite(separation):
                p.metrics[f"{sid}.{n}.obstacles"] = round(separation, 6)
            if math.isfinite(minimum):
                p.metrics[f"{sid}.{n}.floor"] = round(float(minimum), 6)
