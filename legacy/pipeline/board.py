"""Editable scene and script exchange. A browser download never changes a project."""
import json
import tempfile
from pathlib import Path
from . import checkpoints as cp, jobs, scout
from .format import ASPECTS
from .timeline import Project, need, read

SCHEMA="voxel.board.v1"


def document(path,src):
    script=read(path/"project.json")
    lines=path/"lines.json"
    return dict(schema=SCHEMA,project=path.name,source_sha256=src,script=script,
                lines=read(lines) if lines.exists() else [])


def write(path,src):
    doc=document(path,src)
    p=Project(path,30)
    worker=jobs.build()
    shots=[]
    packets=jobs.plan(p,worker,270)
    for shot,packet in zip(p.shots,packets):
        sid,start,end,_,state=shot
        scene=scout.Scene(p,shot,packet[2])
        frame=(start+end-1)//2
        shots.append(dict(id=sid,start=start/30,end=end/30,state=state,
                          image=scout.native(scene,worker,[frame],render=True),
                          lines=[c["key"] for c in p.cues if c["start"]<end*1600 and c["end"]>start*1600]))
    view=dict(shots=shots,flags=p.flags,markers=p.markers,world=p.world,inventory=p.inventory)
    html=(jobs.ROOT/"tools/board.html").read_text(encoding="utf8")
    payload=json.dumps(dict(doc=doc,view=view),allow_nan=False).replace("<",r"\u003c")
    dest=cp.local(cp.local(jobs.ROOT/"output"/"boards")/p.id)
    need(cp.fingerprint(path)==src,"source changed building board")
    cp.dump(dest/"board.json",doc)
    cp.atomic(dest/"index.html",html.replace("__BOARD__",payload))
    return dict(shots=len(shots),duration=p.duration,script=p.inventory,
                flags=p.flags,markers=p.markers),[dest/"index.html",dest/"board.json"]


def apply(path,file,expected):
    data=read(file)
    need(isinstance(data,dict) and set(data)=={"schema","project","source_sha256","script","lines"}
         and data["schema"]==SCHEMA and data["source_sha256"]==expected and data["project"]==path.name,
         "board is stale, invalid or belongs to another project")
    script=data["script"]
    need(script["id"]==path.name and isinstance(script["title"],str) and script["title"].strip(),
         "invalid board id or title")
    need(isinstance(data["lines"],list),"invalid script")
    current=document(path,expected)
    need(cp.fingerprint(path)==expected,"source changed")
    with tempfile.TemporaryDirectory(dir=path.parent) as folder:
        stage=Path(folder)/path.name
        cp.copy_sources(path,stage)
        if current["script"]!=script:
            cp.dump(stage/"project.json",script)
        if current["lines"]!=data["lines"]:
            cp.dump(stage/"lines.json",data["lines"])
        worker=jobs.build()
        for aspect in dict.fromkeys([script.get("aspect","portrait"),*script.get("deliveries",{})]):
            need(aspect in ASPECTS,"invalid aspect")
            for fps,edge in ((12,270),(30,720)):
                p=Project(stage,fps,aspect=aspect)
                jobs.plan(p,worker,edge)
        return cp.commit(path,stage,expected)

