import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core.native import package
from core.store import LEGACY, ROOT, Store, fingerprint, guard, inspect_source


class TestFreeze(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(prefix="v1 Ω ")
        self.addCleanup(d.cleanup)
        self.base = Path(d.name)
        self.src = self.base / "starter"
        shutil.copytree(LEGACY / "projects" / "starter", self.src)
        self.store = Store(self.base / "state", "starter")

    def fake(self, expected=None):
        with (
            patch("core.native.pin", return_value=({}, None)),
            patch("core.native.render", return_value={"frames": 1, "sha256": "test"}),
        ):
            return self.store.freeze(self.src, expected, 36)["revision"]

    def test_original_manifest(self):
        self.assertEqual(len(package()), 185)

    def test_offline_envelope(self):
        rev = self.fake()
        result = subprocess.check_output(
            [
                sys.executable,
                "-S",
                ROOT / "v1.py",
                "--store",
                self.store.base,
                "status",
                "starter",
                "--deep",
            ]
        )
        self.assertLess(len(result), 2048)
        self.assertEqual(json.loads(result)["result"]["revision"], rev)

    def test_roundtrip_rgb_and_noop(self):
        before = inspect_source(self.src)
        item = self.store.freeze(self.src, None, 36)
        self.assertEqual(item["rendered_frames"], 36)
        self.assertEqual(item["source_sha256"], fingerprint(before[1]))
        self.assertEqual(inspect_source(self.src), before)
        out = self.store.export(self.base / "exported")
        self.assertEqual(inspect_source(Path(out["folder"])), before)
        self.assertEqual(
            self.store.verify(36, Path(out["folder"]))["rgb_sha256"], item["rgb_sha256"]
        )
        with patch("core.native.pin", side_effect=AssertionError):
            self.assertEqual(self.store.freeze(self.src, item["revision"], 0)["rendered_frames"], 0)

    def test_stale_expect_and_undo(self):
        first = self.fake()
        (self.src / "hero.vox").write_bytes(b"example")
        second = self.fake(first)
        with self.assertRaises(ValueError):
            self.fake(first)
        with self.assertRaises(ValueError):
            self.store.rollback(first)
        self.assertEqual(len(list((self.store.root / "objects").iterdir())), 2)
        self.assertEqual(self.store.rollback(second)["revision"], first)
        self.assertEqual(self.store.rollback(first)["revision"], second)

    def test_process_dies_at_commit_and_rollback(self):
        first = self.fake()
        (self.src / "costume.txt").write_bytes(b"brass")
        second = self.fake(first)
        # Real process death while holding the writer lock on either side of replace.
        for after, wanted in ((False, second), (True, first)):
            code = """
import os,sys
from pathlib import Path
from core.store import Store
old=os.replace
def interrupt(src,dst):
    if Path(dst).name=="HEAD":
        if int(sys.argv[3]):
            old(src,dst)
        os._exit(71)
    old(src,dst)
os.replace=interrupt
Store(Path(sys.argv[1]),"starter").rollback(sys.argv[2])
"""
            p = subprocess.run(
                [sys.executable, "-S", "-c", code, self.store.base, second, str(int(after))],
                cwd=ROOT,
                timeout=10,
            )
            self.assertEqual(p.returncode, 71)
            self.assertEqual(self.store.head()["revision"], wanted)
            self.store.read(wanted, deep=True)
        self.assertEqual(self.store.rollback(first)["revision"], second)

    def test_changed_source_aborts(self):
        def change(*args):
            (self.src / "file").write_text("change")
            return {}

        with patch("core.native.pin", return_value=({}, None)), patch("core.native.render", change):
            with self.assertRaisesRegex(ValueError, "changed during freeze"):
                self.store.freeze(self.src, None, 36)
        self.assertIsNone(self.store.head())

    def test_missing_asset_blocks_restore(self):
        (self.src / "asset").write_bytes(b"brass")
        first = self.fake()
        (self.src / "asset").write_bytes(b"iron")
        second = self.fake(first)
        key = self.store.read(first)["files"]["asset"]
        self.store.object_path(key).write_bytes(b"")
        with self.assertRaises(ValueError):
            self.store.rollback(second)
        self.assertEqual(self.store.head()["revision"], second)

    def test_stale_dependency(self):
        self.fake()
        with patch("core.native.pin", return_value=({"changed": True}, None)):
            with self.assertRaisesRegex(ValueError, "drift"):
                self.store.verify(36)

    def test_locked_and_cross_case(self):
        self.fake()
        with guard(self.store.root):
            with self.assertRaisesRegex(ValueError, "busy"):
                self.fake()
        with self.assertRaisesRegex(ValueError, "collision"):
            Store(self.store.base, "Starter").head()

    def test_export_never_overwrites(self):
        self.fake()
        with self.assertRaisesRegex(ValueError, "overwrite"):
            self.store.export(self.base)
        with self.assertRaisesRegex(ValueError, "overlaps"):
            self.store.export(self.store.root)

    def test_block_paths_and_links(self):
        with self.assertRaises(ValueError):
            Store(self.store.base, "../../tmp")
        try:
            (self.src / "a").symlink_to(self.src / "project.json")
        except OSError:
            self.skipTest("links unavailable")
        with self.assertRaisesRegex(ValueError, "linked"):
            self.fake()

    def test_generated_is_disposable(self):
        (self.src / "generated").mkdir()
        (self.src / "generated" / "preview").write_text("test")
        self.assertEqual(len(self.store.read(self.fake())["files"]), 1)

    def test_reject_schema_and_mismatch(self):
        for version, name in ((3, "starter"), (2, "foreign")):
            (self.src / "project.json").write_text(json.dumps(dict(id=name, version=version)))
            with self.assertRaises(ValueError):
                self.fake()

    def test_refuse_aliases(self):
        (self.src / "A").touch()
        (self.src / "a").touch()
        if len(list(self.src.iterdir())) < 3:
            self.skipTest("case insensitive")
        with self.assertRaisesRegex(ValueError, "collision"):
            self.fake()

    def test_new_revision_zero_budget(self):
        with patch("core.native.pin", side_effect=AssertionError):
            with self.assertRaisesRegex(ValueError, "budget"):
                self.store.freeze(self.src, None, 0)
        self.assertIsNone(self.store.head())

    def test_bad_asset_not_published(self):
        rev = self.fake()
        bad = self.src / "v1-assets" / "actor"
        bad.mkdir(parents=True)
        (bad / "assets.lock.json").write_bytes(b"{}")
        with self.assertRaises(ValueError):
            self.fake(rev)
        self.assertEqual(self.store.head()["revision"], rev)

    def test_valid_sibling_export(self):
        self.fake()
        outside = self.base / "sibling"
        out = self.store.export(outside)
        self.assertEqual(inspect_source(Path(out["folder"])), inspect_source(self.src))
