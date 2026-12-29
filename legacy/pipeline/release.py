"""Reviewed build state. A receipt describes one specific artifact and its inputs."""

from datetime import datetime, timezone
import json, re, time, shutil
import numpy as np, scipy, PIL, sys
from .jobs import ROOT, sha, digest, version
from .timeline import need, read


def location(project, profile, clean):
    stem = project + ("-clean" if clean else "")
    return ROOT / "output" / f"{project}-{profile}{'-clean' if clean else ''}" / (stem + ".mp4")


def revision(p, worker, clean):
    files = [
        q
        for q in p.root.rglob("*")
        if q.is_file() and q.relative_to(p.root).parts[0] != "generated"
    ]
    files.extend(
        [
            ROOT / "studio.py",
            ROOT / "tools/desk.html",
            *sorted((ROOT / "engine").glob("*.*")),
            *sorted((ROOT / "pipeline").glob("*.py")),
            *sorted((ROOT / "tools").glob("*.py")),
            *sorted((ROOT / "assets/biomes").glob("*.json")),
            *sorted((ROOT / "fonts").glob("*.ttf")),
        ]
    )
    inputs = {str(q.relative_to(ROOT)): digest(q) for q in sorted(files)}
    lock = dict(
        studio="5.0.0",
        inputs=inputs,
        worker=digest(worker),
        catalog=p.catalog,
        clean=clean,
        tools=[
            version(["ffmpeg", "-version"]),
            sys.version,
            np.__version__,
            scipy.__version__,
            PIL.__version__,
        ],
    )
    return sha(json.dumps(lock, sort_keys=True).encode()), lock


def event(project, stage, **fields):
    f = ROOT / "output" / f"{project}.jsonl"
    f.parent.mkdir(exist_ok=True)
    with f.open("a", encoding="utf8") as stream:
        stream.write(
            json.dumps(dict(time=datetime.now(timezone.utc).isoformat(), stage=stage, **fields))
            + "\n"
        )
    print(stage, fields, flush=True)


def proof(title, rev):
    report = title.with_suffix(".json")
    r = read(report)
    need(r["revision"] == rev and digest(title) == r["master_sha256"], "outdated or changed video")
    return dict(revision=rev, video=r["master_sha256"], report=digest(report))


def approved(title, rev):
    try:
        return proof(title, rev) == read(title.with_suffix(".approval.json"))["proof"]
    except (OSError, ValueError, KeyError):
        return False


def approve(title, rev, note):
    need(note and note.strip(), "record reviewer and decision with --note")
    receipt = dict(proof=proof(title, rev), review=note, at=datetime.now(timezone.utc).isoformat())
    from .checkpoints import dump
    dump(title.with_suffix(".approval.json"),receipt)
    return receipt


def gate(project, profile, clean, rev):
    stages = {
        "animatic": [],
        "preview": ["animatic"],
        "review": ["animatic"],
        "compact": ["animatic", "preview"],
        "final": ["animatic", "preview"],
    }
    for prev in stages[profile]:
        title = location(project, prev, clean)
        need(approved(title, rev), f"Review {title} first. Missing or stale {prev} approval.")


def publish(candidate, title, lock):
    # Preserve the complete verified candidate and keep a convenient current copy.
    audit_path = candidate / "frame_audit.json"
    audit = read(audit_path)
    audit["video"] = title.name
    audit_path.write_text(json.dumps(audit, indent=2))
    (candidate / "inputs.json").write_text(json.dumps(lock, indent=2))
    dest = (
        ROOT
        / "versions"
        / title.parent.name
        / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    )
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(candidate, dest)
    # Archive links point back to the live project, so update their relative depth.
    page = dest / title.with_suffix(".html").name
    page.write_text(
        page.read_text(encoding="utf8").replace("../../projects/", "../../../projects/"),
        encoding="utf8",
    )
    edit = dest / "edit.txt"
    edit.write_text(edit.read_text().replace("../../cache/", "../../../cache/"))
    title.parent.mkdir(parents=True, exist_ok=True)
    for stale in [*title.parent.glob("overlay_*.png"), title.parent / "frame_audit_flags.png", title.parent / "pops.srt"]:
        if stale.is_file() and not (candidate / stale.name).exists():
            stale.unlink()
    for f in candidate.iterdir():
        if f.name != title.name:
            f.replace(title.parent / f.name)
    (candidate / title.name).replace(title)
    return dest


def prune(days, apply=False):
    need(days >= 1, "retain at least a day")
    protected = set()
    output=ROOT/"output"
    reports=list(output.glob("*/*.json"))
    reports.extend((output/"production").glob("*/*/*/*/film.json"))
    for report in reports:
        r = read(report)
        if isinstance(r, dict):
            protected.update(c["key"] for c in r.get("cache", []))
    cutoff = time.time() - days * 86400
    for path in sorted((ROOT / "cache").glob("*.mp4")):
        receipt = path.with_suffix(".sha256")
        if path.stem in protected or not re.fullmatch("[a-f0-9]{64}", path.stem):
            continue
        if path.is_symlink() or receipt.is_symlink() or not receipt.is_file():
            continue
        if max(path.stat().st_mtime, receipt.stat().st_mtime) > cutoff:
            continue
        if digest(path) != receipt.read_text():
            continue
        print("prune" if apply else "would prune", path.name, path.stat().st_size)
        if apply:
            path.with_suffix(".verified").unlink(missing_ok=True)
            receipt.unlink()
            path.unlink()
