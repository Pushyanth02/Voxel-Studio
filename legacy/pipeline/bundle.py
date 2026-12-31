"""Portable source-only project bundle. Cache and approval receipts stay local."""

import json, tempfile, zipfile
from pathlib import Path
from .jobs import ROOT, digest
from .timeline import need


def export(project):
    folder = ROOT / "bundles"
    folder.mkdir(exist_ok=True)
    files = {}
    for path in sorted(project.root.rglob("*")):
        rel = path.relative_to(project.root)
        if rel.parts[0] == "generated" or "__pycache__" in rel.parts:
            continue
        need(not path.is_symlink(), "remove linked files before bundling")
        if path.is_file():
            need(
                not any(s.startswith(".") for s in rel.parts),
                "remove hidden files before bundling: " + str(rel),
            )
            files[path] = digest(path)
    manifest = {str(path.relative_to(project.root).as_posix()): h for path, h in files.items()}
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        staged = Path(tmp) / "source.zip"
        with zipfile.ZipFile(staged, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for path, h in files.items():
                archive.write(path, project.id + "/" + path.relative_to(project.root).as_posix())
                need(digest(path) == h, "project changed during bundle")
            archive.writestr(project.id + ".sha256.json", json.dumps(manifest, indent=2))
        with zipfile.ZipFile(staged) as archive:
            need(archive.testzip() is None, "bundle CRC mismatch")
        result = folder / (project.id + "-" + digest(staged)[:12] + ".zip")
        staged.replace(result)
        return result
