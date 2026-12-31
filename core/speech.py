"""Local, content-bound English takes. All timing after intake is in 48 kHz samples."""

import io
import json
import re
import subprocess as sp
import tempfile
import wave
from pathlib import Path

from .store import ID, LEGACY, digest, filename, guard, mkdir, need, path_checked, publish, stable

RATE = 48000
STEP = 1600
TOTAL = STEP * 360
WORD = re.compile("[a-z]+(?:'[a-z]+)*")
ROLES = ("guard", "scout", "narrator")


def stamp(samples):
    secs, ms = divmod((samples + 24) // 48, 1000)
    return f"{secs // 3600:02}:{secs // 60 % 60:02}:{secs % 60:02},{ms:03}"


def subtitles(cues):
    return "".join(
        f"{i + 1}\n{stamp(c['start'])} --> {stamp(c['end'])}\n{c['text']}\n\n"
        for i, c in enumerate(cues)
    ).encode()


def read(path):
    p = path_checked(path)
    need(p.is_file() and p.stat().st_size <= 1_000_000, "missing or oversized " + p.name)
    return json.loads(p.read_bytes())


def load(script):
    script = path_checked(script)
    cfg = read(script)
    need(
        cfg["schema"] == "voxel.speech/1" and 1 <= len(cfg["lines"]) <= 32, "invalid speech script"
    )
    seen = set()
    last = 0
    for row in cfg["lines"]:
        key, role, text = row["id"], row["role"], row["text"]
        need(ID.fullmatch(key) and key.lower() not in seen, "invalid or duplicate line id")
        filename(key + ".wav")
        seen.add(key.lower())
        need(role in ROLES and role in cfg["profiles"], "unknown speaker")
        profile = cfg["profiles"][role]
        need(
            profile["draft"] in ("rms", "slt", "awb", "kal", "kal16")
            and isinstance(profile["direction"], str),
            "invalid profile",
        )
        need(
            0 < len(text) <= 240
            and re.fullmatch(r"""[A-Za-z .,!?'"-]+""", text)
            and WORD.findall(text.lower()),
            "write words in English, spell out numbers",
        )
        a, b = row["start"], row["end"]
        need(type(a) == type(b) == int and last <= a < b <= 360, "overlap or invalid frame range")
        need(
            row.get("emotion", "neutral") in ("neutral", "urgent", "resolve", "concern"),
            "unknown expression",
        )
        gain = row.get("gain_db", 0)
        need(type(gain) in (int, float) and -12 <= gain <= 6, "gain outside -12..6 dB")
        last = b
    return cfg


def jobs(script, cfg):
    result = []
    for row in cfg["lines"]:
        path = path_checked(script.parent / (row["id"] + ".wav"))
        result.append(
            dict(
                id=row["id"],
                role=row["role"],
                profile=cfg["profiles"][row["role"]],
                text=row["text"],
                max_samples=STEP * (row["end"] - row["start"]),
                file=path.name,
                present=path.is_file(),
            )
        )
    return result


def draft(script, cfg, out):
    """Generate an explicit scratch project. Never replace a selected performance."""
    out = path_checked(out)
    need(not out.exists() and not out.is_relative_to(LEGACY), "new project directory required")
    mkdir(out.parent)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        root = Path(tmp) / "draft"
        root.mkdir()
        for job in jobs(script, cfg):
            (root / "line.txt").write_text(job["text"], encoding="ascii")
            voice = job["profile"]["draft"]
            base = [
                "ffmpeg",
                "-loglevel",
                "error",
                "-nostdin",
                "-f",
                "lavfi",
                "-i",
                "flite=textfile=line.txt:voice=" + voice,
            ]
            raw = sp.check_output(
                base + ["-f", "s16le", "-ar", "48000", "-ac", "1", "pipe:1"], cwd=root, timeout=20
            )
            import numpy as np

            x = np.frombuffer(raw, "<i2")
            voiced = np.flatnonzero(np.abs(x.astype(int)) > 80)
            need(len(voiced) > 0, "empty draft")
            x = x[max(0, voiced[0] - 2400) : voiced[-1] + 4800]
            speed = max(1, len(x) / (job["max_samples"] - min(2400, job["max_samples"] // 10)))
            need(speed <= 2, "draft too long for " + job["id"])
            if speed > 1:
                raw = sp.check_output(
                    [
                        "ffmpeg",
                        "-loglevel",
                        "error",
                        "-f",
                        "s16le",
                        "-ar",
                        "48000",
                        "-ac",
                        "1",
                        "-i",
                        "pipe:0",
                        "-af",
                        f"atempo={speed}",
                        "-f",
                        "s16le",
                        "pipe:1",
                    ],
                    input=x.tobytes(),
                    timeout=20,
                )
                x = np.frombuffer(raw, "<i2")
            need(len(x) <= job["max_samples"], "draft overflow")
            with wave.open(str(root / job["file"]), "wb") as w:
                w.setparams((1, 2, RATE, 0, "NONE", ""))
                w.writeframes(x.tobytes())
        (root / "line.txt").unlink()
        publish(root / "script.json", stable(cfg))
        root.rename(out)
    return dict(
        script=str(out / "script.json"),
        provider="FFmpeg Flite timing draft",
        lines=len(cfg["lines"]),
    )


def take(folder, row):
    import numpy as np

    path = path_checked(folder / (row["id"] + ".wav"))
    need(path.is_file() and path.stat().st_size < 2_000_000, "missing or oversized " + path.name)
    data = path.read_bytes()
    with wave.open(io.BytesIO(data)) as w:
        need(w.getparams()[:3] == (1, 2, RATE), "expected mono PCM16 48000 Hz")
        n = w.getnframes()
        need(0 < n <= (row["end"] - row["start"]) * STEP, "take longer than slot " + row["id"])
        x = np.frombuffer(w.readframes(n), "<i2").astype(float) / 32768
        need(len(x) == n and np.max(abs(x)) > 0.001, "truncated or silent take")
    identity = dict(
        audio_sha256=digest(data),
        text=row["text"],
        role=row["role"],
        samples=n,
        schema="voxel.phones/1",
    )
    return x, identity, path_checked(folder / "timing" / (digest(stable(identity)) + ".json"))


def align(x, identity):
    import importlib.metadata

    import numpy as np
    from pocketsphinx import Decoder
    from scipy.signal import resample_poly

    raw = np.clip(np.rint(resample_poly(x, 1, 3) * 32768), -32768, 32767).astype("<i2").tobytes()
    decoder = Decoder(lm=None, loglevel="ERROR")
    tokens = WORD.findall(identity["text"].lower())
    need(
        all(decoder.lookup_word(t) for t in tokens),
        "unknown dictionary word, supply reviewed timing",
    )
    decoder.set_align_text(" ".join(tokens))
    for subword in [False, True]:
        if subword:
            decoder.set_alignment()
        decoder.start_utt()
        decoder.process_raw(raw, full_utt=True)
        decoder.end_utt()
    words = []
    for word in decoder.get_alignment():
        if word.name.startswith("<"):
            continue
        phones = [[p.name, p.start * 480, min(len(x), (p.start + p.duration) * 480)] for p in word]
        words.append(dict(word=word.name.split("(")[0], phones=phones))
    return dict(
        identity=identity,
        engine="pocketsphinx " + importlib.metadata.version("pocketsphinx"),
        words=words,
    )


def validate(data, identity):
    from legacy.pipeline.phonemes import SHAPES

    need(
        data["identity"] == identity and isinstance(data["engine"], str) and data["engine"],
        "stale take or timing",
    )
    tokens = WORD.findall(identity["text"].lower())
    need(tokens == [w["word"] for w in data["words"]], "timing transcript mismatch")
    end = 0
    for word in data["words"]:
        need(word["phones"], "missing phones")
        for symbol, a, b in word["phones"]:
            need(symbol in SHAPES and SHAPES[symbol] != "X", "unknown or silent phone")
            need(
                type(a) == type(b) == int and end <= a < b <= identity["samples"],
                "invalid phone interval",
            )
            end = b


def prepare(script, cfg, create=False):
    root = path_checked(script).parent
    if create:
        need(not root.is_relative_to(LEGACY), "align outside legacy")
    lines = []
    generated = 0
    for row in cfg["lines"]:
        x, identity, path = take(root, row)
        if create and not path.exists():
            data = align(x, identity)
            validate(data, identity)
            with guard(path.parent):
                if not path.exists():
                    publish(path, stable(data))
                    generated += 1
        need(path.exists(), "run speech-align for " + row["id"] + " (" + path.name + ")")
        data = read(path)
        validate(data, identity)
        lines.append((row, x, data))
    return lines, generated


def recognize(lines, model_path):
    """Independent transcription, no script vocabulary or grammar supplied."""
    import numpy as np
    import vosk
    from scipy.signal import resample_poly

    path = path_checked(model_path)
    need(path.is_dir(), "local Vosk model directory required")
    vosk.SetLogLevel(-1)
    model = vosk.Model(str(path))
    checks = {}
    for row, x, _ in lines:
        rec = vosk.KaldiRecognizer(model, 16000)
        pcm = np.clip(np.rint(resample_poly(x, 1, 3) * 32768), -32768, 32767).astype("<i2")
        rec.AcceptWaveform(pcm.tobytes())
        text = json.loads(rec.FinalResult())["text"]
        checks[row["id"]] = dict(
            transcript=text, match=WORD.findall(text.lower()) == WORD.findall(row["text"].lower())
        )
    return dict(lines=checks, all_match=all(item["match"] for item in checks.values()))
