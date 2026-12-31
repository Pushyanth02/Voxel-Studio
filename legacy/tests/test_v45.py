"""End-to-end coverage for portable entry points, temporal checks and proposals."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import agent
from pipeline import cameras, jobs, scout
from pipeline.timeline import Project, read
from tools.check_direction import run


class CameraTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.worker = jobs.build()

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.data = dict(id="screen",title="A test",version=2,initial={},set="custom",
                         aspect="landscape",objects=dict(lead=dict(type="actor",rig="nico",pos=[0,0,0])),
                         shots=[dict(id="one",end=1,requires={},effects={},action="Watch",
                         cause="A",reaction="B",review={"hero":"lead"},direct=dict(
                         path=[[u,0,0,3,1.56,0,0,1.15,.1] for u in (0,1)]))])
        self.shot = self.data["shots"][0]
        self.panel = dict(type="box",size=[.62,.65,.1],color="#e6ca25",pos=[0,1.3,1.31])

    def compile(self,fps=12):
        (self.root/"project.json").write_text(json.dumps(self.data))
        return Project(self.root,fps)

    def inspect(self,p):
        return cameras.analyse(p,self.worker,alternatives=False)[0]["shots"][0]

    def test_fifty_labels(self):
        result=run()
        self.assertTrue(result["passed"],result)
        self.assertEqual(result["frames"],600)
        self.assertFalse(result["missed_blocks"])

    def test_transient_occlusion_exact_boundary(self):
        self.data["objects"]["panel"]=dict(self.panel,visible=[[0,0],[.4,0],[.5,1],[.58,0],[1,0]])
        row=self.inspect(self.compile())
        self.assertEqual(row["issues"],[dict(code="occluded",subject="lead",first=6,last=6,count=1)])

    def test_shutter_samples_and_punch(self):
        self.shot.update(shutter=dict(samples=4,degrees=270),punch=dict(at=.25,zoom=1.3))
        p=self.compile()
        sh=p.shots[0]
        scene=scout.Scene(p,sh,p.packet(sh,720))
        self.assertEqual(len(scene.rows),12)
        self.assertLess(scene.camera(6)[6],scene.camera(0)[6])
        rows=scout.trace(scene,self.worker,list(scene.rows))
        self.assertEqual(len(rows),12)
        self.assertEqual(scene.packet([6]),scout.Scene(p,sh,p.packet(sh,270)).packet([6]))

    def test_angles_replay_and_source_integrity(self):
        self.data["objects"]["panel"]=self.panel
        p=self.compile()
        before=agent.fingerprint(self.root)
        packet=p.packet(p.shots[0])
        report,_=cameras.analyse(p,self.worker)
        row=report["shots"][0]
        self.assertEqual(len(row["options"]),3)
        self.assertIn("occluded",[i["code"] for i in row["issues"]])
        self.assertTrue(row["suggestion"])
        self.assertEqual(p.packet(p.shots[0]),packet)
        self.assertEqual(before,agent.fingerprint(self.root))
        self.shot["direct"]=row["options"][0]["direct"]
        improved=self.inspect(self.compile())
        self.assertEqual(improved["issues"],[])
        self.assertEqual(improved["eye_uv"],row["options"][0]["eye_uv"])

    def test_insert_and_hidden(self):
        self.shot.update(hide=["lead"])
        p=self.compile()
        row=cameras.analyse(p,self.worker)[0]["shots"][0]
        self.assertEqual(row["issues"][0]["code"],"hidden")
        self.assertEqual(row["options"],[])
        self.shot.update(review=dict(insert=True))
        self.assertEqual(self.inspect(self.compile())["issues"],[])

    def test_impact_trace_and_depth(self):
        self.data["objects"]["panel"]=self.panel
        p=self.compile()
        p.impacts[3]=[("hit",[0,1.2,.34]),("miss",[8,1.3,0])]
        row=self.inspect(p)
        self.assertEqual([m["issue"] for m in row["impacts"]],["impact_blocked","impact_cropped"])

    def test_existing_impact_kinds(self):
        for name in ("duel","catch"):
            p=Project(jobs.ROOT/"projects"/name,30)
            jobs.plan(p,self.worker,270)
            self.assertEqual(len([m for s in p.visual.values() for m in s["impacts"]]),1)

    def test_subtitle_reservation(self):
        for pt in self.shot["direct"]["path"]:
            pt[7]=1.68
        self.assertIn("subtitle_zone",[r["code"] for r in self.inspect(self.compile())["issues"]])
        self.shot["review"]["subtitles"]=False
        self.assertEqual(self.inspect(self.compile())["issues"],[])

    def test_screen_order(self):
        self.data["objects"]["friend"]=dict(type="actor",rig="archer",pos=[.68,0,0])
        self.shot["review"]["partner"]="friend"
        p=self.compile()
        scene,rows,row=scout.inspect(p,p.shots[0],self.shot,self.worker,p.packet(p.shots[0]))
        wrong=scout.evaluate(p,self.shot,rows,row["subjects"],row["order"][::-1])
        self.assertIn("axis_crossing",[r["code"] for r in wrong["issues"]])

    def test_three_aspects(self):
        for aspect in ("portrait","square","landscape"):
            self.data["aspect"]=aspect
            p=self.compile()
            row=cameras.analyse(p,self.worker)[0]["shots"][0]
            self.assertEqual(row["issues"],[])
            self.assertFalse(row["options"][0]["issues"])

    def test_guard_rejects_occlusion(self):
        self.shot.update(protectFaces=["lead"])
        self.data["objects"]["panel"]=self.panel
        p=self.compile()
        with self.assertRaisesRegex(ValueError,"occluded"):
            jobs.plan(p,self.worker,270)
        self.assertTrue(cameras.analyse(p,self.worker)[0]["shots"][0]["suggestion"])

    def test_look_cache_and_corruption(self):
        p=self.compile()
        with patch.object(jobs,"ROOT",self.root):
            a=self.inspect(p)
            b=self.inspect(p)
            self.assertEqual((a["cache_hits"],b["cache_hits"]),(0,1))
            next(self.root.rglob("*.bin")).write_bytes(b"stale")
            self.assertEqual(self.inspect(p)["cache_hits"],0)
            self.data["objects"]["panel"]=self.panel
            self.assertEqual(self.inspect(self.compile())["cache_hits"],0)

    def test_bad_config(self):
        for c in [{"hero":"missing"},{"hero":"lead","side":"up"},{"hero":"lead","partner":"lead"},
                  {"insert":False},{"hero":"lead","subtitles":1},{"hero":"lead","typo":1}]:
            self.shot["review"]=c
            with self.subTest(c=c),self.assertRaises(ValueError):
                self.compile()

    def test_reaction_timing_and_explicit_override(self):
        self.data.update(beats=[dict(id="ping",at=.1,sound=dict(type="bell"))],
                         reactions=[dict(actor="lead",pose="deadpan",at="@ping",delay=.2,blend=.1,hold=.3)])
        self.data["objects"]["lead"]["tilt"]=.21
        p=self.compile()
        self.assertEqual(p.get("lead","closed",.27),0)
        self.assertAlmostEqual(p.get("lead","closed",.45),.32)
        self.assertAlmostEqual(p.get("lead","closed",.68),.32)
        self.assertEqual(p.get("lead","closed",.9),0)
        self.assertEqual(p.get("lead","tilt",.52),.21)
        self.data["reactions"]*=2
        with self.assertRaisesRegex(ValueError,"overlapping"):
            self.compile()

    def test_visits(self):
        self.data["shots"]=[dict(self.shot,id=f"s{i}",room=r,end=i+1) for i,r in enumerate(["a","b","a"])]
        self.data["shots"][1]["changes"]={"lead":{"damage":.8}}
        (self.root/"world.json").write_text(json.dumps(dict(rooms=dict(a=dict(set="home"),b=dict(set="guild")))))
        p=self.compile()
        self.assertTrue(p.visits["s2"]["same_layout"])
        self.assertEqual(p.visits["s2"]["changes"],["lead"])

    def test_escape_offline_board(self):
        self.data["title"]="</script><script>example</script>"
        p=self.compile()
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            (base/"tools").mkdir()
            (base/"tools/scout.html").write_bytes((jobs.ROOT/"tools/scout.html").read_bytes())
            with patch.object(jobs,"ROOT",base):
                r,files=cameras.write(p,self.worker,boards=True,alternatives=False)
                self.assertNotIn(self.data["title"],files[1].read_text())
                self.assertEqual(read(files[0]),r)


class Agents(unittest.TestCase):
    def cli(self,*args,status=0):
        with tempfile.TemporaryDirectory(prefix="other workspace ") as cwd:
            proc=subprocess.run([sys.executable,str(jobs.ROOT/"agent.py"),*args],
                                cwd=cwd,capture_output=True,text=True)
        self.assertEqual(proc.returncode,status,proc.stdout+proc.stderr)
        self.assertEqual(len(proc.stdout.splitlines()),1)
        result=json.loads(proc.stdout)
        self.assertEqual(result["schema"],"voxel.agent.v1")
        return result

    def test_external_workspace_and_stale_guard(self):
        r=self.cli("inspect","-p","encore")
        self.assertEqual(len(r["source_sha256"]),64)
        self.assertEqual(self.cli("plan","-p","encore","--expect","0"*64,status=4)["state"],"stale_source")
        check=self.cli("validate","-p","encore","--shot","suspend","--expect",r["source_sha256"])
        self.assertEqual(check["result"]["shots"],1)

    def test_json_failures_and_no_approvals(self):
        for args in [("inspect","-p","../starter"),("approve","-p","starter"),
                     ("init",),("status","-p","absent123"),("run","-p","starter","--profile","final")]:
            self.assertFalse(self.cli(*args,status=2)["ok"])

    def test_lock(self):
        with agent.exclusive("starter"):
            self.assertIn("another agent",self.cli("inspect","-p","starter",status=2)["error"])

    def test_strict_scout(self):
        result=self.cli("scout","-p","relay","--shot","cross","--check-only","--strict",status=3)
        self.assertEqual(result["state"],"findings")
        self.assertEqual(result["issues"][0]["code"],"cropped")
        self.assertTrue(all(not Path(x).is_absolute() for x in result["artifacts"]))

    def test_hash_excludes_generated(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            h=agent.fingerprint(p)
            (p/"generated").mkdir()
            (p/"generated"/"x").write_bytes(b"file")
            self.assertEqual(agent.fingerprint(p),h)
            (p/"world.json").write_bytes(b"{}")
            self.assertNotEqual(agent.fingerprint(p),h)
