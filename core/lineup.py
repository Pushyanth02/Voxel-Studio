"""Studio cards use the exact block geometry and pivots used by the pilot."""

import math
import subprocess as sp

from .store import (
    LEGACY,
    digest,
    file_hash,
    guard,
    mkdir,
    need,
    path_checked,
    publish,
    stable,
)

# Wardrobe, rig, floor x and z, body yaw, head yaw, head roll and leg splay.
CAST = (
    ("denim", "tall", -4.12, 1.37, 0.26, -0.44, 0.045, 0.055),
    ("plum", "field", -3.25, 0.87, 0.11, 0.13, -0.046, 0.215),
    ("honey", "tall", -2.22, -0.24, 0.27, -0.6, 0.080, 0.024),
    ("lagoon", "tall", -1.075, -0.39, -0.21, 0.50, -0.02, 0.014),
    ("fern", "field", 0.02, 0.16, 0.16, -0.65, -0.063, 0.037),
    ("poppy", "tall", 1.16, -0.35, -0.21, 0.57, 0.058, 0.015),
    ("frost", "field", 2.18, 0.52, 0.17, 0.17, -0.103, 0.172),
    ("amber", "field", 3.19, 0.88, -0.22, 0.63, -0.093, 0.039),
    ("grove", "tall", 4.19, 1.21, 0.06, -0.42, -0.018, 0.156),
)


def packet(number=0, t=0, look=None, profile="tall", spin=0, motion="idle"):
    from scipy.spatial.transform import Rotation

    from .parts import Boxes, actor
    from .rig import Y, Z, evaluate, yaw

    scene = Boxes()
    rows = CAST if look is None else ((look, profile, 0, 0, spin, 0, 0, 0),)
    for i, (costume, name, x, z, heading, turn, roll, splay) in enumerate(rows):
        if motion == "step":
            x, z = -0.41 * math.sin(heading), -0.41 * math.cos(heading)
        pose = evaluate(name, motion, t, origin=(x, 0, z), heading=heading, style="block")
        if look is None:
            # Offset pivots for the staged still, keeping facial anchors local.
            j, f = pose["joints"], pose["frames"]
            r = yaw(heading + turn) @ Rotation.from_rotvec(Z * roll).as_matrix()
            for key in ("head", "eye.r", "eye.l", "mouth"):
                j[key] = j["neck"] + r @ f["head"].T @ (j[key] - j["neck"])
            f["head"] = r
            for k, side in [(-1, ".r"), (1, ".l")]:
                pivot = j["hip" + side]
                tilt = Rotation.from_rotvec(f["feet"][:, 2] * k * splay).as_matrix()
                for key in ("knee", "ankle", "toe"):
                    j[key + side] = pivot + tilt @ (j[key + side] - pivot)
                pivot = j["shoulder" + side]
                tilt = Rotation.from_rotvec(
                    f["chest"][:, 2] * k * (0.02 + 0.012 * (i % 3))
                ).as_matrix()
                for key in ("elbow", "wrist", "palm"):
                    j[key + side] = pivot + tilt @ (j[key + side] - pivot)
            lift = min(j["toe.l"][1], j["toe.r"][1])
            for key in j:
                j[key] = j[key] - lift * Y
        start = len(scene.items)
        actor(scene, pose, costume)
        # In the group portrait fit both arm widths to the same nominal height.
        if look is None and name == "field":
            root = pose["joints"]["pelvis"] * 0
            root[0], root[2] = x, z
            factor = 1.075
            for n in range(start, len(scene.items)):
                pos, size, c, frame, g = scene.items[n]
                scene.items[n] = (
                    root + (pos - root) * factor,
                    tuple(v * factor for v in size),
                    c,
                    frame,
                    g,
                )
    if look is None:
        camera = (0, 1.90, 12, 0, 0.90, 0, 6.43)
    else:
        camera = (
            0,
            1.35,
            5.75,
            0,
            1.09 if motion == "block" else 0.94,
            0,
            2.98 if motion == "block" else 2.36,
        )
    return (
        "-6 -.46 .72 .64 1 1 1 .6 .6 .6 1 1 1 140 210 244 191 226 255 0 0\n"
        + " ".join(map(str, [number, t, 6, *camera, 0, 1, len(scene.items)]))
        + "\n"
        + scene.packet()
    )


HEADER = "-4 0\n-4 0\n"


def render(args):
    import io

    from PIL import Image

    from .block import LOOKS
    from .native import pin
    from .picture import build, plan
    from .speech import read

    need(args.look is None or args.look in LOOKS, "unknown look")
    root = path_checked(args.out)
    need(not root.is_relative_to(LEGACY) and args.budget >= 0, "invalid output or budget")
    spec = plan("landscape", args.edge, "film", args.memory_mb)
    env, _ = pin(legacy_worker=False)
    worker = build(env)
    data = (HEADER + packet(look=args.look, profile=args.profile)).encode()
    w, h = spec["width"], spec["height"]
    config = dict(
        schema="voxel.lineup/1",
        width=w,
        height=h,
        worker=file_hash(worker),
        environment=env,
        packet=digest(data),
        looks=[args.look] if args.look else [c[0] for c in CAST],
        profiles=[args.profile] if args.look else [c[1] for c in CAST],
    )
    key = digest(stable(config))
    mkdir(root)
    png = path_checked(root / (key + ".png"))
    receipt = path_checked(root / (key + ".json"))
    result = dict(
        image=str(png),
        receipt=str(receipt),
        looks=config["looks"],
        profiles=config["profiles"],
        available=list(LOOKS),
        style="block",
    )
    with guard(root):
        if receipt.exists():
            saved = read(receipt)
            need(saved["config"] == config and file_hash(png) == saved["sha256"], "damaged lineup")
            return dict(result, cached=True, rendered_frames=0)
        need(args.budget >= 1, "lineup needs one frame")
        raw = sp.check_output(
            [worker, str(w), str(h), "2", str(spec["lanes"])], input=data, timeout=60
        )
        need(len(raw) == w * h * 3, "incomplete studio render")
        buf = io.BytesIO()
        Image.frombytes("RGB", (w, h), raw).save(buf, format="PNG")
        data = buf.getvalue()
        if png.exists():
            need(file_hash(png) == digest(data), "conflicting lineup file")
        else:
            publish(png, data)
        publish(receipt, stable(dict(config=config, sha256=digest(data))))
    return dict(result, cached=False, rendered_frames=1)
