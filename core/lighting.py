"""Resolve a compact lighting track per cut. EV affects the camera, gain affects surfaces."""

from .store import need

# Order is part of the -7 header and its -8 extension.
LIMITS = dict(
    exposure=(-3, 3),
    intensity=(0, 3),
    key=(0, 3),
    fill=(0, 3),
    rim=(0, 3),
    lamps=(0, 3),
    emission=(0, 3),
    bloom=(0, 1.5),
    threshold=(0.25, 2),
    radius=(0.25, 3),
    volume=(0, 1),
    sun_angle=(-75, 75),
    shadow_strength=(0, 1.25),
)
BASE = dict(
    exposure=0,
    intensity=1,
    key=1,
    fill=1,
    rim=1,
    lamps=1,
    emission=1,
    bloom=0.2,
    threshold=1,
    radius=1,
    volume=0,
    sun_angle=0,
    shadow_strength=1,
)
PRESETS = {
    "platform": dict(
        exposure=-0.06,
        fill=0.93,
        rim=1.15,
        lamps=1.08,
        bloom=0.43,
        threshold=0.91,
        radius=1.14,
    ),
    "vault": dict(
        exposure=-0.14,
        key=0.89,
        fill=0.99,
        rim=0.98,
        lamps=0.88,
        emission=0.95,
        bloom=0.36,
        threshold=0.96,
        radius=0.87,
    ),
    "garden": dict(
        exposure=-0.16,
        intensity=0.96,
        key=0.93,
        fill=0.97,
        rim=0.9,
        lamps=0.64,
        emission=0.92,
        bloom=0.28,
        threshold=1.04,
        radius=0.95,
    ),
}


def check(track):
    need(
        isinstance(track, dict) and set(track) <= set(LIMITS),
        "unknown lighting control",
    )
    for k, v in track.items():
        lo, hi = LIMITS[k]
        values = v if isinstance(v, list) else [v, v]
        need(
            len(values) == 2
            and all(type(x) in (int, float) and lo <= x <= hi for x in values),
            f"lighting {k} needs a value or endpoint pair within [{lo}, {hi}]",
        )


def resolve(place, shot):
    return {
        **BASE,
        **PRESETS[place["set"]],
        **place.get("lighting", {}),
        **shot.get("lighting", {}),
    }


def packet(track, t):
    u = t * t * (3 - 2 * t)

    def at(v):
        return v[0] + u * (v[1] - v[0]) if isinstance(v, list) else v

    values = [at(track.get(k, BASE[k])) for k in LIMITS]
    extended = values[-3:] != [0, 0, 1]
    return (
        ("-8 " if extended else "-7 ")
        + " ".join(format(v, ".7g") for v in (values if extended else values[:-3]))
        + " "
    )
