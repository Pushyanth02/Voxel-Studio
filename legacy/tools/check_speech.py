"""Optional Linux Flite 2.x fixture. Measure native lip timing against TTS segment times."""
import ctypes as ct
import json
import tempfile
from pathlib import Path

from pipeline import jobs
from pipeline.timeline import Project, need
from tools.check_motion import trace


def synthesize():
    lib = ct.CDLL("libflite.so.1", mode=ct.RTLD_GLOBAL)
    voice_lib = ct.CDLL("libflite_cmu_us_slt.so.1")
    ptr, string = ct.c_void_p, ct.c_char_p

    def bind(module, name, result, *params):
        fn = getattr(module, name)
        fn.argtypes = list(params)
        fn.restype = result
        return fn

    bind(lib, "flite_init", None)()
    voice = bind(voice_lib, "register_cmu_us_slt", ptr, string)(None)
    need(voice, "missing Flite voice")
    speak = bind(lib, "flite_synth_text", ptr, string, ptr)
    relation = bind(lib, "utt_relation", ptr, ptr, string)
    head = bind(lib, "relation_head", ptr, ptr)
    feature = bind(lib, "item_feat_string", string, ptr, string)
    end_time = bind(lib, "item_feat_float", ct.c_float, ptr, string)
    advance = bind(lib, "item_next", ptr, ptr)
    wave = bind(lib, "utt_wave", ptr, ptr)
    save = bind(lib, "cst_wave_save_riff", ct.c_int, ptr, string)
    free = bind(lib, "delete_utterance", None, ptr)

    def make(text, path):
        utterance = speak(text.encode(), voice)
        need(utterance, "Flite synthesis failed")
        try:
            stream = relation(utterance, b"Segment")
            need(stream, "Flite segment times unavailable")
            item = head(stream)
            start, cues = 0., []
            while item:
                end = end_time(item, b"end")
                name = feature(item, b"name").decode().upper()
                if end > start:
                    cues.append(dict(start=start, end=end, value=name))
                start = end
                item = advance(item)
            save(wave(utterance), bytes(path))
            # The synthesizer may pad or truncate the final silence.
            import wave as wav
            with wav.open(str(path)) as audio:
                duration = audio.getnframes() / audio.getframerate()
            if cues[-1]["value"] == "PAU":
                cues[-1]["end"] = duration
            return cues
        finally:
            free(utterance)
    return make


def main():
    make = synthesize()
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        (root/"takes").mkdir()
        lines, dialogue, marks, open_marks = [], [], [], []
        position = .2
        for verb in ("Bring", "Move", "Pack", "Keep", "Open", "Repair"):
            for obj in ("the blue map", "my bag", "the paper box", "my lamp", "the big book"):
                text = verb + " " + obj + "."
                key = f"line{len(lines)}"
                lines.append([key,"reader","slt",1,1,text,"neutral"])
                dialogue.append(dict(line=key,at=position,take=1))
                path = root/"takes"/(key+"1.wav")
                cues = make(text,path)
                path.with_suffix(".json").write_text(json.dumps(
                    dict(audio_sha256=jobs.digest(path),phonemes=cues)))
                for cue in cues:
                    start, end = cue["start"], cue["end"]
                    if cue["value"] in ("P", "B", "M"):
                        marks.append((key,position+start,position+end))
                    if cue["value"] in ("AA","AE","EY","AH","EH","IH","IY","OW","AO") and end-start>.067:
                        open_marks.append(position+(start+end)/2)
                position += cues[-1]["end"]+.15
        data = dict(version=2, id="speech", set="custom", initial={}, dialogue=dialogue,
                    objects=dict(reader=dict(type="actor",rig="nico")),
                    shots=[dict(id="test",end=position,requires={},effects={},cause="Read",
                                action="Speak",reaction="Pause",
                                camera=[[t,0,1.3,3,0,1.3,0,1,0] for t in (0,1)])])
        (root/"project.json").write_text(json.dumps(data))
        (root/"lines.json").write_text(json.dumps(lines))
        p = Project(root,30)
        jaws = [row[2] for row in trace(p)]
        need(len(jaws) == p.frames, "missing traced speech frames")
        errors = []
        for key,start,end in marks:
            center = round(15*(start+end))
            candidates = [abs(i/30-start)*30 for i in range(center-2,center+3)
                          if jaws[i] <= .02 and start-.5/30 <= i/30 < end+.5/30]
            errors.append(min(candidates,default=999))
        hits = sum(d <= 2 for d in errors)
        opened = sum(jaws[round(t*30)] > .15 for t in open_marks)
        print(json.dumps(dict(lines=len(lines),frames=len(jaws),closures=len(errors),
                              within_two=hits,open_vowels=int(opened),vowels=len(open_marks)),indent=2))
        need(len({k for k,_,_ in marks}) == 30 and hits >= .95*len(errors), "closure timing")
        need(len(open_marks)>30 and opened >= .95*len(open_marks), "missing vowel motion")


if __name__ == "__main__":
    main()
