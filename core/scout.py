"""Render only selected pilot samples. Never start an encoder or build a mix."""

import os
import subprocess as sp
import tempfile
from pathlib import Path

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
    sync_dir,
)


def render(args, shots):
    from PIL import Image
    from .acting import acting, compile_tracks
    from .detail import architecture
    from .direction import packet, stage
    from .native import pin
    from .parts import station
    from .picture import build, plan
    from .speech import load, prepare, read

    root = path_checked(args.out)
    need(not root.is_relative_to(LEGACY) and args.budget >= 0, "check budget and output folder")
    profile = plan(args.aspect, args.edge, args.quality, args.memory_mb)
    detailed = profile["mode"] != "classic"

    def sampler(i):
        return stage(i, args.style)

    if args.script:
        lines, _ = prepare(args.script, load(args.script))
        sampler = acting(sampler, compile_tracks(lines)["faces"])
    w, h = profile["width"], profile["height"]
    scene = station(2.65, midnight=True) + architecture() if detailed else station(2.98)
    inputs = (
        scene
        + "".join(packet(i, args.aspect, "main", sampler, detailed, args.looks) for i in shots)
    ).encode()
    env, worker = pin(legacy_worker=not detailed)
    if detailed:
        worker = build(env)
    cfg = dict(
        schema="voxel.scout/1",
        style=args.style,
        width=w,
        height=h,
        aspect=args.aspect,
        quality=profile["mode"],
        worker=file_hash(worker),
        environment=env,
        packets=digest(inputs),
        frames=list(shots),
        source=file_hash(Path(__file__)),
    )
    folder = path_checked(root / digest(stable(cfg)))
    names = ["sheet.png"] + [f"{i:03d}.png" for i in shots]
    result = dict(
        sheet=str(folder / "sheet.png"),
        receipt=str(folder / "receipt.json"),
        frames=list(shots),
        picture=dict(profile, style=args.style, looks=args.looks),
    )
    with guard(root):
        if folder.exists():
            record = read(folder / "receipt.json")
            need(stable(record["config"]) == stable(cfg), "damaged scout receipt")
            for name in names:
                need(
                    file_hash(path_checked(folder / name)) == record["hashes"][name],
                    "damaged " + name,
                )
            return dict(**result, cached=True, rendered_frames=0)
        need(args.budget >= len(shots), "insufficient scout frame budget")
        cmd = (
            [worker, str(w), str(h), str(int(profile["coverage"] ** 0.5)), str(profile["lanes"])]
            if detailed
            else [worker, str(w), "render", str(h)]
        )
        with tempfile.TemporaryDirectory(dir=root) as tmp:
            target = Path(tmp) / "stage"
            mkdir(target)
            # Keep only the current full-size frame and the small contact sheet in RAM.
            with tempfile.TemporaryFile(dir=tmp) as stream:
                stream.write(inputs)
                stream.seek(0)
                with sp.Popen(
                    cmd, stdin=stream, stdout=sp.PIPE, env=dict(os.environ, VOXEL_CPU_THREADS="1")
                ) as proc:
                    try:
                        scale = min(1, 480 / max(w, h))
                        x, y = round(w * scale), round(h * scale)
                        sheet = Image.new("RGB", (3 * x + 8, 2 * y + 4), "#071425")
                        for i, name in enumerate(names[1:]):
                            chunk = proc.stdout.read(w * h * 3)
                            need(len(chunk) == w * h * 3, "incomplete scout frame")
                            im = Image.frombytes("RGB", (w, h), chunk)
                            im.save(target / name, compress_level=2)
                            sheet.paste(
                                im.resize((x, y), Image.Resampling.LANCZOS),
                                (i % 3 * (x + 4), i // 3 * (y + 4)),
                            )
                        need(
                            proc.stdout.read(1) == b"" and proc.wait(timeout=15) == 0,
                            "scout output error",
                        )
                    finally:
                        if proc.poll() is None:
                            proc.kill()
            sheet.save(target / names[0], compress_level=3)
            hashes = {n: file_hash(target / n) for n in names}
            publish(target / "receipt.json", stable(dict(config=cfg, hashes=hashes)))
            need(not folder.exists(), "scout destination changed")
            target.rename(folder)
            sync_dir(root)
    return dict(**result, cached=False, rendered_frames=len(shots))
