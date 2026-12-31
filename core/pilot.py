"""Bounded, local production of a paired sequence and its verification record."""

import json
import os
import shutil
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


def options(sub):
    sub.add_parser("fight-check")
    at = sub.add_parser("fight-pose")
    at.add_argument("frame", type=int)
    movie = sub.add_parser("fight")
    movie.add_argument("--out", type=Path, required=True)
    movie.add_argument("--angle", choices=["main", "oblique"], default="main")
    movie.add_argument("--aspect", choices=["landscape", "square", "portrait"], default="landscape")
    movie.add_argument("--edge", type=int, choices=[270, 360, 540, 720, 1080], default=270)
    movie.add_argument("--quality", choices=["film", "fast", "classic", "auto"], default="auto")
    movie.add_argument("--memory-mb", type=int)
    movie.add_argument("--start", type=int, default=0)
    movie.add_argument("--end", type=int, default=360)
    movie.add_argument("--budget", type=int, default=360)


def verify(sampler=None, detailed=False):
    from functools import lru_cache

    from .direction import audit_views
    from .fight import audit, stage

    sampler = sampler or lru_cache(maxsize=360)(stage)
    report = audit(sampler)
    report["views"] = audit_views(sampler, detailed)
    need(all(v["min_margin"] >= 0.02 for v in report["views"].values()), "unframed pilot anchor")
    return report


def perform(args):
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    from .fight import SAMPLES, stage
    from .rig import serial

    if args.cmd == "fight-check":
        from functools import lru_cache

        return verify(lru_cache(maxsize=360)(lambda i: stage(i, args.style)), args.style == "block")
    if args.cmd == "fight-pose":
        return dict(
            frame=args.frame, tick=args.frame * SAMPLES, cast=serial(stage(args.frame, args.style))
        )
    return render(
        args.out,
        args.aspect,
        args.angle,
        args.edge,
        args.start,
        args.end,
        args.budget,
        quality=args.quality,
        style=args.style,
        looks=args.looks,
        cap=args.memory_mb,
    )


def render(
    out,
    aspect,
    angle,
    edge,
    start,
    end,
    budget,
    faces=None,
    quality="classic",
    cap=None,
    style="cinematic",
    looks=None,
):
    from .direction import ANGLES, ASPECTS, packet
    from .fight import COUNT, EVENT, FPS, PLAN, SAMPLES
    from .foley import wav
    from .native import pin
    from .picture import build, plan
    from .parts import station
    from .rig import CONFIG

    need(0 <= start < end <= COUNT and budget >= 0, "invalid pilot frame range or budget")
    need(
        angle in ANGLES and aspect in ASPECTS and edge in (270, 360, 540, 720, 1080),
        "invalid camera or size",
    )
    out = path_checked(out)
    need(not out.is_relative_to(LEGACY), "render outside legacy")
    profile = plan(aspect, edge, quality, cap)
    detailed = profile["mode"] != "classic"
    cols, rows = ASPECTS[aspect]
    width, height = edge * cols // min(cols, rows), edge * rows // min(cols, rows)
    tools = {}
    for name in ("ffmpeg", "ffprobe"):
        exe = shutil.which(name)
        need(exe, name + " required")
        tools[name] = file_hash(Path(exe))
    environment, worker = pin(legacy_worker=not detailed)
    if detailed:
        worker = build(environment)
    config = dict(
        looks=looks or {},
        style=style,
        quality=profile["mode"],
        worker_sha256=file_hash(worker),
        schema="voxel.fight/1",
        aspect=aspect,
        angle=angle,
        width=width,
        height=height,
        start=start,
        end=end,
        plan=PLAN,
        rig=CONFIG,
        tools=tools,
        environment=environment,
        sources={
            name: file_hash(Path(__file__).with_name(name + ".py"))
            for name in [
                "pilot",
                "block",
                "picture",
                "direction",
                "detail",
                "fight",
                "foley",
                "parts",
                "rig",
                "motion",
                "acting",
                "speech",
                "store",
                "native",
            ]
        },
    )
    if faces is not None:
        config["acting"] = digest(stable(faces[start:end]))
    key = digest(stable(config))
    mkdir(out)
    root = path_checked(out / key)
    result = dict(
        movie=str(root / "pilot.mp4"),
        picture=dict(profile, style=style, looks=looks or {}),
        effects=str(root / "effects.wav"),
        receipt=str(root / "receipt.json"),
        frames=end - start,
        bind_sample=(EVENT["bind"] - start) * SAMPLES if start <= EVENT["bind"] < end else None,
    )
    with guard(out):
        if root.exists():
            raw = path_checked(root / "receipt.json").read_bytes()
            record = json.loads(raw)
            need(stable(record["config"]) == stable(config), "damaged pilot receipt")
            for name in ("pilot.mp4", "effects.wav"):
                need(
                    file_hash(path_checked(root / name)) == record["hashes"][name],
                    "damaged " + name + ", use a new output directory",
                )
            return dict(**result, cached=True, rendered_frames=0)
        need(end - start <= budget, "pilot frame budget exceeded")
        from functools import lru_cache

        from .fight import stage

        sampler = lru_cache(maxsize=COUNT)(lambda i: stage(i, style))
        report = verify(sampler, detailed)
        if faces is not None:
            from .acting import acting

            sampler = acting(sampler, faces)
        with tempfile.TemporaryDirectory(dir=out) as tmp:
            folder = Path(tmp) / "stage"
            folder.mkdir()
            audio = folder / "effects.wav"
            movie = folder / "pilot.mp4"
            publish(audio, wav(start, end))
            with tempfile.TemporaryFile(dir=tmp) as packets:
                if detailed:
                    from .detail import architecture

                    packets.write((station(2.65, midnight=True) + architecture()).encode())
                else:
                    packets.write(station(2.98).encode())
                for i in range(start, end):
                    packets.write(packet(i, aspect, angle, sampler, detailed, looks).encode())
                packets.seek(0)
                command = [worker, str(width), "render", str(height)]
                if detailed:
                    command = [
                        worker,
                        str(width),
                        str(height),
                        "2" if profile["coverage"] == 4 else "1",
                        str(profile["lanes"]),
                    ]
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
                                str(FPS),
                                "-i",
                                "pipe:0",
                                "-i",
                                audio,
                                "-c:v",
                                "libx264",
                                "-preset",
                                "veryfast",
                                "-threads",
                                "1",
                                "-crf",
                                "16",
                                "-pix_fmt",
                                "yuv420p",
                                "-c:a",
                                "aac",
                                "-b:a",
                                "160k",
                                "-movflags",
                                "+faststart",
                                movie,
                            ],
                            stdin=proc.stdout,
                            check=True,
                            timeout=480,
                        )
                        need(proc.wait(timeout=10) == 0, "render failed")
                    finally:
                        proc.stdout.close()
                        if proc.poll() is None:
                            proc.kill()
            probe = json.loads(
                sp.check_output(
                    [
                        "ffprobe",
                        "-v",
                        "error",
                        "-count_frames",
                        "-show_entries",
                        "stream=codec_type,sample_rate,nb_read_frames,duration,start_time,width,height,r_frame_rate",
                        "-of",
                        "json",
                        movie,
                    ],
                    timeout=60,
                )
            )["streams"]
            video, sound = probe
            need(
                video["codec_type"] == "video"
                and int(video["nb_read_frames"]) == end - start
                and video["width"] == width
                and video["height"] == height
                and video["r_frame_rate"] == f"{FPS}/1"
                and sound["codec_type"] == "audio"
                and int(sound["sample_rate"]) == PLAN["sample_rate"]
                and all(
                    abs(float(s["start_time"])) < 1 / FPS
                    and abs(float(s["duration"]) - (end - start) / FPS) < 1 / FPS
                    for s in probe
                ),
                "audio or video verification failed",
            )
            with movie.open("rb") as stream:
                os.fsync(stream.fileno())
            hashes = {p.name: file_hash(p) for p in (movie, audio)}
            publish(
                folder / "receipt.json",
                stable(dict(config=config, hashes=hashes, streams=probe, checks=report)),
            )
            need(not root.exists(), "destination changed")
            folder.rename(root)
            sync_dir(out)
    return dict(**result, cached=False, rendered_frames=end - start)
