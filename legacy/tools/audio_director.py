"""Project-local casting and acoustic processing."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Dict
import numpy as np
from scipy import signal
from scipy.io import wavfile


def expected_voice_for_actor(actor_name, cast):
    """Exact IDs only. No cross-project fallback or name guessing."""
    if actor_name not in cast or not cast[actor_name].get("voice"):
        raise ValueError("no voice assigned for " + actor_name)
    return cast[actor_name]["voice"].casefold()


def resample_to_48k_mono(src_wav: Path, dst_wav: Path) -> None:
    dst_wav.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-nostdin",
            "-i",
            str(src_wav),
            "-af",
            "highpass=f=75,acompressor=threshold=0.16:ratio=2.4:attack=6:release=85,alimiter=limit=0.88:level=false",
            "-ar",
            "48000",
            "-ac",
            "1",
            "-c:a",
            "pcm_s16le",
            str(dst_wav),
        ],
        check=True,
    )


def apply_shout_dsp(src_wav: Path, dst_wav: Path, indoor_to_outdoor: bool = True) -> None:
    """Apply realistic acoustic shout projection (vocal presence boost, harmonic drive, room slapback)."""
    tmp = dst_wav.with_suffix(".tmp48.wav")
    resample_to_48k_mono(src_wav, tmp)
    sr, data = wavfile.read(tmp)
    tmp.unlink(missing_ok=True)
    x = data.astype(np.float32) / 32768.0
    # 1. Remove low rumble, boost shout-formant presence (1.8-4.2 kHz)
    x = signal.sosfilt(signal.butter(2, 130, fs=sr, btype="high", output="sos"), x)
    pres = signal.sosfilt(signal.butter(2, [1750, 4100], fs=sr, btype="band", output="sos"), x)
    x = x + 0.55 * pres
    # 2. Warm vocal-cord saturation drive for genuine shouted edge
    rms = np.sqrt(np.mean(x**2) + 1e-8)
    x = np.tanh((x / (rms * 3.8)) * 1.65)
    # 3. Optional indoor-to-outdoor wooden-house resonance + courtyard slapback
    if indoor_to_outdoor:
        # Slight wooden-wall low-pass attenuation of ultra-highs + 42ms/95ms outdoor slapback
        body = signal.sosfilt(signal.butter(2, 3400, fs=sr, btype="low", output="sos"), x)
        out = np.zeros(len(body) + int(0.18 * sr), dtype=np.float32)
        out[: len(body)] += body * 0.92
        d1, d2 = int(0.038 * sr), int(0.092 * sr)
        out[d1 : d1 + len(body)] += body * 0.24
        out[d2 : d2 + len(body)] += body * 0.11
        x = out
    # Normalize cleanly to -1.5 dBFS peak (~0.84) so pipeline limiter doesn't crush it
    peak = float(np.max(np.abs(x)) + 1e-8)
    x = np.clip(x * (0.84 / peak), -0.95, 0.95)
    wavfile.write(dst_wav, sr, (x * 32767.0).astype("<i2"))
