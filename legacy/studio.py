"""Voxel Studio 5.0 | local production CLI."""

import argparse, json, sys, shutil, os, time, subprocess as sp, tempfile
from pathlib import Path
from pipeline.timeline import Project, label, need, read
from pipeline import jobs, history, delivery, desk, release, qc, voices, assets
from pipeline.jobs import ROOT

PROFILES = {
    "animatic": (270, 12),
    "preview": (540, 30),
    "review": (720, 30),
    "compact": (720, 30),
    "final": (1080, 30),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command",
        choices=[
            "doctor",
            "scout",
            "status",
            "bundle",
            "run",
            "approve",
            "assets",
            "prune",
            "takes",
            "lock",
            "init",
            "validate",
            "plan",
            "render",
            "audit",
            "feedback",
            "history",
            "auto",
            "voices",
            "desk",
        ],
    )
    parser.add_argument("-p", "--project", default="starter", help="folder name inside projects")
    parser.add_argument("--profile", choices=list(PROFILES), default="preview")
    parser.add_argument("--workers", type=int, default=max(1, min(4, (os.cpu_count() or 2) // 2)))
    parser.add_argument("--memory-mb", type=int, help="maximum estimated render worker pool in MiB")
    parser.add_argument("--clean", action="store_true", help="deliver without burned captions")
    parser.add_argument("--shot", help="single shot to update in cache, or feedback target")
    parser.add_argument("--note")
    parser.add_argument("--models", type=Path)
    parser.add_argument("--budget", type=int, help="maximum uncached frames to render")
    parser.add_argument(
        "--voice", choices=["takes", "flite", "voicestudio", "coqui"], default="takes"
    )
    parser.add_argument(
        "--asr", action="store_true", help="compare selected takes using local Whisper"
    )
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--apply", action="store_true", help="apply cache pruning after a dry run")
    parser.add_argument("--aspect", choices=["portrait","square","landscape"])
    parser.add_argument("--video-sha256")
    a = parser.parse_args()
    project = label(a.project)
    from pipeline import checkpoints as cp
    path = cp.guard(ROOT,project)
    if a.aspect or a.video_sha256:
        need(a.command=="approve" and a.aspect and a.video_sha256 and not a.clean,
             "aspect approval needs --aspect and --video-sha256")
        from agent import exclusive
        from pipeline import production
        with exclusive(project):
            print(production.approve(path,a.aspect,a.profile,a.video_sha256,a.note))
        return
    if a.command == "prune":
        release.prune(a.days, a.apply)
        return
    if a.command == "assets":
        from types import SimpleNamespace
        from pipeline import world
        source = SimpleNamespace(root=path, p=read(path / "project.json"))
        world.expand(source)
        _, index = assets.catalog(path, source.p)
        print(json.dumps(index, indent=2))
        return
    if a.command == "doctor":
        jobs.doctor()
        print("CPU renderer | profiles", PROFILES)
        print(
            "Optional",
            {
                tool: shutil.which(tool)
                for tool in ["vengi-thumbnailer", "vengi-voxconvert", "cmake"]
            },
        )
        print(
            "Scratch Flite:",
            " flite " in sp.check_output(["ffmpeg", "-filters"], text=True, stderr=sp.DEVNULL),
        )
        return
    if a.command == "init":
        path.mkdir(parents=True, exist_ok=False)
        (path / "takes").mkdir()
        p = read(ROOT / "templates/default.json")
        p["title"] = project
        p["id"] = project
        (path / "project.json").write_text(json.dumps(p, indent=2))
        print("Created", path)
        return
    if a.command == "voices":
        need(a.models, "pass --models PATH to your Kokoro model folder")
        sp.run([sys.executable, ROOT / "tools/voices.py", path, a.models], check=True)
        return
    need(1 <= a.workers <= 16, "workers must be between 1 and 16")
    need(
        not a.shot or a.command in ("render", "auto", "feedback", "plan", "validate", "scout"),
        "shot only applies to render, auto, feedback, plan, validate and scout",
    )
    stages = {}
    last = time.monotonic()
    def mark(stage):
        nonlocal last
        now = time.monotonic()
        stages[stage] = round(now - last, 4)
        last = now

    batch = a.command in ("run", "render", "auto", "approve")
    if batch or a.command in ("takes", "lock"):
        release.event(project, "voice", provider=a.voice)
        takes = voices.make(path, a.voice, a.asr)
        if a.command == "takes":
            print(json.dumps(takes, indent=2))
            return
        need(all(i.get("match", True) for i in takes), "ASR mismatch, inspect with takes --asr")
    mark("voice")
    w, fps = PROFILES[a.profile]
    p = Project(path, fps)
    need(p.id == project, "folder and project id must agree")
    if a.command == "scout":
        from pipeline.cameras import write
        result,paths = write(p, jobs.build(), a.shot)
        print("Frames checked", result["checked_frames"], "Shots flagged", result["flagged_shots"])
        for item in paths:
            print(item)
        return
    if a.command == "lock":
        from pipeline.continuity import lock
        print("Locked", lock(p))
        return
    if a.command == "bundle":
        from pipeline.bundle import export

        jobs.plan(p, jobs.build())
        print("Saved", export(p))
        return
    if a.command == "status":
        rev, _ = release.revision(p, jobs.build(), a.clean)
        for stage in ("animatic", "preview", p.p.get("delivery", "compact")):
            title = release.location(project, stage, a.clean)
            if stage in ("animatic", "preview") and release.approved(title, rev):
                print(stage, "approved")
                continue
            try:
                release.proof(title, rev)
            except (OSError, ValueError, KeyError):
                print("Next render", stage)
            else:
                print(
                    "Ready for review" if stage in ("animatic", "preview") else "Delivered", title
                )
            break
        return
    if batch:
        worker = jobs.build()
        rev, lock = release.revision(p, worker, a.clean)
        if a.command == "run":
            a.profile = next(
                (
                    k
                    for k in ("animatic", "preview")
                    if not release.approved(release.location(project, k, a.clean), rev)
                ),
                p.p.get("delivery", "compact"),
            )
            w, fps = PROFILES[a.profile]
            if p.fps != fps:
                p = Project(path, fps)
        release.gate(project, a.profile, a.clean, rev)
        if a.command == "approve":
            need(a.profile in ("animatic", "preview"), "choose animatic or preview")
            title = release.location(project, a.profile, a.clean)
            decision = release.approve(title, rev, a.note)
            release.event(project, "approved", profile=a.profile, **decision)
            return
        release.event(
            project,
            "locked",
            revision=rev,
            profile=a.profile,
            markers=p.markers,
            models=len(p.models),
        )
        if a.command == "run" and a.profile in ("animatic", "preview"):
            title = release.location(project, a.profile, a.clean)
            try:
                release.proof(title, rev)
            except (OSError, ValueError, KeyError):
                pass
            else:
                print("Awaiting review", title.with_suffix(".html"))
                return
        if a.command == "run" and a.profile in ("compact", "final"):
            title = release.location(project, a.profile, a.clean)
            if title.exists():
                try:
                    release.proof(title, rev)
                    print("Already delivered", title)
                    return
                except (OSError, ValueError, KeyError):
                    pass
    if a.shot:
        need(a.shot in [s[0] for s in p.shots], "no such shot")
    if a.command == "feedback":
        need(a.note and a.shot, "supply --shot and --note")
        history.note(project, a.shot, a.note)
        return
    hints = history.learn(project, a.profile)
    if a.command == "history":
        print(json.dumps(hints, indent=2))
        return
    title = release.location(project, a.profile, a.clean)
    if a.command == "desk":
        print("Review", desk.write(p, title, a.profile))
        return
    if a.command == "audit":
        if title.with_suffix(".json").exists() and "revision" in read(title.with_suffix(".json")):
            release.proof(title, release.revision(p, jobs.build(), a.clean)[0])
        report = delivery.audit(p, title, w)
        print(json.dumps(report, indent=2))
        history.record(project, a.profile, report)
        return
    mark("load_and_revision")
    start = time.monotonic()
    if not batch:
        worker = jobs.build()
    p.flags.extend(qc.blocking(p))
    packets = jobs.plan(p, worker, w, only=a.shot)
    mark("preflight")
    if a.command == "validate":
        print(p.profile, p.markers)
        print("PASS", len(packets), "shots", sum(x[1] for x in packets), "frames", p.metrics, p.flags)
        return
    if a.command == "plan":
        from pipeline.format import bitrate
        print("Markers", p.markers, "Seed map", p.seeds)
        print("Native work", p.profile)
        print("Stage seconds", stages)
        print("Contact measurements", p.metrics)
        if p.world:
            print("Continuity", p.world)
        print("Video cache", jobs.estimate(p, worker, packets, w, a.workers, a.memory_mb))
        print("Delivery ceiling (MB)", p.p.get("maxMB"), "Target kb/s",bitrate(p,w))
        print("Review frames",p.evidence)
        print(
            json.dumps([dict(id=s[0], start=s[1], end=s[2], state=s[4]) for s in p.shots], indent=2)
        )
        print("Previous audits and review hints", hints)
        return
    if a.command == "auto":
        # Reuse audit and feedback to test recently problematic cuts first.
        priority = [s for s in packets if s[0] in hints["priority"]]
        if priority:
            print("Review priority:", [s[0] for s in priority])
        packets.sort(key=lambda item: item[0] not in hints["priority"])
        if hints["seconds_per_frame"] and hints["seconds_per_frame"] > 0.4:
            a.workers = min(a.workers, 2)
    release.event(project, "render", profile=a.profile, stats=p.profile)
    report = jobs.render(p, worker, packets, w, a.workers, a.budget, a.memory_mb)
    mark("render_and_encode")
    if a.shot:
        print("Cached", report[0])
        return
    order = [s[0] for s in p.shots]
    report.sort(key=lambda s: order.index(s["id"]))
    release.event(project, "premux", cached=sum(x["cached"] for x in report))
    with tempfile.TemporaryDirectory(dir=ROOT / "output") as tmp:
        stage = Path(tmp)
        candidate = stage / title.name
        # Only promote the candidate after complete decode and track checks.
        video, levels = delivery.assemble(
            p, report, w, stage, not a.clean, hints["gain_trim_db"] if a.command == "auto" else 0
        )
        mark("mix_and_assembly")
        findings = delivery.audit(p, video, w)
        mark("audit")
        findings.update(levels)
        findings.update(
            cache=report,
            stage_seconds=stages,
            elapsed=round(time.monotonic() - start, 2),
            workers=p.schedule["workers"],
            schedule=p.schedule,
            project=project,
            profile=a.profile,
            prior=hints["last_flags"],
            review_order=hints["priority"],
            speech=[{k: v for k, v in c.items() if k not in ("x", "shape")} for c in p.cues],
            states={s[0]: s[4] for s in p.shots},
            master_sha256=jobs.digest(video),
        )
        findings.update(
            revision=rev, markers=p.markers, seeds=p.seeds, native=p.profile, takes=takes
        )
        need(release.revision(p, worker, a.clean)[0] == rev, "inputs changed while rendering")
        video.replace(candidate)
        candidate.with_suffix(".json").write_text(json.dumps(findings, indent=2), encoding="utf8")
        desk.write(p, candidate, a.profile)
        archive = release.publish(stage, title, lock)
    history.record(project, a.profile, findings)
    release.event(
        project,
        "export" if a.profile in ("compact", "final") else "review",
        video=str(title),
        archive=str(archive),
    )
    print("Review desk", title.with_suffix(".html"))
    print(title, findings["flags"], findings["lufs"], "LUFS", findings["true_peak_dbtp"], "dBTP")
    if a.profile in ("animatic", "preview"):
        print(
            "After review: python studio.py approve -p",
            project,
            "--profile",
            a.profile,
            "--clean" if a.clean else "",
            "--note 'Reviewer and decision'",
        )


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, TypeError, IndexError, OSError, sp.CalledProcessError) as e:
        print("STOP:", e, file=sys.stderr)
        sys.exit(1)
