"""Linux comparison of two trusted native workers on one fixed 720p packet."""
import argparse
import json
import resource
import statistics
import subprocess
import time
from pathlib import Path
from pipeline import jobs
from pipeline.timeline import Project, need


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("reference",type=Path)
    parser.add_argument("--output",type=Path)
    args = parser.parse_args()
    p = Project(jobs.ROOT/"projects/catch",30)
    # Keep static batches and look commands preceding the ten single-sample frames.
    lines = p.packet(p.shots[-1],720).splitlines()
    cut = [i for i, line in enumerate(lines) if not line.startswith(b"-")][9]
    data = b"\n".join(lines[:cut+1])+b"\n"
    results = {}
    workers = [("reference",args.reference),("current",jobs.build())]
    expected = None
    for i in range(4):
        for name, worker in (workers if i%2==0 else workers[::-1]):
            record = results.setdefault(name,dict(worker=jobs.digest(worker),wall=[],cpu=[]))
            before = resource.getrusage(resource.RUSAGE_CHILDREN)
            start=time.perf_counter()
            raw = subprocess.check_output([worker.resolve(),"1280","render","720"],input=data)
            wall=time.perf_counter()-start
            after = resource.getrusage(resource.RUSAGE_CHILDREN)
            cpu=after.ru_utime-before.ru_utime+after.ru_stime-before.ru_stime
            need(len(raw)==1280*720*3*10,"unexpected RGB length")
            rgb = jobs.sha(raw)
            if expected is None:
                expected=rgb
            need(rgb==expected, "mismatched RGB")
            record["wall"].append(round(wall,5))
            record["cpu"].append(round(cpu,5))
    for record in results.values():
        for kind in ("wall","cpu"):
            record["median_"+kind]=statistics.median(record[kind])
    results["rgb_sha256"]=expected
    encoded=json.dumps(results,indent=2)
    print(encoded)
    if args.output:
        args.output.write_text(encoded+"\n")


if __name__ == "__main__":
    main()
