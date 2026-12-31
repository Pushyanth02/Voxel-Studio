"""Check scheduled performances against the actual mix at the 48 kHz sample clock."""
import json
import math
from pathlib import Path
import subprocess
import tempfile
import zipfile

import numpy as np
from scipy import signal
from scipy.io import wavfile

from . import jobs, sound
from .speech import SR
from .timeline import audio, need


def spectrum(samples):
    # Coarse spectral balance for editorial comparison. No voice identification.
    f, psd = signal.welch(samples,SR,nperseg=min(2048,len(samples)))
    bins = np.geomspace(100,7500,17)
    power = np.histogram(f,bins,weights=psd)[0].astype(float)
    db = 10*np.log10(np.maximum(power, max(1e-15, power.max()*1e-5)))
    return db-db.mean()


def references(p):
    profiles = {}
    for actor,path,limit in getattr(p,"voice_references",()):
        profiles[actor] = (spectrum(audio(path)),limit)
    return profiles


def decoded(path, cues):
    """Stream the decoded mono mix, retaining just the current line."""
    cmd = ["ffmpeg","-v","error","-nostdin","-i",path,"-map","0:a:0",
           "-ar",str(SR),"-ac","1","-f","f32le","-"]
    with subprocess.Popen(cmd,stdout=subprocess.PIPE) as proc:
        try:
            cursor = 0
            for c in cues:
                gap = (c["start"]-cursor)*4
                while gap:
                    chunk = proc.stdout.read(min(gap,262144))
                    need(chunk,"decoded audio ends before "+c["id"])
                    gap -= len(chunk)
                size = (c["end"]-c["start"])*4
                data = proc.stdout.read(size)
                need(len(data)==size,"truncated audio for "+c["id"])
                yield np.frombuffer(data,"<f4")
                cursor = c["end"]
            while proc.stdout.read(262144):
                pass
            need(proc.wait()==0,"audio decode failed")
        finally:
            proc.stdout.close()


def metrics(expected, received):
    """Zero-lag match plus 80 ms active-window checks for dropouts and masking."""
    need(len(expected)==len(received)>0 and np.isfinite(received).all(),"invalid decoded line")
    x,y = np.asarray(expected,dtype=np.float64),np.asarray(received,dtype=np.float64)
    xy = np.sum(x*y)
    xx,yy = np.sum(x*x),np.sum(y*y)
    corr = float(xy / max(1e-12,math.sqrt(xx*yy)))
    # Estimate coherent speech energy against all residual audio including distortion.
    coherent = min(yy,max(0.,xy)**2/max(1e-12,xx))
    margin = 10*math.log10((coherent+1e-15)/(max(0.,yy-coherent)+1e-15))
    db = 10*math.log10(yy/len(y)+1e-15)
    starts = np.arange(0,len(x),3840)
    ex,ey,cross = [np.add.reduceat(v,starts) for v in (x*x,y*y,x*y)]
    active = ex > max(1e-9,.04*ex.max())
    local = cross/np.sqrt(ex*ey+1e-20)
    missing = active & ((local<.22) | (ey < ex*.0001))
    return dict(correlation=round(corr,4),margin_db=round(margin,2),level_dbfs=round(db,2),
                windows=int(active.sum()),dropouts=int(missing.sum()))


def audit(p, path):
    cfg = p.p.get("speechQC",{})
    profiles = references(p)
    rows,issues = [],[]
    # Strict zip also exhausts the generator so decoder failures at EOF are reported.
    for cue,y in zip(p.cues,decoded(path,p.cues),strict=True):
        m = metrics(sound.direct_voice(cue),y)
        codes = []
        if m["level_dbfs"] < -52 or m["correlation"] < .30 or not m["windows"]:
            codes.append("missing_or_changed")
        elif m["margin_db"] < cfg.get("minMarginDb",3):
            codes.append("masked")
        if m["dropouts"] >= max(2,math.ceil(m["windows"]*.15)):
            codes.append("partial_dropout")
        if cue["actor"] in profiles:
            ref,limit = profiles[cue["actor"]]
            distance = float(np.sqrt(np.mean((spectrum(cue["x"])-ref)**2)))
            m["reference_delta_db"] = round(distance,2)
            if distance>limit:
                codes.append("review_timbre")
        row = dict(id=cue["id"],line=cue["key"],actor=cue["actor"],take=cue["take"],
                   start=cue["start"],end=cue["end"],words=cue["words"],
                   direction=cue["direction"],performance=cue["performance"],
                   timing=cue["timing"],timed=cue["timed"],offscreen=cue["mode"]=="offscreen",
                   audio_sha256=cue["audio_sha256"],codes=codes,**m)
        rows.append(row)
        issues.extend(dict(line=cue["id"],code=code) for code in codes)
    return dict(lines=rows,issues=issues,checked=len(rows),timed=sum(r["timed"] for r in rows),
                sample_rate=SR,media_sha256=jobs.digest(path))


def manifest(p, folder, source):
    result = {}
    for name in ("dialogue","effects","music","mix"):
        path = folder/(name+".wav")
        rate,data = wavfile.read(path,mmap=True)
        need(rate==SR and data.shape==(p.samples,2) and data.dtype==np.int16,
             "incorrect stem format "+name)
        result[name] = dict(file=path.name,sha256=jobs.digest(path),bytes=path.stat().st_size)
    return dict(schema="voxel.stems.v1",project=p.id,source_sha256=source,rate=SR,channels=2,
                samples=p.samples,pcm_bits=16,fps=p.fps,files=result,
                mix="Reference premix after saturation. Individual stems precede the master bus.")


def export(p, source):
    from .delivery import subtitles
    parent = jobs.ROOT/"output"/(p.id+"-audio")
    parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=parent) as tmp:
        folder = Path(tmp)
        sound.mix(p,folder)
        subtitles(p,folder)
        report = audit(p,folder/"mix.wav")
        report["inventory"] = p.inventory
        report["issues"] += p.inventory["issues"]
        data = manifest(p,folder,source)
        for name,value in (("audio.json",report),("manifest.json",data)):
            (folder/name).write_text(json.dumps(value,indent=2),encoding="utf8")
        template = (jobs.ROOT/"tools/audio.html").read_text(encoding="utf8")
        page = template.replace("__REPORT__",json.dumps(report).replace("<",r"\u003c"))
        (folder/"index.html").write_text(page,encoding="utf8")
        archive = folder/"stems.zip"
        files = sorted(folder.iterdir())
        with zipfile.ZipFile(archive,"w",zipfile.ZIP_DEFLATED,compresslevel=2) as z:
            for path in files:
                entry = zipfile.ZipInfo(path.name)
                entry.compress_type = zipfile.ZIP_DEFLATED
                with path.open("rb") as src, z.open(entry,"w",force_zip64=True) as dest:
                    while chunk := src.read(1024*256):
                        dest.write(chunk)
        with zipfile.ZipFile(archive) as z:
            need(z.testzip() is None,"stem package checksum failed")
        dest = parent/(p.id+"-"+jobs.digest(archive)[:16]+".zip")
        archive.replace(dest)
        return report,dest
