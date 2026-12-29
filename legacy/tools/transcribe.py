"""Optional offline Vosk word timings for selected recordings or the decoded edit."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from pipeline import jobs
from pipeline.speech import normalized
from pipeline.timeline import read, need, label, Project


def recognize(model, path):
    import vosk
    rec = vosk.KaldiRecognizer(model, 16000)
    rec.SetWords(True)
    words = []
    with subprocess.Popen(["ffmpeg","-v","error","-nostdin","-protocol_whitelist","file,pipe",
                           "-i",path,"-map","0:a:0","-ac","1","-ar","16000","-f","s16le","-"],
                          stdout=subprocess.PIPE) as decoder:
        while chunk := decoder.stdout.read(8000):
            if rec.AcceptWaveform(chunk):
                words.extend(json.loads(rec.Result()).get("result",[]))
        need(decoder.wait()==0,"audio decode failed")
    words.extend(json.loads(rec.FinalResult()).get("result",[]))
    return words


def match_edit(cues, words):
    groups = [[] for _ in cues]
    extra = []
    i = 0
    for word in words:
        center = (word["start"]+word["end"])*24000
        while i<len(cues) and center>=cues[i]["end"]:
            i += 1
        if i<len(cues) and center>=cues[i]["start"]:
            groups[i].append(word)
        else:
            extra.append(word)
    rows = []
    for c,heard in zip(cues,groups):
        text = " ".join(w["word"] for w in heard)
        match = normalized(text)==normalized(c["words"])
        drift = None
        if match and c.get("timed") and len(heard)==len(c["wordSpans"]):
            drift = max(abs(x[k]-y[k]/48000) for x,y in zip(heard,c["wordSpans"])
                        for k in ("start","end"))
        rows.append(dict(id=c["id"],actor=c["actor"],expected=c["words"],heard=text,
                         match=match,words=heard,max_drift_seconds=drift))
    return dict(lines=rows, unexpected=extra,
                ok=not extra and all(r["match"] and (r["max_drift_seconds"] or 0)<=.20 for r in rows))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-p","--project",required=True)
    parser.add_argument("--model",type=Path,required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--video",type=Path)
    mode.add_argument("--write",action="store_true",help="create missing matching take sidecars")
    args = parser.parse_args()
    root = jobs.ROOT/"projects"/label(args.project)
    need(args.model.is_dir(),"provide an installed local Vosk model")
    import vosk
    vosk.SetLogLevel(-1)
    model = vosk.Model(str(args.model.resolve()))
    if args.video:
        p = Project(root,30)
        before = jobs.digest(args.video)
        report = match_edit(p.cues,recognize(model,args.video))
        need(before==jobs.digest(args.video),"edit changed while transcribing")
        report["sha256"] = before
    else:
        lines = {x[0]:x[5] for x in read(root/"lines.json")}
        rows = []
        seen = set()
        for e in read(root/"project.json")["dialogue"]:
            key = label(e["line"])
            need(e["take"] in (1,2),"invalid take")
            wav = root/"takes"/(key+str(e["take"])+".wav")
            if wav in seen:
                continue
            seen.add(wav)
            before = jobs.digest(wav)
            words = recognize(model,wav)
            need(jobs.digest(wav)==before,"take changed while transcribing")
            heard = [w["word"] for w in words]
            match = [normalized(w) for w in heard]==[normalized(w) for w in lines[key].split()]
            side = wav.with_suffix(".words.json")
            data = dict(source="vosk/"+args.model.name,audio_sha256=before,words=words)
            status = "read_only"
            if args.write and match:
                if side.exists():
                    status = "existing"
                    match = read(side)==data
                else:
                    with side.open("x",encoding="utf8") as f:
                        json.dump(data,f,indent=2)
                    status = "created"
            rows.append(dict(line=key,expected=lines[key],heard=" ".join(heard),match=match,
                             words=words,status=status))
        report = dict(lines=rows,ok=all(x["match"] for x in rows))
    print(json.dumps(report,indent=2))
    return 0 if report["ok"] else 3


if __name__=="__main__":
    sys.exit(main())
