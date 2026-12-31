"""Exercise the unpacked agent distribution without dependencies or a writable home."""

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def check(condition, message):
    if not condition:
        raise ValueError(message)


def main():
    with tempfile.TemporaryDirectory(prefix="Studio package Ω ") as tmp:
        dest = Path(tmp)
        archive = dest / "example.zip"
        subprocess.run(
            [sys.executable, "-S", ROOT / "maintenance/release.py", archive,
             "--example", ROOT / "examples/Passage/story.json"],
            check=True,
        )
        with zipfile.ZipFile(archive) as z:
            check(z.testzip() is None, "corrupt archive")
            check(len(z.namelist()) == len(set(z.namelist())), "duplicate path")
            for name in z.namelist():
                path = Path(name)
                check(not path.is_absolute() and ".." not in path.parts, "unsafe path")
                check(not set(path.parts).intersection({"tests", ".git", "work", "__pycache__"}),
                      "development file in runtime")
            z.extractall(dest)
        manifest = json.loads((dest / "example.json").read_bytes())
        for name, sha in manifest["files"].items():
            check(hashlib.sha256((dest / name).read_bytes()).hexdigest() == sha, name)
        for action in ("import", "plan"):
            cmd = manifest["commands"][action]
            check(cmd[:3] == ["python", "-S", "v1.py"], "unexpected CLI")
            output = subprocess.check_output(
                [sys.executable, *cmd[1:]], cwd=dest / manifest["cwd"],
                env=dict(os.environ, PATH="", HOME=str(archive), PYTHONDONTWRITEBYTECODE="1"),
            )
            data = json.loads(output)
            check(data["ok"] and data["paid_calls"] == 0, action)
            result = data["result"]
            check(result["revision"] == manifest["revision"], "revision mismatch")
            check(result["rendered_frames"] == 0, "unexpected render")
        check(result["pending_frames"] == 606, "incomplete Passage schedule")
        check(len(result["impacts"]) == 3, "incorrect duel schedule")
        print("Verified Passage import and plan with no third-party modules.")


if __name__ == "__main__":
    main()
