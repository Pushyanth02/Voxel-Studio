#!/usr/bin/env python3
"""Voxel Studio 3.0 — Rhubarb Lip Sync & Acoustic Viseme Bridge.

Converts Rhubarb Lip Sync JSON mouth cues (A-H, X) into Voxel Studio
`talk` (jaw openness 0..1) and `round` (lip rounding 0..1) keyframe tracks.
Falls back to a deterministic 25ms RMS/spectral-centroid viseme extractor
when the `rhubarb` CLI binary is not installed on PATH.
"""
import argparse
import json
import shutil
import subprocess
from pathlib import Path
import numpy as np
from scipy.io import wavfile

# Preston Blair / Rhubarb shape -> (talk_openness, lip_roundness)
RHUBARB_MAP = {
    "X": (0.00, 0.00),  # rest / closed
    "A": (0.05, 0.05),  # P, B, M closed lips
    "B": (0.28, 0.12),  # K, S, T clenched
    "C": (0.58, 0.22),  # EH, AE open
    "D": (0.92, 0.18),  # AA wide open
    "E": (0.62, 0.72),  # AO, ER rounded mid
    "F": (0.36, 0.95),  # UW, OW, W tight round
    "G": (0.24, 0.15),  # F, V lip-teeth
    "H": (0.48, 0.25),  # L tongue-up
}


def rhubarb_cues_to_tracks(cues, offset_sec: float = 0.0):
    talk, rnd = [], []
    for c in cues:
        t = round(offset_sec + float(c["start"]), 4)
        o, r = RHUBARB_MAP.get(str(c["value"]).upper(), (0.0, 0.0))
        talk.append([t, o])
        rnd.append([t, r])
    if cues:
        t_end = round(offset_sec + float(cues[-1]["end"]), 4)
        talk.append([t_end, 0.0])
        rnd.append([t_end, 0.0])
    return {"talk": talk, "round": rnd}


def extract_visemes(wav_path: Path, offset_sec: float = 0.0, dialog_text: str = ""):
    rhubarb_bin = shutil.which("rhubarb")
    if rhubarb_bin:
        cmd = [rhubarb_bin, "-f", "json", str(wav_path)]
        if dialog_text:
            tmp_txt = wav_path.with_suffix(".rhubarb.txt")
            tmp_txt.write_text(dialog_text, encoding="utf8")
            cmd += ["-d", str(tmp_txt)]
        out = subprocess.check_output(cmd, text=True)
        data = json.loads(out)
        return {"engine": "rhubarb", **rhubarb_cues_to_tracks(data.get("mouthCues", []), offset_sec)}

    # Deterministic acoustic fallback (RMS -> openness, low/high band ratio -> rounding)
    sr, x = wavfile.read(wav_path)
    if x.ndim > 1:
        x = x.mean(axis=1)
    x = x.astype(np.float32) / max(1.0, float(np.max(np.abs(x))))
    hop = max(1, int(sr * 0.04))
    talk, rnd = [], []
    for i in range(0, len(x), hop):
        seg = x[i : i + hop]
        if len(seg) < 16:
            break
        rms = float(np.sqrt(np.mean(seg ** 2)))
        spec = np.abs(np.fft.rfft(seg * np.hanning(len(seg))))
        freqs = np.fft.rfftfreq(len(seg), 1.0 / sr)
        lo = float(spec[(freqs >= 180) & (freqs < 750)].sum())
        hi = float(spec[(freqs >= 750) & (freqs < 2800)].sum()) + 1e-6
        t = round(offset_sec + i / sr, 4)
        open_v = round(min(1.0, max(0.0, (rms - 0.04) * 3.2)), 3)
        round_v = round(min(1.0, max(0.0, (lo / hi) * 0.35)) if open_v > 0.1 else 0.0, 3)
        talk.append([t, open_v])
        rnd.append([t, round_v])
    return {"engine": "acoustic_fallback", "talk": talk, "round": rnd}


def main():
    ap = argparse.ArgumentParser(description="Voxel Studio 3.0 — Rhubarb Lip Sync Viseme Extractor")
    ap.add_argument("wav", type=Path)
    ap.add_argument("--offset", type=float, default=0.0)
    ap.add_argument("--text", type=str, default="")
    args = ap.parse_args()
    print(json.dumps(extract_visemes(args.wav, args.offset, args.text), indent=2))


if __name__ == "__main__":
    main()
