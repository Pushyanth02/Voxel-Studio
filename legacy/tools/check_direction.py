"""Reproducible 50-shot camera challenge, scored against authored labels."""
import json
from pathlib import Path
import tempfile
import time
from pipeline import cameras, jobs
from pipeline.timeline import Project, need, read


def script(labels):
    shots = []
    for i,(key,expected,az,el,h,offset,screen) in enumerate(labels):
        # Parameters describe the set and the camera. Expected codes are never
        # supplied to either the project or the camera analyser.
        x,y,z = offset
        review = dict(hero="lead")
        if screen:
            review["side"] = screen
        path = [[u,az+3*u,el,3.6,h,0,x,y,z] for u in [0,1]]
        shot = dict(id=key, end=round((i+1)*.4,3), requires={}, effects={},
                    cause="Cue", action="Watch the performer", reaction="Wait for the cut",
                    changes=dict(panel=dict(pos=PANELS.get(key,[1.45,1.25,.87]))),
                    direct=dict(path=path),review=review)
        if key in HIDDEN:
            shot["hide"]=["lead"]
        shots.append(shot)
    return dict(id="coverage",title="Coverage tests",version=2,set="custom",aspect="landscape",
                initial={},objects=dict(lead=dict(type="actor",rig="nico",pos=[0,0,0]),
                panel=dict(type="box",color="#20838a",size=[.46,.68,.1],pos=[1,1,.8])),
                shots=shots)


PANELS = {
    "pillar":[0,1.3,1.08], "leftFlag":[-.34,1.29,1.18], "rightFlag":[.43,1.38,1.12],
    "nearLens":[0,1.3,2.5], "chin":[0,.91,.87], "slate":[.25,1.41,1.1],
    "window":[-.47,1.66,1.34], "screen":[.22,1.18,1.34],
    "awning":[0,1.68,1.36], "rail":[0,1.04,1.25],
    "behind":[0,1.3,-.91],"clearLeft":[-.58,1.29,.96],"clearRight":[.61,1.28,1.03],
}
HIDDEN = {"missing","exit"}


def run():
    labels = read(jobs.ROOT/"tests"/"coverage45.json")
    need(len(labels)==50 and len(set(x[0] for x in labels))==50,"challenge requires 50 unique cuts")
    worker = jobs.build()
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)
        (path/"project.json").write_text(json.dumps(script(labels)))
        p = Project(path,30)
        before = time.perf_counter()
        report,_ = cameras.analyse(p,worker,alternatives=False)
        elapsed = time.perf_counter()-before
    misses, false, cuts = [],[],[]
    positives = blocked = 0
    for label,row in zip(labels,report["shots"],strict=True):
        key,expected = label[:2]
        need(key==row["id"],"order mismatch")
        found = sorted({i["code"] for i in row["issues"]})
        cuts.append(dict(id=key,expected=expected,detected=found))
        if expected:
            positives += 1
            blocked += int(expected=="occluded")
            if expected not in found:
                misses.append(key)
        elif found:
            false.append(key)
    lost = [r["id"] for r in cuts if r["expected"]=="occluded" and r["id"] in misses]
    need(blocked>=10 and positives==25,"unbalanced challenge")
    return dict(shots=len(labels),frames=p.frames,seconds=round(elapsed,4),
                cache_hits=sum(r["cache_hits"] for r in report["shots"]),
                blocked=blocked,missed_blocks=lost,planted=positives,misses=misses,
                clean=len(labels)-positives,false_alarms=false,
                passed=not lost and len(misses)/positives<=.05 and len(false)/(len(labels)-positives)<.1,
                cuts=cuts)


if __name__=="__main__":
    result=run()
    print(json.dumps(result,indent=2))
    need(result["passed"],"camera challenge failed")
