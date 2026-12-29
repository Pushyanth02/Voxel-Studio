"""Portable noninteractive entry point. Stdout is exactly one JSON envelope."""
import argparse
import contextlib
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from pipeline import checkpoints as cp
from pipeline.checkpoints import fingerprint

ROOT = Path(__file__).resolve().parent
VERSION = "5.0.0"
ACTIONS = ("doctor","inspect","init","status","validate","plan","scout","compare","audio","draft","cache","run","produce","board","apply","checkpoint","rollback","checkpoints")


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def options():
    cli = Parser(description=__doc__, allow_abbrev=False)
    cli.add_argument("action",choices=ACTIONS)
    cli.add_argument("-p","--project")
    cli.add_argument("--profile",choices=("adaptive","animatic","preview","review","compact","final"))
    cli.add_argument("--shot")
    cli.add_argument("--aspects",nargs="+",choices=("portrait","square","landscape"))
    cli.add_argument("--checkpoint")
    cli.add_argument("--file",type=Path)
    cli.add_argument("--expect",help="require an unchanged project source digest")
    cli.add_argument("--boards",action="store_true",help="include an offline HTML comparison")
    cli.add_argument("--check-only",action="store_true",help="skip alternatives in scout")
    cli.add_argument("--strict",action="store_true")
    cli.add_argument("--memory-mb",type=int,help="maximum estimated render worker pool in MiB")
    cli.add_argument("--workers",type=int,default=1)
    cli.add_argument("--budget",type=int)
    a = cli.parse_args()
    for key,value in (("project",a.project),("shot",a.shot)):
        if value is not None and not re.fullmatch("[A-Za-z][A-Za-z0-9_-]{0,63}",value):
            cli.error("invalid "+key)
    if not a.project and a.action!="doctor":
        cli.error("provide a project with -p")
    if a.aspects and a.action!="produce":
        cli.error("aspects requires produce")
    if a.profile=="adaptive" and a.action!="produce":
        cli.error("adaptive requires produce")
    if a.action=="produce" and (a.shot or a.profile=="review"):
        cli.error("produce needs complete edits and a supported stage")
    if (a.action=="apply") != bool(a.file):
        cli.error("apply requires --file")
    if (a.action=="rollback") != bool(a.checkpoint):
        cli.error("rollback requires --checkpoint")
    if a.action in ("apply","rollback") and not a.expect:
        cli.error("provide --expect with current digest")
    if (a.boards or a.check_only) and a.action!="scout":
        cli.error("boards and check-only apply to scout")
    if a.action not in ("plan","validate","scout","compare","audio","draft","cache","produce") and (a.shot or a.profile or a.strict):
        cli.error("unsupported shot, profile or strict option")
    if a.action=="draft" and a.profile not in (None,"animatic","preview"):
        cli.error("draft accepts animatic or preview only")
    if a.memory_mb is not None and (a.action not in ("draft","cache","plan","run","produce") or a.memory_mb<1):
        cli.error("memory-mb needs a positive limit for plan, cache, draft, produce or run")
    if a.shot and a.action=="audio":
        cli.error("audio checks the entire script")
    if a.strict and a.action=="compare":
        cli.error("compare requires an independent human review")
    if a.budget is not None and (a.action not in ("run","draft","cache","produce") or a.budget<0):
        cli.error("budget requires run, draft, produce or cache and a nonnegative frame count")
    if a.expect and a.action in ("doctor","init"):
        cli.error("expect requires an existing project")
    if not 1<=a.workers<=16:
        cli.error("workers must be in 1..16")
    return a


@contextlib.contextmanager
def exclusive(name):
    """OS locks release on process exit. Separate project IDs can run concurrently."""
    folder = ROOT/"build"/"sessions"
    folder.mkdir(parents=True,exist_ok=True)
    with (folder/(name+".lock")).open("a+b") as stream:
        try:
            if os.name=="nt":
                import msvcrt
                stream.seek(0)
                msvcrt.locking(stream.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(stream.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError as exc:
            raise ValueError("another agent is using this project, retry later") from exc
        yield


def integrity():
    manifest=ROOT/"WORKSPACE.json"
    if not manifest.is_file():
        return dict(state="unlisted")
    files=json.loads(manifest.read_text(encoding="utf8"))["files"]
    changed=[]
    for name,expected in files.items():
        path=ROOT/name
        if (not path.resolve().is_relative_to(ROOT) or not path.is_file() or
                hashlib.sha256(path.read_bytes()).hexdigest()!=expected):
            changed.append(name)
    return dict(state="changed" if changed else "intact",files=len(files),changed=changed)


def doctor():
    modules = {n:importlib.util.find_spec(n) is not None for n in ("numpy","scipy","PIL")}
    tools = {n:bool(shutil.which(n)) for n in ("ffmpeg","ffprobe")}
    tools["compiler"] = bool(shutil.which(os.getenv("CXX","g++")) or
                             (not os.getenv("CXX") and shutil.which("clang++")))
    ready = all(modules.values()) and all(tools.values()) and sys.version_info >= (3,10)
    detail = dict(python=sys.version.split()[0],modules=modules,tools=tools,actions=ACTIONS)
    detail.update(package=integrity(),free_disk_mb=shutil.disk_usage(ROOT).free//1048576,
                  writable=os.access(ROOT,os.W_OK),entry="agent.py")
    ready=ready and detail["writable"]
    if ready:
        from pipeline import jobs, resources
        detail.update(resources=resources.devices(),wide_cpu=jobs.wide_available())
        jobs.doctor()
    return dict(ok=ready,state="ready" if ready else "missing_dependencies",
                result=detail,next_action="inspect" if ready else "see README.md"),0 if ready else 2


def rel(path):
    return path.relative_to(ROOT).as_posix()


def studio(a):
    args=[sys.executable,str(ROOT/"studio.py"),a.action,"-p",a.project]
    if a.action=="run":
        args.extend(["--workers",str(a.workers)])
        if a.memory_mb is not None:
            args.extend(["--memory-mb",str(a.memory_mb)])
        if a.budget is not None:
            args.extend(["--budget",str(a.budget)])
    proc=subprocess.run(args,cwd=ROOT,stdout=sys.stderr,stderr=sys.stderr)
    if proc.returncode:
        raise ValueError("studio.py "+a.action+" failed, see stderr")


def execute(a, env):
    path=ROOT/"projects"/a.project
    if path.is_symlink() or not path.resolve().is_relative_to(ROOT):
        raise ValueError("project must be local to the installation")
    if a.action=="init":
        studio(a)
    env["source_sha256"]=fingerprint(path)
    if a.expect is not None and a.expect!=env["source_sha256"]:
        env.update(state="stale_source",next_action="inspect",error="source changed since handoff")
        return 4
    src=env["source_sha256"]
    if a.action=="rollback":
        change=cp.restore(path,a.checkpoint,src)
        env.update(ok=True,state="checked",next_action="inspect",result=change,source_sha256=change["source_sha256"])
        return 0
    if a.action=="checkpoints":
        items=sorted(p.name for p in cp.base(path).glob("*") if re.fullmatch("[0-9a-f]{64}",p.name))
        env.update(ok=True,state="checked",next_action="inspect",result=dict(checkpoints=items))
        return 0
    source=json.loads((path/"project.json").read_text(encoding="utf8"))
    if source["id"]!=a.project:
        raise ValueError("folder and project id differ")
    if a.action=="checkpoint":
        env.update(ok=True,state="checked",next_action="inspect",result=dict(checkpoint=cp.snapshot(path,src)))
        return 0
    if a.action in ("board","apply"):
        from pipeline import board
        if a.action=="board":
            result,files=board.write(path,src)
            env.update(ok=True,state="checked",next_action="edit_board",artifacts=[rel(f) for f in files],result=result)
        else:
            change=board.apply(path,a.file,src)
            env.update(ok=True,state="checked",next_action="board",result=change,source_sha256=change["source_sha256"])
        return 0
    if a.action=="produce":
        from pipeline import production
        result,files,issues,state,step=production.run(path,src,a)
        if fingerprint(path)!=src:
            env.update(state="stale_source",next_action="inspect",error="source changed during production")
            return 4
        fail=bool(issues and a.strict)
        env.update(ok=not fail,state=state,next_action=step,result=result,
                   artifacts=[rel(f) for f in files],issues=issues)
        return 3 if fail else 0
    if a.action in ("init","inspect"):
        env.update(ok=True,state="inspected",next_action="validate",result=dict(
            title=source["title"],schema=source["version"],shots=[s["id"] for s in source["shots"]],
            files=[f.name for f in sorted(path.glob("*.json"))]))
        return 0
    from pipeline import jobs, cameras, qc, release
    from pipeline.timeline import Project
    from studio import PROFILES
    profile=a.profile or ("animatic" if a.action in ("draft","cache") else "preview")
    edge,fps=PROFILES[profile]
    if a.action=="audio":
        from pipeline import audio_review, speech
        info=speech.inventory(path,source)
        problems=info["issues"]
        if any(x["code"]!="unscheduled" or source.get("speechQC",{}).get("allLines") or
               x["line"] in source.get("requiredLines",[]) for x in problems):
            result=dict(inventory=info)
            artifacts=[]
        else:
            result,archive=audio_review.export(Project(path,fps),env["source_sha256"])
            problems=result["issues"]
            artifacts=[rel(archive)]
        if fingerprint(path)!=env["source_sha256"]:
            env.update(state="stale_source",next_action="inspect",error="project changed during audio check")
            return 4
        fail=bool(problems and a.strict)
        env.update(ok=not fail,state="findings" if problems else "checked",
                   next_action="review_findings" if problems else "listen",
                   profile=profile,artifacts=artifacts,result=result,issues=problems)
        return 3 if fail else 0
    if a.action=="run":
        studio(a)
        env["source_sha256"]=fingerprint(path)
    p=Project(path,fps)
    worker=jobs.build()
    artifacts=[]
    issues=[]
    if a.action in ("status","run"):
        rev,_=release.revision(p,worker,False)
        for stage in ("animatic","preview",p.p.get("delivery","compact")):
            title=release.location(a.project,stage,False)
            if stage in ("animatic","preview") and release.approved(title,rev):
                continue
            try:
                release.proof(title,rev)
            except (KeyError,OSError,ValueError):
                state,next_step="render_needed","run"
            else:
                state,next_step=("awaiting_review","human_review") if stage in ("animatic","preview") else ("delivered",None)
                artifacts=[rel(f) for f in (title,title.with_suffix(".html"),title.with_suffix(".json")) if f.exists()]
            env.update(ok=True,state=state,next_action=next_step,artifacts=artifacts,
                       result=dict(profile=stage,revision=rev))
            return 0
    if a.action in ("draft","cache"):
        from pipeline import workspace
        p.flags.extend(qc.blocking(p))
        packets=jobs.plan(p,worker,edge,only=a.shot)
        result,files,issues,step=workspace.process(p,worker,packets,edge,env["source_sha256"],a)
        artifacts=[rel(f) for f in files]
    elif a.action=="compare":
        from pipeline.comparison import write
        result,files=write(p,worker,env["source_sha256"],a.shot)
        artifacts=[rel(f) for f in files]
    elif a.action=="scout":
        report,files=cameras.write(p,worker,a.shot,a.boards,not a.check_only,env["source_sha256"])
        artifacts=[rel(f) for f in files]
        issues=[dict(shot=s["id"],**item) for s in report["shots"] for item in s["issues"]]
        result=dict(frames=report["checked_frames"],shots=len(report["shots"]),
                    flagged_shots=report["flagged_shots"],suggestions={
                        s["id"]:s["suggestion"] for s in report["shots"] if s["suggestion"]})
    else:
        p.flags.extend(qc.blocking(p))
        packets=jobs.plan(p,worker,edge,only=a.shot)
        result=dict(frames=sum(n for _,n,_ in packets),shots=len(packets),metrics=p.metrics,
                    visual=p.visual,stats=p.profile,script=p.inventory)
        if a.action=="plan":
            result["estimate"]=jobs.estimate(p,worker,packets,edge,a.workers,a.memory_mb)
        issues=[dict(message=f) for f in p.flags]
        if a.action=="plan" and not result["estimate"]["schedule"]["fits"]:
            issues.append(dict(code="worker_memory",message="One render worker exceeds the memory estimate. Reduce the profile size or revisit the memory budget."))
    if fingerprint(path)!=env["source_sha256"]:
        env.update(state="stale_source",next_action="inspect",error="project changed during analysis")
        return 4
    fail=bool(a.strict and issues)
    env.update(ok=not fail,state="findings" if issues else "checked",
               next_action="review_findings" if issues else ("scout" if a.action=="validate" else "run"),
               profile=profile,artifacts=artifacts,result=result,issues=issues)
    if a.action in ("draft","cache"):
        env["next_action"]=step
        if result["remaining"] and not fail:
            env["state"]="render_needed"
    if a.action=="plan" and not result["estimate"]["schedule"]["fits"]:
        env["next_action"]="adjust_resources"
    if a.action=="compare":
        env.update(state="awaiting_review",next_action="blind_review")
    return 3 if fail else 0


def main():
    env=dict(schema="voxel.agent.v1",studio=VERSION,ok=False,state="error",artifacts=[],issues=[])
    code=2
    try:
        a=options()
        env.update(action=a.action,project=a.project)
        with contextlib.redirect_stdout(sys.stderr):
            if a.action=="doctor":
                details,code=doctor()
                env.update(details)
            else:
                path=cp.guard(ROOT,a.project)
                cp.local(ROOT/"build"/"sessions")
                with exclusive(a.project):
                    cp.recover(path)
                    code=execute(a,env)
        encoded=json.dumps(env,allow_nan=False)
    except Exception as exc:
        env.update(ok=False,state="error",error=str(exc),kind=type(exc).__name__)
        env.pop("result",None)
        encoded=json.dumps(env)
        code=2
    print(encoded)
    return code


if __name__=="__main__":
    sys.exit(main())
