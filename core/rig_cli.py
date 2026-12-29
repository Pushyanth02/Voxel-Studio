"""Argument definitions remain available with standard-library-only Python."""

import json
from pathlib import Path

from .store import need, path_checked


def options(sub):
    check = sub.add_parser("rig-check")
    check.add_argument("--samples", type=int, default=61)
    for name in ("pose", "preview"):
        p = sub.add_parser(name)
        is_movie = name == "preview"
        p.add_argument("--profile", default="both" if is_movie else "tall")
        p.add_argument("--motion")
        p.add_argument("--asset", type=Path)
        p.add_argument("--expect")
        p.add_argument("--clip")
        if is_movie:
            p.add_argument("--out", type=Path, required=True)
            p.add_argument("--height", type=int, default=270)
            p.add_argument("--fps", type=int, default=12)
            p.add_argument("--frames", type=int)
            p.add_argument("--budget", type=int, default=96)
            p.add_argument("--angle", type=float, default=0)
        else:
            p.add_argument("--phase", type=float, default=0)
        p.add_argument("--controls", type=Path)


def perform(a):
    import os

    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    from .rig import check, evaluate, serial

    if a.cmd == "rig-check":
        return check(a.samples)
    clip = None
    if any(v is not None for v in (a.clip, a.asset, a.expect)):
        need(a.clip and a.asset and a.expect, "supply --asset, --expect and --clip together")
        from .motion import Clip

        clip = Clip(path_checked(a.asset), a.expect, a.clip)
    controls = {}
    if a.controls:
        from .intake import data

        controls = json.loads(data(a.controls, 16384))
        need(set(controls) <= {"face", "origin", "heading", "platform", "grip"}, "invalid control")
    if a.cmd == "preview":
        from .preview import preview

        duration = clip.duration if clip else 8 if a.motion in (None, "reel") else 2
        frames = a.frames if a.frames is not None else max(1, round(duration * a.fps))
        return preview(
            a.out,
            a.motion or ("idle" if clip else "reel"),
            a.profile,
            a.angle,
            a.height,
            a.fps,
            frames,
            a.budget,
            clip,
            controls,
        )
    return serial(evaluate(a.profile, a.motion or "idle", a.phase, clip=clip, **controls))
