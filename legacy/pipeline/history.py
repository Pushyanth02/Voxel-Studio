"""Local append-only metrics. Advisory tuning is separate from explicit feedback."""

import sqlite3, json, statistics
from .jobs import ROOT


def open_db():
    con = sqlite3.connect(ROOT / "history.sqlite")
    con.executescript("""
 CREATE TABLE IF NOT EXISTS runs(id INTEGER PRIMARY KEY, project TEXT, profile TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP, report TEXT);
 CREATE TABLE IF NOT EXISTS feedback(id INTEGER PRIMARY KEY, project TEXT, shot TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP, note TEXT);
 """)
    return con


def record(project, profile, report):
    with open_db() as db:
        db.execute(
            "INSERT INTO runs(project,profile,report) VALUES(?,?,?)",
            (project, profile, json.dumps(report)),
        )


def note(project, shot, message):
    with open_db() as db:
        db.execute(
            "INSERT INTO feedback(project,shot,note) VALUES(?,?,?)", (project, shot, message)
        )


def learn(project, profile):
    with open_db() as db:
        reports = [
            json.loads(r[0])
            for r in db.execute(
                "SELECT report FROM runs WHERE project=? AND profile=? ORDER BY id DESC LIMIT 6",
                (project, profile),
            )
        ]
        notes = list(
            db.execute(
                "SELECT shot,note FROM feedback WHERE project=? ORDER BY id DESC LIMIT 12",
                (project,),
            )
        )
    costs = [
        s["seconds"] / s["frames"] for r in reports for s in r.get("cache", []) if not s["cached"]
    ]
    priority = {n for n, _ in notes}
    for r in reports[:2]:
        for f in r["flags"]:
            if f.split()[0] in {s["id"] for s in r["motion"]}:
                priority.add(f.split()[0])
    # Only carry forward encoder error from a previously measured mix.
    # Never let the learned correction exceed 1 dB.
    residuals = [r["expected_lufs"] - r["lufs"] for r in reports if "expected_lufs" in r]
    correction = round(max(-1, min(1, statistics.median(residuals))), 2) if residuals else 0.0
    # Bound the automatic recommendation. Never rewrite a performance or camera.
    factor = statistics.median(costs) if costs else None
    return dict(
        gain_trim_db=correction,
        runs=len(reports),
        seconds_per_frame=factor,
        priority=sorted(priority),
        notes=notes,
        last_flags=reports[0]["flags"] if reports else [],
        suggestions=(
            ["Review marked shots in a full-rate preview before delivery"] if priority else []
        ),
    )
