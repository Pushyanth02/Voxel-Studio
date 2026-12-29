"""Lighting, interior placement, dynamic sets, material solvers and blinded review."""
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from pipeline import comparison, jobs, scout
from pipeline.timeline import Project,read


class Environment(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.worker=jobs.build()

    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.shot=dict(id="one",end=2,requires={},effects={},cause="A",action="B",reaction="C",
                       camera=[[u,0,1,3,0,.5,0,2.2,0] for u in [0,1]])
        self.box=dict(type="box",pos=[0,.5,0],size=[.8,1,.7],color="#c3874d")
        self.data=dict(version=2,id="studio",seed=412,title="Tests",set="custom",
                       initial={},objects={"block":self.box},shots=[self.shot])
        self.objects=self.data["objects"]

    def put(self,name,data):
        (self.root/name).write_text(json.dumps(data))

    def compile(self):
        self.put("project.json",self.data)
        return Project(self.root,12)

    def native(self,data,mode="geometry",ok=True):
        proc=subprocess.run([self.worker,"108",mode,"108"],input=data,capture_output=True)
        if not ok:
            self.assertNotEqual(proc.returncode,0)
            return
        self.assertEqual(proc.returncode,0,proc.stderr)
        if mode=="geometry":
            return np.loadtxt(io.BytesIO(proc.stdout),ndmin=2)
        return proc.stdout

    def geometry(self):
        p=self.compile()
        return self.native(p.packet(p.shots[0]))

    def test_marker_key_and_short_arc(self):
        base=dict(key=["#FFFFFF",1],fill=["#aaaaaa",.5],rim=["#1133aa",1],
                  fog="#3a2277",sky="#3388aa",haze=.1)
        self.data.update(lightPresets=dict(east=dict(base,sun=[170,35]),west=dict(base,sun=[-170,35])),
                         lighting=dict(keys=[[0,"east"],["@flash","west"]],motes=0),
                         beats=[dict(id="flash",at=1,sound=dict(type="magic"))])
        p=self.compile()
        rig=p.lighting["one"]
        self.assertAlmostEqual(rig.sample(.5)[0],0)
        self.assertLess(rig.sample(.5)[2],-.8)
        self.assertEqual(rig.sample(1),rig.sample(2))
        self.assertEqual(rig.sample(0)[-1],0)

    def test_legacy_override_and_isolated_cache(self):
        self.data["shots"]=[dict(self.shot,end=1),dict(self.shot,id="two",lighting="legacy")]
        self.data["lighting"]="dusk"
        p=self.compile()
        self.data["lighting"]="day"
        q=self.compile()
        self.assertNotEqual(p.packet(p.shots[0]),q.packet(q.shots[0]))
        self.assertEqual(p.packet(p.shots[1]),q.packet(q.shots[1]))
        self.assertNotIn(b"-6 ",p.packet(p.shots[1]))

    def test_scout_tracks_lighting_look_and_shutter(self):
        self.shot.update(shutter=dict(samples=3),look="lantern",lighting=dict(keys=[[0,"day"],[2,"dusk"]]))
        p=self.compile()
        packet=p.packet(p.shots[0],720)
        self.assertEqual(packet.count(b"-6 "),72)
        scene=scout.Scene(p,p.shots[0],packet)
        self.assertEqual(scene.packet([4,9],render=True).count(b"-6 "),2)
        self.assertEqual(len(scout.trace(scene,self.worker,[4,9])),2)
        a=self.native(scene.packet([4,9],render=True),"render")
        b=self.native(scene.packet([9],render=True),"render")
        self.assertEqual(a[len(b):],b)
        self.assertNotEqual(a[:len(b)],b)

    def test_key_fill_rim_change_render(self):
        base=dict(key=["#ffe8a2",1],fill=["#93b4fa",.4],rim=["#5c55ba",1],
                  sun=[25,37],sky="#354568",fog="#594733",haze=.16)
        self.data["lighting"]="local"
        pixels=[]
        self.box["rot"]=[0,.45,0]
        for k in (None,"key","fill","rim"):
            rig=base.copy()
            if k:
                rig[k]=["#FFFFFF",0]
            self.data["lightPresets"]={"local":rig}
            p=self.compile()
            scene=scout.Scene(p,p.shots[0],p.packet(p.shots[0]))
            pixels.append(self.native(scene.packet([0],render=True),"render"))
        self.assertEqual(len(set(pixels)),4)

    def test_invalid_lighting(self):
        for rig in ("unknown",dict(keys=[]),dict(keys=[[1,"day"],[0,"dusk"]]),
                    dict(keys=[[0,"day"]],motes=2),dict(keys=[[0,"hearth"]],typo=1)):
            self.data["lighting"]=rig
            with self.subTest(rig=rig),self.assertRaises(ValueError):
                self.compile()

    def test_mote_control(self):
        self.data["set"]="home"
        self.data["lighting"]=dict(keys=[[0,"day"]],motes=0)
        base=self.geometry()
        self.data["lighting"]["motes"]=1
        rich=self.geometry()
        self.assertGreater(len(rich),len(base)+24*100)

    def test_room_module_and_rotation(self):
        self.put("world.json",dict(interiors=dict(bar=dict(cup=dict(self.box,pos=[1,2,3]))),
            rooms=dict(inn=dict(set="home",modules=[dict(id="left",interior="bar",at=[2,0,1],turn=1),
                                                     dict(id="right",interior="bar")]))))
        self.shot["room"]="inn"
        p=self.compile()
        self.assertEqual(p.get("left_cup","pos",0),[5,2,0])
        self.assertAlmostEqual(p.get("left_cup","rot",0)[1],np.pi/2)
        self.assertEqual(p.get("right_cup","pos",0),[1,2,3])
        self.assertEqual(p.home["right_cup"],"inn")

    def test_bad_modules(self):
        self.shot["room"]="hall"
        good=dict(id="n",interior="bar")
        for mods in [[good,good],[dict(good,turn=5)],[dict(good,interior="missing")]]:
            self.put("world.json",dict(interiors=dict(bar=dict(shelf=self.box)),
                                       rooms=dict(hall=dict(set="home",modules=mods))))
            with self.assertRaises(ValueError):
                self.compile()

    def test_water_surface_ripple_and_bottom(self):
        self.objects.clear()
        self.objects["water"]=dict(type="water",size=[3,.3,4],amplitude=.07,grid=[6,8],speed=0)
        still=self.geometry()
        self.objects["water"]["at"]=.5
        rippled=self.geometry()
        self.assertEqual(len(still),24*48)
        self.assertTrue((still[:,1]==5).all())
        np.testing.assert_allclose(rippled[:,3]-rippled[:,6]/2,-.3,atol=1e-6)
        np.testing.assert_array_equal(still[:6*48],rippled[:6*48])
        self.assertGreater(abs(rippled[:,3]-still[:,3]).max(),.003)

    def test_water_bounds(self):
        for grid,amp in [([64,64],.01),([8,0],.01),([8,4],.15),([3.1,5],.01)]:
            self.objects["w"]=dict(type="water",size=[1,.2,1],amplitude=amp,grid=grid)
            with self.assertRaises(ValueError):
                p=self.compile()
                p.packet(p.shots[0])

    def test_zones_seed_and_time(self):
        for style in ("rain","walkers","drift"):
            self.objects.clear()
            self.objects["bg"]=dict(type="activity",size=[6,1.4,2],style=style,count=6)
            a=self.geometry()
            np.testing.assert_array_equal(a,self.geometry())
            self.data["seed"]+=1
            self.assertFalse(np.array_equal(a,self.geometry()))
            self.assertFalse(np.array_equal(a[a[:,0]==0,2:],a[a[:,0]==6,2:]))

    def test_zero_density_and_caps(self):
        self.objects["dust"]=dict(type="activity",size=[2,2,2],density=0,count=200)
        self.assertEqual(len(self.geometry()),24)
        self.objects["more"]=dict(self.objects["dust"])
        self.objects["again"]=dict(self.objects["dust"])
        with self.assertRaisesRegex(ValueError,"budget"):
            self.compile()
        self.shot["hide"]=["again"]
        self.assertEqual(self.compile().environment["one"]["particles"],400)

    def test_bad_zone_parameters(self):
        for delta in [dict(count=0),dict(style="crowds"),dict(style="walkers",count=17),
                      dict(density=1.3),dict(speed=-1),dict(count=1.5)]:
            self.objects["zone"]=dict(type="activity",size=[2,2,2],**delta)
            with self.assertRaises(ValueError):
                p=self.compile()
                p.packet(p.shots[0])

    def fracture(self,material):
        self.put("assets.json",dict(models=dict(test=dict(unit=.1,recipe=dict(
            op="box",size=[12,1,1],color="#cc914a")))))
        self.objects["block"]=dict(type="volume",model="test",pos=[0,.5,0],material=material,
                                   fracture="hit",floor=.1,impulse=1)
        self.objects["tool"]=dict(self.box,pos=[0,.6,0],size=[.01,.01,.01])
        self.data["beats"]=[dict(id="hit",at=.5,sound=dict(type="impact"),contact=dict(
            target="block",tool="tool",tip=[0,0,0],surface=[0,.1,0]))]
        return self.geometry()

    def test_material_fragment_shape_and_rest(self):
        for name,n,mat in [("auto",12,None),("stone",6,0),("wood",3,2),("metal",4,1)]:
            data=self.fracture(name)
            # The static contact tool precedes the dynamic volume on every frame.
            self.assertEqual(len(data[data[:,0]==6]),2)
            parts=data[data[:,0]==7][1:]
            self.assertEqual(len(parts),n)
            self.assertAlmostEqual(parts[:,5].sum(),1.2,places=5)
            if mat is not None:
                self.assertTrue((parts[:,1]==mat).all())
            end=data[data[:,0]==23][1:]
            np.testing.assert_allclose(end[:,3]-end[:,6]/2,.1,atol=1e-6)
            np.testing.assert_allclose(end[:,2:],data[data[:,0]==22][1:,2:])

    def test_volume_rejects_bad_material_and_missing_contact(self):
        with self.assertRaisesRegex(ValueError,"unknown volume material"):
            self.fracture("ice")
        self.data["beats"]=[]
        with self.assertRaisesRegex(ValueError,"fracture beat"):
            self.compile()

    def test_static_material(self):
        self.fracture("metal")
        self.data["beats"]=[]
        self.objects["block"].pop("fracture")
        p=self.compile()
        native=p.packet(p.shots[0])
        self.assertIn(b"-2 1 ",native)
        self.assertEqual(self.native(native)[0,1],1)

    def test_native_rejects_bad_grid(self):
        self.objects.clear()
        self.objects["water"]=dict(type="water",grid=[16,12],size=[5,.5,5])
        p=self.compile()
        data=p.packet(p.shots[0]).replace(b" 16 12 ",b" 64 64 ")
        self.native(data,ok=False)

    def test_reference_packet(self):
        self.data["lighting"]="day"
        self.objects["lake"]=dict(type="water",pos=[1,0,0],size=[5,.25,5])
        self.objects["rain"]=dict(type="activity",style="rain",size=[2,2,1])
        p=self.compile()
        ref=p.packet(p.shots[0],legacy_environment=True)
        self.assertNotIn(b"-6 ",ref)
        data=self.native(ref)
        self.assertEqual(len(data),48)
        self.assertAlmostEqual(data[1,3]+data[1,6]/2,0)

    def test_demo_projects(self):
        for project in ("lanterns","workshop"):
            p=Project(jobs.ROOT/"projects"/project,30)
            jobs.plan(p,self.worker,720)
            self.assertFalse(p.flags,p.flags)
            self.assertTrue(p.environment)
            if project=="workshop":
                self.assertEqual(len(p.visual["bench"]["impacts"]),3)


class Review(unittest.TestCase):
    def setUp(self):
        self.key=dict(schema="voxel.key.v1",run="a",pairs=[dict(candidate="A"),dict(candidate="B")])
        self.vote=dict(schema="voxel.vote.v1",run="a",ballot="fixture",
                       answers=[dict(prefer=s,faces="both",caption="both") for s in ("A","B")])

    def test_no_votes(self):
        self.assertIsNone(comparison.score(self.key,[])["meets_target"])

    def test_scoring(self):
        result=comparison.score(self.key,[self.vote])
        self.assertEqual(result["preference"],1)
        self.assertTrue(result["meets_target"])
        self.vote["answers"][0]["caption"]="B"
        self.assertFalse(comparison.score(self.key,[self.vote])["meets_target"])
        self.vote["answers"][1]["prefer"]="tie"
        self.assertEqual(comparison.score(self.key,[self.vote])["preference"],.5)

    def test_duplicate_wrong_and_incomplete(self):
        for votes in [[self.vote,self.vote],[dict(self.vote,run="b")],[dict(self.vote,answers=[])]]:
            with self.assertRaises(ValueError):
                comparison.score(self.key,votes)

    def test_anonymous_page_and_separate_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)
            (path/"tools").mkdir()
            (path/"tools/comparison.html").write_bytes((jobs.ROOT/"tools/comparison.html").read_bytes())
            p=Project(jobs.ROOT/"projects/lanterns",30)
            worker=jobs.build()
            with patch.object(jobs,"ROOT",path):
                report,(page,key)=comparison.write(p,worker,"fixture",only="wish")
                self.assertEqual(report["pairs"],3)
                self.assertNotIn('"candidate"',page.read_text())
                self.assertEqual(read(key)["run"],report["run"])
                self.assertEqual(len(set(i["candidate"] for i in read(key)["pairs"])),2)
