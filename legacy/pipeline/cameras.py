"""Rank camera paths without changing the project, caches of renders or review decisions."""
import json
import math
from pathlib import Path
import tempfile
import numpy as np
from . import jobs, scout
from .timeline import need


def paths(scene, spec, rows, names):
    if not names:
        return
    frames = list(rows)
    if any(n not in faces for faces,_ in rows.values() for n in names):
        return
    aspect = scene.p.inverse_aspect
    side = spec.get("review",{}).get("side","any")
    # Fit every requested subject, including in tall frames.
    centers, normals, heights = [], [], []
    for faces,_ in rows.values():
        pts = np.array([faces[n][:3] for n in names])
        center = pts.mean(axis=0)
        size = max(faces[n][6] for n in names)
        span = 2*max(np.linalg.norm((v-center)[[0,2]]) for v in pts)
        heights.append(max((span+size*.97)*aspect, 1.32*size+np.ptp(pts[:,1])*1.65))
        centers.append(center)
        normals.append(faces[names[0]][3:6])
    normal = np.mean(normals,axis=0)
    heading = math.degrees(math.atan2(normal[0],normal[2]))
    h = max(heights)
    for title,offset,el,zoom in [("Close",0,3,1.), ("Left angle",-32,8,1.19), ("Right angle",32,5,1.32)]:
        az = heading+offset
        angle = math.radians(az)
        horizontal = np.array([math.cos(angle),0.,-math.sin(angle)])
        shift = {"left":.135,"right":-.135,"any":0}[side] if len(names)==1 else 0
        keys = []
        for u in (0.,.5,1.):
            i = round(u*(len(frames)-1))
            focus = centers[i].copy()
            focus[1] -= .115*h*zoom
            focus += horizontal * shift*h*zoom/aspect
            keys.append([round(float(x),6) for x in
                         (u,az,el,max(2.8,h*1.65),h*zoom,0,*focus)])
        yield title,dict(path=keys)


def angle(scene):
    c = scene.camera(next(iter(scene.rows)))
    return math.degrees(math.atan2(c[0]-c[3],c[2]-c[5]))


def grade(row, az, prev, side):
    u,v = row["eye_uv"]
    target = {"left":.35,"right":.65,"any":.5}[side]
    framing = 0 if u is None else min(20,30*abs(u-target)+45*abs(v-.385))
    variety = 0
    if prev and prev["subjects"]==row["subjects"] and row["subjects"]:
        delta = abs((az-prev["angle"]+180)%360-180)
        scale = abs((row["eye_spacing"] or 0)-(prev["eye_spacing"] or 0))
        if delta < 25 and scale < .024:
            variety = 9
    safety = sum((44 if r["code"] in ("occluded","cropped","turned","hidden","impact_blocked",
                 "impact_cropped") else 21) + 9*r["count"]/row["frames"] for r in row["issues"])
    return round(max(0.,100-framing-variety-safety),1)


def analyse(p, worker, only=None, boards=False, alternatives=True):
    results, pictures = [], {}
    prior = None
    need(not only or any(sh[0]==only for sh in p.shots), "unknown shot")
    for spec,shot in zip(p.p["shots"],p.shots):
        sid,a,b = shot[:3]
        if only and sid!=only:
            continue
        scene, rows, row = scout.inspect(p,shot,spec,worker,p.packet(shot,270),prior,True)
        names = row["subjects"]
        side = spec.get("review",{}).get("side","any")
        row["angle"] = round(angle(scene),3)
        row["score"] = grade(row,row["angle"],prior,side)
        row["inferred"] = bool(names and not spec.get("review") and not spec.get("protectFaces"))
        row["options"] = []
        if alternatives:
            for title,direct in paths(scene,spec,rows,names):
                traced = scout.trace(scene,worker,list(rows),direct)
                order = scout.previous_order(prior,names) or row["order"]
                option = scout.evaluate(p,spec,traced,names,order)
                az = direct["path"][0][1]
                option.update(title=title, direct=direct, score=grade(option,az,prior,side))
                row["options"].append(option)
            row["options"].sort(key=lambda opt:(bool(opt["issues"]),-opt["score"]))
        row["suggestion"] = next((o["title"] for o in row["options"]
                                  if not o["issues"] and o["score"] > row["score"]),None)
        frame = row["issues"][0]["first"] if row["issues"] else (
                row["impacts"][0]["frame"] if row["impacts"] else (a+b)//2)
        row["compare_frame"] = frame
        if boards:
            pictures[sid] = [scout.native(scene,worker,[frame],path,True)
                             for path in [None]+[opt["direct"] for opt in row["options"]]]
        row["cache_hits"],row["native_requests"] = scene.hits,scene.calls
        results.append(row)
        prior = row
    return dict(schema="voxel.scout.v1", project=p.id, title=p.p["title"], fps=p.fps,
                width=scout.dimensions(p,180)[0],height=scout.dimensions(p,180)[1],
                project_sha256=jobs.digest(p.root/"project.json"), worker_sha256=jobs.digest(worker),
                shots=results, flagged_shots=sum(bool(r["issues"]) for r in results),
                checked_frames=sum(r["frames"] for r in results)),pictures


def write(p,worker,only=None,boards=True,alternatives=True,source_sha256=None):
    result,pictures = analyse(p,worker,only,boards,alternatives)
    if source_sha256:
        result["source_sha256"] = source_sha256
    suffix = ("-shot-"+only if only else "") + ("" if alternatives else "-check")
    if not boards:
        suffix += "-data"
    path = jobs.ROOT/"output"/(p.id+"-scout-"+str(p.fps)+suffix)
    path.mkdir(parents=True,exist_ok=True)
    contents = {"scout.json":json.dumps(result,indent=2,allow_nan=False)}
    if boards:
        page = (jobs.ROOT/"tools/scout.html").read_text(encoding="utf8")
        data = json.dumps(dict(report=result,images=pictures),allow_nan=False).replace("<",r"\u003c")
        contents["index.html"] = page.replace("__SCOUT__",data)
    with tempfile.TemporaryDirectory(dir=path) as tmp:
        for name,text in contents.items():
            item = Path(tmp)/name
            item.write_text(text,encoding="utf8")
            item.replace(path/name)
    return result,[path/name for name in contents]
