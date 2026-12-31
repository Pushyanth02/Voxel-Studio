"""4.3 object-led contacts, planted steps and attention. Times are global seconds."""
import math
import numpy as np

from . import performance as perf
from .acting import POSES
from .staging import SIDES, body, ease, event, fields, point
from .timeline import need


def interval(p, a, b):
    need(all(type(t) in (float, int) for t in (a, b)) and 0 <= a < b <= p.duration,
         f"invalid clip interval {a} to {b}")


def reserve(schedule, key, a, b, clip):
    slots = schedule.setdefault(key, [])
    need(all(b <= start or a >= end for start, end, _ in slots),
         f"overlapping clips for {key}")
    slots.append((a, b, clip))


def active(slots, t):
    return next((clip for a, b, clip in slots if a <= t < b), None)


def owner(p, prop, t):
    return active(p.owners.get(prop, ()), t)


def prepare(p):
    p.reaches, p.owners, p.steps, p.attention = {}, {}, {}, {}
    p.hinges = set()
    for name, pivot in p.p.get("hinges", {}).items():
        obj = p.objects[name]
        need(obj["type"] in ("box", "volume") and name not in p.bindings
             and "fracture" not in obj, name + " requires an independent hinge")
        local = point(pivot)
        rest = point(obj["pos"])
        scale = obj.get("scale", 1)
        need(type(scale) in (int, float) and scale > 0, name + " hinge needs fixed scale")
        delta = local * scale
        fixed = rest + perf.rotation(p.get(name, "rot", 0, perf.ZERO)).apply(delta)
        def hinged(t, name=name, fixed=fixed, delta=delta):
            return (fixed - perf.rotation(p.get(name, "rot", t, perf.ZERO)).apply(delta)).tolist()
        p.props[name, "pos"] = hinged
        p.hinges.add(name)
    for clip in p.p.get("interactions", []):
        fields(clip, "actor hand prop start grasp release end anchor")
        n, side, prop = clip["actor"], clip["hand"], clip["prop"]
        a, g, r, b = (clip[k] for k in ("start", "grasp", "release", "end"))
        interval(p, a, b)
        interval(p, g, r)
        event(p, n, a, "reach " + prop)
        need(a <= g < r <= b and side in SIDES, n + " invalid grip timing or side")
        key = n, side
        need(prop in p.objects and p.objects[prop]["type"] not in
             ("actor", "light", "sparks", "trail", "wave", "residue", "burst")
             and prop not in p.bindings and "fracture" not in p.objects[prop],
             prop + " needs an independent rigid prop")
        need(key not in p.supports and key not in p.grips and key not in p.links
             and p.falls.get(n, {}).get("brace") != side, n + "." + side + " already reserved")
        point(clip.get("anchor", [0, 0, 0]))
        reserve(p.reaches, key, a, b, clip)
        reserve(p.owners, prop, g, r, key)
        event(p, n, g, "grasp " + prop)
        if r < p.duration:
            event(p, n, r, "release " + prop)

    for clip in p.p.get("steps", []):
        fields(clip, "actor foot start end to lift")
        n, side, a, b = (clip[k] for k in ("actor", "foot", "start", "end"))
        interval(p, a, b)
        event(p, n, a, "lift " + side)
        actor = p.objects[n]
        need(side in SIDES and not {"step","locomotion","sit","kneel"} & actor.keys()
             and n not in p.falls, n + " planted steps need a standing rig without automatic gait")
        angles = point(actor.get("rot", [0, 0, 0]))
        scale = actor.get("scale", 1)
        need(angles[0] == angles[2] == 0 and type(scale) in (int,float) and scale > 0,
             n + " steps require constant scale and upright fixed yaw")
        if n not in p.steps:
            origin = p.get(n, "pos", 0, perf.ZERO)
            size = scale * perf.SIZES[actor["rig"]]
            rot = perf.rotation(angles)
            feet = {s: [(0, 0, origin + rot.apply([sign*.123*size, 0, 0]), 0)]
                    for sign, s in zip((-1, 1), SIDES)}
            p.steps[n] = feet, rot, size
        feet = p.steps[n][0]
        lift = clip.get("lift", .085)
        need(type(lift) in (int,float) and 0 < lift <= .25, n + " invalid step lift")
        need(a >= max(track[-1][1] for track in feet.values()), n + " steps overlap or out of order")
        feet[side].append((a, b, point(clip["to"]), lift))
        if b < p.duration:
            event(p, n, b, "plant " + side)
            if p.p.get("autoSteps") and p.get(n, "visible", b, 1) >= .5:
                p.p.setdefault("sounds", []).append(dict(type="step", at=b, gain=.78))

    for clip in p.p.get("attention", []):
        fields(clip, "actor target start end offset blend reaction strength")
        n, target, a, b = (clip[k] for k in ("actor", "target", "start", "end"))
        interval(p, a, b)
        event(p, n, a, "look at " + target)
        need(n != target and target in p.objects, n + " invalid attention target")
        point(clip.get("offset", [0, 0, 0]))
        strength, blend = clip.get("strength", 1), clip.get("blend", min(.16, (b-a)/2))
        need(type(strength) in (int,float) and 0 <= strength <= 1
             and type(blend) in (int,float) and 0 <= 2*blend <= b-a+1e-8
             and clip.get("reaction", "neutral") in POSES, n + " bad attention settings")
        reserve(p.attention, n, a, b, clip)
    for n, slots in p.attention.items():
        for k in ("brows", "shock", "arch", "closed", "mood", "tilt", "pitch"):
            if k in p.objects[n] or not any(k in POSES[c.get("reaction","neutral")] for _,_,c in slots):
                continue
            # Explicit keyframes win. A listening beat temporarily layers over acting.
            base = p.props.get((n, k), lambda t: [0])
            def layer(t, key=k, slots=slots, base=base):
                v = base(t)[0]
                clip = active(slots, t)
                if clip is None:
                    return [v]
                value = POSES[clip.get("reaction", "neutral")].get(key, v)
                return [v + (value - v) * weight(clip, t, .4)]
            p.props[n,k] = layer


def weight(c, t, delay=0):
    a, b = c["start"], c["end"]
    blend = c.get("blend", min(.16, (b-a)/2))
    amount = 1 if not blend else min(ease(((t-a)/blend-delay)/(1-delay)), ease((b-t)/blend))
    return amount * c.get("strength", 1)


def target(p, clip, t):
    prop = clip["prop"]
    pos = p.get(prop, "pos", t, perf.ZERO)
    rotation = perf.rotation(p.get(prop, "rot", t, perf.ZERO))
    return pos + rotation.apply(clip.get("anchor", perf.ZERO)) * p.get(prop, "scale", t, 1)


def wrist(p, clip, t, base):
    a, g, r, b = (clip[k] for k in ("start", "grasp", "release", "end"))
    if t < g:
        amount = ease((t-a)/(g-a))
    elif t >= r:
        amount = ease((b-t)/(b-r))
    else:
        amount = 1
        need(p.get(clip["prop"], "visible", t, 1) >= .5, clip["prop"] + " hidden during grip")
    # Follow the current handle during approach. Withdraw from the release
    # position so the outgoing hand does not chase a departing prop.
    return base * (1-amount) + target(p, clip, min(r,t)) * amount


def foot(track, t):
    pos = track[0][2]
    for a, b, landing, lift in track[1:]:
        if t <= a:
            break
        if t < b:
            u = (t-a)/(b-a)
            return pos + (landing-pos)*ease(u) + [0, lift*math.sin(math.pi*u)**2, 0]
        pos = landing
    return pos


def ankles(p, n, t):
    feet, rot, size = p.steps[n]
    origin = p.get(n, "pos", t, perf.ZERO)
    for i, side in zip((-1, 1), SIDES):
        ankle = rot.inv().apply(foot(feet[side], t) - origin) / size + [0, .114, 0]
        d = np.linalg.norm(ankle - [.123*i, .495, 0])
        need(.02 < d <= .48 and ankle[1] < .495, f"{n} unreachable foot plant at {t:.4f}s")
        yield from ankle


def targets(p, n, t):
    c = active(p.attention.get(n, ()), t)
    flags = int(n in p.steps) + 2 * int(c is not None)
    if not flags:
        return []
    out = [flags]
    if flags & 1:
        out.extend(ankles(p, n, t))
    if c:
        name = c["target"]
        offset = np.array(c.get("offset", perf.ZERO))
        if p.objects[name]["type"] == "actor":
            focus = body(p, name, t, [0, 1.27, .26]) + offset
        elif name in p.dogs:
            from .canine import mouth
            focus = mouth(p, name, t) + offset
        else:
            focus = p.get(name, "pos", t, perf.ZERO) + offset
        out.extend([*focus, weight(c,t)])
    return out


def check(p):
    for prop, slots in p.owners.items():
        for a, b, (n, side) in slots:
            # Include exact grabs even between frames and evaluate the last
            # instant of ownership separately from the next holder.
            times = [a, math.nextafter(b,a)]
            times.extend(i/60 for i in range(math.ceil(60*a), math.ceil(60*b)) if a <= i/60 < b)
            peak = 0
            for t in times:
                need(p.get(n, "visible", t, 1) >= .5, n + " hidden during grip")
                palm = perf.socket(p, n, side, t)
                shoulder = body(p, n, t, [.309 if side=="right" else -.309,.925,.005])
                scale = perf.SIZES[p.objects[n]["rig"]] * p.get(n,"scale",t,1)
                reach = float(np.linalg.norm(shoulder-palm)/scale)
                need(.01 < reach <= .4858, f"{n}.{side} unreachable grip on {prop} at {t:.4f}s")
                peak = max(peak, reach)
            p.metrics[f"{n}.{side}.{prop}@{a}"] = round(peak, 6)
