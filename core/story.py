"""Standard-library story compiler, revision store and agent commands."""

import io
import json
import os
import re
import tempfile
import wave
from pathlib import Path

from . import duel, lighting, models, performance, wardrobe
from .intake import data
from .store import (
    HEX,
    ID,
    LEGACY,
    decode,
    digest,
    filename,
    guard,
    need,
    path_checked,
    publish,
    stable,
    sync_dir,
)

SETS = ("platform", "vault", "garden")
PROPS = (
    "lamp",
    "crate",
    "pine",
    "bench",
    "gate",
    "books",
    "pot",
    "clock",
    "shelter",
    "banner",
    "rubble",
    "brazier",
)
GEAR = ("coat", "pack", "scarf", "cap", "goggles")
MOTIONS = (
    "idle",
    "step",
    "turn",
    "reaction",
    "block",
    "sit",
    "walk",
    "run",
    "attack",
    "equip",
    "hold",
    "fall",
    "rise",
    "kneel",
)
CAMERAS = ("wide", "medium", "close", "orbit", "follow")
SCHEMA = "voxel.story/1"
MAX = 54000


def number(x, lo, hi):
    return type(x) in (float, int) and lo <= x <= hi


def draft(src, out):
    """One line per camera cut, with persistent cast and location."""
    places = {}
    cast = {}
    shots = []
    names = []
    place = "platform"
    for line in data(src, 65536).decode("utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("@"):
            parts = line[1:].split()
            need(
                parts and parts[0] in SETS and len(set(parts)) == len(parts),
                "use @set followed by distinct actors",
            )
            place, *names = parts
            continue
        label, sep, text = line.partition(":")
        need(sep, "use Name/motion: line or Narrator: line")
        who, _, motion = label.strip().partition("/")
        text = text.strip()
        speaker = who if who != "Narrator" else None
        stage = names.copy()
        if speaker and speaker not in stage:
            stage.append(speaker)
        for name in stage:
            if name not in cast:
                i = len(cast)
                cast[name] = dict(
                    look=list(wardrobe.LOOKS)[i % len(wardrobe.LOOKS)],
                    profile=("tall", "field")[i % 2],
                )
        actors = [
            dict(id=name, motion=motion or "idle") if name == speaker else dict(id=name)
            for name in stage
        ]
        places[place] = dict(set=place)
        shot = dict(
            id=f"cut{len(shots) + 1}",
            place=place,
            actors=actors,
            frames=max(45, 24 + max(11 * len(text.split()), 2 * len(text))),
            text=text,
            camera="wide"
            if not speaker or not shots
            else "close"
            if len(stage) > 1
            else "medium",
        )
        if speaker:
            shot["speaker"] = speaker
        shots.append(shot)
    doc = dict(schema=SCHEMA, cast=cast, places=places, shots=shots)
    validate(doc, {})
    out = path_checked(out)
    need(not out.is_relative_to(LEGACY), "keep source outside legacy")
    with guard(out.parent):
        need(not out.exists(), "fresh output required")
        publish(out, (json.dumps(doc, indent=2, ensure_ascii=False) + "\n").encode())
    return dict(
        source=str(out),
        shots=len(shots),
        actors=list(cast),
        frames=sum(i["frames"] for i in shots),
        rendered_frames=0,
    )


def takes(raw):
    with wave.open(io.BytesIO(raw)) as w:
        count = w.getnframes()
        need(
            w.getparams()[:3] == (1, 2, 48000) and 0 < count <= 48000 * 60,
            "use mono PCM16 48kHz WAV up to 60s",
        )
        pcm = w.readframes(count)
        need(len(pcm) == count * 2, "truncated voice take")
        return pcm


def fields(obj, allowed):
    need(
        type(obj) == dict and not set(obj) - set(allowed.split()),
        "unknown fields in " + str(list(obj))[:120],
    )


def validate(doc, files):
    fields(doc, "schema cast places shots models")
    need(doc["schema"] == SCHEMA, "unknown story schema")
    cast, places, shots = doc["cast"], doc["places"], doc["shots"]
    imports = doc.get("models", {})
    need(
        isinstance(shots, list)
        and 1 <= len(shots) <= 512
        and len(cast) <= 128
        and len(places) <= 128
        and len(imports) <= 64,
        "story size limit",
    )
    for group in (cast, places, imports):
        need(
            type(group) == dict and all(ID.fullmatch(k) for k in group),
            "invalid identifier",
        )
    need(not set(imports) & set(PROPS), "model shadows built-in prop")
    sizes = {}
    for name, file in imports.items():
        model = decode(files[file])
        models.validate(model)
        sizes[name] = len(model["boxes"])

    def props(rows):
        need(type(rows) == list and len(rows) <= 64, "prop list limit")
        for p in rows:
            fields(p, "id x y z yaw scale")
            need(p["id"] in PROPS or p["id"] in imports, "unknown prop")
            need(
                all(number(p.get(k, 0), -20, 20) for k in ("x", "y", "z", "yaw"))
                and number(p.get("scale", 1), 0.01, 10),
                "invalid placement",
            )
        return sum(sizes.get(p["id"], 48) for p in rows)

    for p in places.values():
        fields(p, "set props lighting")
        lighting.check(p.get("lighting", {}))
        need(p["set"] in SETS, "unknown set")
        props(p.get("props", []))
    for name, c in cast.items():
        fields(c, "profile look scale gear attach")
        wardrobe.resolve(c["look"])
        need(
            c.get("profile", "tall") in ("field", "tall")
            and number(c.get("scale", 1), 0.7, 1.3),
            "invalid body",
        )
        g = c.get("gear", [])
        need(
            isinstance(g, list) and len(g) == len(set(g)) and set(g) <= set(GEAR),
            "invalid wardrobe",
        )
        if "attach" in c:
            a = c["attach"]
            fields(a, "id socket scale")
            need(
                a["id"] in imports
                and a["socket"] in ("head", "left", "right", "back")
                and number(a.get("scale", 1), 0.01, 5),
                "invalid socket",
            )
    seen = set()
    total = 0
    for s in shots:
        fields(
            s,
            "id frames actors place props text speaker take offset camera focus lighting timing spoken duel visibility caption_only",
        )
        lighting.check(s.get("lighting", {}))
        need(
            ID.fullmatch(s["id"]) and s["id"] not in seen,
            "invalid or duplicate shot id",
        )
        seen.add(s["id"])
        need(
            type(s["frames"]) == int and 1 <= s["frames"] <= 1800,
            "shot needs 1–1800 frames",
        )
        total += s["frames"]
        need(
            s["place"] in places and s.get("camera", "wide") in CAMERAS,
            "unknown location or camera",
        )
        count = props(places[s["place"]].get("props", [])) + props(s.get("props", []))
        need(
            isinstance(s["actors"], list) and len(s["actors"]) <= 6,
            "at most six actors per shot",
        )
        present = set()
        for actor in s["actors"]:
            fields(actor, "id motion x z yaw gesture hand look_at")
            if "gesture" in actor:
                need(actor["gesture"] in performance.GESTURES, "unknown gesture")
                need(
                    actor["gesture"] in ("nod", "shake")
                    or actor.get("motion", "idle") in ("idle", "reaction", "turn"),
                    "arm gestures need idle, turn or reaction",
                )
            if "hand" in actor:
                need(
                    actor.get("gesture") in ("offer", "halt")
                    and actor["hand"] in ("left", "right"),
                    "invalid gesture hand",
                )
            key = actor["id"]
            need(
                key in cast
                and key not in present
                and actor.get("motion", "idle") in MOTIONS,
                "unknown or duplicate actor or action",
            )
            need(
                all(number(actor.get(k, 0), -8, 8) for k in ("x", "z", "yaw")),
                "actor placement outside stage",
            )
            present.add(key)
            if "attach" in cast[key]:
                count += sizes[cast[key]["attach"]["id"]]
        need(count <= 12000, "reduce props or simplify models")
        for entry in s["actors"]:
            if "look_at" in entry:
                need(
                    entry["look_at"] in present and entry["look_at"] != entry["id"],
                    "look_at needs another visible actor",
                )
        need(
            s.get("visibility", "off") in ("auto", "check", "off"),
            "invalid visibility mode",
        )
        if s.get("visibility", "off") != "off":
            need(present, "visibility requires an actor")
        if "duel" in s:
            duel.validate(s, cast)
        if s.get("camera") == "follow":
            need(present, "follow needs an actor")
        for key in ("speaker", "focus"):
            if key in s:
                need(s[key] in present, "speaker or focus missing from shot")
        text = s.get("text", "")
        need(
            type(text) == str
            and len(text) <= 480
            and all(ch.isprintable() for ch in text),
            "invalid caption",
        )
        if "caption_only" in s:
            need(
                type(s["caption_only"]) is bool and text and "take" not in s,
                "caption_only requires a caption without audio",
            )
        offset = s.get("offset", 0)
        need(type(offset) == int and 0 <= offset < s["frames"], "invalid speech offset")
        if "take" in s:
            need(
                len(takes(files[s["take"]])) <= (s["frames"] - offset) * 3200,
                "take longer than shot " + s["id"],
            )
        if "timing" in s or "spoken" in s:
            need(
                "speaker" in s and "take" in s,
                "timing requires a visible speaker and a take",
            )
            performance.identity(s, files)
            if "timing" in s:
                performance.validated(s, files)
    need(total <= MAX, "story exceeds 30 minutes")
    return total


def snapshot(path):
    src = path_checked(path)
    doc = decode(data(src, 2**21))
    files = {}
    total = 0
    refs = [(v, "json") for v in doc.get("models", {}).values()] + [
        (s["take"], "wav") for s in doc["shots"] if "take" in s
    ]
    refs.extend((s["timing"], "json") for s in doc["shots"] if "timing" in s)
    for name, ext in refs:
        need(
            re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,63}\." + ext, name)
            and name.lower() != "story.json",
            "use a flat portable asset name",
        )
        filename(name)
        if name in files:
            continue
        raw = data(src.parent / name, 1024**2 if ext == "json" else 6000000)
        total += len(raw)
        need(total <= 128 * 1024**2, "story resources exceed 128 MiB")
        files[name] = raw
    need(len({n.lower() for n in files}) == len(files), "case collision")
    validate(doc, files)
    return doc, files


class Story:
    def __init__(self, store, name):
        need(ID.fullmatch(name), "invalid story id")
        filename(name)
        self.name = name
        self.root = path_checked(Path(store) / ".stories" / name)
        need(not self.root.is_relative_to(LEGACY), "keep story outside legacy")
        self.head = path_checked(self.root / "HEAD")

    def current(self):
        return data(self.head, 64).decode() if self.head.exists() else None

    def blob(self, key):
        need(HEX.fullmatch(key), "invalid source key")
        return path_checked(self.root / "objects" / key)

    def read(self, rev):
        need(rev and HEX.fullmatch(rev), "missing story revision")
        raw = data(self.root / "history" / rev, 4 * 1024**2)
        need(digest(raw) == rev, "damaged story history")
        meta = decode(raw)
        need(meta["project"] == self.name, "wrong story")
        files = {}
        for n, k in meta["assets"].items():
            filename(n)
            raw = data(self.blob(k), 6000000)
            need(digest(raw) == k, "damaged " + n)
            files[n] = raw
        validate(meta["story"], files)
        return meta, files

    def commit(self, expected, doc, files):
        need(self.current() == expected, "stale story revision")
        hashes = {n: digest(v) for n, v in files.items()}
        if expected:
            old, _ = self.read(expected)
            if old["story"] == doc and old["assets"] == hashes:
                return expected
        for name, key in hashes.items():
            if not self.blob(key).exists():
                publish(self.blob(key), files[name])
        raw = stable(dict(project=self.name, story=doc, assets=hashes, parent=expected))
        revision = digest(raw)
        publish(self.root / "history" / revision, raw)
        self.read(revision)
        publish(self.head, revision.encode())
        return revision

    def export(self, doc, files, path):
        need(
            not path_checked(path).is_relative_to(self.root),
            "fresh external folder required",
        )
        return write_source(doc, files, path)


def write_source(doc, files, path):
    out = path_checked(path)
    need(
        not out.exists() and not out.is_relative_to(LEGACY),
        "fresh external folder required",
    )
    from .store import mkdir

    mkdir(out.parent)
    with tempfile.TemporaryDirectory(dir=out.parent) as d:
        stage = Path(d) / "source"
        publish(
            stage / "story.json",
            (json.dumps(doc, indent=2, ensure_ascii=False) + "\n").encode(),
        )
        for name, raw in files.items():
            publish(stage / name, raw)
        need(not out.exists(), "destination changed")
        stage.rename(out)
        sync_dir(out.parent)
    return str(out)


def options(sub):
    actions = sub.add_parser("story").add_subparsers(dest="action", required=True)
    actions.add_parser("library")
    edge = actions.add_parser(
        "edge-voice", help="send missing spoken lines to Edge TTS online"
    )
    edge.add_argument("source", type=Path)
    edge.add_argument("--out", type=Path, required=True)
    edge.add_argument("--voice", action="append", default=[], metavar="CAST_ID=VOICE")
    edge.add_argument("--default", default="en-US-AndrewNeural")
    align = actions.add_parser("align")
    align.add_argument("source", type=Path)
    align.add_argument("--out", required=True, type=Path)
    for action in (
        "draft",
        "bake",
        "import",
        "export",
        "rollback",
        "status",
        "plan",
        "scout",
        "render",
        "result",
    ):
        p = actions.add_parser(action)
        if action not in ("draft", "bake"):
            p.add_argument("project")
        if action in ("draft", "bake", "import"):
            p.add_argument("source", type=Path)
        if action in ("draft", "bake", "export"):
            p.add_argument("--out", required=True, type=Path)
        if action not in ("draft", "status", "plan"):
            p.add_argument("--expect", required=action != "import")
        if action == "rollback":
            p.add_argument("--target")
        if action == "bake":
            p.add_argument("--resolution", type=int, default=20)
        if action in ("scout", "plan", "render", "result"):
            p.add_argument(
                "--aspect",
                choices=("landscape", "portrait", "square"),
                default="landscape",
            )
            p.add_argument(
                "--edge", choices=(270, 360, 540, 720, 1080), type=int, default=270
            )
            p.add_argument("--quality", choices=("fast", "film"), default="fast")
            p.add_argument("--memory-mb", type=int)
            p.add_argument("--budget", type=int, default=30)
            if action == "scout":
                p.add_argument("--page", type=int, default=1)
                p.add_argument(
                    "--sample",
                    choices=("start", "middle", "end", "impact"),
                    default="middle",
                )


def perform(a):
    if a.action == "library":
        return dict(
            lighting=lighting.LIMITS,
            presets=lighting.PRESETS,
            sets=SETS,
            props=PROPS,
            gear=GEAR,
            motions=MOTIONS,
            duel_moves=list(duel.MOVES),
            visibility=["off", "check", "auto"],
            gestures=performance.GESTURES,
            cameras=CAMERAS,
            looks=list(wardrobe.LOOKS),
            schema=SCHEMA,
            fps=30,
            max_frames=MAX,
        )
    if a.action == "edge-voice":
        from .edge_voice import prepare

        return prepare(a.source, a.out, a.voice, a.default)
    if a.action == "align":
        return performance.align(a.source, a.out)
    if a.action == "draft":
        return draft(a.source, a.out)
    if a.action == "bake":
        return models.bake(a.source, a.expect, a.out, a.resolution)
    repo = Story(a.store, a.project)
    with guard(repo.root):
        rev = repo.current()
        if a.action not in ("status", "plan"):
            need(a.expect == rev, "stale story revision, read story status")
        if a.action == "import":
            rev = repo.commit(rev, *snapshot(a.source))
        meta, files = repo.read(rev)
        if a.action == "rollback":
            prev, old = repo.read(a.target or meta["parent"])
            rev = repo.commit(rev, prev["story"], old)
            meta, files = repo.read(rev)
        doc = meta["story"]
        result = dict(
            project=a.project,
            revision=rev,
            parent=meta["parent"],
            shots=len(doc["shots"]),
            frames=sum(s["frames"] for s in doc["shots"]),
            rendered_frames=0,
        )
        if a.action == "export":
            result["folder"] = repo.export(doc, files, a.out)
        if a.action in ("plan", "render", "scout", "result"):
            from .sequence import Sequence

            os.environ["OPENBLAS_NUM_THREADS"] = "1"
            result.update(Sequence(repo, rev, doc, files, a).run())
        return result
