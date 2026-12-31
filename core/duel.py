"""Shot-local contact schedule shared by posing, camera, particles and Foley."""

import math
from .store import need

# Impact height in metres, strength and signed horizontal offset.
MOVES = {
    "cross": (1.647, 0.8, 0.0),
    "high": (1.793, 1.0, 0.045),
    "low": (1.335, 0.66, -0.09),
}


def validate(s, cast):
    beats = s["duel"]
    need(type(beats) == list and 1 <= len(beats) <= 24, "duel requires 1–24 beats")
    last = -50
    for b in beats:
        need(
            isinstance(b, dict)
            and set(b) == {"frame", "move"}
            and isinstance(b["move"], str)
            and b["move"] in MOVES,
            "unknown beat",
        )
        t = b["frame"]
        need(
            type(t) == int and 20 <= t <= s["frames"] - 31 and t - last >= 51,
            "allow 20 approach frames, 30 recovery frames and 51 frames between contacts",
        )
        last = t
    actors = s["actors"]
    need(
        len(actors) == 2 and s.get("camera", "wide") in ("wide", "orbit"),
        "duels require two actors and a wide or orbit view",
    )
    for entry, profile in zip(actors, ("tall", "field")):
        c = cast[entry["id"]]
        need(
            set(entry) == {"id"}
            and c.get("profile", "tall") == profile
            and c.get("scale", 1) == 1,
            "use tall then field, scale 1, only id in duel actor entries",
        )


def at(beats, i):
    # The recovery window is longer than anticipation.
    b = min(beats, key=lambda b: abs(i - b["frame"] - 5))
    age = i - b["frame"]
    y, power, x = MOVES[b["move"]]
    return age, (x, y, 0.0), power


def poses(beats, i):
    from .fight import performance, blade, nearest, THICK
    from .rig import N

    age, point, power = at(beats, i)
    f = 140 + min(50, max(0, age + 20))
    pair = [
        performance(f, r, "block", exchange=(point, power)) for r in ("guard", "scout")
    ]
    tips = [blade(p) for p in pair]
    u, v = nearest(*tips)
    gap = N(u - v) - THICK
    need(gap >= -1e-6, "blade penetration")
    if 0 <= age < 3:
        need(abs(gap) < 1e-6 and N((u + v) / 2 - point) < 0.001, "duel contact drift")
    else:
        need(gap > 1e-7, "unexpected contact")
    return pair


def shake(beats, i):
    age, _, power = at(beats, i)
    if not 0 <= age < 13:
        return 0.0
    return power * 0.042 * math.cos(age * 1.72) * math.exp(-age * 0.32)


def mix(s, voice):
    import numpy as np
    from .foley import hit, filter_noise
    from .speech import STEP

    samples = np.frombuffer(voice, dtype="<i2").astype(float) / 32768
    fx = np.zeros(len(samples))
    rng = np.random.default_rng(748)
    strike = hit()
    for b in s["duel"]:
        j = b["frame"] * STEP
        _, gain, _ = MOVES[b["move"]]
        n = min(len(strike), len(fx) - j)
        fx[j : j + n] += gain * strike[:n] * 0.69
        u = np.linspace(0, 1, 9 * STEP)
        air = filter_noise(rng, len(u), 180, 2100) * np.sin(math.pi * u) ** 2
        fx[j - len(u) : j] += gain * 0.052 * air
        t = np.arange(5 * STEP) / 48000
        fx[j : j + len(t)] += (
            gain * 0.23 * np.sin(2 * math.pi * t * (121 - 224 * t)) * np.exp(-25 * t)
        )
    fx[-STEP * 3 :] *= np.linspace(1, 0, STEP * 3)
    out = samples + np.tanh(fx) * (0.88 - np.minimum(0.85, abs(samples)))
    return np.rint(np.clip(out, -1, 0.99996) * 32767).astype("<i2").tobytes()
