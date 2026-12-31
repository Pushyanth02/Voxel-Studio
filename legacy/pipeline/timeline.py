"""Pure scene compiler. Authoring uses seconds. All outputs use integer frame indices."""

from bisect import bisect_right
from pathlib import Path
import json, math, re, wave
import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.signal import resample_poly
from functools import lru_cache

SETS = "dungeon forge guild home vault custom".split()
RIGS = "nico felix lucy elder daren emperor extra guard mother archer priest".split()
KINDS = "actor hammer anvil blade box light fire sword bottle ingot sparks knight seal crystal brazier bell woodsword infernal dagger frostbow book dragon statue monster volume burst wave trail residue _actor_ext woodaxe woodlog _pose arrow _pose41 _pose43 dog activity water".split()
FACE = "yaw pitch tilt mood talk closed tear step lean gaze brows round pack".split()
EXT_FACE = "shock arch damage".split()
FIELDS = {
    "activity": ["size","style","count","speed","color","density"],
    "water": ["size","grid","speed","color","amplitude","at"],
    "dog": ["coat", "bib", "collar", "earColor", "gait", "wag", "perk", "blink", "yaw", "pitch", "tilt"],
    "volume": ["model", "fracture", "impulse", "floor", "material"],
    "actor": FACE
    + EXT_FACE
    + [
        "wear",
        "stridePhase",
        "acting",
        "kneel",
        "twist",
        "locomotion",
        "sit",
        "left",
        "right",
        "leftLocal",
        "rightLocal",
        "shirt",
        "hair",
        "skin",
        "rig",
    ],
    "blade": ["bend"],
    "light": ["color", "radius", "gain"],
    "box": ["size", "color", "glow"],
    "sparks": ["color", "at", "life"],
    "burst": ["color", "at", "life"],
    "wave": ["color", "at", "life"],
    "trail": ["color", "target", "start", "end", "width", "tip"],
    "residue": ["color", "at", "life", "style"],
    "sword": ["power"],
    "bottle": ["full"],
    "seal": ["open"],
    "knight": ["knee", "pitch", "yaw", "power", "angle"],
    "crystal": ["color", "glow"],
    "bell": ["glow"],
    "woodsword": ["wear"],
    "infernal": ["power"],
    "dagger": ["power"],
    "frostbow": ["power", "draw", "loaded"],
    "woodaxe": [],
    "arrow": ["power"],
    "woodlog": ["split"],
    "book": ["open"],
    "dragon": ["flap"],
    "statue": ["glow"],
    "monster": ["power"],
}


def need(test, reason):
    if not test:
        raise ValueError(reason)


def read(path):
    return json.loads(Path(path).read_text(encoding="utf8"))


def label(s):
    need(
        isinstance(s, str) and re.fullmatch("[A-Za-z][A-Za-z0-9_-]{0,63}", s),
        "unsafe or invalid id " + str(s),
    )
    return s


def color(s):
    if s is None:
        return -1
    need(re.fullmatch("#[0-9a-fA-F]{6}", s), "expected #RRGGBB")
    return int(s[1:], 16)


def require_state(state, expected, n):
    for k, v in expected.items():
        need(k in state and state[k] == v, f"{n}: need {k}={v!r}, got {state.get(k, 'missing')!r}")


def curve(value, width, duration):
    a = np.asarray(value, dtype=float)
    need(np.isfinite(a).all(), "non-finite control point")
    if a.ndim < 2:
        need(a.size == width, f"expected {width} values in {value}")
        return lambda t: a.reshape(-1).tolist()
    need(
        a.ndim == 2
        and a.shape[1] == width + 1
        and len(a) >= 2
        and (np.diff(a[:, 0]) > 0).all()
        and a[0, 0] >= 0
        and a[-1, 0] <= duration + 1e-6,
        "bad keyframes " + str(value),
    )
    f = PchipInterpolator(a[:, 0], a[:, 1:])
    return lambda t: f(min(a[-1, 0], max(a[0, 0], t))).tolist()


def audio(path):
    with wave.open(str(path), "rb") as f:
        need(f.getnchannels() == 1 and f.getsampwidth() == 2, f"{path} needs mono PCM16")
        x = np.frombuffer(f.readframes(f.getnframes()), "<i2").astype(np.float32) / 32768
        sr = f.getframerate()
    need(len(x) > 0 and np.max(abs(x)) > 0.001, f"{path} empty/silent")
    return resample_poly(x, 48000 // math.gcd(sr, 48000), sr // math.gcd(sr, 48000))


def performance(root, lines, entry):
    key = label(entry["line"])
    speaker, voice, speed1, speed2, words, direction = lines[key]
    take = int(entry["take"])
    path = root / "takes" / f"{key}{take}.wav"
    x = audio(path)
    from .speech import timing
    dry_samples = len(x)
    dry_seconds = dry_samples / 48000
    # Optional cut at a phrase boundary, measured in seconds in the dry recording.
    if "pause" in entry:
        pos, seconds = entry["pause"]
        i = round(pos * 48000)
        need(240 < i < len(x) - 240 and 0 <= seconds <= 3, key + " invalid pause")
        x[i - 240 : i] *= np.linspace(1, 0, 240)
        x[i : i + 240] *= np.linspace(0, 1, 240)
        x = np.concatenate((x[:i], np.zeros(round(seconds * 48000)), x[i:]))
    start = round(entry["at"] * 48000)
    mouth = root / "takes" / f"{key}{take}.json"
    data = read(mouth) if mouth.exists() else {}
    if "audio_sha256" in data:
        from .jobs import digest

        need(
            data["audio_sha256"] == digest(path), key + " stale visemes, realign the new recording"
        )
    aligned = "phonemes" in data
    if aligned:
        from .phonemes import convert
        cues = convert(data, key, dry_seconds)
    else:
        cues = data.get("mouthCues", [])
    shapes = {
        "A": (0, 0),
        "B": (0.27, 0),
        "C": (0.52, 0.08),
        "D": (1, 0),
        "E": (0.59, 0.65),
        "F": (0.32, 1),
        "G": (0.18, 0),
        "H": (0.57, 0.17),
        "X": (0, 0),
    }

    last = 0
    for cue in cues:
        need(
            cue["value"] in shapes
            and last
            <= cue["start"]
            < cue["end"]
            <= len(x) / 48000 - entry.get("pause", [0, 0])[1] + 0.02,
            key + " invalid visemes",
        )
        last = cue["end"]

    starts = [v["start"] for v in cues]

    def shape(t):
        n = round(t * 48000) - start
        if n < 0 or n >= len(x):
            return (0.0, 0.0)
        if entry.get("offscreen", False):
            return (0.0, 0.0)
        if cues:
            if "pause" in entry and n >= i:
                if n < i + round(seconds * 48000):
                    return (0.0, 0.0)
                n -= round(seconds * 48000)
            idx = bisect_right(starts, n / 48000) - 1
            if idx >= 0 and n / 48000 < cues[idx]["end"]:
                return shapes[cues[idx]["value"]]
            return (0.0, 0.0)
        seg = x[max(0, n - 1200) : n + 1200]
        if len(seg) < 2:
            return (0.0, 0.0)
        rms = np.sqrt(np.mean(seg * seg))
        b = np.mean(abs(np.diff(seg)))
        return min(0.95, float(rms * 7)), float(np.clip(0.78 - 3 * b / (rms + 0.003), 0, 0.7))

    return dict(
        key=key,
        actor=speaker,
        start=start,
        end=start + len(x),
        words=words,
        direction=direction,
        voice=voice,
        take=take,
        x=x,
        gain=entry.get("gain", 1),
        shape=shape,
        **timing(path, words, entry, start, dry_samples),
        mode=("offscreen" if entry.get("offscreen", False) else "phonemes" if aligned
              else "visemes" if cues else "estimated"),
    )


class Project:
    def __init__(self, path, fps, *, aspect=None):
        self.root = Path(path).resolve()
        self.p = read(self.root / "project.json")
        p = self.p
        self.framing = {}
        if aspect is not None:
            from .format import reframe
            self.framing = reframe(p, aspect)
        need(p["version"] == 2 and fps in [12, 24, 30, 60], "schema v2 and supported fps required")
        self.id = label(p["id"])
        need(
            p.get("delivery", "compact") in ("compact", "final"),
            "delivery must be compact or final",
        )
        self.fps = fps
        from .format import dimensions, sampling, shutter, bitrate

        width, height = dimensions(self, 720)
        self.inverse_aspect = height / width
        sampling(self, 720)
        from . import assets, director

        need(
            type(p.get("seed", 0)) == int and p.get("seed", 0) >= 0,
            "seed must be a nonnegative integer",
        )
        from . import continuity, acting, world
        world.expand(self)
        continuity.coverage(p)
        from . import speech
        speech.prepare(self)
        director.lock(self)
        self.models, self.catalog = assets.catalog(self.root, p)
        self.model_ids = {key: i for i, key in enumerate(self.models)}
        self.duration = p["shots"][-1]["end"]
        self.frames = round(self.duration * fps)
        need(self.frames > 0, "empty timeline")
        need(0 <= p.get("fadeOut", 0.2) <= self.duration, "invalid fade")
        need(0 < self.duration <= 3600, "duration out of range")
        bitrate(self, 720)
        shutter(self, {}, 720)
        state = p["initial"].copy()
        start = 0
        seen = set()
        self.shots = []
        self.flags = []
        for shot in p["shots"]:
            shutter(self, shot, 720)
            sid = label(shot["id"])
            need(type(shot.get("plannedHold", False)) is bool, sid + " plannedHold needs a boolean")
            end = round(shot["end"] * fps)
            need(sid not in seen and end > start, sid + " duplicate or empty")
            seen.add(sid)
            for k in ["cause", "action", "reaction"]:
                need(shot[k].strip(), sid + " missing " + k)
            require_state(state, shot["requires"], sid)
            state.update(shot["effects"])
            cam = director.camera(self, shot, start, end)
            self.shots.append((sid, start, end, cam, dict(state)))
            start = end
        require_state(state, p.get("goals", {}), "ending")
        self.props = {}
        self.objects = p["objects"]
        self.scene = SETS.index(p["set"])
        for name, spec in self.objects.items():
            label(name)
            kind = spec["type"]
            need(kind in KINDS and not kind.startswith("_"), "unknown type " + kind)
            if kind == "volume":
                need(spec["model"] in self.models, name + " missing prototype")
            if kind in ("sparks", "burst", "wave", "residue"):
                need(
                    0 <= spec["at"] < self.duration and spec["life"] > 0,
                    name + " invalid vfx timing",
                )
            if kind == "trail":
                need(
                    spec["target"] in self.objects
                    and 0 <= spec["start"] < spec["end"] <= self.duration + 0.05,
                    name + " invalid trail config",
                )
            if kind == "actor":
                need(isinstance(spec.get("wear", []), list), name + " wear requires a list")
                need(spec["rig"] in RIGS, name + " bad rig")
            for k, v in spec.items():
                need(
                    k in FIELDS.get(kind, []) + ["type", "pos", "rot", "scale", "visible"],
                    name + " unknown " + k,
                )
                if k in ("wear", "acting") and kind == "actor":
                    continue
                if k in [
                    "gait",
                    "material",
                    "grid",
                    "count",
                    "stridePhase",
                    "locomotion",
                    "type",
                    "rig",
                    "model",
                    "fracture",
                    "target",
                    "start",
                    "end",
                    "style",
                    "width",
                ]:
                    continue
                if k in ["color", "shirt", "hair", "skin", "coat", "bib", "collar", "earColor"]:
                    color(v)
                    continue
                self.props[name, k] = curve(
                    v,
                    (
                        3
                        if k
                        in (
                            "pos",
                            "rot",
                            "size",
                            "tip",
                            "left",
                            "right",
                            "leftLocal",
                            "rightLocal",
                        )
                        else 1
                    ),
                    self.duration,
                )
            for side in ["left", "right"]:
                need(
                    side not in spec or side + "Local" not in spec,
                    name + " conflicting hand targets",
                )
        self.bindings = {}
        for obj, link in p.get("attachments", {}).items():
            actor, side = link
            need(
                self.objects[actor]["type"] == "actor"
                and side in ("left", "right")
                and self.objects[obj]["type"] not in ("actor", "dog")
                and (side in self.objects[actor] or side + "Local" in self.objects[actor]),
                obj + " needs a world or local hand track",
            )
            need("pos" not in self.objects[obj], obj + " cannot override socket")
            self.bindings[obj] = (actor, side)
        from . import performance as motion

        from . import staging, clips

        world.prepare(self)
        acting.prepare(self)
        acting.reactions(self)
        continuity.visibility(self)
        from . import environment
        environment.prepare(self)
        staging.prepare(self)
        motion.prepare(self)
        if p.get("musicFile"):
            track = (self.root / p["musicFile"]).resolve()
            need(
                track.is_relative_to(self.root) and track.is_file(),
                "musicFile must exist in project",
            )
        clips.prepare(self)
        motion.launches(self)
        self.samples = self.frames * (48000 // fps)
        last = 0
        for c in self.cues:
            need((c["mode"] == "offscreen" and c["actor"] not in self.objects) or
                 self.objects.get(c["actor"], {}).get("type") == "actor", "invalid speaker")
            need(
                last <= c["start"] < c["end"] <= self.samples,
                c["key"] + " overlaps or overruns timeline",
            )
            last = c["end"]
        for event in p.get("sounds", []):
            need(
                event["type"]
                in (
                    "strike",
                    "cloth",
                    "bell",
                    "step",
                    "whoosh",
                    "impact",
                    "ui",
                    "magic",
                    "horn",
                    "wood_crack",
                    "stone_shatter",
                    "metal_clang",
                    "armor_thud",
                    "magic_burst",
                    "pathetic_ding",
                    "heartbeat",
                    "chicken_cluck",
                )
                and 0 <= event["at"] < self.duration,
                "invalid sound event",
            )
        for ov in p.get("overlays", []):
            need(
                isinstance(ov.get("title"), str)
                and ov["title"].strip()
                and 0 <= ov["start"] < ov["end"] <= self.duration + 1e-6,
                "invalid overlay timing or title",
            )
            need(
                ov.get("style", "system") in ("system", "title", "callout"),
                "invalid overlay style",
            )
            if "accent" in ov:
                color(ov["accent"])
            y = float(ov.get("y", 0.22))
            need(0.08 <= y <= 0.72, "overlay y outside 9:16 mobile safe zone (0.08..0.72)")
        for music in p.get("music", []):
            need(0 <= music[0] < self.duration and len(music) > 1, "invalid music entry")
        times = [c[0] for c in p.get("music", [])]
        need(all(b > a for a, b in zip(times, times[1:])), "music cues out of order")
        continuity.check(self)
        self.metrics = {}
        world.check(self)
        self.marked = []
        self.check_contacts()
        self.evidence = []
        clips.check(self)
        staging.check(self)
        director.check(self)
        for spec, shot in zip(p["shots"], self.shots):
            for proof in spec.get("evidence", []):
                self.prove(shot, proof)
        from . import scout
        scout.prepare(self)

    def project_point(self, shot, frame, point):
        sid, a, b, cam, _ = shot
        c = cam((frame - a) / max(1, b - a - 1))
        look = np.subtract(c[3:6], c[:3])
        focus = np.linalg.norm(look)
        need(focus > 0.001, sid + " invalid focus")
        z = look / focus
        x = np.cross(z, [0, 1, 0])
        need(np.linalg.norm(x) > 0.0001 and c[6] > 0.01, sid + " invalid camera")
        x /= np.linalg.norm(x)
        y = np.cross(z, x)
        v = point - c[:3]
        depth = v @ z
        need(depth > 0.05, sid + " evidence behind lens")
        u, w = v @ x, v @ y
        co, si = math.cos(c[7]), math.sin(c[7])
        uv = 0.5 + np.array([(u * co + w * si) * self.inverse_aspect, w * co - u * si]) * focus / (
            depth * c[6]
        )
        need(np.min(uv) > 0.02 and np.max(uv) < 0.98, sid + " evidence out of frame")
        return uv

    def prove(self, shot, proof):
        """Check a story fact against an animated channel and the camera at a real frame."""
        sid, a, b, cam, state = shot
        require_state(state, proof["fact"], sid)
        frame = round(proof["at"] * self.fps)
        need(a <= frame < b, sid + " evidence outside shot")
        t = frame / self.fps
        name = proof["object"]
        channel = proof["channel"]
        need((name, channel) in self.props, sid + " evidence channel missing")
        value = self.get(name, channel, t)
        low, high = proof["range"]
        need(
            low <= value <= high and self.get(name, "visible", t, 1) >= 0.5,
            sid + " visual evidence mismatch",
        )
        point = np.array(self.get(name, "pos", t, [0, 0, 0])) + proof.get("worldOffset", [0, 0, 0])
        uv = self.project_point(shot, frame, point)
        self.evidence.append(
            dict(
                shot=sid,
                frame=frame,
                fact=proof["fact"],
                object=name,
                channel=channel,
                value=round(value, 5),
                screen_uv=uv.round(4).tolist(),
            )
        )

    def get(self, n, k, t, default=0):
        if k == "visible" and n in self.masked:
            i = min(len(self.cut_ends) - 1, bisect_right(self.cut_ends, t))
            if self.masked[n][i]:
                return 0
        if n in self.changed and k in ("pos", "rot", "damage"):
            from .world import resolve
            value = resolve(self, n, k, t)
            if value is not None:
                return value
        if n in self.breaks and k in ("pos", "rot", "scale"):
            t = min(t, self.breaks[n])
        if k == "pos" and n in self.bindings:
            from .performance import socket

            return socket(self, *self.bindings[n], t)
        f = self.props.get((n, k))
        if f is None:
            return default
        v = f(t)
        return v[0] if len(v) == 1 else v

    def check_contacts(self):
        for x in self.p.get("contacts", []):
            n = x["tool"]
            at = x["at"]
            target = x["target"]
            need(
                n in self.bindings and self.objects[n]["type"] == "hammer",
                "contact needs an attached hammer",
            )
            need(self.objects[target]["type"] == "blade", "expected blade")
            need(0 <= at < self.duration, "bad contact time")
            pos = np.array(self.get(n, "pos", at))
            angle = self.get(n, "rot", at, [0] * 3)
            need(abs(angle[0]) + abs(angle[1]) < 1e-5, "hammer contact supports a planar swing")
            s = self.get(n, "scale", at, 1)
            r = angle[2]
            face = pos + s * np.array(
                [
                    -0.2075 * math.cos(r) - 0.36 * math.sin(r),
                    -0.2075 * math.sin(r) + 0.36 * math.cos(r),
                    0,
                ]
            )
            goal = np.array(self.get(target, "pos", at)) + [
                0,
                (0.05 + self.get(target, "bend", at)) * self.get(target, "scale", at, 1),
                0,
            ]
            need(self.get(target, "rot", at, [0] * 3) == [0, 0, 0], "blade must be level")
            self.marked.append((min(self.frames-1, round(at*self.fps)), n+"-"+target, goal))
            error = float(np.linalg.norm(face - goal))
            self.metrics[f"{n}@{at}"] = round(error, 6)
            need(error <= 0.015, f"{n} strike misses by {error:.3f} m")
            need(
                any(
                    y["type"] == "strike" and abs(y["at"] - at) <= 1 / self.fps
                    for y in self.p.get("sounds", [])
                ),
                "missing synchronized strike",
            )
        for c in self.p.get("holds", []):
            start, end = c["range"]
            need(0 <= start < end <= self.duration, "invalid hold")
            delta = [
                np.linalg.norm(
                    np.subtract(self.get(*c["a"], t), self.get(*c["b"], t)) - c["offset"]
                )
                for t in np.linspace(start, end, 2 + round((end - start) * self.fps))
            ]
            need(max(delta) < 0.015, "hand hold drift")
            self.metrics["hold_" + str(start)] = round(float(max(delta)), 6)

    def object(self, name, o, t, protect=(), model_ids=None):
        kind = o["type"]
        g = lambda k, d=0: self.get(name, k, t, d)
        if g("visible", 1) < 0.5:
            return []
        need(g("scale", 1) > 0, name + " invalid scale")
        z = [0, 0, 0]
        vals = [KINDS.index(kind), *g("pos", z), *g("rot", z), g("scale", 1)]
        if kind in ("activity","water"):
            from . import environment
            vals.extend(environment.payload(self,name,o,t))
        elif kind == "dog":
            from .canine import payload
            vals.extend(payload(self, name, o, t))
        elif kind == "arrow":
            vals.append(g("power", 1))
        elif kind == "volume":
            from .assets import seed
            from .environment import MATERIALS

            vals.extend(
                [
                    (self.model_ids if model_ids is None else model_ids)[o["model"]]
                    + 1024*MATERIALS.index(o.get("material","auto")),
                    max(0, t - self.breaks.get(name, t)),
                    g("floor"),
                    g("impulse", 2),
                    seed(self.p.get("seed", 0), name),
                ]
            )
        elif kind == "actor":
            vals.extend(
                [RIGS.index(o["rig"]), *[color(o.get(k)) for k in ("shirt", "hair", "skin")]]
            )
            from . import performance as motion

            phase, weight, support, nod, lean = motion.gait(self, name, t)
            speech = next(
                (
                    motion.speech(c, t)
                    for c in self.cues
                    if c["actor"] == name and c["start"] <= t * 48000 < c["end"]
                ),
                (0, 0),
            )
            vals.extend(
                [
                    g(k, speech[0] if k == "talk" else speech[1] if k == "round" else 0)
                    + (lean if k == "lean" else -0.8 * lean if k == "pitch" else 0)
                    for k in FACE
                ]
            )
            ext = [g(k, 0) for k in EXT_FACE]
            vals[0] = 34
            if name in self.steps or name in self.attention:
                from .clips import targets
                extra = targets(self, name, t)
                if extra:
                    vals[0] = 35
                    vals[12:12] = extra
            sit = g("sit")
            need(0 <= sit <= 1, name + " sit must be in [0,1]")
            vals.extend(
                [*ext, phase, weight, support, nod, sit, self.phase[name], int(name in protect)]
            )
            from .staging import layers

            need(
                0 <= g("kneel") <= 1 - sit and abs(g("twist")) <= 1.6,
                name + " incompatible kneel/sit or excessive twist",
            )
            vals.extend([g("kneel"), g("twist"), *layers(self, name, t)])
            for side in ("left", "right"):
                goal = motion.socket(self, name, side, t)
                vals.extend([2, *goal, *motion.grip(self, name, side, t)])
        elif kind == "box":
            need(min(g("size", z)) > 0, name + " nonpositive box")
            vals.extend([*g("size"), color(o["color"]), g("glow")])
        elif kind == "light":
            vals.extend([color(o["color"]), g("radius", 1), g("gain", 1)])
        elif kind in ("sparks", "burst", "wave"):
            q = (t - o["at"]) / o["life"]
            if not 0 <= q <= 1:
                return []
            vals.extend([color(o["color"]), q])
        elif kind == "residue":
            q = (t - o["at"]) / o["life"]
            if not 0 <= q <= 1:
                return []
            vals.extend([color(o["color"]), int(o.get("style", 0)), q])
        elif kind == "trail":
            if not (o["start"] <= t <= o["end"]):
                return []
            tgt = o["target"]
            from .performance import rotation

            if self.get(tgt, "visible", t, 1) < 0.5 or t > self.breaks.get(tgt, self.duration):
                return []

            def tip(at):
                offset = self.get(name, "tip", at, z)
                return np.array(self.get(tgt, "pos", at, z)) + rotation(
                    self.get(tgt, "rot", at, z)
                ).apply(offset) * self.get(tgt, "scale", at, 1)

            p0, p1 = tip(max(o["start"], t - 0.05)), tip(t)
            vals.extend([*p0, *p1, color(o["color"]), float(o.get("width", 0.05))])
        elif kind == "crystal":
            vals.extend([color(o["color"]), g("glow", 1)])
        elif kind == "knight":
            vals.extend([g(k, int(k == "power")) for k in FIELDS[kind]])
        elif kind in (
            "blade",
            "bottle",
            "sword",
            "seal",
            "bell",
            "woodsword",
            "infernal",
            "dagger",
            "book",
            "dragon",
            "statue",
            "monster",
            "woodlog",
        ):
            vals.append(
                g(
                    FIELDS[kind][0],
                    int(kind in ("sword", "infernal", "dagger", "book", "monster")),
                )
            )
        elif kind == "frostbow":
            need(0 <= g("draw") <= 1, name + " draw outside [0,1]")
            vals += [g("power", 1.0), g("draw", 0.0), int(g("loaded", 1) >= 0.5)]
        return vals

    def packet(self, shot, edge=270, *, legacy_environment=False):
        name, a, b, cam, _ = shot
        rows = []
        active = [(n, o) for n, o in self.objects.items() if n not in self.hidden[name]]
        if legacy_environment:
            active = [(n,dict(o,material="auto") if o["type"]=="volume" else o)
                      for n,o in active if o["type"]!="activity"]
        needed = {o["model"] for _, o in active if o["type"] == "volume"}
        model_ids = {}
        for key, model in self.models.items():
            if key not in needed:
                continue
            model_ids[key] = len(model_ids)
            rows.append(
                "-1 "
                + str(len(model))
                + " "
                + " ".join(format(x, ".9g") for run in model for x in run)
            )
        dynamic = []
        static_vols = []
        static_objs = []
        for n, o in active:
            row = self.states[name].get(n, {})
            if row.get("costume"):
                o = {**o, **self.costumes[row["costume"]]}
            is_static = (
                not row.get("owner") and
                n not in self.bindings and n not in self.hinges
                and not ({"fracture", "visible"} & o.keys())
                and all(
                    not isinstance(v, list) or not v or not isinstance(v[0], list)
                    for v in o.values()
                )
            )
            if is_static and o["type"] == "volume":
                static_vols.append(self.object(n, o, a / self.fps, model_ids=model_ids)[1:])
            elif is_static and o["type"] == "box":
                static_objs.append(self.object(n, o, a / self.fps))
            else:
                dynamic.append((n, o))
        if static_vols:
            rows.append(
                "-2 "
                + str(len(static_vols))
                + " "
                + " ".join(format(x, ".9g") for item in static_vols for x in item)
            )
        if static_objs:
            rows.append(
                "-4 "
                + str(len(static_objs))
                + " "
                + " ".join(format(x, ".9g") for item in static_objs for x in item)
            )
        from .format import shutter

        sh_meta = next(sh for sh in self.p["shots"] if sh["id"] == name)
        samples, aperture = shutter(self, sh_meta, edge)
        if samples > 1:
            rows.append(f"-5 {samples}")
        prev = None
        for k in range(a * samples, b * samples):
            i, sub = divmod(k, samples)
            x = max(a, i - sub * aperture / samples)
            t = x / self.fps
            camera = list(cam((x - a) / max(1, b - a - 1)))
            punch = sh_meta.get("punch")
            if punch:
                pat = float(punch["at"])
                pf = round(pat * self.fps)
                pin = max(1, int(punch.get("in", 3)))
                pstay = max(0, int(punch.get("stay", 8)))
                pout = max(1, int(punch.get("out", 10)))
                pzoom = max(1.0, min(1.6, float(punch.get("zoom", 1.15))))
                if pf <= i < pf + pin:
                    u = (i - pf) / pin
                    camera[6] /= 1.0 + (pzoom - 1.0) * (0.5 - 0.5 * math.cos(math.pi * u))
                elif pf + pin <= i < pf + pin + pstay:
                    camera[6] /= pzoom
                elif pf + pin + pstay <= i < pf + pin + pstay + pout:
                    u = (i - (pf + pin + pstay)) / pout
                    camera[6] /= pzoom - (pzoom - 1.0) * (0.5 - 0.5 * math.cos(math.pi * u))
            from .v261 import LOOK_CODES

            look_name = sh_meta.get("look", self.p.get("look", "base"))
            look_code = LOOK_CODES.get(look_name, 0)
            if any(lo <= t < hi for lo, hi in self.p.get("_impactWindows", [])):
                look_code = 1
            if not legacy_environment and name in self.lighting:
                rows.append("-6 "+" ".join(format(v,".9g") for v in self.lighting[name].sample(t)))
            if look_code:
                rows.append(f"-3 {look_code}")
            need(
                camera[6] > 0
                and np.linalg.norm(np.subtract(camera[:3], camera[3:6])[[0, 2]]) > 0.00001,
                name + " degenerate camera",
            )
            v = np.subtract(camera[:3], camera[3:6])
            v /= max(0.00001, np.linalg.norm(v))
            if sub == 0 and prev is not None:
                rate = math.degrees(math.acos(np.clip(v @ prev, -1, 1))) * self.fps
                if rate > 95 and name + " fast pan" not in self.flags:
                    self.flags.append(name + " fast pan")
            if sub == 0:
                prev = v
            protect = sh_meta.get("protectFaces", [])
            need(isinstance(protect, list), name + " protectFaces requires a list")
            for actor in protect:
                need(
                    actor in self.phase and self.get(actor, "visible", t, 1) >= 0.5,
                    name + " missing protected actor " + actor,
                )
            items = [self.object(n, s, t, protect, model_ids) for n, s in dynamic]
            if legacy_environment:
                # Keep the same footprint and nominal waterline in the 4.5 reference.
                from .performance import rotation
                for j,item in enumerate(items):
                    if item and item[0]==38:
                        center=item[1:4]+rotation(item[4:7]).apply([0,-item[9]*item[7]/2,0])
                        items[j]=[4,*center,*item[4:11],item[13],0]
            fade = (
                min(1, (self.frames - 1 - i) / max(1, self.fps * self.p.get("fadeOut", 0.2)))
                if self.p.get("fadeOut", 0.2) > 0
                else 1
            )
            vals = [i, t, self.scenes[name], *camera, fade, sum(bool(x) for x in items)] + [
                v for x in items for v in x
            ]
            rows.append(" ".join(format(x, ".9g") for x in vals))
        return ("\n".join(rows) + "\n").encode("ascii")
