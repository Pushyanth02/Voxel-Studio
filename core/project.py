"""Local Night Shift revisions. A handoff includes only the current source closure."""

import io
import json
import re
import stat
import tempfile
import uuid
import wave
import zipfile
from pathlib import Path

from . import speech, wardrobe
from .store import (
    HEX,
    ID,
    LEGACY,
    digest,
    file_hash,
    filename,
    guard,
    need,
    path_checked,
    publish,
    stable,
    sync_dir,
)

SCHEMA = "voxel.workspace/1"
ROLES = ("guard", "scout")
MAX_BYTES = 32 * 1024 * 1024
MEMBER = re.compile(
    r"(script\.json|[A-Za-z][A-Za-z0-9_-]{0,63}\.wav|(?:timing|packs)/[a-f0-9]{64}\.json)"
)


def bounded(path, limit):
    p = path_checked(path)
    need(p.is_file() and p.stat().st_size <= limit, "missing or oversized " + p.name)
    return p.read_bytes()


def voice_files(script):
    """Select the exact timing sidecar by recording identity, never glob a project."""
    script = path_checked(script)
    cfg = speech.load(script)
    result = {"script.json": stable(cfg)}
    for row in cfg["lines"]:
        role = row["role"]
        start, end = row["start"], row["end"]
        need(
            role == "narrator"
            or (role == "scout" and 120 <= start < end <= 312)
            or (role == "guard" and (end <= 240 or start >= 312)),
            "speaker outside shot",
        )
        name = row["id"] + ".wav"
        raw = bounded(script.parent / name, 1999999)
        with wave.open(io.BytesIO(raw), "rb") as w:
            n = w.getnframes()
            need(
                w.getparams()[:3] == (1, 2, 48000)
                and 0 < n <= (end - start) * speech.STEP
                and len(w.readframes(n)) == 2 * n,
                "invalid take",
            )
        identity = dict(
            schema="voxel.phones/1",
            text=row["text"],
            role=role,
            samples=n,
            audio_sha256=digest(raw),
        )
        timing = "timing/" + digest(stable(identity)) + ".json"
        sidecar = bounded(script.parent / timing, 1000000)
        data = json.loads(sidecar)
        need(
            data["identity"] == identity
            and [x["word"] for x in data["words"]] == speech.WORD.findall(row["text"].lower()),
            "stale take or timing",
        )
        prev = 0
        for item in data["words"]:
            need(item["phones"], "empty timing")
            for symbol, a, b in item["phones"]:
                need(
                    type(a) == type(b) == int and prev <= a < b <= n and isinstance(symbol, str),
                    "invalid timing",
                )
                prev = b
        result[name] = raw
        result[timing] = sidecar
    need(sum(map(len, result.values())) <= MAX_BYTES - 200000, "speech source too large")
    return result


def validate_meta(meta, project):
    need(
        set(meta) == {"schema", "project", "parent", "lineage", "cast", "files"}
        and meta["schema"] == SCHEMA
        and meta["project"] == project,
        "wrong handoff project or schema",
    )
    need(
        re.fullmatch("[0-9a-f]{32}", meta["lineage"])
        and (meta["parent"] is None or HEX.fullmatch(meta["parent"])),
        "invalid ancestry",
    )
    need(set(meta["cast"]) == set(ROLES), "invalid cast")
    for item in meta["cast"].values():
        need(set(item) == {"look", "pack"} and ID.fullmatch(item["look"]), "invalid actor")
        if item["pack"] is None:
            wardrobe.resolve(item["look"])
        else:
            need(HEX.fullmatch(item["pack"]), "invalid pack reference")
    need(isinstance(meta["files"], dict) and len(meta["files"]) <= 67, "invalid file list")
    for name, h in meta["files"].items():
        need(MEMBER.fullmatch(name) and HEX.fullmatch(h), "invalid source path or digest")
        filename(name.split("/")[-1])


def packs(cast):
    return {"packs/" + v["pack"] + ".json": v["pack"] for v in cast.values() if v["pack"]}


def resolve(meta, read):
    looks = {}
    for role, item in meta["cast"].items():
        key, name = item["pack"], item["look"]
        if key:
            pack = wardrobe.validate(read(key), key)
            need(name in pack["looks"], "look missing from pack")
            looks[role] = pack["looks"][name]
        else:
            wardrobe.resolve(name)
            looks[role] = name
    return looks


class Project:
    def __init__(self, store, project):
        need(ID.fullmatch(project), "invalid project name")
        filename(project)
        self.name = project
        self.base = path_checked(Path(store) / ".projects")
        need(not self.base.is_relative_to(LEGACY), "keep store outside legacy")
        self.root = path_checked(self.base / project.lower())
        self.head = path_checked(self.root / "HEAD")

    def blob(self, key):
        need(HEX.fullmatch(key), "invalid object digest")
        return path_checked(self.root / "objects" / key)

    def current(self):
        return bounded(self.head, 64).decode() if self.head.exists() else None

    def read(self, revision, deep=True):
        need(revision and HEX.fullmatch(revision), "missing or invalid project revision")
        raw = bounded(self.root / "history" / revision, 65536)
        need(digest(raw) == revision, "damaged revision")
        meta = json.loads(raw)
        validate_meta(meta, self.name)
        if deep:
            for key in set(meta["files"].values()):
                need(file_hash(self.blob(key)) == key, "damaged project source")
        return meta

    def require(self, expected):
        need(self.current() == expected, "stale project revision, read workspace status")
        return self.read(expected)

    def source(self, meta):
        return digest(
            stable({k: v for k, v in meta["files"].items() if not k.startswith("packs/")})
        )

    def looks(self, meta):
        return resolve(meta, lambda key: bounded(self.blob(key), 65536))

    def script(self, meta):
        if "script.json" not in meta["files"]:
            return None
        folder = path_checked(self.root / "inputs" / self.source(meta))
        for name, h in meta["files"].items():
            if name.startswith("packs/"):
                continue
            p = path_checked(folder / name)
            if not p.exists():
                publish(p, source=self.blob(h), expected=h)
            need(file_hash(p) == h, "staged source changed")
        return folder / "script.json"

    def status(self):
        rev = self.current()
        meta = self.read(rev)
        progress = path_checked(self.root / "progress.json")
        journal = speech.read(progress) if progress.exists() else {}
        return dict(
            project=self.name,
            revision=rev,
            last_render=journal if journal.get("revision") == rev else None,
            parent=meta["parent"],
            cast=meta["cast"],
            voiced="script.json" in meta["files"],
            files=len(meta["files"]),
            rendered_frames=0,
        )

    def commit(self, meta, updates, expected):
        # Call under project lock. A stale or incomplete import never advances HEAD.
        validate_meta(meta, self.name)
        need(self.current() == expected, "stale project revision")
        for name, raw in updates.items():
            h = meta["files"][name]
            need(digest(raw) == h, "source digest mismatch")
            if not self.blob(h).exists():
                publish(self.blob(h), raw, expected=h)
        for h in set(meta["files"].values()):
            need(file_hash(self.blob(h)) == h, "damaged source object")
        self.looks(meta)
        raw = stable(meta)
        revision = digest(raw)
        publish(self.root / "history" / revision, raw)
        self.read(revision)
        need(self.current() == expected, "stale project revision")
        publish(self.head, revision.encode())
        return self.status()

    def create(self, script=None):
        with guard(self.root):
            need(self.current() is None, "project already exists")
            data = voice_files(script) if script else {}
            meta = dict(
                schema=SCHEMA,
                project=self.name,
                parent=None,
                lineage=uuid.uuid4().hex,
                cast={r: dict(look=r, pack=None) for r in ROLES},
                files={k: digest(v) for k, v in data.items()},
            )
            return self.commit(meta, data, None)

    def change(self, a):
        with guard(self.root):
            old = self.require(a.expect)
            meta = dict(old, parent=a.expect, cast=dict(old["cast"]))
            updates = {}
            if a.action == "rollback":
                target = a.target or old["parent"]
                need(target and target != a.expect, "no previous revision")
                need(
                    self.root.joinpath("history", target).is_file()
                    if HEX.fullmatch(target)
                    else False,
                    "target unavailable in this local history",
                )
                prev = self.read(target)
                need(prev["lineage"] == old["lineage"], "different project lineage")
                meta.update(files=prev["files"], cast=prev["cast"])
            elif a.action == "script":
                updates = voice_files(a.script)
                meta["files"] = {
                    **packs(meta["cast"]),
                    **{k: digest(v) for k, v in updates.items()},
                }
            else:
                need(bool(a.pack) == bool(a.pack_sha), "supply --pack and --pack-sha together")
                if a.pack:
                    raw, p = wardrobe.load(a.pack, a.pack_sha)
                    need(a.look in p["looks"], "unknown pack look")
                    updates["packs/" + a.pack_sha + ".json"] = raw
                else:
                    wardrobe.resolve(a.look)
                meta["cast"][a.role] = dict(look=a.look, pack=a.pack_sha)
                meta["files"] = {
                    k: v for k, v in old["files"].items() if not k.startswith("packs/")
                }
                meta["files"].update(packs(meta["cast"]))
            changed = any(old[k] != meta[k] for k in ("cast", "files"))
            result = dict(project=self.name, changed=changed, rendered_frames=0, cast=meta["cast"])
            if a.action == "swap":
                result["visible_ranges"] = (
                    [[0, 240], [312, 360]] if a.role == "guard" else [[120, 312]]
                )
                if a.dry_run:
                    return dict(result, revision=a.expect, preview=True)
            if changed:
                result.update(self.commit(meta, updates, a.expect))
            else:
                result.update(self.status())
            return result

    def checkout(self, expected, destination):
        from .store import mkdir

        out = path_checked(destination)
        need(
            not out.exists()
            and not out.is_relative_to(self.base)
            and not out.is_relative_to(LEGACY),
            "fresh external checkout required",
        )
        mkdir(out.parent)
        with guard(self.root), tempfile.TemporaryDirectory(dir=out.parent) as d:
            meta = self.require(expected)
            stage = Path(d) / "project"
            publish(stage / "workspace.json", stable(meta))
            for name, key in meta["files"].items():
                publish(stage / name, source=self.blob(key), expected=key)
            need(not out.exists(), "checkout destination changed")
            stage.rename(out)
            sync_dir(out.parent)
            return dict(
                revision=expected, folder=str(out), files=len(meta["files"]) + 1, rendered_frames=0
            )

    def send(self, expected, destination):
        out = path_checked(destination)
        need(
            not out.is_relative_to(self.base)
            and not out.is_relative_to(LEGACY)
            and not out.exists(),
            "fresh external handoff path required",
        )
        with guard(self.root):
            meta = self.require(expected)
            archive = io.BytesIO()
            with zipfile.ZipFile(archive, "w") as z:

                def add(name, raw):
                    info = zipfile.ZipInfo(name)
                    info.compress_type = zipfile.ZIP_DEFLATED
                    info.external_attr = 0o100600 << 16
                    z.writestr(info, raw)

                add("workspace.json", stable(meta))
                for name, h in sorted(meta["files"].items()):
                    raw = bounded(self.blob(h), 2000000)
                    need(digest(raw) == h, "source changed")
                    add(name, raw)
            need(not out.exists(), "destination changed")
            publish(out, archive.getvalue())
            return dict(
                project=self.name,
                revision=expected,
                archive=str(out),
                sha256=file_hash(out),
                bytes=out.stat().st_size,
                files=len(meta["files"]) + 1,
                rendered_frames=0,
            )

    def restore(self, archive, expected):
        need(HEX.fullmatch(expected), "require sender revision")
        with (
            guard(self.root),
            zipfile.ZipFile(io.BytesIO(bounded(archive, MAX_BYTES + 1048576))) as z,
        ):
            entries = z.infolist()
            need(
                len(entries) <= 68
                and len({m.filename for m in entries}) == len(entries)
                and sum(m.file_size for m in entries) <= MAX_BYTES,
                "invalid handoff size or duplicate",
            )
            for m in entries:
                need(
                    m.filename == m.orig_filename
                    and m.file_size <= 2000000
                    and stat.S_IFMT(m.external_attr >> 16) in (0, stat.S_IFREG)
                    and m.compress_type in (0, 8)
                    and not m.flag_bits & 1,
                    "invalid handoff member",
                )
            need(z.getinfo("workspace.json").file_size <= 65536, "oversized manifest")
            raw = z.read("workspace.json")
            meta = json.loads(raw)
            need(digest(raw) == expected and stable(meta) == raw, "unexpected handoff revision")
            validate_meta(meta, self.name)
            need(
                set(z.namelist()) == set(meta["files"]) | {"workspace.json"},
                "unexpected handoff member",
            )
            current = self.current()
            if current:
                old = self.read(current)
                need(
                    old["lineage"] == meta["lineage"]
                    and (current == expected or current == meta["parent"]),
                    "stale or unrelated handoff",
                )
            data = {name: z.read(name) for name in meta["files"]}
            need(
                all(digest(raw) == meta["files"][n] for n, raw in data.items()),
                "damaged handoff member",
            )
            files = packs(meta["cast"])
            if "script.json" in data:
                with tempfile.TemporaryDirectory(dir=self.root) as d:
                    for name, b in data.items():
                        if not name.startswith("packs/"):
                            publish(Path(d) / name, b)
                    files.update(
                        {k: digest(v) for k, v in voice_files(Path(d) / "script.json").items()}
                    )
            need(files == meta["files"], "missing or unreferenced handoff source")
            return self.commit(meta, data, current)
