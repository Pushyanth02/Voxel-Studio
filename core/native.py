"""The only bridge that imports the 5.0 production dependencies."""

import hashlib
import importlib.metadata as md
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

from .store import LEGACY, digest, file_hash, need, path_checked, stable

MANIFEST = "a5c0db1b074021d80eeeab067331506c569ba04c023c31e847a96f2fa8e5e84d"


def package():
    manifest = path_checked(LEGACY / "WORKSPACE.json")
    need(file_hash(manifest) == MANIFEST, "legacy manifest drift")
    entries = json.loads(manifest.read_bytes())["files"]
    for name, key in entries.items():
        need(file_hash(path_checked(LEGACY / name)) == key, "legacy drift in " + name)
    return entries


def dependency(name):
    dist = md.distribution(name)
    records = {}
    for item in dist.files or ():
        if ".." in item.parts or item.suffix in {".pyc", ".pyo"}:
            continue
        p = Path(item.locate())
        if p.is_file():
            records[item.as_posix()] = file_hash(p)
    need(records, "missing dependency inventory for " + name)
    return dict(version=dist.version, files=len(records), sha256=digest(stable(records)))


def pin(legacy_worker=True):
    entries = package()
    sys.path.insert(0, str(LEGACY))
    for key in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[key] = "1"
    deps = {name: dependency(name) for name in ("numpy", "scipy", "Pillow")}
    from pipeline import jobs

    path_checked(LEGACY / "build")
    worker = path_checked(jobs.build()) if legacy_worker else None
    compiler = shutil.which(jobs.compiler() or "")
    need(compiler, "C++20 compiler required")
    cpu = platform.processor()
    if Path("/proc/cpuinfo").is_file():
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                cpu = line.split(":", 1)[-1].strip()
                break
    env = dict(
        worker_sha256=file_hash(worker) if worker else None,
        compiler_sha256=file_hash(Path(compiler)),
        cpu=cpu,
        machine=platform.machine(),
        os=platform.system(),
        python=sys.version,
        python_sha256=file_hash(Path(sys.executable)),
        dependencies=deps,
        legacy_manifest_sha256=MANIFEST,
        library_sha256=digest(
            stable({k: v for k, v in entries.items() if k.startswith("assets/")})
        ),
    )
    return env, worker


def render(folder, worker, budget):
    from pipeline.assets import instantiate
    from pipeline.format import dimensions
    from pipeline.timeline import Project

    # Keep conversion workers and online services outside the pinned RGB test.
    if (folder / "assets.json").exists():
        cfg = json.loads((folder / "assets.json").read_bytes())
        for model in cfg.get("models", {}).values():
            spec = instantiate(model, cfg.get("templates", {}))
            if "file" in spec:
                need(
                    spec["file"].lower().endswith(".vox") and not spec.get("convert"),
                    "unlocked conversion dependency",
                )
    p = Project(folder, 12)
    need(0 < p.frames <= budget <= 1440, "frame budget exceeded, maximum 1440")
    width, height = dimensions(p, 180)
    h = hashlib.sha256()
    packets = {}
    for shot in p.shots:
        sid, start, end = shot[:3]
        need(end - start <= 360, "split shots above 360 frames")
        packet = p.packet(shot, 180)
        packets[sid] = digest(packet)
        raw = subprocess.run(
            [worker, str(width), "render", str(height)],
            input=packet,
            capture_output=True,
            timeout=120,
            check=True,
            env=dict(os.environ, VOXEL_CPU_THREADS="1"),
        ).stdout
        need(len(raw) == (end - start) * width * height * 3, "truncated RGB output")
        h.update(raw)
        del raw
    return dict(
        sha256=h.hexdigest(),
        frames=p.frames,
        fps=12,
        width=width,
        height=height,
        packets=packets,
        format="rgb24",
    )
