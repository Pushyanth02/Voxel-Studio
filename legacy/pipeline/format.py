"""The profile selects the short edge. The project owns framing."""

from .timeline import need

ASPECTS = {"portrait": (9, 16), "landscape": (16, 9), "square": (1, 1)}


def dimensions(project, edge):
    a = project.p.get("aspect", "portrait")
    need(a in ASPECTS, "aspect must be portrait, landscape or square")
    x, y = ASPECTS[a]
    return edge * x // min(x, y), edge * y // min(x, y)


def sampling(project, edge):
    factor = project.p.get("supersample", 1)
    need(type(factor) is int and factor in (1, 2), "supersample must be 1 or 2")
    return factor if edge >= 720 else 1


def shutter(project, shot, edge):
    """Sample the most recent fraction of a frame, never the neighboring shot."""
    spec = shot.get("shutter", project.p.get("shutter", {}))
    need(
        isinstance(spec, dict) and not set(spec) - {"samples", "degrees"}, "invalid shutter fields"
    )
    n, angle = spec.get("samples", 1), spec.get("degrees", 180)
    need(
        type(n) is int and 1 <= n <= 8 and type(angle) in (int, float) and 0 < angle <= 360,
        "shutter needs 1..8 samples and 0 < degrees <= 360",
    )
    return (n, angle / 360) if edge >= 720 else (1, 0)


def bitrate(project, edge):
    """Decimal MB. Leave room for AAC, MP4 sample tables and short-clip overhead."""
    cap = project.p.get("maxMB")
    if cap is None or edge < 720:
        return None
    need(type(cap) in (float, int) and 0 < cap <= 100000, "maxMB must be a positive number")
    seconds = project.frames / project.fps
    rate = int((cap * 970000 - 24576) * 8 / (1000 * seconds)) - 112
    need(rate >= 320, f"maxMB too small for {seconds:.2f}s with 96k audio, increase maxMB")
    return min(rate, 4000 if edge == 720 else 8000)


def reframe(script, aspect):
    """Preserve authored vertical and horizontal coverage when changing aspect."""
    original=script.get("aspect","portrait")
    need(original in ASPECTS and aspect in ASPECTS, "unknown production aspect")
    variants=script.get("deliveries",{})
    need(isinstance(variants,dict) and set(variants)<=set(ASPECTS),"invalid deliveries")
    cfg=variants.get(aspect,{})
    need(isinstance(cfg,dict) and set(cfg)<={"maxMB","heightScale"}, "invalid delivery fields")
    if "maxMB" in cfg:
        cap=cfg["maxMB"]
        need(type(cap) in (int,float) and 0<cap<=100000, "invalid delivery maxMB")
        script["maxMB"]=cap
    x,y=ASPECTS[original]
    u,v=ASPECTS[aspect]
    default=max(1.0,x*v/(y*u))
    scales=cfg.get("heightScale",{})
    names={row["id"] for row in script["shots"]}
    need(isinstance(scales,dict) and set(scales)<=names and all(
        type(k) in (int,float) and 0.25<=k<=6 for k in scales.values()), "invalid shot heightScale")
    script["aspect"]=aspect
    return {name:scales.get(name,default) for name in names}
