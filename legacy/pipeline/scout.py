"""Read-only camera analysis. Use the exact compiled scene, including animation and punch."""
import base64
import io
from pathlib import Path
import subprocess
import tempfile
import numpy as np
from PIL import Image
from . import jobs, director
from .format import dimensions
from .timeline import need, label


def prepare(p):
    p.visual, p.reviews, p.impacts, p.visits = {}, {}, {}, {}
    for n, fall in p.falls.items():
        from .staging import body
        t = fall["hit"]
        p.marked.append((min(p.frames-1, round(p.fps*t)), n+"-wall", body(p,n,t,[0,.93,.18])))
    for f, key, xyz in p.marked:
        p.impacts.setdefault(f, []).append((key, xyz))
    last = {}
    for spec, (sid, a, b, *_) in zip(p.p["shots"], p.shots):
        config = spec.get("review", {})
        need(isinstance(config, dict) and set(config) <= {"hero","partner","side","subtitles","insert"},
             sid + " invalid review fields")
        if "review" in spec:
            need(config == {"insert":True} or ("insert" not in config and "hero" in config),
                 sid + " review requires a hero or an insert")
        for k in ("hero", "partner"):
            if k in config:
                n = label(config[k])
                need(n in p.objects and p.objects[n]["type"] in ("actor","dog"), sid+" invalid "+k)
        need(("partner" not in config or config["partner"] != config["hero"])
             and config.get("side","any") in ("left","right","any")
             and type(config.get("subtitles", True)) is bool, sid + " invalid framing")
        if config or spec.get("protectFaces") or any(a <= i < b for i in p.impacts):
            p.reviews[sid] = config
        w = p.world.get(sid)
        if w and w["room"]:
            room = w["room"]
            if room in last:
                prev = last[room]
                old = p.world[prev]
                changes = [n for n in sorted(old["state"].keys() | w["state"].keys())
                           if old["state"].get(n) != w["state"].get(n)]
                p.visits[sid] = dict(previous=prev, room=room, same_layout=old["layout"]==w["layout"],
                                     changes=changes, entered=sorted(p.hidden[prev]-p.hidden[sid]),
                                     left=sorted(p.hidden[sid]-p.hidden[prev]))
            last[room] = sid


class Scene:
    """Decode packet framing once. Reuse geometry for every camera and sampled frame."""
    def __init__(self, p, shot, data):
        self.p, self.shot = p, shot
        self.hits = 0
        self.calls = 0
        self.worker_hash = None
        self.rows, self.looks, header = {}, {}, []
        look = b""
        for line in data.splitlines():
            if line.startswith((b"-3 ",b"-6 ")):
                look = look+b"\n"+line if look else line
            elif line.startswith(b"-5 "):
                continue
            elif line.startswith(b"-"):
                header.append(line)
            else:
                fields = line.split(b" ",11)
                f = int(fields[0])
                if f not in self.rows:  # First shutter sample is the output time.
                    self.rows[f] = fields
                    self.looks[f] = look
                look = b""
        self.header = header
        need(list(self.rows) == list(range(shot[1],shot[2])), "missing camera frames")

    def camera(self, frame):
        return np.array(self.rows[frame][3:11], dtype=float)

    def packet(self, frames, direct=None, render=False):
        sid, a, b, original, _ = self.shot
        alt = director.camera(self.p, dict(direct=direct, id=sid), a, b) if direct else None
        lines = self.header.copy()
        for f in frames:
            parts = self.rows[f]
            if alt:
                u = (f-a)/max(1,b-a-1)
                cam = alt(u)
                cam[6] *= float(parts[9])/original(u)[6]
                parts = parts[:3]+[format(v,".9g").encode() for v in cam]+parts[11:]
            if self.looks[f]:
                lines.append(self.looks[f])
            if not render:
                marks = self.p.impacts.get(f, [])
                parts = parts + [str(len(marks)).encode()] + [
                    format(v,".9g").encode() for _,point in marks for v in point]
            lines.append(b" ".join(parts))
        return b"\n".join(lines)+b"\n"


def native(scene, worker, frames, direct=None, render=False):
    w,h = dimensions(scene.p, 270 if render else 180)
    packet = scene.packet(frames, direct, render)
    scene.worker_hash = scene.worker_hash or jobs.digest(worker)
    key = jobs.sha(f"{scene.worker_hash}:{w}:{h}:{render}:".encode()+packet)
    folder = jobs.ROOT / "build" / "scout" / scene.p.id
    path = folder / (key+".bin")
    scene.calls += 1
    raw = None
    try:
        data = path.read_bytes()
        if data[:64] == jobs.sha(key.encode()+data[64:]).encode():
            raw = data[64:]
            scene.hits += 1
    except OSError:
        pass
    if raw is None:
        proc = subprocess.run([worker, str(w), "render" if render else "scout", str(h)],
                              input=packet,capture_output=True)
        need(proc.returncode == 0, proc.stderr.decode(errors="replace"))
        raw = proc.stdout
        folder.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=folder) as tmp:
            saved = Path(tmp)/"result"
            saved.write_bytes(jobs.sha(key.encode()+raw).encode()+raw)
            saved.replace(path)
    if render:
        need(len(raw) == 3*w*h, "wrong thumbnail size")
        stream = io.BytesIO()
        Image.frombytes("RGB",(w,h),raw).save(stream,"JPEG",quality=87)
        return base64.b64encode(stream.getvalue()).decode()
    return raw


def trace(scene, worker, frames, direct=None):
    p = scene.p
    actors = [n for n,s in p.objects.items() if s["type"] in ("actor","dog")]
    rows = {}
    raw = native(scene,worker,frames,direct)
    for frame,line in zip(frames,raw.splitlines(),strict=True):
        values = np.fromstring(line,sep=" ")
        names = [n for n in actors if p.get(n,"visible",frame/p.fps,1) >= .5]
        marks = p.impacts.get(frame, [])
        need(values.size == 3+len(names)*20+len(marks)*3 and np.isfinite(values).all()
             and list(values[:3]) == [frame,len(names),len(marks)], "incomplete camera trace")
        end = 3+20*len(names)
        faces = dict(zip(names,values[3:end].reshape(-1,20)))
        impacts = [(key,point) for (key,_),point in zip(marks,values[end:].reshape(-1,3))]
        rows[frame] = faces, impacts
    return rows


def subjects(p, spec, trace_rows, infer=True):
    c = spec.get("review", {})
    names = [c[k] for k in ("hero","partner") if k in c]
    names.extend(n for n in spec.get("protectFaces",[]) if n not in names)
    if not names and infer and not c.get("insert"):
        names = list(next(iter(trace_rows.values()))[0])[:1]
    return names


def evaluate(p, spec, rows, names, expected=None):
    config = spec.get("review",{})
    risks, eye_u, eye_v, sizes, impacts, orders = {}, [], [], [], [], []
    def warn(code,frame,subject):
        k = (code,subject)
        item = risks.setdefault(k,dict(code=code,subject=subject,first=frame,last=frame,count=0))
        item["last"] = frame
        item["count"] += 1

    carried = {row["owner"][0] for obj,row in p.states[spec["id"]].items()
               if row.get("owner") and row["owner"][1]=="mouth" and obj not in p.hidden[spec["id"]]}
    for frame,(faces,marks) in rows.items():
        centers = {}
        for n in names:
            if n not in faces:
                warn("hidden",frame,n)
                continue
            face = faces[n]
            scale, facing = face[6:8]
            points = face[8:].reshape(4,3)
            u,v = points[:2,:2].mean(axis=0)
            centers[n] = u
            size = np.linalg.norm(points[0,:2]-points[1,:2])
            if n == names[0]:
                eye_u.append(float(u))
                eye_v.append(float(v))
                sizes.append(float(size))
                side = config.get("side","any")
                if (side=="left" and u>.52) or (side=="right" and u<.48):
                    warn("screen_side",frame,n)
            if facing <= .05:
                warn("turned",frame,n)
            if np.min(points[:,:2]) < .025 or np.max(points[:,:2]) > .975:
                warn("cropped",frame,n)
            count = 2 if n in carried else 3
            if np.max(points[:count,2]) > .075*scale:
                warn("occluded",frame,n)
            if size < .036:
                warn("too_small",frame,n)
            if config.get("subtitles",True) and points[2,1] > .78:
                warn("subtitle_zone",frame,n)
        if len(names)>=2 and all(n in centers for n in names[:2]):
            order = names[:2] if centers[names[0]] < centers[names[1]] else names[:2][::-1]
            if not expected:
                expected = order
            if expected != order:
                warn("axis_crossing",frame,names[0])
            orders.append(order)
        for key,(x,y,depth) in marks:
            code = ("impact_cropped" if min(x,y,1-x,1-y)<.035 else
                    "impact_blocked" if depth>.13 else None)
            if code:
                warn(code,frame,key)
            impacts.append(dict(id=key,frame=frame,uv=[round(float(x),4),round(float(y),4)],
                                depth_gap=round(float(depth),4),issue=code))
    mean = lambda xs: round(float(np.mean(xs)),4) if xs else None
    return dict(frames=len(rows),subjects=names,order=orders[-1] if orders else None,
                eye_uv=[mean(eye_u),mean(eye_v)],eye_spacing=mean(sizes),
                issues=list(risks.values()),impacts=impacts)


def previous_order(prior,names):
    order = prior.get("order") if prior else None
    return order if order and set(order)==set(names[:2]) else None


def inspect(p, shot, spec, worker, packet, prior=None, infer=False):
    scene = Scene(p,shot,packet)
    rows = trace(scene,worker,list(scene.rows))
    names = subjects(p,spec,rows,infer)
    result = evaluate(p,spec,rows,names,previous_order(prior,names))
    sid,a,b = shot[:3]
    result.update(id=sid,start=a,end=b,room=p.visits.get(sid),
                  reactions=[r for r in p.reactions if r["start"]*p.fps<b and r["end"]*p.fps>a])
    return scene, rows, result


def check(p, shot, spec, worker, packet):
    if shot[0] not in p.reviews:
        return
    prior = next(reversed(p.visual.values()),None)
    _,_,result = inspect(p,shot,spec,worker,packet,prior)
    p.visual[shot[0]] = result
    for issue in result["issues"]:
        msg = f'{shot[0]} {issue["code"]} {issue["subject"]} at frame {issue["first"]}'
        if msg not in p.flags:
            p.flags.append(msg)
