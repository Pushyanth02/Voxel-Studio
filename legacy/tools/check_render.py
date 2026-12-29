"""Cold native RGB benchmark with independent reference parity and draft region checks."""
import argparse
import json
import math
import os
from pathlib import Path
import platform
from statistics import median
import subprocess
import tempfile
from time import perf_counter

import numpy as np
from pipeline import jobs, scout
from pipeline.timeline import Project, need
from pipeline.format import dimensions


def measure(worker, mode, threads, packet, w, h, count):
    env = dict(os.environ,VOXEL_CPU_THREADS=str(threads))
    env.pop("VOXEL_RENDER_STATS",None)
    if mode=="draft":
        env["VOXEL_RENDER_STATS"]="1"
    frames,times=[],[]
    with tempfile.TemporaryFile() as inp, tempfile.TemporaryFile() as log:
        inp.write(packet)
        inp.seek(0)
        start=before=perf_counter()
        with subprocess.Popen([worker,str(w),mode,str(h)],env=env,stdin=inp,
                              stdout=subprocess.PIPE,stderr=log) as proc:
            for _ in range(count):
                frame=proc.stdout.read(w*h*3)
                now=perf_counter()
                times.append(round(1000*(now-before),4))
                before=now
                need(len(frame)==w*h*3,"incomplete native frame")
                frames.append(frame)
            need(not proc.stdout.read(1) and proc.wait()==0,"native benchmark failed")
        elapsed=perf_counter()-start
        log.seek(0)
        diagnostics=[json.loads(row) for row in log] if mode=="draft" else []
    return frames,times,elapsed,diagnostics


def summary(runs):
    times=sorted(t for row in runs for t in row["ms"])
    return dict(median_ms=round(median(times),3),p90_ms=times[math.ceil(.9*len(times))-1],
                slowest_decile_mean_ms=round(float(np.mean(times[-math.ceil(.1*len(times)):])),3),
                wall_s=round(median(r["wall_s"] for r in runs),5),runs=runs)


def compare(p,idx,edge,reference,current,threads,rounds,count):
    w,h=dimensions(p,edge)
    shot=p.shots[idx]
    need(shot[2]-shot[1]>=count,"short shot")
    selected=[shot[1]+round(i*(shot[2]-shot[1]-1)/(count-1)) for i in range(count)]
    packet=scout.Scene(p,shot,p.packet(shot,edge)).packet(selected,render=True)
    cases={"reference":(reference,"render",1),"production":(current,"render",threads),
           "draft":(current,"draft",threads)}
    timings={k:[] for k in cases}
    hashes={}
    for i in range(rounds):
        order=list(cases)
        order=order[i%3:]+order[:i%3]
        result={}
        for name in order:
            frames,times,seconds,diag=measure(*cases[name],packet,w,h,count)
            result[name]=frames
            if name=="draft":
                details=diag
            timings[name].append(dict(ms=times,wall_s=round(seconds,6)))
            digest=jobs.sha(b"".join(frames))
            need(hashes.setdefault(name,digest)==digest,"unstable output "+name)
        need(result["production"]==result["reference"],p.id+" production RGB drift")
    error=face_error=pixels=changed=0
    need(len(details)==count,"missing draft diagnostics")
    for a,b,stats in zip(result["reference"],result["draft"],details):
        diff=np.abs(np.frombuffer(a,np.uint8).astype(np.int16)-np.frombuffer(b,np.uint8)).reshape(h,w,3)
        error+=int(diff.sum())
        for x,y,r,s in stats["regions"]:
            face=diff[y:s,x:r]
            pixels+=face.shape[0]*face.shape[1]
            changed+=int(np.count_nonzero(face.max(axis=2)))
            face_error=max(face_error,int(face.max()))
    need(pixels>0,"no face regions sampled")
    data={k:summary(rows) for k,rows in timings.items()}
    speed={k:round(data["reference"]["wall_s"]/data[k]["wall_s"],3) for k in ("production","draft")}
    return dict(shot=shot[0],frames=selected,rgb_sha256=hashes,dimensions=[w,h],timings=data,
                speedup=speed,draft_mae=round(error/(count*w*h*3),5),face_pixels=pixels,
                face_pixels_changed=changed,face_max_error=face_error)


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("reference",type=Path,help="trusted local 4.7 worker executable")
    cli.add_argument("--edge",type=int,default=360,choices=[270,360,540,720])
    cli.add_argument("--rounds",type=int,default=3)
    cli.add_argument("--count",type=int,default=12)
    cli.add_argument("--threads",type=int,default=2)
    cli.add_argument("--output",type=Path)
    args=cli.parse_args()
    need(1<=args.threads<=16 and 2<=args.count<=24 and 1<=args.rounds<=30,"invalid benchmark limits")
    ref=args.reference.resolve()
    worker=jobs.build()
    report=dict(platform=platform.system(),machine=platform.machine(),compiler=jobs.version([jobs.compiler(),"--version"]),
                reference=jobs.digest(ref),current=jobs.digest(worker),threads=args.threads,
                rounds=args.rounds,scenes={})
    for name,idx in [("catch",2),("midnight",1),("lanterns",0)]:
        folder=jobs.ROOT/"projects"/name
        need((folder/"project.json").is_file(),"prepare projects/"+name+" first, see docs/RENDER.md")
        p=Project(folder,30)
        row=compare(p,idx,args.edge,ref,worker,args.threads,args.rounds,args.count)
        report["scenes"][name]=row
        if args.output:
            args.output.write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2))


if __name__=="__main__":
    main()
