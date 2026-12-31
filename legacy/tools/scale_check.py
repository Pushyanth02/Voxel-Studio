"""Plan-only stress case using the reported Town shot count and duration."""
import json
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

from pipeline import jobs
from pipeline.timeline import Project, read


def main():
    worker = jobs.build()
    data = read(jobs.ROOT / "projects/afterglow/project.json")
    data["id"] = "scale"
    # Keep drifting vault particles out of the repeated close-up test.
    data["set"] = "custom"
    data.pop("maxMB")
    data["shots"] = [
        dict(shot, id=f"cut{i+1}", requires={}, effects={}, end=round(5235*(i+1)/61)/30)
        for i, shot in ((j, data["shots"][j % 3]) for j in range(61))
    ]
    data["goals"] = {}
    with tempfile.TemporaryDirectory() as folder, patch.object(jobs, "ROOT", Path(folder)):
        def plan(only=None):
            (Path(folder)/"project.json").write_text(json.dumps(data))
            start = time.perf_counter()
            p = Project(folder, 30)
            packets = jobs.plan(p, worker, 720, only=only)
            elapsed = time.perf_counter()-start
            checks = [name for name, v in p.profile.items() if not v["check_cached"]]
            print(len(packets), "shots", sum(n for _, n, _ in packets), "frames",
                  len(checks), "native checks", round(elapsed, 3), "s", flush=True)
            return {key:jobs.sha(packet) for key, _, packet in packets}, checks

        before, cold = plan()
        assert len(cold) == 61
        same, warm = plan()
        assert before == same and not warm
        data["shots"][30]["look"] = "flashback"
        after, changed = plan()
        assert changed == ["cut31"]
        assert [key for key in before if before[key] != after[key]] == changed
        subset, checks = plan("cut31")
        assert subset == {"cut31": after["cut31"]} and not checks


if __name__ == "__main__":
    main()
