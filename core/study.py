"""Bounded, offline A/B study of one verified GLB action."""

import json
import os
import shutil
import subprocess as sp
import tempfile
import time
from pathlib import Path

from .store import LEGACY, ROOT, digest, file_hash, mkdir, need, path_checked, publish, stable


def run(asset, expected, out, size, samples, budget):
    from .intake import audit
    from .motion import Clip
    from .native import pin
    from .parts import station
    from .preview import frame
    from PIL import Image

    asset = path_checked(asset)
    out = path_checked(out)
    need(not out.is_relative_to(LEGACY) and not out.exists(), "fresh study folder required")
    info = audit(asset, expected)
    control = json.loads((ROOT / "controls/knight.json").read_bytes())
    need(info["source_sha256"] == control["sha256"], "study requires the exact Knight 1.0 control")
    need(
        budget >= 9 and size in (270, 540, 720) and samples in (4, 16, 32, 64),
        "study needs nine images and a supported size and sample count",
    )
    exe = shutil.which("blender")
    need(exe, "optional Blender 4.3 required")
    clip = Clip(asset, expected, "1H_Melee_Attack_Chop")
    env, worker = pin()
    mkdir(out.parent)
    script = ROOT / "core/skin_study.py"
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        source = Path(tmp) / "Knight.glb"
        publish(source, source=asset / "original.glb", expected=control["sha256"])
        folder = Path(tmp) / "results"
        folder.mkdir()
        cmd = [
            exe,
            "--background",
            "--factory-startup",
            "--disable-autoexec",
            "-t",
            "1",
            "--python-exit-code",
            "1",
            "--python",
            script,
            "--",
            source,
            folder,
            str(size),
            str(samples),
        ]
        r = sp.run(cmd, capture_output=True, timeout=900)
        need(
            r.returncode == 0,
            "Blender study failed: " + (r.stdout + r.stderr).decode(errors="replace")[-300:],
        )
        report = json.loads((folder / "metrics.json").read_bytes())
        need(
            len(report["measurements"]) == 3
            and report["multi_weight_vertices"] > 0
            and all(m["changed_over_mm"] > 0 for m in report["measurements"]),
            "no deformation",
        )
        start = time.perf_counter()
        packets = station() + "".join(
            frame(i, u, "idle", "tall", 0, clip, seconds=u * clip.duration)
            for i, u in enumerate(report["phases"])
        )
        raw = sp.check_output(
            [worker, str(size), "render", str(size)],
            input=packets.encode(),
            timeout=90,
            env=dict(os.environ, VOXEL_CPU_THREADS="1"),
        )
        report["seconds"]["retarget"] = time.perf_counter() - start
        n = size * size * 3
        need(len(raw) == 3 * n, "invalid RGB length")
        for i in range(3):
            Image.frombytes("RGB", (size, size), raw[i * n : (i + 1) * n]).save(
                folder / f"retarget-{i}.png"
            )
        hashes = {}
        for match in ("weighted", "rigid", "retarget"):
            for i in range(3):
                f = folder / f"{match}-{i}.png"
                with Image.open(f) as im:
                    need(im.size == (size, size), "bad frame dimensions")
                    im.verify()
                hashes[f.name] = file_hash(f)
        report.update(
            schema="voxel.study/1",
            input=info,
            images=hashes,
            worker=env["worker_sha256"],
            study=file_hash(script),
            blender_sha256=file_hash(Path(exe)),
        )
        publish(folder / "metrics.json", stable(report))
        need(not out.exists(), "destination changed")
        folder.rename(out)
    return dict(
        report=str(out / "metrics.json"),
        rendered_frames=9,
        seconds=report["seconds"],
        multi_weight_vertices=report["multi_weight_vertices"],
    )
