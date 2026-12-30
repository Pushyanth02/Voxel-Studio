"""Agent CLI for local casting requests, timing and auditable speech delivery."""

import json
import os
import shutil
import subprocess as sp
import tempfile
from pathlib import Path

from . import speech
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
    for name in ("speech-plan", "speech-draft", "speech-align", "speech-check", "speech"):
        p = sub.add_parser(name)
        p.add_argument("script", type=Path)
        if name in ("speech", "speech-draft"):
            p.add_argument("--out", type=Path, required=True)
        if name == "speech-check":
            p.add_argument("--asr-model", type=Path)
        if name == "speech":
            p.add_argument("--edge", type=int, choices=(270, 360, 540, 720, 1080), default=270)
            p.add_argument("--quality", choices=("classic", "auto", "film", "fast"), default="auto")
            p.add_argument("--memory-mb", type=int)
            p.add_argument(
                "--aspect", choices=("landscape", "square", "portrait"), default="landscape"
            )
            p.add_argument("--budget", type=int, default=360)
            p.add_argument("--audio-only", action="store_true")


def perform(args, prepared_picture=None):
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    script = path_checked(args.script)
    cfg = speech.load(script)
    if args.cmd == "speech-plan":
        return dict(jobs=speech.jobs(script, cfg), sample_rate=48000, fps=30)
    if args.cmd == "speech-draft":
        return speech.draft(script, cfg, args.out)
    from .acting import compile_tracks

    lines, created = speech.prepare(script, cfg, args.cmd == "speech-align")
    tracks = compile_tracks(lines)
    report = dict(
        lines=len(lines),
        created=created,
        words=sum(len(d["words"]) for _, _, d in lines),
        narrator_mouth_frames=sum("narrator" in f for f in tracks["faces"]),
        speaking_frames={
            r: sum(f.get(r, {}).get("open", 0) > 0 for f in tracks["faces"])
            for r in ("guard", "scout")
        },
        closures=tracks["closures"],
        captions=tracks["cues"],
        transcript_check="forced alignment only, review by ear",
    )
    if getattr(args, "asr_model", None):
        report["transcript_check"] = speech.recognize(lines, args.asr_model)
    if args.cmd != "speech":
        return report
    return deliver(args, cfg, lines, tracks, report, prepared_picture)


def multiplex(movie, audio, folder):
    from .voice_mix import measure

    target = folder / "performance.mp4"
    sp.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            movie,
            "-i",
            audio / "mix.wav",
            "-i",
            audio / "captions.srt",
            "-map",
            "0:v",
            "-map",
            "1:a",
            "-map",
            "2:s",
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-c:s",
            "mov_text",
            "-metadata:s:s:0",
            "language=eng",
            "-disposition:s:0",
            "default",
            "-movflags",
            "+faststart",
            target,
        ],
        check=True,
        timeout=90,
    )
    streams = json.loads(
        sp.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-count_frames",
                "-show_entries",
                "stream=codec_name,nb_read_frames,sample_rate,duration,start_time,r_frame_rate",
                "-of",
                "json",
                target,
            ],
            timeout=60,
        )
    )["streams"]
    v, a, _ = streams
    need(
        [x["codec_name"] for x in streams] == ["h264", "aac", "mov_text"]
        and v["r_frame_rate"] == "30/1"
        and int(v["nb_read_frames"]) == 360
        and a["sample_rate"] == "48000"
        and all(
            abs(float(t["duration"]) - 12) < 0.001 and float(t["start_time"]) == 0 for t in (v, a)
        ),
        "speech delivery verification failed",
    )
    return dict(streams=streams, encoded=measure(target))


def deliver(args, cfg, lines, tracks, report, prepared_picture=None):
    from . import pilot, voice_mix
    from .acting import subtitles

    out = path_checked(args.out)
    need(not out.is_relative_to(LEGACY) and args.budget >= 0, "invalid output or budget")
    mkdir(out)
    picture = prepared_picture
    if not args.audio_only and picture is None:
        picture = pilot.render(
            out / "picture",
            args.aspect,
            "main",
            args.edge,
            0,
            360,
            args.budget,
            faces=tracks["faces"],
            quality=args.quality,
            style=args.style,
            looks=args.looks,
            cap=args.memory_mb,
        )
    config = dict(
        schema="voxel.performance/1",
        script=cfg,
        timings={row["id"]: d for row, _, d in lines},
        picture=None,
        sources={
            name: file_hash(Path(__file__).with_name(name + ".py"))
            for name in ["speech", "voice_cli", "voice_mix", "acting", "foley", "fight", "store"]
        },
        plan=file_hash(Path(__file__).with_name("fight.json")),
        tracks=digest(stable(tracks)),
        ffmpeg=file_hash(Path(shutil.which("ffmpeg"))),
    )
    import numpy
    import scipy

    config["versions"] = [numpy.__version__, scipy.__version__]

    def cached_build(config, names, builder):
        root = path_checked(out / digest(stable(config)))
        if root.exists():
            receipt = json.loads(path_checked(root / "receipt.json").read_bytes())
            need(stable(config) == stable(receipt["config"]), "damaged speech receipt")
            for name in names:
                need(
                    file_hash(path_checked(root / name)) == receipt["hashes"][name],
                    "damaged " + name,
                )
            return root, receipt["meters"], True
        with tempfile.TemporaryDirectory(dir=out) as tmp:
            folder = Path(tmp) / "stage"
            folder.mkdir()
            meters = builder(folder)
            for k in ("master", "encoded"):
                if k in meters:
                    m = meters[k]
                    need(
                        -16.2 <= m["lufs"] <= -13.8 and m["true_peak_dbtp"] <= -1,
                        "loudness check failed " + str(m),
                    )
            hashes = {n: file_hash(folder / n) for n in names}
            publish(
                folder / "receipt.json",
                stable(dict(config=config, hashes=hashes, meters=meters, checks=report)),
            )
            need(not root.exists(), "destination changed")
            folder.rename(root)
            sync_dir(out)
        return root, meters, False

    def master(folder):
        publish(folder / "tracks.json", stable(tracks))
        publish(folder / "captions.srt", subtitles(tracks["cues"]))
        return dict(master=voice_mix.mix(lines, folder))

    names = ["captions.srt", "tracks.json", "mix.wav"] + [s + ".wav" for s in voice_mix.STEMS]
    with guard(out):
        audio, meters, hit = cached_build(config, names, master)
        paths = {n: str(audio / n) for n in names}
        result = dict(
            files=paths,
            picture=picture["picture"] if picture else None,
            audio_cached=hit,
            rendered_frames=picture["rendered_frames"] if picture else 0,
            audio_receipt=str(audio / "receipt.json"),
        )
        root = audio
        if picture:
            media = dict(
                schema="voxel.soundpicture/1",
                audio=audio.name,
                picture=file_hash(Path(picture["movie"])),
            )
            root, encoded, hit = cached_build(
                media,
                ["performance.mp4"],
                lambda folder: multiplex(picture["movie"], audio, folder),
            )
            paths["performance.mp4"] = str(root / "performance.mp4")
            meters.update(encoded)
    return dict(**result, receipt=str(root / "receipt.json"), cached=hit, meters=meters)
