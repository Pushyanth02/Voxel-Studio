"""One CPU worker for a sequence of rigid poses. No assets or paid calls required."""

import math
import os
import subprocess as sp
import tempfile
from pathlib import Path

from .native import pin
from .parts import Boxes, actor, station
from .rig import CONFIG, MOTIONS, ease, evaluate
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


def frame(
    number,
    t,
    mode="reel",
    profile="both",
    angle=0,
    clip=None,
    controls=None,
    seconds=None,
    style="cinematic",
    look=None,
):
    scene = Boxes()
    close = False
    if mode == "reel":
        if t < 0.31:
            motion, u = "step", t / 0.31
        elif t < 0.53:
            motion, u = "reaction", (t - 0.31) / 0.22
            close = True
            profile = "field"
        else:
            motion, u = "block", (t - 0.53) / 0.47
    else:
        motion, u = mode, t
    if clip:
        motion = "idle"
    two = profile == "both"
    for name, side in (("tall", -1), ("field", 1)):
        if not two and name != profile:
            continue
        origin = (side * 0.76 if two else 0, 0, -0.45 if motion == "step" else 0.0)
        heading = -side * (0.09 if motion == "block" else 0.22) if two else -0.38
        options = {"origin": origin, "heading": heading}
        options.update(controls or {})
        pose = evaluate(name, motion, u, clip=clip, style=style, **options)
        actor(scene, pose, look)
    if close:
        target = [-0.136, 1.48, 0]
        height = 0.748 - 0.112 * ease(u)
        az = 0.358 - 0.224 * ease(u)
        dist = 1.97
    else:
        az = 0.112 * math.sin(math.pi * (u - 0.5)) if mode == "reel" else 0
        dist = 4.15
        target = [0, 1.13 if motion == "block" else 1.02, 0]
        height = 2.855 if motion == "block" else 2.56
    az += math.radians(angle)
    eye = [math.sin(az) * dist, target[1] + (0.095 if close else 0.105), math.cos(az) * dist]
    light = "-6 -.76 .57 .47 1.09 .825 .605 .46 .52 .74 .63 1.22 1.49 28 64 91 21 49 66 .066 0\n"
    header = " ".join(
        map(
            str,
            [
                number,
                round(seconds if seconds is not None else t * 8, 6),
                5,
                *eye,
                *target,
                height,
                0,
                1,
                len(scene.items) + 3,
            ],
        )
    )
    return (
        light + header + "\n5 -1.8 1.93 -1.64 0 0 0 1 16750410 2.15 1.1\n"
        "37 0 .25 -3.32 0 0 0 1 9 3.5 1.44 1 235 47 6911167 3.2 1\n5 1.8 1.93 -1.64 0 0 0 1 16750410 2.15 1.1\n"
        + scene.packet()
    )


def preview(
    out,
    mode,
    profile,
    angle,
    height,
    fps,
    frames,
    budget,
    clip=None,
    controls=None,
    style="cinematic",
    look=None,
    studio=False,
):
    need(
        height in (270, 360, 540, 720)
        and fps in (12, 24, 30)
        and 1 <= frames <= 360
        and budget >= 0,
        "invalid preview settings",
    )
    if studio or look:
        from .block import LOOKS

        need(
            style == "block" and profile != "both" and (look is None or look in LOOKS),
            "select one block profile and a valid look",
        )
    if studio:
        need(
            not clip and not controls and mode in (*MOTIONS, "spin"),
            "studio needs a built-in motion or spin",
        )
    need(
        (mode in (*MOTIONS, "reel") or (studio and mode == "spin"))
        and profile in (*CONFIG["profiles"], "both")
        and abs(angle) <= 75,
        "invalid shot",
    )
    need(
        mode != "reel" or (profile == "both" and clip is None), "reel needs both original profiles"
    )
    need(not clip or mode == "idle", "use idle as the base for retargeting")
    need(not controls or profile != "both", "specify one profile for custom controls")
    out = path_checked(out)
    need(not out.is_relative_to(LEGACY), "preview outside legacy only")
    import shutil

    tools = {}
    for tool in ("ffmpeg", "ffprobe"):
        exe = shutil.which(tool)
        need(exe, tool + " missing")
        tools[tool] = file_hash(Path(exe))
    environment, worker = pin(legacy_worker=not studio)
    width = height * 16 // 9
    command = [worker, str(width), "render", str(height)]
    if studio:
        from . import lineup
        from .picture import build, plan

        spec = plan("landscape", height, "film")
        worker = build(environment)
        command = [worker, str(width), str(height), "2", str(spec["lanes"])]
        look = look or ("guard" if profile == "tall" else "scout")
    config = dict(
        style=style,
        look=look,
        studio=studio,
        worker=file_hash(worker),
        motion=mode,
        profile=profile,
        angle=angle,
        height=height,
        fps=fps,
        frames=frames,
        clip=[clip.sha, clip.name] if clip else None,
        sources={p.name: file_hash(p) for p in Path(__file__).parent.glob("*.py")},
        rig=CONFIG,
        controls=controls,
        environment=environment,
        tools=tools,
    )
    key = digest(stable(config))
    mkdir(out)
    movie = path_checked(out / (key + ".mp4"))
    proof = path_checked(out / (key + ".json"))
    with guard(out):
        if movie.is_file() and proof.is_file():
            sha = file_hash(movie)
            if proof.read_bytes() == stable(dict(config=config, sha256=sha)):
                return dict(movie=str(movie), rendered_frames=0, sha256=sha, cached=True)
        need(frames <= budget, "frame budget exceeded")
        with tempfile.TemporaryDirectory(dir=out) as tmp:
            path = Path(tmp) / "motion.mp4"
            with tempfile.TemporaryFile(dir=tmp) as packets:
                packets.write((lineup.HEADER if studio else station()).encode())
                for i in range(frames):
                    t = i / max(1, frames - 1)
                    if studio:
                        spin = math.radians(angle) + (
                            2 * math.pi * i / frames if mode == "spin" else 0
                        )
                        data = lineup.packet(
                            i, t, look, profile, spin, "idle" if mode == "spin" else mode
                        )
                    else:
                        data = frame(
                            i, t, mode, profile, angle, clip, controls, i / fps, style, look
                        )
                    packets.write(data.encode())
                packets.seek(0)
                with sp.Popen(
                    command,
                    stdin=packets,
                    stdout=sp.PIPE,
                    env=dict(os.environ, VOXEL_CPU_THREADS="1"),
                ) as proc:
                    try:
                        sp.run(
                            [
                                "ffmpeg",
                                "-loglevel",
                                "error",
                                "-f",
                                "rawvideo",
                                "-s",
                                f"{width}x{height}",
                                "-pix_fmt",
                                "rgb24",
                                "-r",
                                str(fps),
                                "-i",
                                "pipe:0",
                                "-an",
                                "-c:v",
                                "libx264",
                                "-crf",
                                "15",
                                "-preset",
                                "veryfast",
                                "-threads",
                                "1",
                                "-pix_fmt",
                                "yuv420p",
                                "-movflags",
                                "+faststart",
                                path,
                            ],
                            stdin=proc.stdout,
                            check=True,
                            timeout=300,
                        )
                        need(proc.wait(timeout=10) == 0, "native worker failed")
                    finally:
                        proc.stdout.close()
                        if proc.poll() is None:
                            proc.kill()
            count = sp.check_output(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-select_streams",
                    "v:0",
                    "-count_frames",
                    "-show_entries",
                    "stream=nb_read_frames",
                    "-of",
                    "csv=p=0",
                    path,
                ],
                timeout=60,
            )
            need(int(count) == frames, "incomplete preview")
            sha = file_hash(path)
            path.replace(movie)
            sync_dir(out)
            publish(proof, stable(dict(config=config, sha256=sha)))
            return dict(movie=str(movie), sha256=sha, rendered_frames=frames, cached=False)
