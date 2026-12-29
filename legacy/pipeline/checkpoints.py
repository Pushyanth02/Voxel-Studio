"""Project-local, content-addressed source checkpoints and recoverable directory swaps."""
from pathlib import Path
import hashlib
import json
import re
import shutil
import tempfile


def require(value, message):
    if not value:
        raise ValueError(message)


def local(path):
    require(not path.is_symlink(), "symlinks are not local workspace files")
    return path


def guard(root, name):
    require(re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,63}",name), "invalid project")
    for key in ("projects","build","cache","output","versions","checkpoints"):
        local(root/key)
    folder = root/"projects"
    if folder.is_dir():
        require(all(p.name == name or p.name.casefold() != name.casefold()
                    for p in folder.iterdir()), "project id collides across filesystems")
    for scope in ("sessions","scout","checked"):
        local(root/"build"/scope)
        local(root/"build"/scope/(name+".lock" if scope=="sessions" else name))
    local(root/"checkpoints"/name)
    return local(folder/name)


def fingerprint(path):
    local(path)
    require(path.is_dir(), "missing project folder")
    digest = hashlib.sha256()
    for item in sorted(path.rglob("*")):
        local(item)
        name = item.relative_to(path)
        if name.parts[0] == "generated":
            continue
        require(item.is_file() or item.is_dir(), "unsupported source file")
        if item.is_file():
            digest.update(name.as_posix().encode("utf8")+b"\0")
            content = hashlib.sha256()
            with item.open("rb") as stream:
                for block in iter(lambda: stream.read(1024*1024),b""):
                    content.update(block)
            digest.update(content.digest())
    return digest.hexdigest()


def copy_sources(source, target):
    shutil.copytree(source,target,symlinks=True,
                    ignore=lambda folder,names: ["generated"] if Path(folder)==source else [])


def base(path):
    return local(path.parents[1]/"checkpoints"/path.name)


def snapshot(path, expected):
    require(re.fullmatch("[a-f0-9]{64}",expected or "") and fingerprint(path)==expected, "source changed while checkpointing")
    folder=base(path)
    folder.mkdir(parents=True, exist_ok=True)
    dest=local(folder/expected)
    if not dest.exists():
        with tempfile.TemporaryDirectory(dir=folder) as tmp:
            stage=Path(tmp)/"data"
            copy_sources(path,stage)
            require(fingerprint(stage)==expected, "checkpoint changed during copy")
            stage.rename(dest)
    require(fingerprint(dest)==expected, "damaged checkpoint")
    return expected


def recover(path):
    # Rename boundaries are on one filesystem. Before commit restore the old
    # directory. After commit keep the new one and the verified undo snapshot.
    old=local(base(path)/".previous")
    if old.exists():
        if not path.exists():
            old.rename(path)
        else:
            # Never discard an unrecognized directory after a concurrent edit.
            undo=fingerprint(old)
            require((base(path)/undo).is_dir(), "unknown previous sources")
            require(fingerprint(base(path)/undo)==undo,
                    "missing undo checkpoint")
            shutil.rmtree(old)


def commit(path, stage, expected):
    new=fingerprint(stage)
    undo=snapshot(path,expected)
    if new!=expected:
        old=base(path)/".previous"
        require(not old.exists() and fingerprint(path)==expected, "another edit is pending")
        path.rename(old)
        try:
            stage.rename(path)
        finally:
            recover(path)
    return dict(undo=undo,source_sha256=new)


def restore(path, target, expected):
    require(re.fullmatch("[0-9a-f]{64}", target or ""), "invalid checkpoint id")
    saved=local(base(path)/target)
    require(fingerprint(saved)==target, "checkpoint verification failed")
    require(json.loads((saved/"project.json").read_text(encoding="utf8"))["id"]==path.name,
            "checkpoint belongs to another project")
    with tempfile.TemporaryDirectory(dir=base(path)) as temp:
        stage=Path(temp)/"restored"
        copy_sources(saved,stage)
        require(fingerprint(stage)==target, "restored data changed")
        return commit(path,stage,expected)


def atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        pending=Path(tmp)/"new"
        pending.write_text(data,encoding="utf8")
        pending.replace(path)


def dump(path, data):
    atomic(path,json.dumps(data,indent=2,ensure_ascii=False,allow_nan=False)+"\n")

