"""Time repeatable audio passes and inject defects in temporary copies of a dialogue scene."""
import argparse
import copy
import json
from pathlib import Path
import statistics
import tempfile
import time
import numpy as np
from scipy.io import wavfile
from pipeline import audio_review, jobs, sound, speech
from pipeline.timeline import Project, label, need


def check(p):
    need(len(p.cues)>=2,"use a project with two or more selected recordings")
    runs, hashes, cases = [],{},[]
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        for _ in range(3):
            start = time.perf_counter()
            sound.mix(p,folder)
            middle = time.perf_counter()
            audit = audio_review.audit(p,folder/"mix.wav")
            end = time.perf_counter()
            runs.append(dict(mix=round(middle-start,5),audit=round(end-middle,5)))
            need(not audit["issues"],"check clean mix first "+str(audit["issues"]))
            for name in ("dialogue","music","effects","mix"):
                digest = jobs.digest(folder/(name+".wav"))
                need(hashes.setdefault(name,digest)==digest,"unstable "+name)
        rate,x = wavfile.read(folder/"mix.wav")
        for i,c in enumerate(p.cues):
            key = c["id"]
            broken = copy.deepcopy(p.p)
            broken["dialogue"] = [e for e in broken["dialogue"] if e["line"]!=c["key"]]
            missing = c["key"] in speech.inventory(p.root,broken)["unscheduled"]
            need(missing,"missed deleted line "+key)
            cases.append(dict(id=key,defect="deleted",detected=True))
            other = p.cues[(i+1)%len(p.cues)]
            src = x[other["start"]:other["end"]]
            for defect in ("mute","swap"):
                damaged = x.copy()
                dest = damaged[c["start"]:c["end"]]
                dest[:] = 0
                if defect=="swap":
                    n = min(len(src),len(dest))
                    dest[:n] = src[:n]
                path = folder/"damaged.wav"
                wavfile.write(path,rate,damaged)
                issues = audio_review.audit(p,path)["issues"]
                found = {row["line"] for row in issues}
                need(found=={key},f"{defect} {key} mismatched detections {found}")
                cases.append(dict(id=key,defect=defect,detected=True,issues=issues))
    return dict(project=p.id,seconds=p.duration,frames=p.frames,runs=runs,
                median_seconds={k:statistics.median(row[k] for row in runs) for k in runs[0]},
                hashes=hashes,clean=audit["issues"],cases=cases)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-p","--project",required=True)
    args=parser.parse_args()
    print(json.dumps(check(Project(jobs.ROOT/"projects"/label(args.project),30)),indent=2))
