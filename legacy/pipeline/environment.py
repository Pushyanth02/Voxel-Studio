"""4.6 environment controls. Resolve time in seconds and geometry in scene units."""
from bisect import bisect_right
import math
from .timeline import color, label, need
from .assets import seed

MATERIALS = ("auto","wood","stone","metal")
ZONES = ("drift","rain","walkers")
PRESETS = {
    "day": dict(sun=[-38,52], key=["#fff4cc",.9], fill=["#ccd9ff",.7],
                rim=["#a7dcff",.9], fog="#ffdfb8", sky="#8bc6fc", haze=.11),
    "dusk": dict(sun=[-62,19], key=["#ffb26a",1.14], fill=["#bbaaf2",.55],
                 rim=["#ffab57",1.7], fog="#db8196", sky="#63568d", haze=.13),
    "blueHour": dict(sun=[48,31], key=["#8dcaff",.79], fill=["#8896df",.49],
                     rim=["#54dfff",1.65], fog="#385689", sky="#193b67", haze=.16),
    "hearth": dict(sun=[-44,27], key=["#ffb16d",1.19], fill=["#cea8bc",.51],
                   rim=["#ffcd79",1.55], fog="#955264", sky="#573766", haze=.115),
}


def scalar(v,lo,hi,description):
    need(type(v) in (int,float) and math.isfinite(v) and lo<=v<=hi,description)
    return v


def vector(v,n,lo,hi,description):
    need(isinstance(v,list) and len(v)==n,description)
    return [scalar(x,lo,hi,description) for x in v]


def rgb(v,gain=255):
    need(isinstance(v,str),"environment color requires #RRGGBB")
    c=color(v)
    return [((c >> bits)&255)*gain/255 for bits in (16,8,0)]


def preset(name, spec):
    label(name)
    need(isinstance(spec,dict) and set(spec)==set(PRESETS["day"]),name+" incomplete lighting preset")
    az,el=vector(spec["sun"],2,-360,360,name+" invalid sun angles")
    scalar(el,2,85,name+" sun elevation must be 2..85 degrees")
    values=[az,el]
    for k in ("key","fill","rim"):
        v=spec[k]
        need(isinstance(v,list) and len(v)==2,name+" requires [color,gain] for "+k)
        values.extend(rgb(v[0],scalar(v[1],0,3,name+" light gain outside 0..3")))
    return values+rgb(spec["fog"])+rgb(spec["sky"])+[scalar(spec["haze"],0,1,"bad haze")]


class Lighting:
    def __init__(self,spec,presets,duration):
        cfg={"keys":[[0,spec]]} if isinstance(spec,str) else spec
        need(isinstance(cfg,dict) and not set(cfg)-{"keys","motes"} and
             isinstance(cfg.get("keys"),list) and cfg["keys"],"lighting needs an ordered key list")
        self.motes=scalar(cfg.get("motes",.18),0,1,"motes outside 0..1")
        self.times,self.values=[],[]
        for row in cfg["keys"]:
            need(isinstance(row,list) and len(row)==2 and label(row[1]) in presets,
                 "unknown lighting key or preset")
            t=scalar(row[0],0,duration,"lighting key outside timeline")
            need(not self.times or t>self.times[-1],"lighting keys out of order")
            self.times.append(t)
            self.values.append(presets[row[1]])

    def sample(self,t):
        i=bisect_right(self.times,t)
        if i==0 or i==len(self.times):
            angles=self.values[max(0,i-1)]
        else:
            a,b=self.values[i-1:i+1]
            u=(t-self.times[i-1])/(self.times[i]-self.times[i-1])
            u=u*u*(3-2*u)
            angles=[x+u*(y-x) for x,y in zip(a,b)]
            angles[0]=a[0]+u*((b[0]-a[0]+180)%360-180)
        az,el=map(math.radians,angles[:2])
        return [math.sin(az)*math.cos(el),math.sin(el),math.cos(az)*math.cos(el),
                *angles[2:],self.motes]


def prepare(p):
    local=p.p.get("lightPresets",{})
    need(isinstance(local,dict) and not set(local)&(set(PRESETS)|{"legacy"}),"reserved lighting preset")
    presets={k:preset(k,v) for k,v in {**PRESETS,**local}.items()}
    p.lighting,p.environment={},{}
    effects=[(n,s) for n,s in p.objects.items()
             if s["type"] in ("water","activity") or "material" in s]
    for sid,shot in ((s["id"],s) for s in p.p["shots"]):
        rig=shot.get("lighting",p.p.get("lighting","legacy"))
        if rig!="legacy":
            p.lighting[sid]=Lighting(rig,presets,p.duration)
        zones,grids,materials={},{},{}
        for n,s in effects:
            if n in p.hidden[sid]:
                continue
            kind=s["type"]
            if kind=="volume":
                finish=s.get("material","auto")
                need(finish in MATERIALS,n+" unknown volume material")
                if finish!="auto":
                    materials[n]=finish
            if kind not in ("activity","water"):
                continue
            size=vector(s.get("size"),3,.001,200,n+" invalid zone size")
            need("color" not in s or isinstance(s["color"],str),n+" invalid environment color")
            scalar(s.get("speed",1),0,20,n+" speed must be constant in 0..20")
            if kind=="activity":
                mode=s.get("style","drift")
                need(mode in ZONES,n+" unknown activity")
                count=s.get("count",4 if mode=="walkers" else 32)
                need(type(count) is int and 1<=count<=(16 if mode=="walkers" else 256),
                     n+" invalid activity count")
                zones[n]=dict(style=mode,count=count)
            else:
                grid=s.get("grid",[16,12])
                need(isinstance(grid,list) and len(grid)==2 and all(type(v) is int and
                     2<=v<=64 for v in grid) and math.prod(grid)<=2048,n+" invalid water grid")
                grids[n]=math.prod(grid)
                if "at" in s:
                    scalar(s["at"],0,p.duration,n+" invalid ripple time")
        particles=sum(z["count"] for z in zones.values() if z["style"]!="walkers")
        walkers=sum(z["count"] for z in zones.values() if z["style"]=="walkers")
        need(particles<=512 and walkers<=24 and sum(grids.values())<=4096,
             sid+" environment budget exceeded")
        if zones or grids or materials or sid in p.lighting:
            p.environment[sid]=dict(lighting=rig,zones=zones,water_cells=grids,materials=materials,
                                    particles=particles,walkers=walkers)


def payload(p,n,obj,t):
    def g(k,d):
        return p.get(n,k,t,d)
    size=obj["size"]
    salt=seed(p.p.get("seed",0),n)
    if obj["type"]=="activity":
        mode=ZONES.index(obj.get("style","drift"))
        count=obj.get("count",4 if mode==2 else 32)
        speed=scalar(g("speed",(.21,3.9,.64)[mode]),0,20,n+" invalid speed")
        density=scalar(g("density",1),-1e-8,1+1e-8,n+" invalid density")
        return [*size,mode,count,salt,color(obj.get("color",("#ffd781","#b1dcff","#4a477b")[mode])),
                speed,min(1,max(0,density))]
    amplitude=scalar(g("amplitude",min(.035,size[1]*.25)),0,size[1]*.39999,n+" bad amplitude")
    speed=scalar(g("speed",1.75),0,20,n+" invalid wave rate")
    return [*size,*obj.get("grid",[16,12]),color(obj.get("color","#206885")),salt,
            amplitude,speed,t-obj["at"] if "at" in obj else -1]


def interiors(cfg):
    """Expand reusable static placements before world ID and layout checks."""
    library=cfg.get("interiors",{})
    need(isinstance(library,dict),"interiors must be a named collection")
    for key,items in library.items():
        label(key)
        need(isinstance(items,dict) and items,key+" interior needs objects")
    for room in cfg.get("rooms",{}).values():
        need(isinstance(room,dict),"invalid room definition")
        modules=room.pop("modules",[])
        need(isinstance(modules,list) and len(modules)<=256,"invalid module list")
        seen=set()
        for ref in modules:
            need(isinstance(ref,dict) and not set(ref)-{"id","interior","at","turn"} and
                 label(ref.get("interior")) in library,"unknown interior")
            prefix=label(ref.get("id"))
            need(prefix not in seen,"duplicate module "+prefix)
            seen.add(prefix)
            at=vector(ref.get("at",[0,0,0]),3,-10000,10000,prefix+" invalid location")
            turn=ref.get("turn",0)
            need(type(turn) is int and 0<=turn<=3,prefix+" needs 0..3 quarter turns")
            objects=room.setdefault("objects",{})
            need(isinstance(objects,dict) and len(objects)+len(library[ref["interior"]])<=65536,
                 "invalid or oversized interior")
            for k,src in library[ref["interior"]].items():
                name=label(prefix+"_"+label(k))
                need(name not in objects and isinstance(src,dict) and src.get("type") in
                     ("box","light","volume","activity","water","brazier","book","bottle","statue"),
                     "duplicate or unsupported interior object "+name)
                x,y,z=vector(src.get("pos",[0,0,0]),3,-10000,10000,name+" invalid position")
                rot=vector(src.get("rot",[0,0,0]),3,-10000,10000,name+" invalid rotation")
                for _ in range(turn):
                    x,z=z,-x
                rot[1]+=turn*math.pi/2
                objects[name]=dict(src,pos=[at[0]+x,at[1]+y,at[2]+z],rot=rot)
