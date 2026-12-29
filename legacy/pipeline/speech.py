"""Script inventory, dry-take evidence and sample-aligned caption timing."""
import math
import re
from .jobs import digest
from .timeline import label, need, read

SR = 48000


def number(value, lo, hi, field):
    need(type(value) in (int, float) and math.isfinite(value) and lo <= value <= hi,
         f"{field} must be in {lo}..{hi}")
    return value


def normalized(text):
    return re.findall(r"\w+", text.casefold().replace("’", "'").replace("'", ""))


def inventory(root, script):
    cfg = script.get("speechQC", {})
    need(isinstance(cfg, dict) and set(cfg) <= {"allLines", "requireWords", "minMarginDb",
                                               "duckEffectsDb", "references"}, "invalid speechQC")
    for key in ("requireWords", "allLines"):
        need(type(cfg.get(key, False)) is bool, "boolean required for "+key)
    number(cfg.get("minMarginDb", 3), -12, 30, "minMarginDb")
    number(cfg.get("duckEffectsDb", 0), 0, 24, "duckEffectsDb")
    path = root / "lines.json"
    rows = read(path) if path.exists() else []
    need(isinstance(rows, list) and all(isinstance(x, list) and len(x)==7 for x in rows),
         "invalid lines.json")
    lines = {label(x[0]): x[1:] for x in rows}
    need(len(rows)==len(lines), "duplicate voice line")
    scheduled = [label(x["line"]) for x in script.get("dialogue", [])]
    missing = sorted((set(lines) | set(script.get("requiredLines", []))) - set(scheduled))
    issues = [{"line": k, "code": "unscheduled"} for k in missing]
    for e in script.get("dialogue", []):
        key, take = e["line"], e.get("take")
        if key not in lines:
            issues.append(dict(line=key, code="unknown_line"))
        if type(take) is not int or take not in (1, 2):
            issues.append(dict(line=key, code="invalid_take"))
            continue
        gain = e.get("gain", 1)
        if type(gain) not in (float,int) or not math.isfinite(gain) or gain <= 0:
            issues.append(dict(line=key, code="muted"))
        wav = root / "takes" / f"{key}{take}.wav"
        if not wav.is_file():
            issues.append(dict(line=key, code="missing_take"))
        else:
            side = wav.with_suffix(".source.json")
            if side.exists():
                meta = read(side)
                src = meta.get("source", {})
                if meta.get("sha256") != digest(wav) or (key in lines and
                   (src.get("actor"),src.get("voice"),src.get("text")) !=
                   (lines[key][0],lines[key][1],lines[key][4])):
                    issues.append(dict(line=key, code="stale_take"))
            if cfg.get("requireWords") and not wav.with_suffix(".words.json").is_file():
                issues.append(dict(line=key, code="missing_transcript"))
    return dict(lines=len(lines), scheduled=len(scheduled), unscheduled=missing, issues=issues)


def prepare(project):
    info = inventory(project.root, project.p)
    project.inventory = info
    project.voice_references = list(reference_files(project))
    for issue in info["issues"]:
        if issue["code"] != "unscheduled" or project.p.get("speechQC", {}).get("allLines"):
            raise ValueError(issue["line"]+" "+issue["code"])


def reference_files(project):
    refs = project.p.get("speechQC",{}).get("references",{})
    need(isinstance(refs,dict),"references must be keyed by speaker")
    for actor,cfg in refs.items():
        label(actor)
        need(isinstance(cfg,dict) and set(cfg) <= {"file","authorization","warnDb"} and
             isinstance(cfg.get("authorization"),str) and cfg["authorization"].strip(),
             actor+" needs a recorded reference authorization")
        need(isinstance(cfg.get("file"),str) and cfg["file"],"missing reference file")
        path = (project.root/cfg["file"]).resolve()
        need(path.is_relative_to(project.root) and path.suffix.lower()==".wav" and path.is_file(),
             "reference must be a local project WAV")
        yield actor,path,number(cfg.get("warnDb",6),1,30,"reference warnDb")


def performance(entry):
    cfg = entry.get("performance", {})
    need(isinstance(cfg, dict) and set(cfg) <= {"tone", "pan", "gainDb", "note"},
         "invalid line performance")
    need(cfg.get("tone", "natural") in ("natural", "warm", "clear", "radio"), "bad line tone")
    need(isinstance(cfg.get("note",""),str), "performance note must be text")
    number(cfg.get("pan", 0), -.9, .9, "line pan")
    number(cfg.get("gainDb", 0), -36, 6, "line gainDb")
    return cfg


def timing(path, text, entry, start, dry_samples):
    """A boundary at an inserted pause belongs to the preceding end and following start."""
    words = text.split()
    need(words and normalized(text), "empty line")
    at, length = (round(v*SR) for v in entry.get("pause", [0,0]))
    side = path.with_suffix(".words.json")
    if side.exists():
        evidence = read(side)
        need(evidence.get("audio_sha256")==digest(path), path.stem+" stale transcript")
        stamps = evidence["words"]
        source = evidence.get("source", "supplied")
        need(isinstance(source, str) and source.strip(), "transcript source required")
        need(isinstance(stamps,list) and len(stamps)==len(words) and
             all(normalized(w)==normalized(s["word"]) for w,s in zip(words, stamps)),
             path.stem+" transcript mismatch")
        spans = [tuple(round(number(s[k],0,dry_samples/SR+.00001,"word time")*SR)
                       for k in ("start","end")) for s in stamps]
    else:
        source = "estimated"
        scale = dry_samples / sum(map(len, words))
        spans, used = [], 0
        for word in words:
            spans.append((round(used*scale),round((used+len(word))*scale)))
            used += len(word)
    result, last = [], 0
    for word,(a,b) in zip(words, spans):
        need(last <= a < b <= dry_samples, path.stem+" invalid word span")
        need(not side.exists() or not length or not a < at < b, path.stem+" pause splits a word")
        last = b
        result.append(dict(word=word,start=start+a+(length if a>=at else 0),
                           end=start+b+(length if b>at else 0)))
    return dict(timing=source, timed=side.exists(), wordSpans=result, audio_sha256=digest(path),
                performance=performance(entry))


def phrases(cue):
    """Split at punctuation, long gaps, or the two-line reading budget."""
    from .delivery import wrap
    words = cue["wordSpans"]
    result, group = [], []
    for i,w in enumerate(words):
        group.append(w["word"])
        following = words[i+1] if i+1<len(words) else None
        text = " ".join(group)
        if following and not (following["start"]-w["end"] >= SR*.3 or
             re.search(r'[.!?…][”"]?$',text) or
             (re.search(r'[,;:][”"]?$',text) and len(group)>=2) or len(group)>=7 or
             len(wrap(text+" "+following["word"]))>2):
            continue
        a = words[i+1-len(group)]["start"]
        b = min(following["start"] if following else cue["end"], w["end"]+round(.12*SR))
        need(len(wrap(text))<=2 and b-a>=480, "invalid phrase caption duration or width")
        result.append(dict(start=a, end=b, words=text))
        group = []
    return result
