"""Production, aspect selection, recovery and project isolation regressions."""
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import agent
from pipeline import board, checkpoints as cp, jobs, production as prod, release, resources
from pipeline.format import dimensions, reframe
from pipeline.timeline import Project


class Fixture(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(prefix="Voxel studio Ω ")
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.path=self.root/"projects/starter"
        self.path.mkdir(parents=True)
        self.file=self.path/"project.json"
        shutil.copyfile(jobs.ROOT/"projects/starter/project.json",self.file)
        self.source=cp.fingerprint(self.path)
        self.script=json.loads(self.file.read_text())
        self.base=prod.folder(self.path,"b"*64,"portrait")


class Snapshots(Fixture):
    def test_missing_folder(self):
        with self.assertRaises(ValueError):
            cp.fingerprint(self.root/"absent")

    def test_undo_includes_recordings(self):
        (self.path/"take.wav").write_bytes(b"example")
        (self.path/"generated").mkdir()
        old=cp.fingerprint(self.path)
        cp.snapshot(self.path,old)
        (self.path/"take.wav").write_bytes(b"changed")
        new=cp.fingerprint(self.path)
        undo=cp.restore(self.path,old,new)
        self.assertEqual(undo["undo"],new)
        self.assertFalse((self.path/"generated").exists())
        self.assertEqual((self.path/"take.wav").read_bytes(),b"example")
        cp.restore(self.path,new,old)
        self.assertEqual(cp.fingerprint(self.path),new)

    def test_interrupted_before_commit(self):
        cp.snapshot(self.path,self.source)
        self.path.rename(cp.base(self.path)/".previous")
        cp.recover(self.path)
        self.assertEqual(cp.fingerprint(self.path),self.source)

    def test_interrupted_after_commit(self):
        cp.snapshot(self.path,self.source)
        old=cp.base(self.path)/".previous"
        self.path.rename(old)
        self.path.mkdir()
        self.file.write_text("{}")
        cp.recover(self.path)
        self.assertFalse(old.exists())
        self.assertTrue((cp.base(self.path)/self.source/"project.json").exists())
        self.assertEqual(self.file.read_text(),"{}")

    def test_failed_swap_restores_original(self):
        stage=self.root/"staged"
        cp.copy_sources(self.path,stage)
        (stage/"notes.txt").write_text("edited")
        rename=Path.rename
        def interrupt(path,target):
            if path==stage:
                raise OSError("simulated failure")
            return rename(path,target)
        with patch.object(Path,"rename",interrupt),self.assertRaises(OSError):
            cp.commit(self.path,stage,self.source)
        self.assertEqual(cp.fingerprint(self.path),self.source)

    def test_damaged_snapshot(self):
        cp.snapshot(self.path,self.source)
        (cp.base(self.path)/self.source/"project.json").write_text("damaged")
        with self.assertRaises(ValueError):
            cp.restore(self.path,self.source,self.source)
        self.assertEqual(cp.fingerprint(self.path),self.source)

    def test_cross_project_restore(self):
        cp.snapshot(self.path,self.source)
        other=self.path.with_name("other")
        other.mkdir()
        (other/"project.json").write_text('{"id":"other"}')
        shutil.copytree(cp.base(self.path),cp.base(other))
        with self.assertRaisesRegex(ValueError,"another project"):
            cp.restore(other,self.source,cp.fingerprint(other))

    def test_checkpoint_escape(self):
        for key in ("..","a"*63,"A"*64,"/"+"x"*63):
            with self.assertRaises(ValueError):
                cp.restore(self.path,key,self.source)

    def test_case_collision(self):
        with self.assertRaises(ValueError):
            cp.guard(self.root,"Starter")

    def test_generated_symlink(self):
        try:
            (self.path/"generated").symlink_to(self.root,target_is_directory=True)
        except OSError:
            self.skipTest("no symlink support")
        with self.assertRaises(ValueError):
            cp.fingerprint(self.path)

    def test_stale_undo(self):
        cp.snapshot(self.path,self.source)
        self.file.write_text("different")
        with self.assertRaises(ValueError):
            cp.restore(self.path,self.source,self.source)
        self.assertEqual(self.file.read_text(),"different")

    def test_ignore_same_snapshot(self):
        cp.snapshot(self.path,self.source)
        cp.snapshot(self.path,self.source)
        self.assertEqual(len(list(cp.base(self.path).iterdir())),1)


class Exchange(Fixture):
    def form(self):
        return board.document(self.path,self.source)

    def submit(self,data):
        file=self.root/"edit.json"
        cp.dump(file,data)
        return board.apply(self.path,file,self.source)

    def test_cannot_change_project(self):
        for key in ("project","source_sha256","schema"):
            data=self.form()
            data[key]="invalid"
            with self.assertRaises(ValueError):
                self.submit(data)
        data=self.form()
        data["script"]["id"]="Elsewhere"
        with self.assertRaises(ValueError):
            self.submit(data)

    def test_continuity_failure_keeps_source(self):
        data=self.form()
        data["script"]["shots"][0]["requires"]={"lamp":"on"}
        with self.assertRaisesRegex(ValueError,"lamp"):
            self.submit(data)
        self.assertEqual(cp.fingerprint(self.path),self.source)

    def test_board_roundtrip(self):
        with patch.object(jobs,"build",return_value=jobs.build()),patch.object(jobs,"ROOT",self.root):
            # Point the page template at the isolated workspace.
            (self.root/"tools").mkdir()
            shutil.copyfile(Path(__file__).parents[1]/"tools/board.html",self.root/"tools/board.html")
            data=self.form()
            data["script"]["title"]="</script> & Ω"
            change=self.submit(data)
            self.assertEqual(change["undo"],self.source)
            details,files=board.write(self.path,change["source_sha256"])
            self.assertEqual(details["shots"],2)
            self.assertNotIn("</script> &",files[0].read_text(encoding="utf8"))
            self.assertEqual(json.loads(files[1].read_text(encoding="utf8")),board.document(self.path,change["source_sha256"]))

    def test_missing_recording_fails(self):
        data=self.form()
        data["lines"]=[["hi","hero","test",1,1,"Hi.",""]]
        data["script"]["dialogue"]=[{"line":"hi","take":1}]
        with self.assertRaisesRegex(ValueError,"missing_take"):
            self.submit(data)
        self.assertFalse((self.path/"lines.json").exists())


class Framing(Fixture):
    def test_narrow_fit(self):
        self.script["aspect"]="landscape"
        scales=reframe(self.script,"portrait")
        self.assertAlmostEqual(scales["resolve"],256/81)

    def test_manual_scale_in_packet(self):
        original=Project(self.path,12)
        self.script["deliveries"]={"square":{"heightScale":{"resolve":1.5},"maxMB":1.2}}
        cp.dump(self.file,self.script)
        square=Project(self.path,12,aspect="square")
        self.assertEqual(dimensions(square,720),(720,720))
        self.assertAlmostEqual(square.shots[1][3](.5)[6],1.5*original.shots[1][3](.5)[6])
        self.assertEqual(square.p["maxMB"],1.2)
        self.assertEqual(json.loads(self.file.read_text())["aspect"],"portrait")

    def test_bad_delivery(self):
        for cfg in ({"maxMB":0},{"other":2},{"heightScale":{"missing":1}},
                    {"heightScale":{"resolve":False}},{"maxMB":float("inf")}):
            self.script["deliveries"]={"portrait":cfg}
            with self.assertRaises(ValueError):
                reframe(self.script,"portrait")

    def test_duplicate_aspects(self):
        with self.assertRaises(ValueError):
            prod.choices(self.script,["square","square"])

    def test_default_and_override(self):
        self.script["deliveries"]={"landscape":{},"square":{}}
        self.assertEqual(prod.choices(self.script,None),["landscape","square"])
        self.assertEqual(prod.choices(self.script,["portrait"]),["portrait"])

    def test_adaptive(self):
        p=SimpleNamespace(p={},frames=36,profile={"a":dict(peak_boxes=150,temporal_samples=1,packet_bytes=80)})
        packets=[("a",36,b"")]
        with patch.object(resources,"cpus",return_value=4),patch.object(resources,"memory",return_value=1024):
            self.assertEqual(prod.preview_edge(p,packets,1,512,1),540)
            self.assertEqual(prod.preview_edge(p,packets,1,180,1),270)
            self.assertEqual(prod.preview_edge(p,packets,1,170,1),180)
            p.frames=800
            self.assertEqual(prod.preview_edge(p,packets,1,512,1),270)
        with patch.object(resources,"cpus",return_value=1),patch.object(resources,"memory",return_value=1024):
            p.frames=12
            self.assertEqual(prod.preview_edge(p,packets,1,None,1),270)


class Review(Fixture):
    rev="b"*64
    def stage(self,profile,approve=True):
        name,sig=prod.select(self.base,self.rev,"portrait",profile,"compact")
        file=prod.title(self.base,name)
        file.parent.mkdir(parents=True)
        file.write_bytes(b"mock movie")
        hashes={}
        for key in prod.SIDECARS:
            side=file.parent/key
            side.write_bytes(b"side")
            hashes[key]=jobs.digest(side)
        cp.dump(file.with_suffix(".json"),dict(master_sha256=jobs.digest(file),revision=sig,sidecars=hashes))
        if approve:
            release.approve(file,sig,"fixture")
        return file,sig

    def next(self,requested=None,aspect="portrait"):
        return prod.select(self.base,self.rev,aspect,requested,"compact")[0]

    def test_cannot_skip_stage(self):
        for stage in ("preview","compact","final"):
            with self.assertRaises(ValueError):
                self.next(stage)
        self.stage("animatic",False)
        self.assertEqual(self.next(),"animatic")

    def test_sequence(self):
        self.stage("animatic")
        self.assertEqual(self.next(),"preview")
        self.stage("preview")
        self.assertEqual(self.next(),"compact")
        self.assertEqual(self.next(aspect="landscape"),"animatic")
        with self.assertRaises(ValueError):
            self.next("final")

    def test_changed_receipt_invalidates_descendants(self):
        file,sig=self.stage("animatic")
        self.stage("preview")
        release.approve(file,sig,"second fixture")
        self.assertEqual(self.next(),"preview")

    def test_portable_audit(self):
        cp.dump(self.path/"frame_audit.json",dict(video="/temporary/path/pending.mp4",frames_checked=8))
        prod.portable_audit(self.path)
        self.assertEqual(json.loads((self.path/"frame_audit.json").read_text()),
                         dict(video="film.mp4",frames_checked=8))

    def test_damaged_audit_restarts_review(self):
        file,_=self.stage("animatic")
        (file.parent/"frame_audit.json").write_text("{}")
        self.assertEqual(self.next(),"animatic")

    def test_damaged_caption_restarts_review(self):
        file,_=self.stage("animatic")
        (file.parent/"dialogue.srt").write_text("changed")
        self.assertEqual(self.next(),"animatic")

    def test_tampered_video(self):
        file,sig=self.stage("animatic")
        file.write_bytes(b"damaged")
        self.assertIsNone(prod.verified(file,sig))

    def test_receipt_bound_to_profile(self):
        self.assertNotEqual(prod.signature(self.rev,"square","adaptive-270",[]),
                            prod.signature(self.rev,"square","animatic",[]))

