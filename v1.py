"""Voxel Studio v1. One JSON response per command."""
import argparse
import json
from pathlib import Path
import sys
from core.store import ROOT, Store, need, path_checked


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def run(argv):
    parser = Parser()
    parser.add_argument("--store", type=Path, default=ROOT/".v1-state")
    sub = parser.add_subparsers(required=True, dest="cmd")
    sub.add_parser("doctor")
    f = sub.add_parser("freeze")
    f.add_argument("folder", type=Path)
    f.add_argument("--expect")
    f.add_argument("--budget", type=int, default=360)
    for name in ("status", "verify", "export", "rollback"):
        p = sub.add_parser(name)
        p.add_argument("project")
        if name == "verify":
            p.add_argument("--against", type=Path)
            p.add_argument("--budget", type=int, default=360)
        if name == "rollback":
            p.add_argument("--expect", required=True)
            p.add_argument("--target")
        if name == "export":
            p.add_argument("parent", type=Path)
            p.add_argument("--revision")
        if name == "status":
            p.add_argument("--deep", action="store_true")
    a = parser.parse_args(argv)
    if a.cmd == "doctor":
        from core.native import package
        import importlib.util as util
        import shutil
        return dict(phase="M0", legacy_files=len(package()), schema_read=[2],
                    python=sys.version.split()[0], modules={name:bool(util.find_spec(name))
                    for name in ("numpy","scipy","PIL")},
                    tools={name:bool(shutil.which(name)) for name in
                           ("g++","clang++","ffmpeg","ffprobe")})
    if a.cmd == "freeze":
        folder = path_checked(a.folder)
        return Store(a.store, folder.name).freeze(folder, a.expect, a.budget)
    state = Store(a.store, a.project)
    head = state.head()
    need(head, "project has no published revision")
    if a.cmd == "rollback":
        return state.rollback(a.expect, a.target)
    if a.cmd == "export":
        return state.export(a.parent, a.revision)
    if a.cmd == "verify":
        return state.verify(a.budget, a.against)
    rec = state.read(head["revision"], a.deep)
    return dict(**head, source_sha256=rec["source_sha256"], files=len(rec["files"]),
                object_check=a.deep, parent=rec["parent"], rgb_sha256=rec["rgb"]["sha256"],
                frames=rec["rgb"]["frames"], rendered_frames=0,
                worker_sha256=rec["environment"].get("worker_sha256"))


if __name__ == "__main__":
    response = dict(schema="voxel.v1.agent/1", paid_calls=0)
    try:
        response.update(ok=True, result=run(sys.argv[1:]))
    except Exception as exc:
        response.update(ok=False, error=dict(kind=type(exc).__name__, message=str(exc)[:500]))
    print(json.dumps(response, separators=(",", ":"), allow_nan=False))
    sys.exit(0 if response["ok"] else 1)
