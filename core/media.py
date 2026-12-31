"""Shared CPU worker, H.264 assembly and stream validation for both render paths."""

import hashlib
import json
import os
import subprocess as sp
import tempfile
from .store import CHUNK, need


def worker_command(worker, profile):
    w, h = profile["width"], profile["height"]
    return [
        worker,
        str(w),
        str(h),
        "2" if profile["mode"] == "film" else "1",
        str(profile["lanes"]),
    ]


def encode(worker, profile, packets, path, frames):
    w, h = profile["width"], profile["height"]
    command = worker_command(worker, profile)
    with tempfile.TemporaryFile(dir=path.parent) as src:
        src.write(packets)
        src.seek(0)
        with sp.Popen(
            command,
            stdin=src,
            stdout=sp.PIPE,
            env=dict(os.environ, VOXEL_CPU_THREADS="1"),
        ) as p:
            try:
                sp.run(
                    [
                        "ffmpeg",
                        "-v",
                        "error",
                        "-f",
                        "rawvideo",
                        "-s",
                        f"{w}x{h}",
                        "-pix_fmt",
                        "rgb24",
                        "-r",
                        "30",
                        "-i",
                        "pipe:0",
                        "-an",
                        "-c:v",
                        "libx264",
                        "-preset",
                        "veryfast",
                        "-threads",
                        "1",
                        "-bf",
                        "0",
                        "-crf",
                        "16",
                        "-pix_fmt",
                        "yuv420p",
                        "-f",
                        "h264",
                        path,
                    ],
                    stdin=p.stdout,
                    check=True,
                    timeout=180,
                )
                need(p.wait(timeout=10) == 0, "picture worker failed")
            finally:
                p.stdout.close()
                if p.poll() is None:
                    p.kill()
    probe(path, w, h, frames)


def probe(path, w, h, frames, *, muxed=False, captions=False, tolerance=0.001):
    streams = json.loads(
        sp.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-threads",
                "1",
                "-count_frames",
                "-show_entries",
                "stream=codec_name,width,height,nb_read_frames,r_frame_rate,duration,start_time,sample_rate",
                "-of",
                "json",
                path,
            ],
            timeout=90,
        )
    )["streams"]
    need(streams, "missing output streams")
    v = streams[0]
    need(
        v["codec_name"] == "h264"
        and v["width"] == w
        and v["height"] == h
        and int(v["nb_read_frames"]) == frames
        and (not muxed or v["r_frame_rate"] == "30/1"),
        "invalid checkpoint video",
    )
    if muxed:
        # Elementary H.264 has no container timestamps. Verify the authored
        # 30 Hz clock on every packet after muxing, including the joins.
        times = sp.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_entries",
                "packet=pts_time",
                "-of",
                "csv=p=0",
                path,
            ],
            timeout=45,
        ).splitlines()
        need(
            len(times) == frames
            and all(abs(float(t) - i / 30) < 0.00001 for i, t in enumerate(times)),
            "discontinuous frame clock",
        )
        expected = ["h264", "aac"] + (["mov_text"] if captions else [])
        need(
            [s["codec_name"] for s in streams] == expected, "unexpected output streams"
        )
        need(
            streams[1]["sample_rate"] == "48000"
            and all(
                float(i["start_time"]) == 0
                and abs(float(i["duration"]) - frames / 30) < tolerance
                for i in streams[:2]
            ),
            "invalid assembled clock",
        )
    return streams


def concatenate(raw, segments):
    """Validate the exact bytes going into the movie, in one bounded pass."""
    with raw.open("wb") as out:
        for path, expected in segments:
            h = hashlib.sha256()
            with path.open("rb") as part:
                for chunk in iter(lambda: part.read(CHUNK), b""):
                    h.update(chunk)
                    out.write(chunk)
            need(expected is None or h.hexdigest() == expected, "checkpoint changed")


def assemble(raw, audio, movie, profile, frames, *, subtitles=None, story=False):
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-fflags",
        "+genpts",
        "-r",
        "30",
        "-f",
        "h264",
        "-i",
        raw,
        "-i",
        audio,
    ]
    if subtitles:
        cmd += ["-i", subtitles, "-c:s", "mov_text"]
    cmd += ["-c:v", "copy", "-c:a", "aac", "-b:a", "128k" if story else "160k"]
    if story:
        # Keep sparse subtitle packets independent of encoder scheduling.
        cmd += ["-max_interleave_delta", "0"]
    sp.run(
        cmd + ["-movflags", "+faststart", movie],
        check=True,
        timeout=300 if story else 90,
    )
    return probe(
        movie,
        profile["width"],
        profile["height"],
        frames,
        muxed=True,
        captions=subtitles is not None,
        tolerance=0.002 if story else 0.001,
    )
