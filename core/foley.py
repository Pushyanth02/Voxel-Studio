"""Deterministic local sound effects. The impact shares the pose sample clock."""

import wave
from io import BytesIO

import numpy as np
from scipy.signal import butter, sosfilt

from .fight import COUNT, EVENT, PLAN, SAMPLES
from .store import need

RATE = PLAN["sample_rate"]


def filter_noise(rng, n, lo, hi):
    band = butter(2, [lo, hi], btype="bandpass", fs=RATE, output="sos")
    x = sosfilt(band, rng.standard_normal(n))
    return x / np.sqrt(np.mean(x * x) + 1e-15)


def hit():
    # Modes of two struck pieces of metal plus the short rattle of the guard.
    rng = np.random.default_rng(189)
    t = np.arange(int(RATE * 1.8)) / RATE
    x = 0.53 * filter_noise(rng, len(t), 850, 12800) * np.exp(-t * 135)
    x += 0.36 * np.sin(2 * np.pi * t * 147) * np.exp(-t * 32)
    for hz, amp, tau in [
        (437, 0.21, 0.176),
        (1171, 0.12, 0.34),
        (1777, 0.17, 0.28),
        (2491, 0.10, 0.17),
        (2819, 0.071, 0.112),
        (3761, 0.115, 0.52),
        (3869, 0.087, 0.241),
        (6533, 0.042, 0.1),
    ]:
        x += amp * np.sin(2 * np.pi * hz * t + rng.uniform(0, 5)) * np.exp(-t / tau)
    return np.tanh(x)


def effects(split=False):
    rng = np.random.default_rng(569)
    n = COUNT * SAMPLES
    bed = 0.011 * filter_noise(rng, n, 630, 7400) + 0.017 * filter_noise(rng, n, 74, 294)
    stereo = np.column_stack([bed + 0.007 * filter_noise(rng, n, 800, 7400) for _ in range(2)])

    if split:
        ambience = stereo
        stereo = np.zeros_like(stereo)

    def cue(frame, x, pan=0, gain=1):
        start = frame * SAMPLES
        need(0 <= start < n, "cue out of range")
        count = min(len(x), n - start)
        stereo[start : start + count] += x[:count, None] * np.sqrt([1 - pan, 1 + pan]) * gain

    for frame, pan, level in [
        (18, -0.51, 0.75),
        (37, -0.423, 0.93),
        (56, -0.35, 0.88),
        (76, -0.24, 0.6),
        (154, -0.46, 0.94),
        (159, 0.3, 1.22),
        (188, 0.46, 0.7),
    ]:
        t = np.arange(int(RATE * 0.36)) / RATE
        boot = 0.27 * np.sin(2 * np.pi * (111 * t - 79 * t * t)) * np.exp(-31 * t)
        boot += 0.092 * filter_noise(rng, len(t), 115, 520) * np.exp(-27 * t)
        boot += 0.054 * filter_noise(rng, len(t), 2500, 8200) * np.exp(-37 * t)
        cue(frame, boot, pan, level)
    for frame, length, pan, level in [
        (89, 0.29, -0.35, 0.027),
        (117, 0.32, 0.33, 0.055),
        (141, 0.38, 0.54, 0.051),
        (EVENT["commit"], 0.37, 0.22, 0.124),
        (EVENT["recoil"], 0.31, -0.23, 0.056),
        (222, 0.57, 0.37, 0.031),
    ]:
        u = np.arange(round(RATE * length)) / (RATE * length)
        rush = filter_noise(rng, len(u), 105, 640) + u * filter_noise(rng, len(u), 950, 4610)
        cue(frame, rush * np.sin(np.pi * u) ** 2, pan, level)
    cue(EVENT["bind"], hit(), gain=1.13)
    # Early reflections from the platform canopy.
    dry = stereo.copy()
    for ms, gain in ((36, 0.18), (79, 0.126), (132, 0.09), (198, 0.053), (301, 0.028)):
        lag = ms * RATE // 1000
        stereo[lag:] += dry[:-lag, ::-1] * gain
    fade = np.linspace(0, 1, RATE // 5)
    stereo[: len(fade)] *= fade[:, None]
    stereo[-len(fade) :] *= fade[::-1, None]
    if split:
        ambience[: len(fade)] *= fade[:, None]
        ambience[-len(fade) :] *= fade[::-1, None]
        return np.tanh(stereo), ambience
    return np.rint(np.tanh(stereo) * 30000).astype("<i2")


def wav(start, end):
    payload = BytesIO()
    with wave.open(payload, "wb") as out:
        out.setnchannels(2)
        out.setsampwidth(2)
        out.setframerate(RATE)
        out.writeframes(effects()[start * SAMPLES : end * SAMPLES].tobytes())
    return payload.getvalue()
