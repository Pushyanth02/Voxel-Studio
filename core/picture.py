"""Bound the extra coverage and compile the M5 CPU worker independently."""

import math
import os
import shutil
import subprocess as sp
import tempfile
from pathlib import Path

from .store import ROOT, digest, file_hash, guard, mkdir, need, path_checked, publish, stable

EDGES = (270, 360, 540, 720, 1080)
MODES = ("classic", "fast", "film", "auto")


def plan(aspect, edge, mode, cap=None):
    from legacy.pipeline.resources import cpus, memory
    from .direction import ASPECTS

    need(aspect in ASPECTS and edge in EDGES and mode in MODES, "invalid picture settings")
    need(cap is None or type(cap) == int and cap > 0, "invalid memory allowance")
    room = memory()
    limit = min(room, cap) if cap is not None else room
    x, y = ASPECTS[aspect]
    pixels = (x * edge // min(x, y)) * (y * edge // min(x, y))

    def estimate(level):
        # Python, subprocesses, transient packet and audio buffers, depth+IDs,
        # two shadow maps, post processing and x264 lookahead. Compiler reserve.
        return max(512, 320 + math.ceil((pixels * (100 + 8 * level * level) + 8 * 1536**2) / 2**20))

    if mode == "auto":
        mode = "film" if edge >= 540 and estimate(2) <= limit else "fast"
    level = 2 if mode == "film" else 1
    need(estimate(level) <= limit, "picture memory estimate exceeds allowance")
    return dict(
        mode=mode,
        coverage=level**2,
        lanes=min(cpus(), 2) if mode != "classic" else 1,
        estimated_mib=estimate(level),
        allowance_mib=limit,
        width=x * edge // min(x, y),
        height=y * edge // min(x, y),
    )


def build(environment):
    from pipeline import jobs

    source = ROOT / "core/picture.cpp"
    flags = ["-std=c++20", "-O3", "-fno-math-errno", "-ffp-contract=off"]
    if os.name != "nt":
        flags.append("-pthread")
    config = dict(
        source=file_hash(source),
        compiler=environment["compiler_sha256"],
        base=environment["legacy_manifest_sha256"],
        flags=flags,
        arch=environment["machine"],
    )
    folder = path_checked(ROOT / "work" / "bin")
    mkdir(folder)
    key = digest(stable(config))
    target = path_checked(folder / (key + (".exe" if os.name == "nt" else ".bin")))
    receipt = path_checked(folder / (key + ".sha256"))
    with guard(folder):
        if target.exists() and receipt.exists():
            need(file_hash(target) == receipt.read_text(), "picture binary changed")
        else:
            with tempfile.TemporaryDirectory(dir=folder) as temp:
                exe = Path(temp) / target.name
                sp.run(
                    [jobs.compiler(), *flags, str(source), "-o", str(exe)], timeout=180, check=True
                )
                if receipt.exists():
                    receipt.unlink()
                os.replace(exe, target)
                publish(receipt, file_hash(target).encode())
    return target
