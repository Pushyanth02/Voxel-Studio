"""Write a self-contained review page with relative media paths, usable via file URLs."""

import json
from .jobs import ROOT, digest
from .timeline import read, need


def write(p, title, profile):
    report = read(title.with_suffix(".json"))
    need(digest(title) == report["master_sha256"], "master differs from report")
    need(
        [s[0] for s in p.shots] == [s["id"] for s in report["motion"]]
        and report["frames"] == p.frames,
        "timeline has changed, render first",
    )
    shots = []
    board_file = title.parent / "storyboard.json"
    board = read(board_file) if board_file.exists() else {}
    cache = {row["id"]: row for row in report.get("cache", [])}
    for spec, (sid, a, b, _, state), motion in zip(p.p["shots"], p.shots, report["motion"]):
        cues = [
            dict(
                c,
                sound_check=next((x for x in (report.get("audio_review") or {}).get("lines",[])
                                  if x["id"]==c.get("id")),None),
                options=[k for k in (1, 2) if (p.root / "takes" / f"{c['key']}{k}.wav").exists()],
            )
            for c in report["speech"]
            if a * 48000 < c["end"] * p.fps and c["start"] * p.fps < b * 48000
        ]
        shots.append(
            dict(
                id=sid,
                action=spec["action"],
                cause=spec["cause"],
                reaction=spec["reaction"],
                start=a / p.fps,
                end=b / p.fps,
                state=state,
                world=p.world.get(sid),
                visual=report.get("visual", {}).get(sid),
                environment=report.get("environment",{}).get(sid),
                cues=cues,
                evidence=[x for x in report.get("evidence", []) if x["shot"] == sid],
                static=motion["static_frames"],
                cached=cache.get(sid, {}).get("cached"),
                look=spec.get("look", p.p.get("look", "base")),
                protected=spec.get("protectFaces", []),
                stills=[dict(frame=i, jpeg=board[str(i)]) for i in sorted({a, (a+b)//2, b-1})
                        if str(i) in board],
                flags=[f for f in report["flags"] if f.startswith(sid+" ") or "("+sid+"):" in f],
            )
        )
    data = dict(
        title=p.p["title"],
        project=p.id,
        profile=profile,
        shots=shots,
        video=title.name,
        bytes=title.stat().st_size,
        planned=report.get("planned_findings", []),
        timings=report.get("stage_seconds", {}),
        cap=p.p.get("maxMB"),
        metrics={
            k: report[k]
            for k in ["lufs", "fps", "frames", "height", "width", "flags", "true_peak_dbtp"]
        },
    )
    page = (
        (ROOT / "tools/desk.html")
        .read_text(encoding="utf8")
        .replace("__JSON__", json.dumps(data).replace("<", r"\u003c"))
    )
    file = title.with_suffix(".html")
    file.write_text(page, encoding="utf8")
    return file
