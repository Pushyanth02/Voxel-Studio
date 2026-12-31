"""Native acceptance checks for contacts, ownership, two-link arms and planted feet."""
import json
import subprocess
import tempfile
from pathlib import Path
import numpy as np
from pipeline import jobs
from pipeline.timeline import Project, read, need


def trace(p):
    worker = jobs.build()
    result = []
    for shot in p.shots:
        raw = subprocess.check_output([worker,"320","joints","180"],input=p.packet(shot,270))
        result.extend(np.fromstring(line,sep=" ") for line in raw.splitlines())
    return np.array(result)


def transfers():
    data = read(jobs.ROOT/"projects/relay/project.json")
    data.pop("maxMB")
    data["objects"].pop("dust")
    data["set"] = "custom"
    data["beats"], data["sounds"], data["attention"] = [], [], []
    data["shots"] = [dict(data["shots"][0], end=20, effects={"passed":True})]
    data["interactions"] = []
    track = []
    for i in range(20):
        left = i%2 == 0
        sign = -1 if left else 1
        data["interactions"].append(dict(actor="scout" if left else "guide",
            hand="right" if left else "left",prop="ember",anchor=[.55*sign,0,0],
            start=max(0,i-.33),grasp=i,release=i+1,end=min(20,i+1.31)))
        track.extend([[i,0,.91,.28],[i+.5,sign*(.07+.004*i),.98+.004*i,.24+.003*i]])
    data["objects"]["ember"]["pos"]=track+[[20,0,.91,.28]]
    data["fadeOut"]=0
    return data


def check():
    with tempfile.TemporaryDirectory() as tmp:
        Path(tmp,"project.json").write_text(json.dumps(transfers()))
        p = Project(tmp,30)
        rows = trace(p).reshape(600,2,31)
        errors, links = [], []
        for i, pair in enumerate(rows):
            t = i/30
            actor = i//30 % 2
            need(pair[:,29:].sum()==1 and pair[actor,30-actor]==1, f"ownership at {i}")
            start = 18 if actor==0 else 9
            shoulder, elbow, palm = pair[actor,start:start+9].reshape(3,3)
            scale = 1 if actor==0 else .98
            expected = np.array(p.get("ember","pos",t)) + [.23*.55*(2*actor-1),0,0]
            errors.append(np.linalg.norm(expected-palm))
            for bone in (shoulder-elbow, elbow-palm):
                links.append(abs(np.linalg.norm(bone)/scale - np.sqrt(.059)))
        need(max(errors)<.001 and max(links)<.001, "palm or elbow mismatch")
    p = Project(jobs.ROOT/"projects/phone",30)
    rows = trace(p)
    need(rows.shape==(90,31),"incomplete step trace")
    drift = []
    for j, side in enumerate(("left","right")):
        anchor = [(-1 if j==0 else 1)*.123,0,-.32]
        for i, xyz in enumerate(rows[:,3+j*3:6+j*3]):
            swinging = False
            for clip in p.p["steps"]:
                if clip["foot"]==side:
                    if clip["end"] <= i/30:
                        anchor=clip["to"]
                    if clip["start"] < i/30 < clip["end"]:
                        swinging=True
            if not swinging:
                drift.append(np.linalg.norm(xyz-anchor))
    need(max(drift)<.02,"planted sole drift")
    return dict(marked_grips=20, transfers=19,held_frames=len(errors),
                max_palm_error_m=float(max(errors)),max_bone_error_rig=float(max(links)),
                planted_samples=len(drift),max_plant_error_m=float(max(drift)))


if __name__ == "__main__":
    print(json.dumps(check(), indent=2))
