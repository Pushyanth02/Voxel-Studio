"""Matched render pairs. The reviewer receives only the offline page, never the answer key."""
import base64
import io
import json
import secrets
import subprocess
from PIL import Image
from . import jobs, scout
from .format import dimensions
from .timeline import need


def samples(p,worker,only=None,reference=None):
    w,h=dimensions(p,360)
    for shot in p.shots:
        sid,a,b=shot[:3]
        if (only and only!=sid) or sid not in p.environment:
            continue
        frames=sorted({a+int((b-a-1)*u) for u in (.22,.52,.8)})
        raw=[]
        for legacy in (True,False):
            scene=scout.Scene(p,shot,p.packet(shot,360,legacy_environment=legacy))
            data=scene.packet(frames,render=True)
            exe=reference if legacy and reference else worker
            output=subprocess.check_output([exe,str(w),"render",str(h)],input=data)
            need(len(output)==w*h*3*len(frames),sid+" missing comparison frames")
            raw.append(output)
        for i,f in enumerate(frames):
            images=[x[i*w*h*3:(i+1)*w*h*3] for x in raw]
            yield dict(shot=sid,frame=f,hashes=[jobs.sha(rgb) for rgb in images]),images


def write(p,worker,source,only=None):
    w,h=dimensions(p,360)
    items=[]
    for row,images in samples(p,worker,only):
        if row["hashes"][0]==row["hashes"][1]:
            continue
        pair=[]
        for rgb in images:
            buf=io.BytesIO()
            Image.frombytes("RGB",(w,h),rgb).save(buf,"JPEG",quality=92)
            pair.append(base64.b64encode(buf.getvalue()).decode())
        items.append((row,pair))
    need(items,"no visible environment change in selected frames")
    rng=secrets.SystemRandom()
    rng.shuffle(items)
    run=secrets.token_hex(8)
    sides=["AB"[(i%2)] for i in range(len(items))]
    if rng.randrange(2):
        sides=sides[::-1] if len(sides)%2==0 else [("B" if s=="A" else "A") for s in sides]
    rng.shuffle(sides)
    trials=[]
    key=dict(schema="voxel.key.v1",run=run,project=p.id,source_sha256=source,
             worker=jobs.digest(worker),fps=p.fps,pairs=[])
    for (row,images),side in zip(items,sides):
        key["pairs"].append(dict(row,candidate=side))
        trials.append(images[::-1] if side=="A" else images)
    folder=jobs.ROOT/"output"/(p.id+"-compare")/run
    folder.mkdir(parents=True)
    board,answers=folder/"review.html",folder/"key.json"
    template=(jobs.ROOT/"tools/comparison.html").read_text(encoding="utf8")
    board.write_text(template.replace("__PAIRS__",json.dumps(dict(run=run,trials=trials))),encoding="utf8")
    answers.write_text(json.dumps(key,indent=2),encoding="utf8")
    return dict(pairs=len(trials),run=run,review_page="review.html",private_key="key.json"),[board,answers]


def score(key,ballots):
    need(key["schema"]=="voxel.key.v1" and key["pairs"],"invalid comparison key")
    seen=set()
    wins=ties=lost_faces=lost_text=0
    for ballot in ballots:
        need(ballot.get("schema")=="voxel.vote.v1" and ballot.get("run")==key["run"]
             and isinstance(ballot.get("ballot"),str) and ballot["ballot"]
             and ballot["ballot"] not in seen,"wrong or duplicate ballot")
        seen.add(ballot["ballot"])
        answers=ballot["answers"]
        need(isinstance(answers,list) and len(answers)==len(key["pairs"]),"incomplete ballot")
        for answer,pair in zip(answers,key["pairs"]):
            side=pair["candidate"]
            need(side in ("A","B") and answer["prefer"] in ("A","B","tie") and
                 answer["faces"] in ("both","A","B","neither","na") and
                 answer["caption"] in ("both","A","B","neither"),"invalid response")
            wins+=answer["prefer"]==side
            ties+=answer["prefer"]=="tie"
            old="B" if side=="A" else "A"
            lost_faces+=answer["faces"]==old
            lost_text+=answer["caption"]==old
    total=len(seen)*len(key["pairs"])
    return dict(run=key["run"],ballots=len(seen),votes=total,wins=wins,ties=ties,
                preference=wins/total if total else None,lost_faces=lost_faces,lost_captions=lost_text,
                meets_target=bool(wins/total>=.7 and not lost_faces and not lost_text) if total else None)
