"""Marker-aware acting layers. A hand-authored channel always wins."""
from bisect import bisect_right
from .timeline import need

POSES = {
    "neutral": {},
    "curious": dict(arch=.86, gaze=.58, pitch=-.09, tilt=.13, lean=.055, mood=.28),
    "doubt": dict(arch=-.93, gaze=-.72, closed=.31, tilt=-.12, mood=-.26, lean=-.04),
    "alarm": dict(shock=1, brows=.042, mood=-.68, pitch=-.14, lean=-.10),
    "grief": dict(mood=-.95, brows=.016, closed=.38, pitch=.21, tilt=.07, lean=.08),
    "hope": dict(mood=.48, brows=.031, shock=.32, pitch=-.12, tilt=-.06, lean=.045),
    "relief": dict(mood=.69, closed=.23, pitch=.055, tilt=.105, lean=-.055),
    "resolve": dict(mood=-.24, brows=-.018, pitch=.09, closed=.12, lean=.09),
    "delight": dict(mood=.72, shock=.48, brows=.036, tilt=-.12, pitch=-.065, lean=.07),
    "deadpan": dict(closed=.32, gaze=.83, arch=.48, pitch=.06, tilt=.035),
}
# The eyes move first. The head and torso settle later.
DELAY = {"mood": .12, "pitch": .22, "tilt": .28, "lean": .36}


def channel(times, blends, targets, delay):
    def value(t):
        i = bisect_right(times, t) - 1
        if i < 0:
            return [0.]
        if not blends[i] or t >= times[i] + blends[i]:
            return [targets[i]]
        u = max(0., ((t - times[i]) / blends[i] - delay) / (1 - delay))
        prev = targets[i - 1] if i else 0.
        return [prev + (targets[i] - prev) * u * u * (3 - 2 * u)]
    return value


def reactions(p):
    """An optional temporary pose after a timed pause. Authored tracks win."""
    windows = {}
    p.reactions = []
    for cue in p.p.get("reactions", []):
        need(isinstance(cue, dict) and not set(cue) - {"actor","pose","at","delay","hold","blend"},
             "invalid reaction fields")
        name, pose = cue.get("actor"), cue.get("pose")
        need(name in p.objects and p.objects[name]["type"] == "actor" and pose in POSES
             and pose != "neutral", "missing reaction actor or pose")
        at, delay, hold, blend = (cue.get(k, v) for k,v in
            (("at",None),("delay",.18),("hold",.42),("blend",.12)))
        need(all(type(v) in (float,int) and v >= 0 for v in (at,delay,hold,blend))
             and hold > 0 and blend > 0, name + " invalid reaction timing")
        a = at + delay
        b = a + 2*blend + hold
        slots = windows.setdefault(name,[])
        need(b <= p.duration + 1e-8 and all(b <= lo or a >= hi for lo,hi in slots),
             name + " overlapping or out of range reaction")
        slots.append((a,b))
        p.reactions.append(dict(actor=name, pose=pose, start=a, hold=a+blend, end=b))
        for k,target in POSES[pose].items():
            if k in p.objects[name]:
                continue
            base = p.props.get((name,k),lambda t:[0.])
            def value(t, a=a, b=b, blend=blend, target=target, base=base):
                if t <= a or t >= b:
                    return base(t)
                w = min(1., (t-a)/blend, (b-t)/blend)
                return [base(t)[0]*(1-w*w*(3-2*w)) + target*w*w*(3-2*w)]
            p.props[name,k] = value


def prepare(p):
    for name, obj in p.objects.items():
        if "acting" not in obj:
            continue
        events = obj["acting"]
        need(isinstance(events, list) and events, name + " needs acting cues")
        times, blends, poses = [], [], []
        for cue in events:
            need(isinstance(cue, dict) and not set(cue) - {"at", "pose", "blend", "strength"}
                 and cue.get("pose") in POSES, name + " invalid acting cue")
            t = cue["at"]
            blend, strength = cue.get("blend", .32), cue.get("strength", 1)
            need(all(type(v) in (int, float) for v in (t, blend, strength))
                 and 0 <= t < p.duration and 0 <= blend <= p.duration - t + 1e-8
                 and 0 <= strength <= 1 and (not times or
                 (t > times[-1] and t >= times[-1] + blends[-1] - 1e-8)),
                 name + " acting times must be ordered without overlapping blends, strength 0..1")
            times.append(t)
            blends.append(blend)
            poses.append({k: v * strength for k, v in POSES[cue["pose"]].items()})
        for k in sorted(set().union(*poses)):
            if (name, k) not in p.props:
                targets = [pose.get(k, 0.) for pose in poses]
                p.props[name, k] = channel(times, blends, targets, DELAY.get(k, 0.))
