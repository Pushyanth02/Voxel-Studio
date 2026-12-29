"""Verify deterministic native renders, matched 4.5 controls and per-shot costs."""
import argparse
import json
from pathlib import Path
import statistics
import subprocess
import time
from pipeline import comparison,jobs,scout
from pipeline.timeline import Project,need


def run(reference=None):
    p=Project(jobs.ROOT/"projects"/"lanterns",30)
    worker=jobs.build()
    pairs=[row for row,_ in comparison.samples(p,worker)]
    if reference:
        original=[row for row,_ in comparison.samples(p,worker,reference=reference.resolve())]
        need(pairs==original,"old-worker mismatch in reference or changed candidate")
    shot=p.shots[0]
    scenes={key:scout.Scene(p,shot,p.packet(shot,360,legacy_environment=key=="reference"))
            for key in ("reference","current")}
    frames=[0,9,17,29,40]
    packets={key:scene.packet(frames,render=True) for key,scene in scenes.items()}
    times={key:[] for key in packets}
    hashes={}
    for i in range(4):
        for key in (list(packets) if i%2==0 else list(packets)[::-1]):
            start=time.perf_counter()
            pixels=subprocess.check_output([worker,"640","render","360"],input=packets[key])
            times[key].append(round(time.perf_counter()-start,5))
            need(len(pixels)==len(frames)*640*360*3,"unexpected frame count")
            need(hashes.setdefault(key,jobs.sha(pixels))==jobs.sha(pixels),"unstable native frames")
    reverse=scenes["current"].packet(frames[::-1],render=True)
    raw=subprocess.check_output([worker,"640","render","360"],input=reverse)
    step=640*360*3
    need(len(raw)==len(frames)*step,"missing reordered frames")
    forward=b"".join(raw[i:i+step] for i in reversed(range(0,len(raw),step)))
    need(jobs.sha(forward)==hashes["current"],"seek changed the render")
    return dict(worker=jobs.digest(worker),reference=jobs.digest(reference) if reference else None,
                frames=frames,seconds=times,median={k:statistics.median(v) for k,v in times.items()},
                rgb_sha256=hashes,reverse_seek=True,pairs=pairs)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--reference",type=Path,help="path to a trusted local 4.5 worker")
    args=cli.parse_args()
    print(json.dumps(run(args.reference),indent=2))
