"""Build a reproducible runtime from the source kit with only referenced example assets."""

import argparse
import io
import json
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core import native, story  # noqa: E402
from core.store import digest, need, path_checked, stable  # noqa: E402

ENGINE = "Voxel-Studio-v1"


def runtime():
    # Verify the complete source inventory before deriving the smaller inventory.
    expected = native.package()
    inventory = json.loads((ROOT / "legacy/WORKSPACE.json").read_bytes())
    inventory["files"] = {
        k: v for k, v in expected.items() if not k.startswith("tests/")
    }
    manifest = stable(inventory)
    entries = {"legacy/WORKSPACE.json": manifest}
    for name, checksum in inventory["files"].items():
        content = path_checked(ROOT / "legacy" / name).read_bytes()
        need(digest(content) == checksum, "legacy file changed while packaging")
        entries["legacy/" + name] = content
    for name in ["v1.py", "AGENTS.md"]:
        entries[name] = path_checked(ROOT / name).read_bytes()
    entries["README.md"] = path_checked(ROOT / "GUIDE.md").read_bytes()
    for name in ("CLAUDE.md", "GEMINI.md"):
        entries[name] = entries["AGENTS.md"]
    # Only ship files from the reviewed list, even when other scripts are present.
    listing = (
        (ROOT / "maintenance/runtime-files.txt").read_text(encoding="utf8").splitlines()
    )
    for name in listing:
        need(
            name.startswith(("core/", "controls/", "examples/"))
            and ".." not in Path(name).parts,
            "unexpected release file",
        )
        entries[name] = path_checked(ROOT / name).read_bytes()
    entries["core/distribution.py"] = f'MANIFEST = "{digest(manifest)}"\n'.encode()
    return {ENGINE + "/" + k: v for k, v in entries.items()}


def example(source, name):
    doc, files = story.snapshot(source)
    with tempfile.TemporaryDirectory() as tmp:
        rev = story.Story(Path(tmp), name).commit(None, doc, files)
    count = len(doc["shots"])
    contents = {name + "/" + k: v for k, v in files.items()}
    contents[name + "/story.json"] = (
        json.dumps(doc, indent=2, ensure_ascii=False) + "\n"
    ).encode()

    def cmd(action, *args, regular=False):
        return (
            ["python"]
            + ([] if regular else ["-S"])
            + ["v1.py", "--store", "../jobs", "story", action, name, *args]
            + ([] if action in ("plan", "import") else ["--expect", rev])
        )

    view = ["--edge", "540"]
    scout = [*view, "--quality", "film", "--budget"]
    commands = {
        "import": cmd("import", "../" + name + "/story.json"),
        "plan": cmd("plan", *view),
        "scout": cmd("scout", *scout, str(min(count,48)), regular=True),
        "cached_scout": cmd("scout", *scout, "0"),
        "render": cmd(
            "render",
            *view,
            "--budget",
            str(sum(s["frames"] for s in doc["shots"])),
            regular=True,
        ),
        "result": cmd("result", *view),
    }
    # Preserve the original page-one command keys. Order every extra page
    # before the render so the printed runbook reviews the complete story.
    for start in range(48, count, 48):
        page = str(1+start//48)
        commands["scout_"+page] = cmd("scout", *scout, str(min(count-start,48)), "--page", page, regular=True)
        commands["cached_scout_"+page] = cmd("scout", *scout, "0", "--page", page)
    for name_key in ("render","result"):
        commands[name_key] = commands.pop(name_key)
    meta = dict(
        cwd=ENGINE,
        revision=rev,
        project=name,
        commands=commands,
        files={k: digest(v) for k, v in contents.items()},
    )
    contents["example.json"] = (json.dumps(meta, indent=2) + "\n").encode()
    lines = "\n".join(" ".join(row) for row in commands.values())
    contents["START.md"] = f"""# Voxel Studio v1 · M9 source build

Unzip into a fresh writable folder. Read example.json for input hashes and argument arrays. Run the commands below from the extracted root. Import and plan use Python 3.10+ with the standard library. Rendering needs NumPy, SciPy, Pillow, a C++20 compiler, FFmpeg with libx264 and AAC, and ffprobe. Run python v1.py doctor in {ENGINE} to check installed tools.

```sh
cd {ENGINE}
{lines}
```

Check each JSON response before continuing. Inspect the storyboard and its metering before rendering. Read result.movie for playback. For shorter sessions, set the render budget to 30 and repeat until published. Keep jobs private and persistent. These commands assume the initial import. For an existing store, check status and use the current revision for --expect. The development kit includes the tests. Use separate stores for different builds.
""".encode()
    return contents


def package(entries):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as out:
        for name, data in sorted(entries.items()):
            out.writestr(
                zipfile.ZipInfo(name),
                data,
                compress_type=zipfile.ZIP_DEFLATED,
                compresslevel=9,
            )
    with zipfile.ZipFile(buf) as z:
        need(z.testzip() is None, "archive check failed")
    return buf.getvalue()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("out", type=Path)
    ap.add_argument("--example", type=Path)
    ap.add_argument("--name", default="Passage")
    a = ap.parse_args()
    entries = runtime()
    if a.example:
        need(
            a.name.casefold()
            not in (ENGINE.casefold(), "jobs", "example.json", "start.md"),
            "reserved project name",
        )
        entries.update(example(a.example, a.name))
    data = package(entries)
    with path_checked(a.out).open("xb") as f:
        f.write(data)
    print(
        json.dumps(
            dict(
                path=str(a.out),
                files=len(entries),
                bytes=len(data),
                sha256=digest(data),
            )
        )
    )


if __name__ == "__main__":
    main()
