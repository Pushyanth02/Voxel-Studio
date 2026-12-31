"""Shared command contract for local agent workspaces."""

import os
from pathlib import Path

from .project import ROLES, Project
from .store import guard


def options(sub):
    command = sub.add_parser("pack-check")
    command.add_argument("pack", type=Path)
    command.add_argument("--expect")
    group = sub.add_parser("workspace")
    actions = group.add_subparsers(dest="action", required=True)
    for action in (
        "init",
        "status",
        "script",
        "plan",
        "scout",
        "swap",
        "rollback",
        "handoff",
        "checkout",
        "restore",
        "render",
        "result",
    ):
        p = actions.add_parser(action)
        p.add_argument("project")
        if action not in ("init", "status", "plan"):
            p.add_argument("--expect", required=True)
        if action in ("init", "script"):
            p.add_argument("--script", type=Path, required=action == "script")
        if action in ("handoff", "checkout"):
            p.add_argument("--out", type=Path, required=True)
        if action == "restore":
            p.add_argument("archive", type=Path)
        if action == "rollback":
            p.add_argument("--target")
        if action == "swap":
            p.add_argument("role", choices=ROLES)
            p.add_argument("look")
            p.add_argument("--pack", type=Path)
            p.add_argument("--pack-sha")
            p.add_argument("--dry-run", action="store_true")
        if action in ("plan", "scout", "render", "result"):
            p.add_argument("--edge", type=int, choices=(270, 360, 540, 720, 1080), default=270)
            p.add_argument(
                "--aspect", choices=("landscape", "square", "portrait"), default="landscape"
            )
            p.add_argument("--quality", choices=("fast", "film"), default="fast")
        if action in ("scout", "render"):
            p.add_argument("--budget", type=int, default=6 if action == "scout" else 30)
            p.add_argument("--memory-mb", type=int)


def perform(a):
    if a.cmd == "pack-check":
        from .store import digest
        from .wardrobe import load

        raw, p = load(a.pack, a.expect)
        return dict(p, sha256=digest(raw), looks=sorted(p["looks"]), rendered_frames=0)
    project = Project(a.store, a.project)
    if a.action == "init":
        return project.create(a.script)
    if a.action == "status":
        return project.status()
    if a.action in ("rollback", "swap", "script"):
        return project.change(a)
    if a.action == "checkout":
        return project.checkout(a.expect, a.out)
    if a.action == "handoff":
        return project.send(a.expect, a.out)
    if a.action == "restore":
        return project.restore(a.archive, a.expect)
    from .checkpoints import Job

    if a.action == "plan":
        rev = project.current()
        return Job(project, rev, project.read(rev), a).plan()
    with guard(project.root):
        meta = project.require(a.expect)
        os.environ["OPENBLAS_NUM_THREADS"] = "1"
        if a.action == "scout":
            from .review import SHOTS
            from .scout import render

            a.script = project.script(meta)
            a.looks = project.looks(meta)
            a.style = "block"
            a.out = project.root / "stills"
            return dict(render(a, SHOTS), project=a.project, revision=a.expect)
        job = Job(project, a.expect, meta, a)
        if a.action == "result":
            return job.result()
        return job.execute()
