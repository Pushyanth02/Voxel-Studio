"""Bounded, resumable work for local agents. No release or approval writes."""
from pathlib import Path
import json
import shutil
import tempfile
from . import delivery, jobs, release


def choose(packets, estimate, budget):
    """Pick whole shots in order. A call that cannot make progress explains why."""
    missing=set(estimate["render"])
    ready,waiting=[],[]
    for row in packets:
        name,count,_=row
        if name in missing and budget is not None:
            if count>budget:
                waiting.append(dict(shot=name,frames=count))
                continue
            budget-=count
        ready.append(row)
    return ready,waiting


def publish_draft(p, worker, edge, clips, source, shot):
    root=jobs.ROOT/"output"
    folder=root/(p.id+"-draft")
    folder.mkdir(parents=True,exist_ok=True)
    # Staging stays exactly two levels below the installation for FFmpeg's
    # relative font and cached segment paths. No shell interpolation.
    with tempfile.TemporaryDirectory(dir=root) as raw:
        stage=Path(raw)
        tag=f"{p.id}-{'shot-'+shot if shot else 'sequence'}-{edge}p"
        target=folder/(tag+".mp4")
        meta=target.with_suffix(".json")
        subs=target.with_suffix(".srt")
        revision=release.revision(p,worker,False)[0]
        identity=jobs.sha(json.dumps([revision,source,shot,p.fps,edge,
                                      [x["key"] for x in clips]]).encode())
        if all(c["cached"] for c in clips):
            try:
                prior=json.loads(meta.read_text())
                if (prior["identity"]==identity and jobs.digest(target)==prior["sha256"] and
                    (shot is not None or jobs.digest(subs)==prior["captions_sha256"])):
                    return [target,meta]+([] if shot else [subs]),True
            except (OSError,ValueError,KeyError,TypeError):
                pass
        report=dict(kind="draft",identity=identity,source_sha256=source,project=p.id,shot=shot,
                    fps=p.fps,frames=sum(c["frames"] for c in clips),
                    audio=shot is None,schedule=p.schedule,cache=clips)
        files=[]
        if shot is not None:
            movie=stage/"clip.mp4"
            shutil.copyfile(jobs.ROOT/"cache"/(clips[0]["key"]+".mp4"),movie)
        else:
            movie,levels=delivery.assemble(p,clips,edge,stage,True)
            report["levels"]=levels
            report["captions_sha256"]=jobs.digest(stage/"dialogue.srt")
            (stage/"dialogue.srt").replace(subs)
            files.append(subs)
        report["sha256"]=jobs.digest(movie)
        record=stage/"draft.json"
        record.write_text(json.dumps(report,indent=2))
        movie.replace(target)
        record.replace(meta)
        return [target,meta,*files],False


def process(p,worker,packets,edge,source,options):
    draft=options.action=="draft"
    estimate=jobs.estimate(p,worker,packets,edge,options.workers,options.memory_mb,draft=draft)
    result=dict(estimate=estimate,quality=estimate["quality"],frames=sum(x[1] for x in packets))
    selected,waiting=choose(packets,estimate,options.budget)
    result["remaining"]=waiting
    result["minimum_next_budget"]=min((s["frames"] for s in waiting),default=0)
    issues=[dict(message=v) for v in p.flags]
    if issues and options.strict:
        return result,[],issues,"review_findings"
    if not selected or (waiting and all(s[0] in estimate["cached"] for s in selected)):
        return result,[],issues,"increase_budget"
    if not estimate["schedule"]["fits"]:
        from .resources import schedule
        cached=set(estimate["cached"])
        partial=schedule(p,[(s[0],s[0] in cached) for s in selected],edge,
                         options.workers,options.memory_mb)
        if not partial["fits"]:
            issues.append(dict(code="worker_memory",message="Selected worker exceeds render memory budget"))
            return result,[],issues,"adjust_resources"
    clips=jobs.render(p,worker,selected,edge,options.workers,options.budget,
                      options.memory_mb,draft=draft)
    result.update(clips=clips,schedule=p.schedule,
                  rendered_frames=sum(c["frames"] for c in clips if not c["cached"]))
    if waiting:
        return result,[],issues,options.action
    if draft:
        paths,hit=publish_draft(p,worker,edge,clips,source,options.shot)
        result["assembly_cached"]=hit
        return result,paths,issues,"view_draft"
    return result,[],issues,"run"
