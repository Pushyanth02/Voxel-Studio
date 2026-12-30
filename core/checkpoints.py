"""Shot-scoped recovery for the 360-frame Night Shift pilot."""

import json
import os
import shutil
import subprocess as sp
import tempfile
from functools import lru_cache
from pathlib import Path

from .speech import read
from .store import (
    ROOT,
    digest,
    file_hash,
    mkdir,
    need,
    path_checked,
    publish,
    stable,
    sync_dir,
)

CUTS = (0, 78, 120, 240, 312, 360)
SHOTS = [(i, min(i + 30, b)) for a, b in zip(CUTS, CUTS[1:]) for i in range(a, b, 30)]


def visible(i):
    if i < 120 or i >= 312:
        return ("guard",)
    if i >= 240:
        return ("scout",)
    return ("guard", "scout")


def code_digest():
    folder = ROOT / "core"
    files = {
        p.name: file_hash(p)
        for p in sorted(folder.iterdir())
        if p.suffix in (".py", ".cpp", ".json")
    }
    files["manifest"] = file_hash(ROOT / "legacy/WORKSPACE.json")
    return digest(stable(files))


def context():
    from .native import pin
    from .picture import build

    env, _ = pin(legacy_worker=False)
    worker = build(env)
    tools = {}
    for tool in ("ffmpeg", "ffprobe"):
        exe = shutil.which(tool)
        need(exe, tool + " required")
        tools[tool] = file_hash(Path(exe))
    return worker, dict(environment=env, worker_sha256=file_hash(worker), tools=tools)


def encode(worker, profile, packets, path, frames):
    w, h = profile["width"], profile["height"]
    command = [
        worker,
        str(w),
        str(h),
        "2" if profile["mode"] == "film" else "1",
        str(profile["lanes"]),
    ]
    with tempfile.TemporaryFile(dir=path.parent) as src:
        src.write(packets)
        src.seek(0)
        with sp.Popen(
            command, stdin=src, stdout=sp.PIPE, env=dict(os.environ, VOXEL_CPU_THREADS="1")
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
    probe(path, w, h, frames, False)


def probe(path, w, h, frames, muxed):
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
            timeout=30,
        ).splitlines()
        need(
            len(times) == frames
            and all(abs(float(t) - i / 30) < 0.00001 for i, t in enumerate(times)),
            "discontinuous frame clock",
        )
        need(
            len(streams) == 2
            and streams[1]["codec_name"] == "aac"
            and streams[1]["sample_rate"] == "48000"
            and all(
                float(i["start_time"]) == 0 and abs(float(i["duration"]) - 12) < 0.001
                for i in streams
            ),
            "invalid assembled clock",
        )
    return streams


class Job:
    def __init__(self, project, revision, meta, args):
        self.project = project
        self.rev = revision
        self.meta = meta
        self.args = args
        self.out = path_checked(project.root / "output")
        self.cache = path_checked(project.root / "segments")
        self.progress = path_checked(project.root / "progress.json")
        self.looks = project.looks(meta)
        self.source = dict(
            engine=code_digest(), edge=args.edge, aspect=args.aspect, quality=args.quality
        )
        self.runtime_file = path_checked(project.root / "runtime.json")
        self.runtime = read(self.runtime_file)["key"] if self.runtime_file.exists() else None
        self.lines = []
        if "script.json" in meta["files"]:
            data = read(project.blob(meta["files"]["script.json"]))
            clocks = {}
            for name, key in meta["files"].items():
                if name.startswith("timing/"):
                    ident = read(project.blob(key))["identity"]
                    clocks[digest(stable([ident[k] for k in ("audio_sha256", "text", "role")]))] = (
                        key
                    )
            for row in data["lines"]:
                if row["role"] == "narrator":
                    continue
                wav = meta["files"][row["id"] + ".wav"]
                timing = clocks[digest(stable([wav, row["text"], row["role"]]))]
                self.lines.append(
                    dict(
                        role=row["role"],
                        start=row["start"],
                        end=row["end"],
                        emotion=row.get("emotion", "neutral"),
                        timing=timing,
                    )
                )
        self.rendered = 0
        self.used = 0

    def key(self, a, b):
        inputs = dict(
            self.source,
            runtime=self.runtime,
            span=[a, b],
            cast={k: self.looks[k] for k in visible(a)},
            voiced="script.json" in self.meta["files"],
            acting=[r for r in self.lines if r["start"] < b and r["end"] > a],
        )
        return digest(stable(inputs))

    def material(self, a, b):
        key = self.key(a, b)
        return (
            key,
            path_checked(self.cache / (key + ".h264")),
            path_checked(self.cache / (key + ".json")),
        )

    def valid(self, a, b):
        key, movie, proof = self.material(a, b)
        if not proof.is_file() or not movie.is_file():
            return False
        try:
            saved = read(proof)
            return saved == dict(key=key, start=a, end=b, sha256=file_hash(movie))
        except (OSError, ValueError):
            return False

    def plan(self):
        from .picture import estimate

        done = []
        missing = []
        for span in SHOTS:
            (done if self.valid(*span) else missing).append(span)
        pending = sum(b - a for a, b in missing)
        pixels = self.args.edge**2
        if self.args.aspect != "square":
            pixels = pixels * 16 // 9
        level = 2 if self.args.quality == "film" else 1
        return dict(
            project=self.project.name,
            revision=self.rev,
            aspect=self.args.aspect,
            edge=self.args.edge,
            quality=self.args.quality,
            verified_frames=360 - pending,
            estimated_mib=estimate(pixels, level),
            pending_coverage_samples=pixels * level**2 * pending,
            next_action="result" if self.record_path().is_file() else "render",
            pending_frames=pending,
            next_budget=missing[0][1] - missing[0][0] if missing else 0,
            pending_ranges=missing,
            rendered_frames=self.rendered,
            paid_calls=0,
            runtime_rechecked=False,
            free_mib=shutil.disk_usage(self.project.root).free // 2**20,
        )

    def log(self, state, active=None):
        publish(
            self.progress,
            stable(
                dict(
                    revision=self.rev,
                    state=state,
                    active=active,
                    rendered_frames=self.rendered,
                    reused_frames=self.used,
                    view=self.source,
                )
            ),
        )

    def publish_result(self, result):
        # All paths in the private result record are relative to this project.
        names = {"movie": result["movie"], "receipt": result["receipt"]}
        if "audio_receipt" in result:
            names["audio_receipt"] = result["audio_receipt"]
        names.update(result.get("files", {}))
        if "effects" in result:
            names["effects"] = result["effects"]
        out = {}
        for name, p in names.items():
            item = path_checked(p)
            rel = item.relative_to(self.project.root)
            out[name] = dict(file=rel.as_posix(), sha256=file_hash(item))
        record = dict(revision=self.rev, view=self.source, outputs=out)
        publish(self.record_path(), stable(record))
        self.log("published")
        return dict(
            result,
            stage="published",
            project=self.project.name,
            revision=self.rev,
            rendered_frames=self.rendered,
            reused_frames=360 - self.rendered,
            pending_frames=0,
            human_review="pending",
            record=str(self.record_path()),
        )

    def record_path(self):
        return path_checked(
            self.project.root / "deliveries" / (digest(stable([self.rev, self.source])) + ".json")
        )

    def result(self):
        p = self.record_path()
        need(p.is_file(), "no published delivery for this revision and view")
        data = read(p)
        need(data["revision"] == self.rev and data["view"] == self.source, "stale result")
        files = {}
        for name, item in data["outputs"].items():
            asset = path_checked(self.project.root / item["file"])
            need(
                asset.is_relative_to(self.out) and file_hash(asset) == item["sha256"],
                "damaged delivery",
            )
            files[name] = str(asset)
        return dict(
            stage="published",
            revision=self.rev,
            project=self.project.name,
            record=str(p),
            movie=files.pop("movie"),
            receipt=files.pop("receipt"),
            files=files,
            rendered_frames=0,
            reused_frames=360,
            pending_frames=0,
            human_review="pending",
        )

    def execute(self):
        a = self.args
        budget = a.budget
        need(0 <= budget <= 360, "choose a new-frame budget from 0 to 360")
        if budget == 0 and self.record_path().exists():
            return self.result()
        if budget < 30:
            initial = self.plan()
            if initial["next_budget"] > budget:
                return dict(initial, stage="paused", reused_frames=0)
        from . import speech
        from .acting import acting, compile_tracks
        from .detail import architecture
        from .direction import packet
        from .fight import stage
        from .parts import station
        from .picture import plan
        from .pilot import verify

        profile = plan(a.aspect, a.edge, a.quality, a.memory_mb)
        worker, platform = context()
        self.runtime = digest(stable(platform))
        publish(self.runtime_file, stable(dict(key=self.runtime)))
        mkdir(self.cache)
        # Only this project owns the lock. An interrupted encoder can leave a
        # scratch file, but the verified segment directory is never swept.
        for d in self.cache.glob("pending-*"):
            if d.is_dir() and not d.is_symlink():
                leftover = path_checked(d / "part.h264")
                if leftover.is_file():
                    leftover.unlink()
                if not any(d.iterdir()):
                    d.rmdir()
        self.log("planned")
        script = self.project.script(self.meta)
        faces = None
        if script:
            lines, _ = speech.prepare(script, speech.load(script))
            faces = compile_tracks(lines)["faces"]
        sampler = lru_cache(maxsize=360)(lambda i: stage(i, "block"))
        checks_path = path_checked(
            self.cache / (digest(stable([self.runtime, self.source["engine"]])) + ".checks")
        )
        if not checks_path.exists():
            report = verify(sampler, True)
            publish(checks_path, stable(dict(report=report, hash=digest(stable(report)))))
        checked = read(checks_path)
        need(digest(stable(checked["report"])) == checked["hash"], "damaged motion checks")
        if faces is not None:
            sampler = acting(sampler, faces)
        scene = station(2.65, midnight=True) + architecture()
        segments = []
        for start, end in SHOTS:
            key, path, proof = self.material(start, end)
            if self.valid(start, end):
                self.used += end - start
            elif end - start > budget - self.rendered:
                self.log("paused", [start, end])
                return dict(
                    self.plan(),
                    stage="paused",
                    runtime_rechecked=True,
                    reused_frames=self.used,
                    progress=str(self.progress),
                )
            else:
                self.log("running", [start, end])
                data = scene + "".join(
                    packet(i, a.aspect, "main", sampler, True, self.looks)
                    for i in range(start, end)
                )
                with tempfile.TemporaryDirectory(dir=self.cache, prefix="pending-") as d:
                    tmp = Path(d) / "part.h264"
                    encode(worker, profile, data.encode(), tmp, end - start)
                    h = file_hash(tmp)
                    publish(path, source=tmp, expected=h)
                    publish(proof, stable(dict(key=key, start=start, end=end, sha256=h)))
                self.rendered += end - start
                self.log("verified", [start, end])
            segments.append((key, path, read(proof)["sha256"]))
        self.log("assembling")
        picture = self.assemble(profile, platform, segments, checked["report"])
        if not script:
            return self.publish_result(picture)
        from argparse import Namespace

        from .voice_cli import perform

        result = perform(
            Namespace(cmd="speech", script=script, out=self.out, budget=budget, audio_only=False),
            prepared_picture=picture,
        )
        result["movie"] = result["files"]["performance.mp4"]
        return self.publish_result(result)

    def assemble(self, profile, platform, segments, checks):
        from .foley import wav

        w, h = profile["width"], profile["height"]
        config = dict(
            platform,
            schema="voxel.fight/1",
            style="block",
            aspect=self.args.aspect,
            quality=self.args.quality,
            width=w,
            height=h,
            angle="main",
            start=0,
            end=360,
            segments=[[key, sha] for key, _, sha in segments],
            looks=self.looks,
            source=self.source,
        )
        parent = path_checked(self.out / "picture")
        mkdir(parent)
        root = path_checked(parent / digest(stable(config)))
        cached = root.exists()
        if not cached:
            with tempfile.TemporaryDirectory(dir=parent) as d:
                tmp = Path(d)
                folder = tmp / "stage"
                mkdir(folder)
                raw = tmp / "continuous.h264"
                with raw.open("wb") as stream:
                    for _, path, sha in segments:
                        need(file_hash(path) == sha, "checkpoint changed")
                        with path.open("rb") as part:
                            shutil.copyfileobj(part, stream)
                movie = folder / "pilot.mp4"
                audio = folder / "effects.wav"
                publish(audio, wav(0, 360))
                sp.run(
                    [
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
                        "-c:v",
                        "copy",
                        "-c:a",
                        "aac",
                        "-b:a",
                        "160k",
                        "-movflags",
                        "+faststart",
                        movie,
                    ],
                    check=True,
                    timeout=90,
                )
                streams = probe(movie, w, h, 360, True)
                with movie.open("rb") as stream:
                    os.fsync(stream.fileno())
                hashes = {p.name: file_hash(p) for p in (movie, audio)}
                publish(
                    folder / "receipt.json",
                    stable(dict(config=config, hashes=hashes, checks=checks, streams=streams)),
                )
                need(not root.exists(), "assembly destination changed")
                folder.rename(root)
                sync_dir(parent)
        saved = read(root / "receipt.json")
        need(stable(saved["config"]) == stable(config), "damaged picture receipt")
        for name in ("pilot.mp4", "effects.wav"):
            need(file_hash(path_checked(root / name)) == saved["hashes"][name], "damaged assembly")
        return dict(
            movie=str(root / "pilot.mp4"),
            effects=str(root / "effects.wav"),
            receipt=str(root / "receipt.json"),
            cached=cached,
            rendered_frames=self.rendered,
            picture=dict(profile, style="block", looks=self.looks),
        )
