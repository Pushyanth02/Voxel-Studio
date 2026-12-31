"""Content-addressed shot rendering at 30 fps. Plan and result are stdlib only."""

import array
import io
import math
import shutil
import subprocess as sp
import sys
import tempfile
import wave
from pathlib import Path

from . import checkpoints, lighting, performance
from .picture import estimate, plan
from .store import digest, file_hash, mkdir, need, path_checked, publish, stable
from .story import MAX, decode, takes


def key(obj):
    return digest(stable(obj))


def mouth(pcm, offset, frames):
    samples = array.array("h", pcm)
    if sys.byteorder != "little":
        samples.byteswap()
    amplitudes = [0.0] * frames
    for i in range(0, len(samples), 1600):
        rms = math.sqrt(sum(x * x for x in samples[i : i + 1600]) / 1600)
        amplitudes[offset + i // 1600] = min(1, max(0, (rms - 90) / 3100) ** 0.68)
    a = [0] + amplitudes + [0]
    return [
        round(0.15 * a[i] + 0.7 * a[i + 1] + 0.15 * a[i + 2], 3) for i in range(frames)
    ]


def stamp(samples):
    secs, ms = divmod((samples + 24) // 48, 1000)
    return f"{secs // 3600:02}:{secs // 60 % 60:02}:{secs % 60:02},{ms:03}"


def compile_shot(doc, s, files):
    cast = {a["id"]: doc["cast"][a["id"]] for a in s["actors"]}
    place = doc["places"][s["place"]]
    props = place.get("props", []) + s.get("props", [])
    names = {p["id"] for p in props} | {
        c["attach"]["id"] for c in cast.values() if "attach" in c
    }
    models = {
        name: digest(files[f])
        for name, f in doc.get("models", {}).items()
        if name in names
    }
    jaw = []
    phones = performance.track(s, files) if "timing" in s else []
    if not phones and "speaker" in s and "take" in s:
        jaw = mouth(takes(files[s["take"]]), s.get("offset", 0), s["frames"])
    return dict(
        lighting=lighting.resolve(place, s),
        actors=s["actors"],
        cast=cast,
        set=place["set"],
        props=props,
        models=models,
        frames=s["frames"],
        camera=s.get("camera", "wide"),
        focus=s.get("focus", s.get("speaker")),
        speaker=s.get("speaker"),
        mouth=jaw,
        visemes=phones,
        duel=s.get("duel"),
        visibility=s.get("visibility", "off"),
    )


def soundtrack(shots, files, folder):
    captions = []
    cursor = 0
    with wave.open(str(folder / "voice.wav"), "wb") as wav:
        wav.setparams((1, 2, 48000, 0, "NONE", "not compressed"))
        for s in shots:
            start = s.get("offset", 0) * 1600
            n = s["frames"] * 1600
            pcm = takes(files[s["take"]]) if "take" in s else b""
            track = bytes(start * 2) + pcm + bytes((n - start) * 2 - len(pcm))
            if s.get("duel"):
                from .duel import mix

                track = mix(s, track)
            wav.writeframesraw(track)
            if s.get("text"):
                a = cursor + start
                b = cursor + n if not pcm else min(cursor + n, a + len(pcm) // 2 + 4800)
                captions.append(
                    f"{len(captions) + 1}\n{stamp(a)} --> {stamp(b)}\n{s['text']}\n\n"
                )
            cursor += n
    if captions:
        (folder / "lines.srt").write_text("".join(captions), encoding="utf8")
    return bool(captions)


def mux(folder, segments, shots, files, profile, frames):
    raw = folder / "sequence.h264"
    with raw.open("wb") as out:
        for part in segments:
            with part.open("rb") as src:
                shutil.copyfileobj(src, out)
    subs = soundtrack(shots, files, folder)
    movie = folder / "story.mp4"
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
        folder / "voice.wav",
    ]
    if subs:
        cmd += ["-i", folder / "lines.srt", "-c:s", "mov_text"]
    sp.run(
        cmd
        + [
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            # Sparse caption packets must not force partial interleaving
            # according to the relative scheduling of the A/V encoders.
            "-max_interleave_delta",
            "0",
            "-movflags",
            "+faststart",
            movie,
        ],
        check=True,
        timeout=300,
    )
    streams = checkpoints.probe(
        movie, profile["width"], profile["height"], frames, False
    )
    need(
        [v["codec_name"] for v in streams]
        == ["h264", "aac"] + (["mov_text"] if subs else []),
        "unexpected output streams",
    )
    need(
        streams[0]["r_frame_rate"] == "30/1"
        and all(
            abs(float(v["duration"]) - frames / 30) < 0.002
            and float(v["start_time"]) == 0
            for v in streams[:2]
        ),
        "A/V timeline mismatch",
    )
    pts = sp.check_output(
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
            movie,
        ],
        timeout=45,
    ).splitlines()
    need(
        len(pts) == frames
        and all(abs(float(t) - i / 30) < 0.00001 for i, t in enumerate(pts)),
        "non-contiguous frame timestamps",
    )
    return movie, streams


def meter(image):
    """Cheap feedback from the unscaled frame, before contact-sheet resampling."""
    import numpy as np

    pixels = np.asarray(image)
    y = np.asarray(image.convert("L"))
    p05, p50, p95 = np.percentile(y, (5, 50, 95))
    hot = float(np.mean(y >= 235))
    dark = float(np.mean(y <= 12))
    flags = []
    if hot > 0.08:
        flags.append("broad_highlights")
    if dark > 0.4:
        flags.append("deep_shadows")
    if p95 - p05 < 48:
        flags.append("low_contrast")
    return dict(
        luma_p05=round(float(p05), 2),
        luma_median=float(p50),
        luma_p95=round(float(p95), 2),
        bright_fraction=round(hot, 6),
        shadow_fraction=round(dark, 6),
        near_peak_channel_fraction=round(float(np.mean(pixels.max(axis=2) >= 245)), 6),
        review=flags,
    )


class Sequence:
    def __init__(self, repo, rev, doc, files, args):
        self.root = repo.root
        self.rev = rev
        self.doc = doc
        self.files = files
        self.args = args
        self.view = dict(
            engine=checkpoints.code_digest(),
            aspect=args.aspect,
            edge=args.edge,
            quality=args.quality,
        )
        self.runtime_file = path_checked(self.root / "runtime.json")
        self.runtime = (
            decode(self.runtime_file.read_bytes())["key"]
            if self.runtime_file.is_file()
            else None
        )
        self.receipt = path_checked(
            self.root / "receipts" / (key([rev, self.view]) + ".json")
        )
        self.parts = path_checked(self.root / "parts")
        self.shots = doc["shots"]
        self.frames = sum(s["frames"] for s in self.shots)
        self.specs = [compile_shot(doc, s, files) for s in self.shots]
        self.models = {n: decode(files[f]) for n, f in doc.get("models", {}).items()}

    def spans(self):
        for index, spec in enumerate(self.specs):
            sig = key([self.view, self.runtime, spec])
            for start in range(0, spec["frames"], 30):
                end = min(start + 30, spec["frames"])
                yield index, start, end, key([sig, start, end])

    def part(self, k):
        return path_checked(self.parts / (k + ".h264"))

    def valid(self, k):
        path = self.part(k)
        stamp = path_checked(path.with_suffix(".sha256"))
        return (
            path.is_file()
            and stamp.is_file()
            and stamp.stat().st_size == 64
            and stamp.read_bytes() == file_hash(path).encode()
        )

    def plan(self):
        missing = {}
        seen = set()
        next_budget = 0
        pending = 0
        repeats = 0
        for i, a, b, k in self.spans():
            if k in seen:
                repeats += b - a
                continue
            seen.add(k)
            if not self.valid(k):
                missing.setdefault(self.shots[i]["id"], []).append([a, b])
                pending += b - a
                next_budget = next_budget or b - a
        pixels = self.args.edge**2
        if self.args.aspect != "square":
            pixels = pixels * 16 // 9
        return dict(
            pending_frames=pending,
            repeated_frames=repeats,
            next_budget=next_budget,
            pending_by_shot=missing,
            impacts=[
                dict(shot=s["id"], **b) for s in self.shots for b in s.get("duel", [])
            ],
            lip_sync={
                s["id"]: ("phonemes" if "timing" in s else "amplitude")
                for s in self.shots
                if "take" in s and "speaker" in s
            },
            estimated_mib=estimate(pixels, 2 if self.args.quality == "film" else 1),
            runtime_rechecked=False,
            has_receipt=self.receipt.exists(),
        )

    def result(self):
        need(self.receipt.exists(), "render this revision and view first")
        r = decode(self.receipt.read_bytes())
        need(r["revision"] == self.rev and r["view"] == self.view, "wrong receipt")
        movie = path_checked(self.root / "movies" / (key(r["delivery"]) + ".mp4"))
        need(file_hash(movie) == r["sha256"], "damaged story delivery")
        return dict(
            stage="published",
            movie=str(movie),
            receipt=str(self.receipt),
            sha256=r["sha256"],
            reused_frames=self.frames,
            pending_frames=0,
            rendered_frames=0,
            human_review="pending",
        )

    def stage(self, i):
        from .staging import Stage

        return Stage(self.specs[i], self.models, self.args.aspect)

    def scout(self, worker=None, profile=None):
        """Reuse identical shots, even across revisions, without trusting damaged tiles."""
        n = len(self.shots)
        need(n <= 48, "scout supports up to 48 shots")
        folder = path_checked(self.root / "scouts")

        def cached(path):
            proof = path_checked(path.with_suffix(".json"))
            if path.is_file() and proof.is_file():
                try:
                    data = decode(proof.read_bytes())
                    rec = data["record"]
                    if (
                        key(rec) == data["checksum"]
                        and rec["id"] == path.stem
                        and rec["sha256"] == file_hash(path)
                    ):
                        return rec["metering"]
                except (KeyError, TypeError, ValueError):
                    pass
            return None

        def save(path, image, readings):
            buf = io.BytesIO()
            image.save(buf, "PNG", compress_level=2)
            payload = buf.getvalue()
            rec = dict(id=path.stem, sha256=digest(payload), metering=readings)
            publish(path, payload)
            publish(
                path.with_suffix(".json"), stable(dict(checksum=key(rec), record=rec))
            )

        ids = [key([self.view, self.runtime, spec]) for spec in self.specs]
        path = path_checked(folder / (key(ids) + ".png"))
        readings = cached(path)
        if readings is not None:
            return dict(
                sheet=str(path),
                rendered_frames=0,
                cached=True,
                metering=readings,
                runtime_rechecked=worker is not None,
            )
        need(
            worker is not None,
            "no verified scout for this view, request a positive budget",
        )
        from PIL import Image

        tiles = {k: path_checked(folder / "tiles" / (k + ".png")) for k in ids}
        records = {k: cached(p) for k, p in tiles.items()}
        missing = sum(r is None for r in records.values())
        need(self.args.budget >= missing, f"scout needs {missing} new frames")
        w, h = profile["width"], profile["height"]
        ratio = min(1, 560 / w, 480 / h)
        tw, th = round(w * ratio), round(h * ratio)
        cols = math.ceil(math.sqrt(n * th * 1.75 / tw))
        cols = n if n <= 3 and tw >= th else min(cols, n)
        readings = []
        sheet = Image.new(
            "RGB",
            (cols * (tw + 6) - 6, math.ceil(n / cols) * (th + 6) - 6),
            (12, 18, 27),
        )
        for i, k in enumerate(ids):
            if records[k] is None:
                stage = self.stage(i)
                idx = self.shots[i]["frames"] // 2
                raw = sp.check_output(
                    [
                        worker,
                        str(w),
                        str(h),
                        "2" if profile["mode"] == "film" else "1",
                        str(profile["lanes"]),
                    ],
                    input=(stage.header + stage.frame(idx)).encode(),
                    timeout=60,
                )
                need(len(raw) == w * h * 3, "incomplete still")
                frame = Image.frombytes("RGB", (w, h), raw)
                reading = dict(frame=idx, **meter(frame))
                if stage.visibility:
                    reading["visibility"] = stage.visibility
                    if stage.visibility["missed_after"]:
                        reading["review"].append("face_visibility")
                tile = frame.resize((tw, th), Image.Resampling.LANCZOS)
                records[k] = reading
                save(tiles[k], tile, reading)
                sheet.paste(tile, (i % cols * (tw + 6), i // cols * (th + 6)))
            else:
                with Image.open(tiles[k]) as tile:
                    sheet.paste(tile, (i % cols * (tw + 6), i // cols * (th + 6)))
            readings.append(dict(index=i, **records[k]))
        save(path, sheet, readings)
        return dict(
            sheet=str(path),
            rendered_frames=missing,
            cached=False,
            metering=readings,
            runtime_rechecked=True,
        )

    def run(self):
        a = self.args
        need(0 <= a.budget <= MAX, "invalid new-frame budget")
        if a.action == "plan":
            return self.plan()
        if a.action == "result" or (
            a.action == "render" and a.budget == 0 and self.receipt.exists()
        ):
            return self.result()
        if a.action == "scout" and a.budget == 0:
            return self.scout()
        if a.action == "render" and a.budget < 30:
            plan0 = self.plan()
            if plan0["next_budget"] > a.budget:
                return dict(plan0, stage="paused")
        profile = plan(a.aspect, a.edge, a.quality, a.memory_mb)
        worker, platform = checkpoints.context()
        self.runtime = key(platform)
        publish(self.runtime_file, stable(dict(key=self.runtime)))
        if a.action == "scout":
            return self.scout(worker, profile)
        mkdir(self.parts)
        count = 0
        parts = []
        hashes = []
        last = None
        for i, start, end, k in self.spans():
            part = self.part(k)
            if not self.valid(k):
                if count + end - start > a.budget:
                    return dict(
                        self.plan(),
                        stage="paused",
                        rendered_frames=count,
                        runtime_rechecked=True,
                    )
                if last != i:
                    stage = self.stage(i)
                    last = i
                packets = stage.header + "".join(
                    stage.frame(f) for f in range(start, end)
                )
                with tempfile.TemporaryDirectory(dir=self.parts) as d:
                    temp = Path(d) / "shot.h264"
                    checkpoints.encode(
                        worker, profile, packets.encode(), temp, end - start
                    )
                    sha = file_hash(temp)
                    publish(part, source=temp, expected=sha)
                    publish(part.with_suffix(".sha256"), sha.encode())
                count += end - start
            parts.append(part)
            hashes.append([k, file_hash(part)])
        delivery = dict(
            view=self.view,
            segments=hashes,
            runtime=self.runtime,
            soundtrack=[
                [
                    s["frames"],
                    s.get("offset", 0),
                    s.get("text", ""),
                    s.get("duel"),
                    digest(self.files[s["take"]]) if "take" in s else None,
                ]
                for s in self.shots
            ],
        )
        path = path_checked(self.root / "movies" / (key(delivery) + ".mp4"))
        proof = path_checked(path.with_suffix(".json"))
        if (
            path.exists()
            and proof.exists()
            and decode(proof.read_bytes())["sha256"] == file_hash(path)
        ):
            streams = decode(proof.read_bytes())["streams"]
        else:
            with tempfile.TemporaryDirectory(dir=self.root) as d:
                movie, streams = mux(
                    Path(d), parts, self.shots, self.files, profile, self.frames
                )
                publish(path, source=movie, expected=file_hash(movie))
                publish(proof, stable(dict(sha256=file_hash(path), streams=streams)))
        publish(
            self.receipt,
            stable(
                dict(
                    schema="voxel.story.delivery/1",
                    revision=self.rev,
                    view=self.view,
                    delivery=delivery,
                    streams=streams,
                    sha256=file_hash(path),
                    shots=[s["id"] for s in self.shots],
                    lighting=[s["lighting"] for s in self.specs],
                    human_review="pending",
                )
            ),
        )
        return dict(
            self.result(), rendered_frames=count, reused_frames=self.frames - count
        )
