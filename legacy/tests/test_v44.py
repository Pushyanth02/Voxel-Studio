import json
import math
from pathlib import Path
import random
import subprocess
import tempfile
import unittest

import numpy as np
from pipeline import assets, canine, continuity, jobs, performance
from pipeline.timeline import Project, read
from tools.check_canine import measure
from tools.vox_import import greedy_runs_x


class Worlds(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)
        self.script = dict(id="cuts", title="Rooms", version=2, initial={}, set="custom",
                           objects={"guide":dict(type="actor", rig="nico", pos=[1,0,0]),
                                    "pup":dict(type="dog")}, shots=[])
        self.box = dict(type="box", pos=[0,.1,1], size=[.2,.2,.2], color="#158283")
        self.rooms = dict(rooms=dict(shop=dict(set="home", objects=dict(gift=self.box)),
                                     hall=dict(set="guild", objects=dict(mat=dict(self.box)))),
                          costumes=dict(coat=dict(shirt="#de3800"), express=dict(collar="#FFBF49")))
        for i in range(11):
            self.script["shots"].append(dict(id="cut"+str(i), end=(i+1)*.25,
                room="hall" if i%2 else "shop", requires={}, effects={}, cause="A", action="B",
                reaction="C", changes={}, camera=[[u,0,1,3,0,.5,0,1.5,0] for u in [0,1]]))
        self.shots = self.script["shots"]

    def compile(self, fps=12):
        for key, data in [("world",self.rooms),("project",self.script)]:
            (self.path/(key+".json")).write_text(json.dumps(data))
        return Project(self.path, fps)

    def test_ten_cuts_seek_and_revisit(self):
        self.shots[0]["changes"] = dict(gift=dict(pos=[.7,.1,1],rot=[0,.6,0]))
        self.shots[4]["changes"] = dict(guide=dict(costume="coat", damage=.8),pup=dict(visible=False))
        self.shots[6]["hide"] = ["gift"]
        self.shots[8]["changes"] = dict(pup=dict(visible=True))
        p = self.compile()
        packets = {s[0]:p.packet(s) for s in reversed(p.shots)}
        self.assertEqual(len(packets), 11)
        self.assertEqual(len({p.world["cut"+str(i)]["layout"] for i in range(0,11,2)}),1)
        self.assertNotEqual(p.world["cut0"]["layout"],p.world["cut1"]["layout"])
        for i, shot in enumerate(p.shots):
            t = shot[1]/12
            self.assertEqual(p.packet(shot),packets[shot[0]])
            self.assertEqual(p.get("pup","visible",t,1),int(i<4 or i>=8))
            self.assertEqual(p.get("guide","damage",t),.8 if i>=4 else 0)
            self.assertEqual(p.get("gift","visible",t,1),int(i%2==0 and i!=6))
            self.assertEqual(p.get("gift","pos",t),[.7,.1,1])
            self.assertEqual(p.get("gift","rot",t),[0,.6,0])
            self.assertEqual(p.scenes[shot[0]],2 if i%2 else 3)
        self.assertIn(b"14563328",packets["cut10"])
        self.assertNotIn(b"14563328",packets["cut0"])
        self.assertEqual(len(jobs.plan(p,jobs.build(),270)),11)

    def test_packet_invalidation(self):
        p = self.compile()
        self.shots[6]["changes"] = dict(gift=dict(pos=[.5,.1,1]))
        q = self.compile()
        changed = [i for i,(a,b) in enumerate(zip(p.shots,q.shots)) if p.packet(a)!=q.packet(b)]
        self.assertEqual(changed,[6,8,10])

    def test_transfer_release_and_room(self):
        self.shots[0]["changes"] = dict(gift=dict(owner=["pup","mouth"]))
        self.shots[1]["changes"] = dict(gift=dict(owner=["guide","right"]))
        self.shots[3]["changes"] = dict(gift=dict(owner=None,pos=[.2,.1,1]))
        p = self.compile(30)
        t = p.shots[1][1]/30
        np.testing.assert_allclose(p.get("gift","pos",t-1e-5), canine.mouth(p,"pup",t-1e-5))
        np.testing.assert_allclose(p.get("gift","pos",t),performance.socket(p,"guide","right",t))
        self.assertEqual(performance.grip(p,"guide","right",t)[0],1)
        self.assertEqual(performance.grip(p,"guide","right",1)[0],0)
        self.assertEqual(p.get("gift","pos",1),[.2,.1,1])
        self.assertIn("gift",p.hidden["cut4"])
        self.assertNotIn("gift",p.hidden["cut5"])

    def test_owner_mask_and_static_release(self):
        self.shots[0]["changes"] = dict(gift=dict(owner=["pup","mouth"]))
        self.shots[1]["hide"] = ["pup"]
        self.shots[2]["changes"] = dict(gift=dict(owner=None,pos=[0,.1,0]))
        p = self.compile()
        self.assertIn("gift",p.hidden["cut1"])
        self.assertFalse(p.packet(p.shots[0]).startswith(b"-4"))
        self.assertTrue(p.packet(p.shots[2]).startswith(b"-4"))

    def test_reject_bad_controls(self):
        for changes in [dict(ghost=dict(visible=False)),dict(guide=dict(damage=-.1)),
                        dict(gift=dict(room="nowhere")),dict(gift=dict(visible=0)),
                        dict(pup=dict(costume="coat")),dict(gift=dict(pos=[0,0])),
                        dict(gift=dict(owner=["pup","right"])),dict(gift=dict(owner=None)),
                        dict(gift=dict(owner=["guide","left"],pos=[0,0,0])),
                        dict(gift=dict(owner=["pup","mouth"]),mat=dict(owner=["pup","mouth"]))]:
            self.shots[0]["changes"] = changes
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.compile()

    def test_unknown_room_and_duplicate(self):
        self.shots[0]["room"]="lost"
        with self.assertRaisesRegex(ValueError,"unknown room"):
            self.compile()
        self.rooms["rooms"]["hall"]["objects"]["gift"]=self.box
        with self.assertRaisesRegex(ValueError,"duplicate world"):
            self.compile()

    def test_no_release_without_placement(self):
        self.shots[0]["changes"] = dict(gift=dict(owner=["pup","mouth"]))
        self.shots[2]["changes"] = dict(gift=dict(owner=None))
        with self.assertRaisesRegex(ValueError,"release needs"):
            self.compile()

    def test_rotated_clearance(self):
        self.box.update(size=[2,.1,.1],rot=[0,0,math.pi/2])
        self.shots[0]["changes"] = dict(gift=dict(owner=["pup","mouth"]))
        with self.assertRaisesRegex(ValueError,"below floor"):
            self.compile()

    def test_obstacle_intersection_and_hidden_room(self):
        self.shots[0]["changes"] = dict(gift=dict(owner=["pup","mouth"]))
        self.rooms["obstacles"]=["mat"]
        self.rooms["rooms"]["hall"]["objects"]["mat"].update(pos=[0,.514,.695],rot=[0,.57,0])
        with self.assertRaisesRegex(ValueError,"cut1 gift intersects mat"):
            self.compile()
        self.shots[1]["changes"] = dict(mat=dict(visible=False))
        p = self.compile()
        self.assertNotIn("cut1.gift.obstacles",p.metrics)

    def test_wardrobe_lock_and_reset(self):
        self.shots[1]["changes"] = dict(pup=dict(costume="express"))
        self.shots[3]["changes"] = dict(pup=dict(costume=None))
        p = self.compile()
        continuity.lock(p)
        self.assertIn(b"16760649",p.packet(p.shots[2]))
        self.assertNotIn(b"16760649",p.packet(p.shots[3]))
        self.rooms["costumes"]["express"]["collar"]="#123456"
        with self.assertRaisesRegex(ValueError,"identity lock"):
            self.compile()

    def test_reject_hinge_or_track_binding(self):
        self.shots[0]["changes"]=dict(gift=dict(owner=["pup","mouth"]))
        self.script["hinges"]={"gift":[0,.1,0]}
        with self.assertRaisesRegex(ValueError,"conflicting prop"):
            self.compile()
        del self.script["hinges"]
        self.box["pos"]=[[0,0,0,0],[1,0,0,1]]
        with self.assertRaisesRegex(ValueError,"conflicting prop"):
            self.compile()

    def test_bad_dog_path_and_layer(self):
        dog = self.script["objects"]["pup"]
        for fields in [dict(gait="fly"),dict(pos=[[0,0,0,0],[1,1,0,0]]),
                       dict(rot=[.2,0,0]),dict(blink=2),dict(scale=0)]:
            self.script["objects"]["pup"]={**dog,**fields}
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                p=self.compile()
                p.packet(p.shots[0])

    def test_rotated_scaled_mouth(self):
        self.script["objects"].pop("guide")
        self.script["objects"]["pup"].update(rot=[0,math.pi/2,0],scale=1.3,
            pos=[[0,0,0,0],[2.75,2,0,0]], yaw=.3,pitch=-.23,tilt=.34)
        p=self.compile()
        raw=subprocess.check_output([jobs.build(),"320","joints","180"],input=p.packet(p.shots[2]))
        for i,line in enumerate(raw.splitlines()):
            row=np.fromstring(line,sep=" ")
            np.testing.assert_allclose(row[2:5],canine.mouth(p,"pup",(6+i)/12),atol=1e-6)


class Library(unittest.TestCase):
    def test_packing_exact(self):
        rng=random.Random(321)
        points={(x,y,z,rng.randrange(1,4)) for x in range(13) for y in range(11)
                for z in range(9) if rng.random()>.1}
        boxes=assets.cuboids(greedy_runs_x(points))
        result=[(x,y,z,k) for a,b,c,d,e,f,k in boxes
                for x in range(a,d) for y in range(b,e) for z in range(c,f)]
        self.assertEqual(len(result),len(points))
        self.assertEqual(set(result),points)

    def test_invalid_params(self):
        cfg=read(jobs.ROOT/"projects/fetch/assets.json")
        templates=cfg["templates"]
        for extra in [dict(params=dict(depth="bad")),dict(params=dict(typo=3)),
                      dict(file="x.vox"),dict(recipe={}),dict(params=dict(tie={})),dict(template="gone")]:
            with self.assertRaises(ValueError):
                assets.instantiate({**cfg["models"]["gift"],**extra},templates)

    def test_both_native_gaits_and_asset_reuse(self):
        p,q=(Project(jobs.ROOT/"projects"/n,30) for n in ("fetch","return"))
        self.assertEqual(p.catalog,q.catalog)
        self.assertEqual(p.models,q.models)
        self.assertEqual(p.world["dash"]["layout"],q.world["notice"]["layout"])
        self.assertEqual(len(p.models["gift"]),7)
        for film,count in [(p,108),(q,53)]:
            result=measure(film)
            self.assertEqual(result["carried_frames"],count)
            self.assertGreater(result["minimum_clearance"],.24)
            self.assertGreater(result["stance_intervals"],15)
