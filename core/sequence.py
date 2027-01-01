"""Content-addressed shot rendering at 30 fps. Plan and result are stdlib only."""

import array
import math
import sys
import tempfile
import wave
from functools import cached_property
from pathlib import Path

from . import media, checkpoints, lighting, performance
from .picture import estimate, plan
from .store import (
    decode,
    digest,
    key,
    file_hash,
    mkdir,
    need,
    path_checked,
    publish,
    stable,
)
from .story import MAX, takes
from .speech import stamp as stamp, subtitles
from .storyboard import meter as meter, scout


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


def dialogue_report(shots, files, max_cps=20, min_seconds=0.75):
    warnings = []
    voiced = sum("take" in s for s in shots)
    for s in shots:
        if not s.get("text"):
            continue
        duration = (s["frames"] - s.get("offset", 0)) / 30
        if "take" in s:
            duration = min(duration, len(takes(files[s["take"]])) / 96000 + 0.1)
        elif not s.get("caption_only"):
            warnings.append(dict(shot=s["id"], reason="missing_take"))
        if duration < min_seconds or len(s["text"]) > max_cps * duration:
            warnings.append(
                dict(shot=s["id"], reason="short_caption", seconds=round(duration, 3))
            )
    return dict(voiced=voiced, warnings=warnings)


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
                captions.append(dict(start=a, end=b, text=s["text"]))
            cursor += n
    if captions:
        (folder / "lines.srt").write_bytes(subtitles(captions))
    return bool(captions)


def mux(folder, segments, shots, files, profile, frames, *, hashes=None):
    raw = folder / "sequence.h264"
    expected = hashes if hashes is not None else [None] * len(segments)
    media.concatenate(raw, zip(segments, expected, strict=True))
    subs = soundtrack(shots, files, folder)
    movie = folder / "story.mp4"
    streams = media.assemble(
        raw,
        folder / "voice.wav",
        movie,
        profile,
        frames,
        subtitles=folder / "lines.srt" if subs else None,
        story=True,
    )
    return movie, streams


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

    @cached_property
    def specs(self):
        return [compile_shot(self.doc, s, self.files) for s in self.shots]

    @cached_property
    def models(self):
        return {n: decode(self.files[f]) for n, f in self.doc.get("models", {}).items()}

    def spans(self):
        for index, spec in enumerate(self.specs):
            # Auto visibility can depend on expression geometry anywhere in
            # the shot. Keep its conservative scope for camera consistency.
            local = spec.get("visibility") != "auto"
            tracks = ("mouth", "visemes") if local else ()
            common = {k: v for k, v in spec.items() if k not in tracks}
            sig = key([self.view, self.runtime, common])
            for start in range(0, spec["frames"], 30):
                end = min(start + 30, spec["frames"])
                yield (
                    index,
                    start,
                    end,
                    key([sig, start, end, [spec[k][start:end] for k in tracks]]),
                )

    def part(self, k):
        return path_checked(self.parts / (k + ".h264"))

    def verified_hash(self, k):
        path = self.part(k)
        stamp = path_checked(path.with_suffix(".sha256"))
        if path.is_file() and stamp.is_file() and stamp.stat().st_size == 64:
            sha = file_hash(path)
            if stamp.read_bytes() == sha.encode():
                return sha
        return None

    def valid(self, k):
        return self.verified_hash(k) is not None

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
            dialogue=dialogue_report(self.shots, self.files),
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
            return scout(self)
        if a.action == "render" and a.budget < 30:
            plan0 = self.plan()
            if plan0["next_budget"] > a.budget:
                return dict(plan0, stage="paused")
        profile = plan(a.aspect, a.edge, a.quality, a.memory_mb)
        worker, platform = checkpoints.context()
        self.runtime = key(platform)
        publish(self.runtime_file, stable(dict(key=self.runtime)))
        if a.action == "scout":
            return scout(self, worker, profile)
        mkdir(self.parts)
        count = 0
        parts = []
        hashes = []
        last = None
        verified = {}
        for i, start, end, k in self.spans():
            part = self.part(k)
            sha = verified.get(k) or self.verified_hash(k)
            if sha is None:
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
                    media.encode(worker, profile, packets.encode(), temp, end - start)
                    sha = file_hash(temp)
                    publish(part, source=temp, expected=sha)
                    publish(part.with_suffix(".sha256"), sha.encode())
                count += end - start
            parts.append(part)
            verified[k] = sha
            hashes.append([k, sha])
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
        record = (
            decode(proof.read_bytes()) if proof.is_file() and path.is_file() else None
        )
        if record and record["sha256"] == file_hash(path):
            streams = record["streams"]
            movie_hash = record["sha256"]
        else:
            with tempfile.TemporaryDirectory(dir=self.root) as d:
                movie, streams = mux(
                    Path(d),
                    parts,
                    self.shots,
                    self.files,
                    profile,
                    self.frames,
                    hashes=[h for _, h in hashes],
                )
                movie_hash = file_hash(movie)
                publish(path, source=movie, expected=movie_hash)
                publish(proof, stable(dict(sha256=movie_hash, streams=streams)))
        publish(
            self.receipt,
            stable(
                dict(
                    schema="voxel.story.delivery/1",
                    revision=self.rev,
                    view=self.view,
                    delivery=delivery,
                    streams=streams,
                    sha256=movie_hash,
                    shots=[s["id"] for s in self.shots],
                    lighting=[s["lighting"] for s in self.specs],
                    human_review="pending",
                )
            ),
        )
        return dict(
            self.result(), rendered_frames=count, reused_frames=self.frames - count
        )
