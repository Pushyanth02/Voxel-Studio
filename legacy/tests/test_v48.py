"""Render scheduling, seek parity, draft separation and portable workspace contracts."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

import agent
from pipeline import jobs, resources, scout, workspace
from pipeline.timeline import Project


class FontCache(unittest.TestCase):
    def test_writes_in_workspace_only_for_caption_process(self):
        from pipeline import delivery
        with tempfile.TemporaryDirectory(prefix="agent Ω ") as folder, \
                patch.object(delivery,"ROOT",Path(folder)), \
                patch.dict(os.environ, XDG_CACHE_HOME="/read-only/cache"):
            env=delivery.caption_environment()
            cache=Path(env["XDG_CACHE_HOME"])
            self.assertTrue(cache.is_dir())
            self.assertTrue(cache.is_relative_to(Path(folder).resolve()))
            self.assertEqual(os.environ["XDG_CACHE_HOME"],"/read-only/cache")


class Resources(unittest.TestCase):
    def setUp(self):
        self.p=SimpleNamespace(p={"aspect":"landscape"},profile={
            k:dict(temporal_samples=1,peak_boxes=2000,packet_bytes=1000) for k in "abcd"})
        self.rows=[(k,False) for k in "abcd"]

    def test_cgroup_and_affinity(self):
        with tempfile.TemporaryDirectory() as d, patch.object(resources,"CGROUP",Path(d)):
            (Path(d)/"cpu.max").write_text("200000 100000")
            with patch("os.cpu_count",return_value=48),patch("os.sched_getaffinity",return_value=set(range(8)),create=True):
                self.assertEqual(resources.cpus(),2)
                (Path(d)/"cpu.max").write_text("max 100000")
                self.assertEqual(resources.cpus(),8)

    def test_memory_headroom(self):
        with tempfile.TemporaryDirectory() as d,patch.object(resources,"CGROUP",Path(d)):
            (Path(d)/"memory.max").write_text(str(128*resources.MIB))
            (Path(d)/"memory.current").write_text(str(64*resources.MIB))
            self.assertLessEqual(resources.memory(),48)

    def test_no_gpu_needed(self):
        with patch("os.path.exists",return_value=False):
            info=resources.devices()
            self.assertEqual(info["backend"],"cpu")
            self.assertFalse(info["gpu_backend"])

    def test_cpu_and_memory(self):
        with patch.object(resources,"memory",return_value=4096),patch.object(resources,"cpus",return_value=4):
            size=resources.worker_mb(self.p,720,"a")
            r=resources.schedule(self.p,self.rows,720,16,size*2)
            self.assertEqual((r["workers"],r["threads_per_worker"]),(2,2))
            self.assertEqual(resources.schedule(self.p,self.rows,720,1)["workers"],1)
            self.assertFalse(resources.schedule(self.p,self.rows,720,4,size-1)["fits"])

    def test_sampling_cost(self):
        cost=resources.worker_mb(self.p,720,"a")
        self.p.p["supersample"]=2
        sampled=resources.worker_mb(self.p,720,"a")
        self.assertGreater(sampled,cost)
        self.p.profile["a"]["temporal_samples"]=8
        self.assertGreater(resources.worker_mb(self.p,720,"a"),sampled)

    def test_cached_work_requires_no_native_slots(self):
        info=resources.schedule(self.p,[("a",True)],720,2,1)
        self.assertTrue(info["fits"])
        self.assertEqual(info["workers"],0)

    def test_nonpositive_limit(self):
        for cap in (0, -2, True):
            with self.assertRaises(ValueError):
                resources.schedule(self.p,self.rows,270,1,cap)

    def test_budget_selects_whole_shots(self):
        jobs_in=[("a",30,b""),("b",20,b""),("c",12,b"")]
        ready,left=workspace.choose(jobs_in,{"render":["a","c"]},12)
        self.assertEqual([x[0] for x in ready],["b","c"])
        self.assertEqual(left,[dict(shot="a",frames=30)])
        self.assertEqual(workspace.choose(jobs_in,{"render":[]},0),(jobs_in,[]))

    def test_package_integrity(self):
        with tempfile.TemporaryDirectory() as d,patch.object(agent,"ROOT",Path(d)):
            root=Path(d)
            self.assertEqual(agent.integrity()["state"],"unlisted")
            (root/"WORKSPACE.json").write_text(json.dumps(dict(files={"x":jobs.sha(b"data")})))
            self.assertEqual(agent.integrity()["changed"],["x"])
            (root/"x").write_bytes(b"data")
            self.assertEqual(agent.integrity()["state"],"intact")
            (root/"x").write_bytes(b"changed")
            self.assertEqual(agent.integrity()["state"],"changed")

    def test_simd_fallback(self):
        with patch.dict(os.environ,VOXEL_SIMD="0"):
            self.assertFalse(jobs.wide_available())

    def test_no_draft_master(self):
        with self.assertRaisesRegex(ValueError,"preview sizes"):
            jobs.encoding(self.p,None,720,True)


class Native(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.worker=jobs.build()

    def setUp(self):
        tmp=tempfile.TemporaryDirectory(prefix="local workspace ")
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.data=dict(id="test",version=2,initial={},title="Test",aspect="landscape",
                       set="home",objects={
                           "floor":dict(type="box",pos=[0,.05,0],size=[4,.1,4],color="#997730"),
                           "hero":dict(type="actor",rig="nico",pos=[[0,-.32,.1,0],[.5,.32,.1,0]])},
                       shots=[dict(id="move",end=.5,cause="A",action="B",reaction="C",
                                   effects={},requires={},camera=[[i,0,1.5,3,0,1,0,2.4,0] for i in (0,1)])])

    def scene(self,edge=270):
        (self.root/"project.json").write_text(json.dumps(self.data))
        p=Project(self.root,12)
        return p,p.packet(p.shots[0],edge)

    def render(self,data,mode="render",lanes=2,w=480,h=270):
        proc=subprocess.run([self.worker,str(w),mode,str(h)],input=data,capture_output=True,check=True,
                            env=dict(os.environ,VOXEL_CPU_THREADS=str(lanes),VOXEL_RENDER_STATS="1"))
        return proc.stdout,[json.loads(line) for line in proc.stderr.splitlines()]

    def test_shadow_and_seeks(self):
        p,data=self.scene()
        raw,diag=self.render(data)
        self.assertEqual([s["shadow_hit"] for s in diag],[0,1,1,1,1,1])
        scene=scout.Scene(p,p.shots[0],data)
        size=480*270*3
        for f in (1,4):
            single,_=self.render(scene.packet([f],render=True),lanes=1)
            self.assertEqual(single,raw[f*size:(f+1)*size])

    def test_light_change_invalidates_shadow(self):
        self.data["lighting"]={"keys":[[0,"day"],[.25,"dusk"]]}
        p,data=self.scene()
        raw,diag=self.render(data)
        self.assertEqual([d["shadow_hit"] for d in diag],[0,0,0,0,1,1])
        scene=scout.Scene(p,p.shots[0],data)
        other,_=self.render(scene.packet([5,3,1],render=True))
        size=480*270*3
        self.assertEqual(other,b"".join(raw[i*size:(i+1)*size] for i in (5,3,1)))

    def test_camera_target_dependency(self):
        self.data["shots"][0]["camera"][1][4]=.5
        _,diag=self.render(self.scene()[1])
        self.assertFalse(any(x["shadow_hit"] for x in diag))

    def test_set_switch_flushes_casters(self):
        _,data=self.scene()
        rows=data.splitlines()
        frames=[i for i,line in enumerate(rows) if not line.startswith(b"-")]
        for i in frames[2:4]:
            parts=rows[i].split()
            parts[2]=b"5"
            rows[i]=b" ".join(parts)
        _,diag=self.render(b"\n".join(rows)+b"\n")
        self.assertEqual([s["shadow_hit"] for s in diag],[0,1,0,1,0,1])

    def test_parallel_identity(self):
        _,data=self.scene()
        for mode in ("render","draft"):
            one=self.render(data,mode,1)[0]
            for threads in (2,4):
                self.assertEqual(one,self.render(data,mode,threads)[0])

    def test_draft_faces(self):
        _,data=self.scene()
        a=self.render(data)[0]
        b,diag=self.render(data,"draft")
        self.assertNotEqual(a,b)
        diff=np.abs(np.frombuffer(a,np.uint8).astype(int)-np.frombuffer(b,np.uint8)).reshape(-1,270,480,3)
        for frame,row in zip(diff,diag):
            self.assertEqual(len(row["regions"]),1)
            x,y,r,s=row["regions"][0]
            self.assertLessEqual(frame[y:s,x:r].max(),1)

    def test_partial_bands_portrait_and_square(self):
        _,data=self.scene()
        for w,h in [(270,480),(270,270),(96,98)]:
            single=self.render(data,"draft",1,w,h)[0]
            self.assertEqual(single,self.render(data,"draft",3,w,h)[0])

    def test_shutter_samples(self):
        self.data["shutter"]=dict(samples=2,degrees=90)
        _,data=self.scene(720)
        one,diag=self.render(data,"render",1)
        self.assertEqual(len(diag),12)
        self.assertEqual(len(one),6*480*270*3)
        self.assertEqual(one,self.render(data,"render",2)[0])

    def test_separate_cache_and_resume(self):
        p,_=self.scene()
        with patch.object(jobs,"ROOT",self.root):
            packets=jobs.plan(p,self.worker,90)
            first=jobs.render(p,self.worker,packets,90,2,6,draft=True)
            self.assertEqual(jobs.estimate(p,self.worker,packets,90)["uncached_frames"],6)
            second=jobs.render(p,self.worker,packets,90,2,0,1,draft=True)
            self.assertTrue(second[0]["cached"])
            self.assertEqual(first[0]["key"],second[0]["key"])
            with self.assertRaisesRegex(ValueError,"memory-mb"):
                jobs.render(p,self.worker,packets,90,2,6,1)

    def test_draft_memory_advice(self):
        p,_=self.scene()
        with patch.object(jobs,"ROOT",self.root):
            packets=jobs.plan(p,self.worker,90)
            opt=SimpleNamespace(budget=6,action="draft",workers=8,memory_mb=1,strict=True)
            result,files,issues,step=workspace.process(p,self.worker,packets,90,"digest",opt)
            self.assertEqual(step,"adjust_resources")
            self.assertEqual(issues[0]["code"],"worker_memory")
            self.assertFalse(files)

    def test_no_progress_response(self):
        p,_=self.scene()
        with patch.object(jobs,"ROOT",self.root):
            packets=jobs.plan(p,self.worker,90)
            opt=SimpleNamespace(budget=0,action="cache",workers=2,memory_mb=256,strict=False)
            result,files,_,step=workspace.process(p,self.worker,packets,90,"digest",opt)
            self.assertEqual(step,"increase_budget")
            self.assertEqual(result["minimum_next_budget"],6)
            self.assertEqual(files,[])
