"""Explicit online speech preparation. Import and render remain offline."""

import os
import re
import subprocess
import tempfile
from pathlib import Path

from .store import LEGACY, need, path_checked


def record(text, voice, work):
    """Request only the line text, then normalize to a portable PCM take."""
    need(re.fullmatch(r"[A-Za-z0-9-]{3,96}", voice), "invalid voice name")
    with tempfile.TemporaryDirectory(dir=work) as folder:
        path = Path(folder)
        mp3 = path / "read.mp3"
        wav = path / "take.wav"
        cmd = ["edge-tts", "--voice", voice, "--write-media", str(mp3)]
        proxy = os.getenv("HTTPS_PROXY") or os.getenv("https_proxy")
        if proxy:
            cmd += ["--proxy", proxy]
        cmd.append("--text=" + text)
        try:
            subprocess.run(cmd, check=True, capture_output=True, timeout=120)
        except (subprocess.SubprocessError, OSError):
            raise ValueError(
                "Edge TTS failed. Check edge-tts installation, voice and network."
            ) from None
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-i",
                str(mp3),
                "-ar",
                "48000",
                "-ac",
                "1",
                "-c:a",
                "pcm_s16le",
                str(wav),
            ],
            check=True,
            timeout=60,
            capture_output=True,
        )
        return wav.read_bytes()


def prepare(source, out, voices, default):
    from .story import snapshot, takes, validate, write_source
    from .store import mkdir

    doc, files = snapshot(source)
    out = path_checked(out)
    need(
        not out.exists() and not out.is_relative_to(LEGACY),
        "fresh external folder required",
    )
    mkdir(out.parent)
    selected = {}
    for pair in voices:
        actor, sep, value = pair.partition("=")
        need(sep and actor in doc["cast"] and value, "use CAST_ID=VOICE")
        selected[actor] = value
    rendered = []
    for i, s in enumerate(doc["shots"]):
        if "take" in s or not s.get("text") or s.get("caption_only"):
            continue
        name = f"edge{i + 1}.wav"
        need(name.lower() not in {n.lower() for n in files}, "take filename collision")
        voice = selected.get(s.get("speaker"), default)
        raw = record(s["text"], voice, out.parent)
        samples = len(takes(raw)) // 2
        s["frames"] = max(
            s["frames"], s.get("offset", 0) + (samples + 1599) // 1600 + 4
        )
        need(s["frames"] <= 1800, "split long shot " + s["id"])
        files[name] = raw
        s["take"] = name
        rendered.append(s["id"])
    need(sum(map(len, files.values())) <= 128 * 1024**2, "story exceeds asset limit")
    validate(doc, files)
    return dict(
        source=write_source(doc, files, out), voiced=rendered, rendered_frames=0
    )
