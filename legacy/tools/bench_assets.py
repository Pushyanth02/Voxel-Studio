"""Compare parcel templates with the same recipes expanded as ordinary X strips."""
from pathlib import Path
import json
import shutil
import statistics
import subprocess
import tempfile
import time
from pipeline import assets, jobs
from pipeline.timeline import Project, read, need


def main():
    worker = jobs.build()
    source = jobs.ROOT / "projects/fetch"
    records, packets = {}, {}
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        for filename in ("project.json", "world.json", "assets.json"):
            shutil.copyfile(source / filename, root / filename)
        for mode in ("merged", "strips"):
            if mode == "strips":
                cfg = read(root / "assets.json")
                for name, obj in cfg["models"].items():
                    expanded = assets.instantiate(obj, cfg["templates"])
                    cfg["models"][name] = {k:v for k,v in expanded.items() if k not in ("template", "params")}
                (root / "assets.json").write_text(json.dumps(cfg))
            p = Project(root, 12)
            packets[mode] = p.packet(p.shots[0], 270)
            records[mode] = dict(boxes={k:len(v) for k,v in p.models.items()},
                                 packet_bytes=len(packets[mode]), wall=[])
            hashes = {k:v["sha256"] for k,v in p.catalog.items()}
            if mode == "merged":
                previous = hashes
            else:
                need(previous == hashes, "different voxels")
    for repeat in range(4):
        for mode in (list(packets) if repeat%2 else list(packets)[::-1]):
            start = time.perf_counter()
            raw = subprocess.check_output([worker,"480","render","270"],input=packets[mode])
            elapsed = time.perf_counter() - start
            need(len(raw)==480*270*3*19, "wrong frame count")
            records[mode]["wall"].append(round(elapsed,5))
            need(records[mode].setdefault("rgb", jobs.sha(raw)) == jobs.sha(raw), "unstable render")
    for rec in records.values():
        rec["median_wall"] = statistics.median(rec["wall"])
    print(json.dumps(records,indent=2))


if __name__ == "__main__":
    main()
