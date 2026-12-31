"""Schema 2 source snapshots. One durable HEAD change publishes a revision."""

import hashlib
import json
import os
import re
import shutil
import tempfile
import unicodedata
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LEGACY = ROOT / "legacy"
HEX = re.compile("[0-9a-f]{64}")
ID = re.compile("[A-Za-z][A-Za-z0-9_-]{0,63}")
CHUNK = 1024 * 1024


def need(test, reason):
    if not test:
        raise ValueError(reason)


def decode(raw):
    def unique(rows):
        need(len(dict(rows)) == len(rows), "duplicate JSON field")
        return dict(rows)

    return json.loads(raw, object_pairs_hook=unique)


def stable(value):
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":")
    ).encode("utf8")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def key(obj):
    return digest(stable(obj))


def file_hash(path):
    h = hashlib.sha256()
    with path.open("rb") as src:
        for part in iter(lambda: src.read(CHUNK), b""):
            h.update(part)
    return h.hexdigest()


def path_checked(path):
    path = Path(path).absolute()
    for node in (path, *path.parents):
        need(
            not node.is_symlink() and not getattr(node, "is_junction", lambda: False)(),
            "linked path refused",
        )
    return Path(os.path.normpath(path))


def filename(name):
    need(
        name
        and name not in (".", "..")
        and not name.endswith((" ", "."))
        and not re.search(r'[\x00-\x1f<>:"/\\|?*]', name)
        and not re.fullmatch(r"(?i:CON|AUX|PRN|NUL|COM[1-9]|LPT[1-9])", name.split(".")[0]),
        "non-portable name",
    )


def inspect_source(path):
    path = path_checked(path)
    need(path.is_dir(), "project folder required")
    files = {}
    size = 0

    def visit(folder):
        nonlocal size
        seen = set()
        for item in sorted(folder.iterdir()):
            path_checked(item)
            filename(item.name)
            key = unicodedata.normalize("NFC", item.name).casefold()
            need(key not in seen, "case or Unicode collision")
            seen.add(key)
            if folder == path and item.name == "generated":
                continue
            if item.is_dir():
                visit(item)
            else:
                need(item.is_file(), "unsupported source type")
                size += item.stat().st_size
                need(size <= 2**30 and len(files) < 10000, "source exceeds 1 GiB or 10000 files")
                rel = item.relative_to(path).as_posix()
                files[rel] = file_hash(item)

    visit(path)
    need("project.json" in files, "missing project.json")
    info = json.loads((path / "project.json").read_bytes())
    need(type(info.get("version")) is int and info["version"] == 2, "expected schema 2")
    name = info["id"]
    need(ID.fullmatch(name) and path.name == name, "id must match project folder")
    return name, files


def fingerprint(files):
    # Match the legacy Path ordering even when a directory shares a file prefix.
    h = hashlib.sha256()
    for name in sorted(files, key=lambda s: s.split("/")):
        h.update(name.encode("utf8") + b"\0" + bytes.fromhex(files[name]))
    return h.hexdigest()


def sync_dir(folder):
    if os.name != "nt":
        fd = os.open(folder, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def mkdir(folder):
    path_checked(folder)
    if not folder.exists():
        mkdir(folder.parent)
        folder.mkdir(mode=0o700, exist_ok=True)
        sync_dir(folder.parent)
    need(folder.is_dir(), "expected directory")


def publish(path, data=None, source=None, expected=None):
    path_checked(path)
    mkdir(path.parent)
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".pending-", delete=False) as f:
        tmp = Path(f.name)
        try:
            if source is not None:
                with source.open("rb") as src:
                    shutil.copyfileobj(src, f, CHUNK)
            else:
                f.write(data)
            f.flush()
            os.fsync(f.fileno())
            f.close()
            if expected:
                need(file_hash(tmp) == expected, "object changed while copying")
            os.replace(tmp, path)
            sync_dir(path.parent)
        finally:
            f.close()
            tmp.unlink(missing_ok=True)


@contextmanager
def guard(folder):
    mkdir(folder)
    # OS locks release even on abrupt process exit.
    with path_checked(folder / ".lock").open("a+b") as f:
        try:
            if os.name == "nt":
                import msvcrt

                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise ValueError("project busy") from exc
        yield


class Store:
    def __init__(self, base, name):
        need(ID.fullmatch(name), "invalid project id")
        filename(name)
        self.base = path_checked(base)
        need(not self.base.is_relative_to(LEGACY), "keep state outside legacy")
        self.name = name
        self.root = self.base / name.lower()
        path_checked(self.root)

    def external(self, folder):
        path = path_checked(folder)
        need(
            not path.is_relative_to(self.base) and not self.base.is_relative_to(path),
            "source or export overlaps state",
        )
        return path

    def head(self):
        path = path_checked(self.root / "HEAD")
        if not path.exists():
            return None
        val = json.loads(path.read_bytes())
        need(val["project"] == self.name, "project id collision")
        need(HEX.fullmatch(val["revision"]), "invalid head")
        return val

    def expected(self, token):
        head = self.head()
        need((head["revision"] if head else None) == token, "stale head, read status first")
        return head

    def object_path(self, key):
        need(HEX.fullmatch(key), "invalid object key")
        return path_checked(self.root / "objects" / key)

    def read(self, rev, deep=False):
        need(HEX.fullmatch(rev), "invalid revision")
        raw = path_checked(self.root / "revisions" / rev / "manifest.json").read_bytes()
        need(digest(raw) == rev, "damaged revision")
        rec = json.loads(raw)
        need(
            rec["project"] == self.name and rec["source_sha256"] == fingerprint(rec["files"]),
            "wrong project or source digest",
        )
        for name, key in rec["files"].items():
            for part in name.split("/"):
                filename(part)
            if deep:
                need(file_hash(self.object_path(key)) == key, "damaged object")
        return rec

    def advance(self, rev, previous):
        self.expected(previous)
        head = dict(project=self.name, revision=rev, undo=previous)
        publish(self.root / "HEAD", stable(head))
        return head

    def rollback(self, expected, target=None):
        with guard(self.root):
            head = self.expected(expected)
            target = target or head["undo"]
            need(target and target != expected, "no different revision to restore")
            self.read(target, deep=True)
            return self.advance(target, expected)

    def materialize(self, files, dest):
        mkdir(dest)
        for name, key in files.items():
            publish(dest / name, source=self.object_path(key), expected=key)
        need(inspect_source(dest) == (self.name, files), "round-trip mismatch")

    def export(self, parent, rev=None):
        parent = path_checked(parent)
        need(not parent.is_relative_to(LEGACY), "export outside legacy")
        dest = self.external(parent / self.name)
        need(not dest.exists(), "export would overwrite an existing folder")
        rev = rev or self.head()["revision"]
        rec = self.read(rev)
        mkdir(parent)
        with guard(self.root), tempfile.TemporaryDirectory(dir=parent) as tmp:
            stage = Path(tmp) / self.name
            self.materialize(rec["files"], stage)
            need(not dest.exists(), "destination changed")
            stage.rename(dest)
            sync_dir(parent)
        return dict(folder=str(dest), revision=rev, source_sha256=rec["source_sha256"])

    def freeze(self, src, expected, budget):
        from .native import pin, render

        src = self.external(src)
        with guard(self.root):
            head = self.expected(expected)
            name, files = inspect_source(src)
            need(name == self.name, "wrong project")
            previous = self.read(expected, deep=True) if head else None
            if previous and previous["files"] == files:
                return dict(
                    **head,
                    source_sha256=previous["source_sha256"],
                    reused=True,
                    rendered_frames=0,
                    new_bytes=0,
                )
            need(0 < budget <= 1440, "new revision requires a positive budget up to 1440 frames")
            new = 0
            for rel, key in files.items():
                out = self.object_path(key)
                if not out.exists():
                    publish(out, source=src / rel, expected=key)
                    new += out.stat().st_size
                need(file_hash(out) == key, "damaged stored object")
            with tempfile.TemporaryDirectory(dir=self.root) as temp:
                copy = Path(temp) / name
                self.materialize(files, copy)
                # Only the reserved v1 import directory has the new lock semantics.
                imports = copy / "v1-assets"
                if imports.exists():
                    from .intake import audit

                    for folder in imports.iterdir():
                        audit(folder)
                env, worker = pin()
                rgb = render(copy, worker, budget)
            rec = dict(
                schema="v1.freeze/1",
                source_version=2,
                project=name,
                parent=expected,
                files=files,
                source_sha256=fingerprint(files),
                environment=env,
                rgb=rgb,
            )
            raw = stable(rec)
            rev = digest(raw)
            manifest = self.root / "revisions" / rev / "manifest.json"
            publish(manifest, raw, expected=rev)
            self.read(rev, deep=True)
            need(inspect_source(src) == (name, files), "source changed during freeze")
            return dict(
                **self.advance(rev, expected),
                source_sha256=rec["source_sha256"],
                reused=False,
                rendered_frames=rgb["frames"],
                new_bytes=new,
                rgb_sha256=rgb["sha256"],
            )

    def verify(self, budget, against=None):
        from .native import pin, render

        with guard(self.root):
            rev = self.head()["revision"]
            rec = self.read(rev, deep=True)
            if against:
                against = self.external(against)
                need(inspect_source(against) == (self.name, rec["files"]), "source mismatch")
            env, worker = pin()
            need(env == rec["environment"], "dependency or worker drift")
            with tempfile.TemporaryDirectory(dir=self.root) as tmp:
                dest = Path(tmp) / self.name
                if against:
                    shutil.copytree(
                        against,
                        dest,
                        symlinks=True,
                        ignore=lambda p, n: ["generated"] if Path(p) == against else [],
                    )
                    need(inspect_source(dest) == (self.name, rec["files"]), "input changed")
                else:
                    self.materialize(rec["files"], dest)
                result = render(dest, worker, budget)
            need(result == rec["rgb"], "native RGB or packet mismatch")
            return dict(
                revision=rev,
                source_sha256=rec["source_sha256"],
                rgb_sha256=result["sha256"],
                rendered_frames=result["frames"],
                compared="external" if against else "stored",
            )
