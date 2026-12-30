"""Agent control tests use disposable stores and an original synthetic wardrobe."""

import json
import os
import subprocess as sp
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from core.checkpoints import Job, SHOTS
from core.project import Project
from core.store import ROOT, digest, stable, guard, publish
from core.wardrobe import validate
from v1 import run


class Workspace(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="agent edit Ω ")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store = self.root / "state"
        self.p = Project(self.store, "Demo")
        self.rev = self.p.create()["revision"]
        self.path = self.root / "colors.json"
        self.pack = dict(
            schema="voxel.wardrobe/1",
            id="colors",
            version="1.0.0",
            rig="block32/1",
            author="test",
            license="CC0-1.0",
            looks={"rose": dict(base="fern", colors=dict(coat="#f4208A"))},
        )
        raw = stable(self.pack)
        self.path.write_bytes(raw)
        self.sha = digest(raw)

    def cmd(self, action, *args, store=None, project="Demo", expect=None):
        argv = ["--store", str(store or self.store), "workspace", action, project, *map(str, args)]
        if expect:
            argv += ["--expect", expect]
        return run(argv)

    def swap(self, *extra):
        return self.cmd(
            "swap",
            "scout",
            "rose",
            "--pack",
            self.path,
            "--pack-sha",
            self.sha,
            *extra,
            expect=self.rev,
        )

    def job(self, edge=270, aspect="landscape", quality="fast"):
        rev = self.p.current()
        return Job(
            self.p,
            rev,
            self.p.read(rev),
            SimpleNamespace(edge=edge, aspect=aspect, quality=quality),
        )

    def test_no_heavy_imports(self):
        env = dict(os.environ, HOME=str(self.root / "missing"), PATH="")
        for action, extra in [
            ("status", []),
            ("plan", []),
            ("render", ["--expect", self.rev, "--budget", "0"]),
        ]:
            v = json.loads(
                sp.check_output(
                    [
                        sys.executable,
                        "-S",
                        ROOT / "v1.py",
                        "--store",
                        self.store,
                        "workspace",
                        action,
                        "Demo",
                        *extra,
                    ],
                    env=env,
                )
            )
            self.assertEqual(v["paid_calls"], 0)
            self.assertEqual(v["result"]["rendered_frames"], 0)

    def test_dry_run_and_stale_head(self):
        a = self.swap("--dry-run")
        self.assertEqual(a["visible_ranges"], [[120, 312]])
        self.assertEqual(self.p.current(), self.rev)
        new = self.swap()["revision"]
        self.assertNotEqual(new, self.rev)
        with self.assertRaisesRegex(ValueError, "stale"):
            self.swap()
        undo = self.cmd("rollback", expect=new)
        self.assertEqual(undo["cast"]["scout"]["look"], "scout")
        self.assertNotEqual(undo["revision"], self.rev)
        self.assertEqual(
            self.cmd("rollback", expect=undo["revision"])["cast"]["scout"]["pack"], self.sha
        )

    def test_noop_edit(self):
        r = self.cmd("swap", "guard", "guard", expect=self.rev)
        self.assertFalse(r["changed"])
        self.assertEqual(self.rev, r["revision"])

    def test_invalid_pack_is_atomic(self):
        for bad in (
            dict(license=""),
            dict(rig="other"),
            dict(version="1"),
            dict(extra={}),
            dict(looks={"bad": dict(base="guard", colors=dict(coat="#xyz"))}),
        ):
            with self.assertRaises(ValueError):
                validate(stable(dict(self.pack, **bad)))
        with self.assertRaises(ValueError):
            validate(b'{"id":"a","id":"b"}')
        self.path.write_bytes(stable(dict(self.pack, version="1.0.1")))
        with self.assertRaisesRegex(ValueError, "digest"):
            self.swap()
        self.assertEqual(self.rev, self.p.current())

    def test_lock_and_isolation(self):
        with guard(self.p.root):
            with self.assertRaisesRegex(ValueError, "busy"):
                self.swap()
            other = self.cmd("init", project="Other")
            self.assertNotEqual(other["revision"], self.rev)
        with self.assertRaises(ValueError):
            self.cmd("status", project="demo")
        with self.assertRaises(ValueError):
            self.cmd("init", project="../Outside")
        with self.assertRaises(ValueError):
            self.cmd("init", project="AUX")

    def test_roundtrip_and_stale_handoff(self):
        b = self.root / "other"
        first = self.root / "old.zip"
        current = self.root / "current.zip"
        self.p.send(self.rev, first)
        self.cmd("restore", first, store=b, expect=self.rev)
        rev = self.swap()["revision"]
        self.p.send(rev, current)
        self.path.unlink()
        other = self.cmd("restore", current, store=b, expect=rev)
        self.assertEqual(other["cast"]["scout"]["pack"], self.sha)
        self.assertEqual(self.cmd("restore", current, store=b, expect=rev)["revision"], rev)
        with self.assertRaisesRegex(ValueError, "stale"):
            self.cmd("restore", first, store=b, expect=self.rev)
        self.assertEqual(self.cmd("status", store=b)["revision"], rev)
        with self.assertRaisesRegex(ValueError, "fresh"):
            self.p.send(rev, current)

    def test_reject_tampering_and_unexpected_members(self):
        rev = self.swap()["revision"]
        src = self.root / "ok.zip"
        self.p.send(rev, src)
        dest = Project(self.root / "restore", "Demo")
        with self.assertRaisesRegex(ValueError, "unexpected"):
            dest.restore(src, self.rev)
        for extra in ("../bad", "unlisted", None):
            changed = self.root / "changed.zip"
            with zipfile.ZipFile(src) as zin, zipfile.ZipFile(changed, "w") as z:
                for name in zin.namelist():
                    z.writestr(
                        name,
                        b"bad" if extra is None and name.startswith("packs/") else zin.read(name),
                    )
                if extra:
                    z.writestr(extra, b"x")
            with self.assertRaises(ValueError):
                dest.restore(changed, rev)
            self.assertIsNone(dest.current())

    def test_checkout_does_not_edit_pinned_source(self):
        rev = self.swap()["revision"]
        dest = self.root / "take"
        self.cmd("checkout", "--out", dest, expect=rev)
        (dest / "packs" / (self.sha + ".json")).write_bytes(b"edit")
        self.assertEqual(self.p.status()["revision"], rev)
        with self.assertRaises(ValueError):
            self.cmd("checkout", "--out", dest, expect=rev)
        self.p.blob(self.sha).write_bytes(b"bad")
        with self.assertRaisesRegex(ValueError, "damaged"):
            self.p.status()

    def test_shots_and_asset_invalidation(self):
        self.assertEqual([i for a, b in SHOTS for i in range(a, b)], list(range(360)))
        self.assertLessEqual(max(b - a for a, b in SHOTS), 30)
        base = self.job()
        rev = self.swap()["revision"]
        changed = self.job()
        self.assertEqual(sum(b - a for a, b in SHOTS if base.key(a, b) != changed.key(a, b)), 192)
        self.cmd("swap", "guard", "plum", expect=rev)
        new = self.job()
        self.assertEqual(sum(b - a for a, b in SHOTS if new.key(a, b) != changed.key(a, b)), 288)
        for other in (self.job(720), self.job(aspect="portrait"), self.job(quality="film")):
            self.assertNotEqual(new.key(0, 30), other.key(0, 30))

    def test_partial_cache_revalidated(self):
        job = self.job()
        k, p, r = job.material(0, 30)
        publish(p, b"fixture")
        self.assertFalse(job.valid(0, 30))
        publish(r, stable(dict(key=k, start=0, end=30, sha256=digest(b"fixture"))))
        self.assertEqual(job.plan()["pending_frames"], 330)
        p.write_bytes(b"changed")
        self.assertEqual(job.plan()["pending_frames"], 360)
        with patch("core.checkpoints.context", side_effect=AssertionError):
            self.assertEqual(
                self.cmd("render", "--budget", "29", expect=self.rev)["stage"], "paused"
            )

    def test_gain_does_not_invalidate_visible_segments(self):
        import test_speech

        fixture = test_speech.Speech()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        extra = fixture.root / "unrelated.txt"
        extra.write_bytes(b"private")
        rev = self.cmd("script", "--script", fixture.script, expect=self.rev)["revision"]
        base = self.job()
        fixture.row["gain_db"] = -2
        fixture.script.write_bytes(stable(fixture.cfg))
        new = self.cmd("script", "--script", fixture.script, expect=rev)["revision"]
        self.assertNotEqual(new, rev)
        job = self.job()
        self.assertTrue(all(base.key(a, b) == job.key(a, b) for a, b in SHOTS))
        self.assertNotIn("unrelated.txt", job.meta["files"])
        fixture.row["emotion"] = "concern" if fixture.row.get("emotion") != "concern" else "resolve"
        fixture.script.write_bytes(stable(fixture.cfg))
        self.cmd("script", "--script", fixture.script, expect=new)
        after = self.job()
        self.assertNotEqual(job.key(78, 108), after.key(78, 108))
        self.assertEqual(job.key(312, 342), after.key(312, 342))

    def test_real_recovery_boundary(self):
        with tempfile.TemporaryDirectory(dir=self.root) as d:
            state = Path(d)
            rev = self.cmd("init", store=state)["revision"]
            r = self.cmd("render", "--budget", "30", expect=rev, store=state)
            self.assertEqual(r["stage"], "paused")
            self.assertNotIn("movie", r)
            self.assertEqual(r["verified_frames"], 30)
            self.assertEqual(self.cmd("plan", store=state)["pending_frames"], 330)
            (next((Project(state, "Demo").root / "segments").glob("*.h264"))).write_bytes(b"bad")
            self.assertEqual(self.cmd("plan", store=state)["pending_frames"], 360)
