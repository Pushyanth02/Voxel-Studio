"""Release boundaries and shared render path invariants."""

import io
import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace

from core import media, speech, story
from core.sequence import Sequence
from core.store import ROOT, digest, decode
from maintenance import release


class Maintenance(unittest.TestCase):
    def test_runtime_is_reproducible_and_checked(self):
        entries = release.runtime()
        raw = release.package(entries)
        self.assertEqual(raw, release.package(release.runtime()))
        self.assertFalse(
            any(
                set(Path(n).parts)
                & {"tests", "work", "__pycache__", ".git", "maintenance"}
                for n in entries
            )
        )
        with tempfile.TemporaryDirectory() as tmp:
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                z.extractall(tmp)
            root = Path(tmp) / release.ENGINE
            cmd = [sys.executable, "-S", "v1.py", "doctor"]
            result = subprocess.check_output(cmd, cwd=root)
            self.assertEqual(json.loads(result)["result"]["legacy_files"], 165)
            (root / "legacy/agent.py").write_text("changed")
            p = subprocess.run(cmd, cwd=root, capture_output=True)
            self.assertNotEqual(p.returncode, 0)
            self.assertIn("legacy drift", json.loads(p.stdout)["error"]["message"])

    def test_example_only_references(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "story.json"
            story.draft(ROOT / "examples/short.txt", source)
            (source.parent / "other.wav").write_bytes(b"private")
            items = release.example(source, "Demo")
            self.assertEqual(
                set(items), {"Demo/story.json", "START.md", "example.json"}
            )

    def test_concatenation_detects_changed_segment(self):
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp) / "test.h264"
            part = Path(tmp) / "part.h264"
            part.write_bytes(b"abc")
            chunks = [(part, digest(b"abc"))] * 2
            media.concatenate(raw, chunks)
            self.assertEqual(raw.read_bytes(), b"abcabc")
            part.write_bytes(b"bad")
            with self.assertRaisesRegex(ValueError, "checkpoint changed"):
                media.concatenate(raw, chunks)

    def test_assembly_clock_and_duplicate_keys(self):
        cues = [dict(start=3600 * 48000, end=3600 * 48000 + 1600, text="Go")]
        self.assertIn(b"01:00:00,000 --> 01:00:00,033", speech.subtitles(cues))
        with self.assertRaises(ValueError):
            decode('{"actor":{"x":1,"x":2}}')

    def test_lazy_planning(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "story.json"
            story.draft(ROOT / "examples/short.txt", source)
            doc, files = story.snapshot(source)
            args = SimpleNamespace(edge=270, aspect="portrait", quality="fast")
            seq = Sequence(story.Story(Path(tmp), "Demo"), "rev", doc, files, args)
            self.assertNotIn("specs", vars(seq))
            self.assertGreater(seq.plan()["pending_frames"], 0)
            self.assertNotIn("models", vars(seq))
