"""Run with python -m tools.benchmark in a trusted installation. No approvals or publishing."""
import argparse
import json
import statistics
import subprocess
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from pipeline import jobs
from pipeline.timeline import Project
from tools.frame_audit import _frame_metrics, _frame_diff


def timed(fn, repeats):
    times = []
    for _ in range(repeats):
        start = time.perf_counter()
        result = fn()
        times.append(time.perf_counter() - start)
    return result, [round(t, 5) for t in times]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeat", type=int, default=3)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.repeat < 1:
        parser.error("choose at least one repetition")
    worker = jobs.build()
    project = Project(jobs.ROOT / "projects/catch", 12)
    high = Project(project.root, 30)
    packet = high.packet(high.shots[-1], 720)
    result = {"worker": jobs.digest(worker), "ffmpeg": jobs.version(["ffmpeg", "-version"]),
              "compiler": jobs.version([jobs.compiler(), "--version"])}
    def record(key, fn, repeats=args.repeat):
        value, times = timed(fn, repeats)
        result[key] = {"seconds": times, "median": statistics.median(times)}
        return value

    raw = record("native_720p_release", lambda: subprocess.check_output(
        [worker, "1280", "render", "720"], input=packet))
    assert len(raw) == 25 * 1280 * 720 * 3
    result["rgb_sha256"] = jobs.sha(raw)
    sample = Image.frombytes("RGB", (1280, 720), raw[:1280*720*3]).resize((270, 152))
    portrait = sample.resize((270, 480))
    def measure():
        return [_frame_metrics(img) for img in (sample, portrait)] + [_frame_diff(sample, sample)]
    result["metrics"] = record("audit_10_pairs", lambda: [measure() for _ in range(10)])[-1]
    with tempfile.TemporaryDirectory() as td, patch.object(jobs, "ROOT", Path(td)):
        plan = lambda: jobs.plan(project, worker, 270)
        packets = record("plan_cold", plan, 1)
        record("plan_warm", plan)
        def render(budget):
            return jobs.render(project, worker, packets, 270, 2, budget)
        cold = record("render_cold", lambda: render(48), 1)
        warm = record("render_warm", lambda: render(0))
        assert not any(x["cached"] for x in cold) and all(x["cached"] for x in warm)
        result["clips"] = [jobs.digest(Path(td)/"cache"/(x["key"]+".mp4")) for x in cold]
    encoded = json.dumps(result, indent=2)
    print(encoded)
    if args.output:
        args.output.write_text(encoded + "\n")


if __name__ == "__main__":
    main()
