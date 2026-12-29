"""Sample-accurate stem mixer. Apply a common limiter to preserve additive stems."""

import json
import subprocess as sp
import wave

import numpy as np
from scipy.ndimage import maximum_filter1d, uniform_filter1d

from .foley import effects
from .speech import RATE, STEP, TOTAL
from .store import need

STEMS = ("narration", "dialogue", "ambience", "effects")


def measure(source):
    raw = isinstance(source, np.ndarray)
    args = ["-f", "f32le", "-ar", str(RATE), "-ac", "2", "-i", "pipe:0"] if raw else ["-i", source]
    r = sp.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-nostats",
            *args,
            "-map",
            "0:a:0",
            "-af",
            "loudnorm=print_format=json",
            "-f",
            "null",
            "-",
        ],
        input=source.astype("<f4").tobytes() if raw else None,
        capture_output=True,
        check=True,
        timeout=30,
    )
    data = json.loads(r.stderr[r.stderr.rindex(b"{") : r.stderr.rindex(b"}") + 1])
    return dict(lufs=float(data["input_i"]), true_peak_dbtp=float(data["input_tp"]))


def mix(lines, folder):
    channels = {key: np.zeros((TOTAL, 2)) for key in STEMS[:2]}
    channels["effects"], channels["ambience"] = effects(split=True)
    active = np.zeros(TOTAL)
    for row, x, data in lines:
        start = STEP * row["start"]
        narration = row["role"] == "narrator"
        target = channels["narration" if narration else "dialogue"]
        # Use active RMS so an internal dramatic pause doesn't raise the level.
        rms = np.sqrt(np.mean(x[np.abs(x) > 0.025 * max(abs(x))] ** 2))
        signal = x * (0.131 / rms) * 10 ** (row.get("gain_db", 0) / 20)
        pan = {"narrator": 0, "guard": -0.095, "scout": 0.095}[row["role"]]
        target[start : start + len(x)] += signal[:, None] * np.sqrt([1 - pan, 1 + pan])
        for w in data["words"]:
            active[start + w["phones"][0][1] : start + w["phones"][-1][2]] = 1
    # Anticipate speech and release into the pause without clipping consonants.
    duck = uniform_filter1d(maximum_filter1d(active, 9601), 7201)[:, None]
    channels["effects"] *= 0.42 * (1 - 0.65 * duck)
    channels["ambience"] *= 0.39 * (1 - 0.47 * duck)
    raw = sum(channels.values())
    gain = 1.0
    for _ in range(4):
        peak = maximum_filter1d(np.max(abs(raw), axis=1), 2401)
        scale = uniform_filter1d(np.minimum(gain, 0.71 / np.maximum(peak, 1e-9)), 1801)[:, None]
        meter = measure(raw * scale)
        if abs(meter["lufs"] + 15) < 0.18:
            break
        need(-60 < meter["lufs"] < 10, "unusable speech mix")
        gain *= 10 ** ((-15 - meter["lufs"]) / 20)
    mixed = np.zeros((TOTAL, 2), dtype=np.int32)

    def save(key, pcm):
        need(abs(pcm).max() < 32768, "clipped stem " + key)
        with wave.open(str(folder / (key + ".wav")), "wb") as wav:
            wav.setparams((2, 2, RATE, 0, "NONE", ""))
            wav.writeframes(pcm.astype("<i2").tobytes())

    for key, signal in channels.items():
        pcm = np.rint(signal * scale * 32767).astype(np.int32)
        mixed += pcm
        save(key, pcm)
    save("mix", mixed)
    return meter
