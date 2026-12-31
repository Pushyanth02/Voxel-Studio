"""4.7 regression, failure injection and offline stem handoffs."""
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import zipfile

import numpy as np
from scipy.io import wavfile
from scipy import signal

from pipeline import audio_review as ar, delivery, jobs, sound, speech
from pipeline.timeline import Project
from tools.transcribe import match_edit


def save(path, data):
    path.write_text(json.dumps(data))


class Speech(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.takes = self.root/"takes"
        self.takes.mkdir()
        self.wav = self.takes/"a1.wav"
        self.side = self.wav.with_suffix(".words.json")
        rng = np.random.default_rng(470)
        for i,name in enumerate(("a","b")):
            x = signal.sosfilt(signal.butter(3,[240+1300*i,1100+1600*i],fs=48000,
                                           btype="band",output="sos"),rng.normal(size=38400))
            wavfile.write(self.takes/(name+"1.wav"),48000,np.int16(x*7000))
        self.lines = [["a","guide","voiceA",1,1,"Wait here. Go now!","quiet"],
                      ["b","hero","voiceB",1,1,"All clear.","firm"]]
        self.cfg = dict(allLines=True)
        self.p = json.loads((jobs.ROOT/"templates/default.json").read_text())
        self.p.update(dialogue=[dict(line="a",take=1,offscreen=True,at=.1),
                                dict(line="b",take=1,at=1.55)],captions="phrase",speechQC=self.cfg)
        self.p.pop("music",None)
        self.entry = self.p["dialogue"][0]
        self.evidence = dict(audio_sha256=jobs.digest(self.wav),source="fixture",
                             words=[dict(word=w,start=i*.2,end=i*.2+.14) for i,w in
                                    enumerate(["wait","here","go","now"])])
        save(self.side,self.evidence)
        save(self.root/"lines.json",self.lines)

    def load(self):
        save(self.root/"project.json", self.p)
        return Project(self.root,30)

    def test_offscreen_narrator_without_rig(self):
        p = self.load()
        self.assertNotIn("guide",p.objects)
        self.assertEqual(p.cues[0]["shape"](.35),(0.,0.))
        self.assertEqual(p.cues[0]["actor"],"guide")
        self.assertFalse(p.cues[1]["timed"])

    def test_visible_narrator_requires_rig(self):
        self.entry["offscreen"]=False
        with self.assertRaisesRegex(ValueError,"invalid speaker"):
            self.load()

    def test_entire_script_absent(self):
        self.p["dialogue"]=[]
        self.assertEqual(speech.inventory(self.root,self.p)["unscheduled"],["a","b"])
        with self.assertRaisesRegex(ValueError,"unscheduled"):
            self.load()

    def test_inventory_collects_all(self):
        self.wav.unlink()
        self.entry["gain"]=0
        self.p["dialogue"].pop()
        self.assertEqual({x["code"] for x in speech.inventory(self.root,self.p)["issues"]},
                         {"muted","missing_take","unscheduled"})

    def test_legacy_unused_line(self):
        self.p.pop("speechQC")
        self.p["dialogue"].pop()
        self.assertEqual(self.load().inventory["unscheduled"],["b"])

    def test_swapped_wav_fails_evidence(self):
        self.wav.write_bytes((self.takes/"b1.wav").read_bytes())
        with self.assertRaisesRegex(ValueError,"stale transcript"):
            self.load()

    def test_silent_wav(self):
        wavfile.write(self.wav,48000,np.zeros(36000,dtype=np.int16))
        with self.assertRaisesRegex(ValueError,"silent"):
            self.load()

    def test_required_words(self):
        self.cfg["requireWords"]=True
        with self.assertRaisesRegex(ValueError,"b missing_transcript"):
            self.load()

    def test_mistimed_and_wrong_words(self):
        for edit in (dict(start=.02),dict(end=.85),dict(end=.19),dict(word="later")):
            self.evidence["words"][1]=dict(dict(word="here",start=.2,end=.34),**edit)
            save(self.side,self.evidence)
            with self.assertRaises(ValueError):
                self.load()

    def test_pause_and_phrase(self):
        self.entry["pause"]=[.4,.36]
        c=self.load().cues[0]
        rows=speech.phrases(c)
        self.assertEqual([r["words"] for r in rows],["Wait here.","Go now!"])
        self.assertEqual(rows[1]["start"],round(.86*48000))
        self.assertLess(rows[0]["end"],rows[1]["start"])
        self.assertEqual(c["end"],round(1.26*48000))

    def test_no_pause_midword(self):
        self.entry["pause"]=[.25,.3]
        with self.assertRaisesRegex(ValueError,"splits a word"):
            self.load()

    def test_word_pop_preserves_all_words(self):
        self.p["captions"]="word_pop"
        delivery.subtitles(self.load(),self.root)
        self.assertEqual((self.root/"pops.srt").read_text().count("-->"),6)

    def test_performance_changes_audio_not_timing(self):
        orig=self.load().cues[0]
        for tone in ("radio","warm","clear"):
            self.entry["performance"]=dict(tone=tone,pan=-.25,gainDb=-2,note="low")
            cue=self.load().cues[0]
            self.assertEqual(cue["wordSpans"],orig["wordSpans"])
            self.assertFalse(np.array_equal(sound.direct_voice(orig),sound.direct_voice(cue)))

    def test_bad_performance(self):
        for bad in (dict(tone="bad"),dict(gainDb=15),dict(pan=True),dict(pan=1),dict(nope=True)):
            self.entry["performance"]=bad
            with self.assertRaises(ValueError):
                self.load()

    def test_reference_requires_authorization(self):
        self.cfg["references"]={"guide":dict(file="takes/a1.wav")}
        with self.assertRaisesRegex(ValueError,"authorization"):
            ar.references(self.load())

    def test_reference_locality(self):
        self.cfg["references"]={"guide":dict(file="../private.wav",authorization="fixture")}
        with self.assertRaisesRegex(ValueError,"local"):
            ar.references(self.load())

    def test_reference_balance(self):
        self.cfg["references"]={"guide":dict(file="takes/b1.wav",authorization="fixture",warnDb=2)}
        p=self.load()
        sound.mix(p,self.root)
        report=ar.audit(p,self.root/"mix.wav")
        self.assertEqual(report["issues"],[dict(line="a",code="review_timbre")])

    def test_muted_and_swapped_after_mix(self):
        p=self.load()
        sound.mix(p,self.root)
        path=self.root/"mix.wav"
        self.assertEqual(ar.audit(p,path)["issues"],[])
        rate,x=wavfile.read(path)
        a,b=[slice(c["start"],c["end"]) for c in p.cues]
        for mode in ("mute","swap","drop"):
            y=x.copy()
            if mode=="mute":
                y[a]=0
            elif mode=="swap":
                y[a],y[b]=x[b],x[a]
            else:
                y[a][8000:22000]=0
            wavfile.write(path,rate,y)
            issues=ar.audit(p,path)["issues"]
            code="partial_dropout" if mode=="drop" else "missing_or_changed"
            self.assertIn(dict(line="a",code=code),issues)
            self.assertEqual(any(r["line"]=="b" for r in issues),mode=="swap")

    def test_masking(self):
        p=self.load()
        x=sound.direct_voice(p.cues[0])
        y=x+np.random.default_rng(17).normal(0,.23,len(x))
        m=ar.metrics(x,y)
        self.assertLess(m["margin_db"],3)
        self.assertGreater(m["correlation"],.30)

    def test_ducking(self):
        base=self.load()
        sound.mix(base,self.root)
        _,fx=wavfile.read(self.root/"effects.wav")
        self.cfg["duckEffectsDb"]=12
        sound.mix(self.load(),self.root)
        _,duck=wavfile.read(self.root/"effects.wav")
        self.assertLess(np.std(duck[10000:36000]),.65*np.std(fx[10000:36000]))
        np.testing.assert_array_equal(duck[-5000:],fx[-5000:])

    def test_export_integrity(self):
        p=self.load()
        with patch.object(jobs,"ROOT",self.root):
            (self.root/"tools").mkdir()
            (self.root/"tools/audio.html").write_text("__REPORT__")
            report,out=ar.export(p,"abc")
        self.assertEqual(report["checked"],2)
        with zipfile.ZipFile(out) as z:
            self.assertFalse(any("takes" in n for n in z.namelist()))
            m=json.loads(z.read("manifest.json"))
            self.assertEqual(m["samples"],p.samples)
            self.assertEqual(set(m["files"]),{"dialogue","music","effects","mix"})
            for f in m["files"].values():
                self.assertEqual(hashlib.sha256(z.read(f["file"])).hexdigest(),f["sha256"])
            self.assertIn(b"Go now!",z.read("dialogue.srt"))

    def test_source_metadata_stops_swaps(self):
        save(self.wav.with_suffix(".source.json"),dict(sha256=jobs.digest(self.wav),
             source=dict(actor="hero",voice="voiceB",text=self.lines[1][5])))
        self.assertEqual(speech.inventory(self.root,self.p)["issues"],[dict(line="a",code="stale_take")])

    def test_agent_strict_inventory_before_build(self):
        import agent
        self.entry["gain"]=0
        self.p["id"]="demo"
        save(self.root/"project.json",self.p)
        project = self.root/"projects"/"demo"
        project.mkdir(parents=True)
        for name in ("project.json","lines.json"):
            (project/name).write_bytes((self.root/name).read_bytes())
        from argparse import Namespace
        a=Namespace(action="audio",project="demo",profile=None,strict=True,expect=None)
        env={}
        with patch.object(agent,"ROOT",self.root), patch.object(jobs,"build",side_effect=AssertionError):
            self.assertEqual(agent.execute(a,env),3)
            self.assertEqual(env["state"],"findings")
            self.assertEqual(env["artifacts"],[])
            self.assertEqual({x["code"] for x in env["issues"]},{"missing_take","muted"})
            a.expect="0"*64
            self.assertEqual(agent.execute(a,env),4)

    def test_transcript_missed_and_extra(self):
        c=self.load().cues
        words=[dict(w,start=w["start"]+.1,end=w["end"]+.1) for w in self.evidence["words"]]
        words.append(dict(word="intrusion",start=1,end=1.2))
        r=match_edit(c,words)
        self.assertFalse(r["ok"])
        self.assertTrue(r["lines"][0]["match"])
        self.assertFalse(r["lines"][1]["match"])
        self.assertEqual(len(r["unexpected"]),1)

    def test_shifted_transcript(self):
        cue=self.load().cues[0]
        cue.update(end=60000)
        words=[dict(w,start=w["start"]+.4,end=w["end"]+.4) for w in self.evidence["words"]]
        report=match_edit([cue],words)
        self.assertTrue(report["lines"][0]["match"])
        self.assertFalse(report["ok"])
