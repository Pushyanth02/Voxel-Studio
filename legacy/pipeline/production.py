"""Budgeted multi-aspect production. Only explicit reviewer commands can approve."""
import json
from pathlib import Path
import tempfile
import time
from . import checkpoints as cp, delivery, desk, jobs, qc, release, resources, workspace
from types import SimpleNamespace
from .format import ASPECTS, dimensions, reframe, bitrate
from .timeline import Project, need, read

SIZES={"animatic":(270,12),"preview":(540,30),"compact":(720,30),"final":(1080,30)}
REVIEWS=("animatic","preview")
SIDECARS=("film.html","dialogue.srt","resolved.json","frame_audit.json","storyboard.json")


def portable_audit(pack):
    report=pack/"frame_audit.json"
    data=read(report)
    data["video"]="film.mp4"
    cp.dump(report,data)


def choices(source, requested):
    aspects = requested or list(source.get("deliveries",{})) or [source.get("aspect","portrait")]
    need(all(x in ASPECTS for x in aspects) and len(set(aspects))==len(aspects),
         "use distinct portrait, square or landscape aspects")
    return aspects


def folder(path, rev, aspect):
    out=path.parents[1]
    for key in ("output","production",path.name,rev,aspect):
        out=cp.local(out/key)
    return out


def title(base, stage):
    return cp.local(base/stage)/"film.mp4"


def signature(revision, aspect, stage, parents):
    return jobs.sha(json.dumps([revision,aspect,stage,parents],sort_keys=True).encode())


def verified(movie, sig):
    try:
        proof=release.proof(movie,sig)
        report=read(movie.with_suffix(".json"))
        for name in SIDECARS:
            if jobs.digest(movie.parent/name)!=report["sidecars"][name]:
                return None
        return proof
    except (KeyError,ValueError,TypeError,OSError):
        return None


def select(base, rev, aspect, requested, master):
    parents=[]
    for stage in (*REVIEWS,master):
        sig=signature(rev,aspect,stage,parents)
        movie=title(base,stage)
        if requested==stage:
            return stage,sig
        if stage==master:
            need(requested is None, "master profile must match project delivery")
            return stage,sig
        proof=verified(movie,sig)
        if not proof or not release.approved(movie,sig):
            need(requested is None, "missing or stale "+aspect+" "+stage+" review")
            return stage,sig
        parents.append(jobs.digest(movie.with_suffix(".approval.json")))


def approve(path, aspect, stage, digest, note):
    need(stage in REVIEWS and aspect in ASPECTS,"choose an aspect and review stage")
    cp.guard(path.parents[1],path.name)
    cp.recover(path)
    src=cp.fingerprint(path)
    p=Project(path,30)
    need(p.id==path.name,"project id mismatch")
    rev=release.revision(p,jobs.build(),False)[0]
    base=folder(path,rev,aspect)
    _,sig=select(base,rev,aspect,stage,p.p.get("delivery","compact"))
    movie=title(base,stage)
    proof=verified(movie,sig)
    need(proof and proof["video"]==digest and cp.fingerprint(path)==src,
         "review the current video and supply its --video-sha256")
    need(not release.approved(movie,sig),"review already recorded")
    return release.approve(movie,sig,note)


def preview_edge(p, packets, workers, limit, count):
    # Keep a stable resolution for resumable batches. Budget changes affect
    # shot selection only, so repeated small calls never reset completed work.
    for edge in (540,270,180):
        schedule=resources.schedule(p,[(s,False) for s,_,_ in packets],edge,workers,limit)
        if edge==540 and (schedule["cpu_slots"]<4 or p.frames*count>180):
            continue
        if schedule["fits"]:
            return edge
    return 180


def publish(p, worker, base, stage, edge, clips, source, sig, rev, schedule, draft):
    start=time.monotonic()
    movie=title(base,stage)
    (jobs.ROOT/"output").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=jobs.ROOT/"output") as tmp:
        work=Path(tmp)
        video,levels=delivery.assemble(p,clips,edge,work,True)
        info=delivery.audit(p,video,edge)
        info.update(levels)
        info.update(cache=clips, project=p.id, aspect=p.p["aspect"], profile=stage,
                    source_sha256=source,revision=sig,production_revision=rev,
                    master_sha256=jobs.digest(video),schedule=schedule,
                    speech=[{k:v for k,v in cue.items() if k not in ("x","shape")} for cue in p.cues],
                    maxMB=p.p.get("maxMB"),heightScale=p.framing,draft=draft,
                    stage_seconds={"assembly_and_audit":round(time.monotonic()-start,3)})
        pack=work/"verified"
        pack.mkdir()
        candidate=pack/movie.name
        video.rename(candidate)
        for name in ("resolved.json","dialogue.srt","storyboard.json","frame_audit.json","frame_audit_flags.png"):
            if (work/name).exists():
                (work/name).rename(pack/name)
        portable_audit(pack)
        cp.dump(candidate.with_suffix(".json"),info)
        page=desk.write(p,candidate,stage)
        page.write_text(page.read_text(encoding="utf8").replace("../../projects/","../../../../../../projects/"),
                        encoding="utf8")
        info["sidecars"]={name:jobs.digest(pack/name) for name in SIDECARS}
        cp.dump(candidate.with_suffix(".json"),info)
        need(verified(candidate,sig) and cp.fingerprint(p.root)==source and
             release.revision(p,worker,False)[0]==rev,"inputs changed during production")
        base.mkdir(parents=True,exist_ok=True)
        if movie.parent.exists():
            movie.parent.rename(base/(stage+"-damaged-"+str(time.time_ns())))
        pack.rename(movie.parent)
    return movie


def run(path, source, a):
    raw=read(path/"project.json")
    aspects=choices(raw,a.aspects)
    draft=a.profile=="adaptive"
    worker=jobs.build()
    initial=Project(path,30)
    rev=release.revision(initial,worker,False)[0]
    master=raw.get("delivery","compact")
    plans=[]
    for aspect in aspects:
        # Validate every requested configuration before spending the shared budget.
        variant=raw.copy()
        reframe(variant,aspect)
        bitrate(SimpleNamespace(p=variant,frames=initial.frames,fps=30),720)
        base=folder(path,rev,aspect)
        if draft:
            stage,sig="adaptive",None
        else:
            stage,sig=select(base,rev,aspect,a.profile,master)
        plans.append((aspect,base,stage,sig))
    budget=a.budget
    files,rows,issues=[],[],[]
    for aspect,base,stage,sig in plans:
        edge,fps=(270,12) if draft else SIZES[stage]
        # A verified production receipt needs no shot compilation.
        previous=not draft and verified(title(base,stage),sig)
        p=initial if previous else Project(path,fps,aspect=aspect)
        packets=None
        if draft:
            packets=jobs.plan(p,worker,edge)
            edge=preview_edge(p,packets,a.workers,a.memory_mb,len(aspects))
            if edge!=270:
                packets=jobs.plan(p,worker,edge)
            stage="adaptive-"+str(edge)
            sig=signature(rev,aspect,stage,[])
        movie=title(base,stage)
        geometry=SimpleNamespace(p=dict(aspect=aspect))
        row=dict(aspect=aspect,stage=stage,dimensions=dimensions(geometry,edge),fps=fps,
                 frames=round(p.duration*fps),rendered_frames=0,
                 maxMB=raw.get("deliveries",{}).get(aspect,{}).get("maxMB",raw.get("maxMB")),remaining=[])
        rows.append(row)
        proof=previous or verified(movie,sig)
        row["assembly_cached"]=bool(proof)
        if not proof:
            if packets is None:
                packets=jobs.plan(p,worker,edge)
            p.flags.extend(qc.blocking(p))
            issues.extend(dict(aspect=aspect,message=x) for x in p.flags)
            if p.flags and (a.strict or not draft):
                row.update(next_action="review_findings")
                continue
            estimate=jobs.estimate(p,worker,packets,edge,a.workers,a.memory_mb,draft=draft)
            selected,remaining=workspace.choose(packets,estimate,budget)
            row.update(remaining=remaining,minimum_next_budget=min(
                (s["frames"] for s in remaining),default=0))
            if remaining and all(s[0] in estimate["cached"] for s in selected):
                row.update(next_action="increase_budget")
                continue
            schedule=resources.schedule(p,[(s,s in estimate["cached"]) for s,_,_ in selected],
                                        edge,a.workers,a.memory_mb)
            row.update(schedule=schedule)
            if not schedule["fits"]:
                issues.append(dict(aspect=aspect,code="worker_memory",message="Insufficient render allowance"))
                row.update(next_action="adjust_resources")
                continue
            clips=jobs.render(p,worker,selected,edge,a.workers,budget,a.memory_mb,draft=draft)
            row["rendered_frames"]=sum(c["frames"] for c in clips if not c["cached"])
            if budget is not None:
                budget-=row["rendered_frames"]
            if remaining:
                row.update(next_action="produce")
                continue
            publish(p,worker,base,stage,edge,clips,source,sig,rev,p.schedule,draft)
            proof=verified(movie,sig)
            need(proof,"verification failed after publishing")
        info=read(movie.with_suffix(".json"))
        issues.extend(dict(aspect=aspect,message=flag) for flag in info["flags"])
        action="view_draft" if draft else None
        if stage in REVIEWS:
            action="produce" if release.approved(movie,sig) else "human_review"
        row.update(next_action=action,video_sha256=proof["video"],bytes=info["bytes"],
                   video=movie.relative_to(jobs.ROOT).as_posix())
        files.extend([movie,movie.with_suffix(".html"),movie.with_suffix(".json")])
    result=dict(revision=rev,variants=rows,rendered_frames=sum(r["rendered_frames"] for r in rows),
                budget_left=budget)
    actions={r["next_action"] for r in rows}
    step=next((s for s in ("adjust_resources","review_findings","produce","increase_budget",
                           "human_review","view_draft") if s in actions),None)
    state={None:"delivered","human_review":"awaiting_review","view_draft":"checked"}.get(step,"render_needed")
    if issues:
        state="findings"
        if step in (None,"view_draft","human_review"):
            step="review_findings"
    return result,files,issues,state,step

