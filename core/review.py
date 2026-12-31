"""Streaming Night Shift technical checks. Human decisions are separate records."""

import json
import os
import subprocess as sp
from pathlib import Path

from .store import LEGACY, digest, file_hash, need, path_checked, publish, stable

CUTS = (0, 78, 120, 240, 312)
SHOTS = (36, 105, 160, 212, 281, 335)
SCHEMA = "voxel.picture.review/1"


def options(sub):
    from .picture import EDGES, MODES

    for name in ("picture-plan", "picture-check", "picture-scout"):
        p = sub.add_parser(name)
        p.add_argument("--aspect", choices=["landscape", "portrait", "square"], default="landscape")
        p.add_argument("--edge", choices=EDGES, type=int, default=720)
        p.add_argument(
            "--quality",
            choices=MODES if name == "picture-plan" else MODES[:-1],
            default="auto" if name == "picture-plan" else "film",
        )
        if name == "picture-scout":
            p.add_argument("script", type=Path)
            p.add_argument("--out", type=Path, required=True)
            p.add_argument("--budget", type=int, default=len(SHOTS))
            p.add_argument("--memory-mb", type=int)
        elif name == "picture-plan":
            p.add_argument("--memory-mb", type=int)
        else:
            p.add_argument("movie", type=Path)
            p.add_argument("--receipt", type=Path, required=True)
            p.add_argument("--out", type=Path, required=True)
            p.add_argument("--decision", type=Path)
    test = sub.add_parser("skin-study")
    test.add_argument("asset", type=Path)
    test.add_argument("--expect", required=True)
    test.add_argument("--out", type=Path, required=True)
    test.add_argument("--budget", type=int, default=9)
    test.add_argument("--size", type=int, default=540, choices=[270, 540, 720])
    test.add_argument("--samples", type=int, default=16, choices=[4, 16, 32, 64])


def perform(args):
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    if args.cmd == "picture-scout":
        from .scout import render

        return render(args, SHOTS)
    if args.cmd == "skin-study":
        from .study import run

        return run(args.asset, args.expect, args.out, args.size, args.samples, args.budget)
    if args.cmd == "picture-plan":
        from .picture import plan

        return dict(
            aspect=args.aspect,
            **plan(args.aspect, args.edge, args.quality, args.memory_mb),
            uncached_frames=360,
            rendered_frames=0,
            sample_frames=SHOTS,
        )
    return inspect(args)


def check_decision(record, identity):
    need(
        record.get("schema") == "voxel.picture.decision/1" and record.get("identity") == identity,
        "decision belongs to another export",
    )
    need(
        record.get("decision") in ("approved", "changes_requested")
        and isinstance(record.get("reviewer"), str)
        and record["reviewer"].strip(),
        "missing reviewer or decision",
    )
    need(
        all(
            type(record.get(k)) == bool
            for k in ("silhouettes", "detail", "stability", "readability")
        ),
        "incomplete human checks",
    )
    if record["decision"] == "approved":
        need(
            all(record[k] for k in ("silhouettes", "detail", "stability", "readability")),
            "cannot approve failed checks",
        )
    return record["decision"]


def probe(movie):
    return json.loads(
        sp.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "stream=codec_name,codec_type,width,height,start_time,duration,nb_frames,sample_rate,r_frame_rate",
                "-of",
                "json",
                movie,
            ],
            timeout=45,
        )
    )["streams"]


def check_streams(streams, width, height):
    need(
        [s["codec_name"] for s in streams] == ["h264", "aac", "mov_text"],
        "expected voiced pilot with captions",
    )
    v, a, c = streams
    need(v["width"] == width and v["height"] == height, "wrong view size")
    need(
        v["r_frame_rate"] == "30/1"
        and int(v["nb_frames"]) == 360
        and a["sample_rate"] == "48000"
        and all(
            abs(float(t["duration"]) - 12) < 0.001 and float(t["start_time"]) == 0 for t in [v, a]
        ),
        "invalid pilot clock",
    )


def face(f, poses, aspect, w, h, detailed):
    """Project visible close-up landmarks into the actual analysis raster."""
    import numpy as np
    from .direction import camera

    eye, target, size, bank = camera(f, aspect, "main", poses, detailed)
    eye = np.array(eye)
    direction = np.array(target) - eye
    focal = h * np.linalg.norm(direction) / size
    direction /= np.linalg.norm(direction)
    side = np.cross(direction, [0, 1, 0])
    side /= np.linalg.norm(side)
    down = np.cross(direction, side)
    j = poses["scout" if 240 <= f < 312 else "guard"]["joints"]

    def uv(pt):
        ray = pt - eye
        a = focal / (ray @ direction)
        return np.array([w * 0.5 + ray @ side * a, h * 0.5 + ray @ down * a])

    span = np.linalg.norm(uv(j["eye.r"]) - uv(j["eye.l"]))
    return uv(j["mouth"]), span


def impulse(left, center, right):
    """Short-lived luma reversals. Motion, glints and rain also contribute."""
    import numpy as np

    a = center - left
    b = center - right
    return float(np.mean(((a > 18) & (b > 18)) | ((a < -18) & (b < -18))))


def scan(stream, w, h, aspect, detailed, style="cinematic"):
    import numpy as np
    from .direction import margin
    from .fight import stage

    history = []
    flicker = []
    low = []
    margins = []
    contrast = []
    eyes = []
    detail = []
    clipping = []
    for i in range(360):
        raw = stream.read(w * h)
        need(len(raw) == w * h, "short decode")
        plane = np.frombuffer(raw, np.uint8).reshape(h, w).astype(np.int16)
        if i in CUTS:
            history.clear()
        if len(history) == 2:
            flicker.append((impulse(history[0], history[1], plane), i - 1))
            history.pop(0)
        history.append(plane)
        if plane.std() < 6:
            low.append(i)
        clipping.append(float(np.mean(plane >= 253)))
        detail.append(float(np.mean(np.abs(np.diff(plane, axis=1)))))
        poses = stage(i, style)
        margins.append(margin(i, aspect, "main", poses, detailed))
        if 78 <= i < 120 or i >= 240:
            (x, y), span = face(i, poses, aspect, w, h, detailed)
            radius = max(3, round(span * 0.38))
            x, y = round(x), round(y)
            patch = plane[max(0, y - radius) : y + radius + 1, max(0, x - radius) : x + radius + 1]
            need(patch.size, "mouth outside view")
            contrast.append(float(np.ptp(patch)))
            eyes.append(float(span))
    need(not stream.read(1), "extra video frames")
    return dict(
        frames=360,
        analysis_size=[w, h],
        low_variance=low,
        max_clipped_fraction=max(clipping),
        median_horizontal_gradient=float(np.median(detail)),
        min_anchor_margin=float(min(margins)),
        tightest_frame=int(np.argmin(margins)),
        closeup_min_eye_span_px=min(eyes),
        closeup_mouth_contrast_p05=float(np.percentile(contrast, 5)),
        impulse_fraction_p95=float(np.percentile([x for x, i in flicker], 95)),
        impulse_peaks=[dict(frame=i, fraction=x) for x, i in sorted(flicker, reverse=True)[:4]],
    )


def verify_config(record, folder, schema):
    config = record["config"]
    need(
        config["schema"] == schema and digest(stable(config)) == folder.name,
        "receipt configuration changed",
    )
    return config


def inspect(args):
    from .direction import ASPECTS
    from .voice_mix import measure
    from .speech import read

    movie = path_checked(args.movie)
    out = path_checked(args.out)
    need(not out.is_relative_to(LEGACY) and not out.exists(), "fresh report path required")
    receipt = read(args.receipt)
    sha = file_hash(movie)
    need(sha == receipt["hashes"]["performance.mp4"], "movie differs from speech receipt")
    receipt_dir = path_checked(args.receipt).parent
    from .store import HEX

    verify_config(receipt, receipt_dir, "voxel.soundpicture/1")
    picture_hash = receipt["config"]["picture"]
    audio_key = receipt["config"]["audio"]
    need(HEX.fullmatch(picture_hash) and HEX.fullmatch(audio_key), "invalid master references")
    master = path_checked(receipt_dir.parent / audio_key)
    record = read(master / "receipt.json")
    verify_config(record, master, "voxel.performance/1")
    srt = path_checked(master / "captions.srt")
    need(file_hash(srt) == record["hashes"][srt.name], "captions changed")
    # Resolve the actual picture by its digest, not a caller-supplied quality label.
    picture_root = path_checked(receipt_dir.parent / "picture")
    config = None
    for folder in picture_root.iterdir():
        if not HEX.fullmatch(folder.name):
            continue
        p = read(folder / "receipt.json")
        if p["hashes"]["pilot.mp4"] == picture_hash:
            need(file_hash(path_checked(folder / "pilot.mp4")) == picture_hash, "picture changed")
            config = verify_config(p, folder, "voxel.fight/1")
            break
    need(
        config and config["aspect"] == args.aspect and config["quality"] == args.quality,
        "picture source or mode mismatch",
    )
    x, y = ASPECTS[args.aspect]
    width, height = x * args.edge // min(x, y), y * args.edge // min(x, y)
    need(
        config["angle"] == "main"
        and config["start"] == 0
        and config["end"] == 360
        and (config["width"], config["height"]) == (width, height),
        "wrong pilot view or duration",
    )
    streams = probe(movie)
    check_streams(streams, width, height)
    captions = sp.check_output(
        ["ffmpeg", "-v", "error", "-i", movie, "-map", "0:s:0", "-f", "srt", "pipe:1"], timeout=30
    )
    need(
        captions.strip().replace(b"\r", b"") == srt.read_bytes().strip().replace(b"\r", b""),
        "encoded subtitle mismatch",
    )
    w, h = x * 270 // min(x, y), y * 270 // min(x, y)
    command = [
        "ffmpeg",
        "-v",
        "error",
        "-xerror",
        "-threads",
        "1",
        "-i",
        movie,
        "-map",
        "0:v:0",
        "-filter_threads",
        "1",
        "-vf",
        f"scale={w}:{h}:flags=area",
        "-pix_fmt",
        "gray",
        "-f",
        "rawvideo",
        "pipe:1",
    ]
    with sp.Popen(command, stdout=sp.PIPE) as proc:
        try:
            stats = scan(
                proc.stdout,
                w,
                h,
                args.aspect,
                args.quality != "classic",
                config.get("style", "cinematic"),
            )
            need(proc.wait(timeout=15) == 0, "decode error")
        finally:
            if proc.poll() is None:
                proc.kill()
    meter = measure(movie)
    checks = dict(
        frames=not stats["low_variance"],
        margins=stats["min_anchor_margin"] >= 0.02,
        exposure=stats["max_clipped_fraction"] < 0.10,
        mouth=stats["closeup_mouth_contrast_p05"] >= 25,
        eyes=stats["closeup_min_eye_span_px"] >= 10,
        stability=stats["impulse_fraction_p95"] <= 0.05,
        audio=-16.2 <= meter["lufs"] <= -13.8 and meter["true_peak_dbtp"] <= -1,
    )
    identity = dict(sha256=sha, aspect=args.aspect, edge=args.edge, quality=args.quality)
    human = read(args.decision) if args.decision else None
    decision = check_decision(human, identity) if args.decision else "pending"
    need(file_hash(movie) == sha, "movie changed during review")
    result = dict(
        schema=SCHEMA,
        style=config.get("style", "cinematic"),
        identity=identity,
        automatic_pass=all(checks.values()),
        checks=checks,
        human_review=decision,
        ready_for_release_review=all(checks.values()) and decision == "approved",
    )
    publish(
        out,
        stable(
            dict(
                **result,
                stats=stats,
                streams=streams,
                audio=meter,
                decision=human,
                notes="Projection and luminance proxies only. Rain, motion and sparks can raise transient counts. Inspect native resolution and subtitles manually.",
            )
        ),
    )
    return dict(**result, report=str(out))
