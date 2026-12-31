import numpy as np
from scipy import signal
from scipy.io import wavfile

sr = 48000
pi = np.pi
rng = np.random.default_rng(79)


def time(d):
    return np.arange(round(sr * d), dtype=np.float32) / sr


def tone(freq, d, dec=1, att=0.01):
    t = time(d)
    return (
        np.sin(t * 2 * pi * freq)
        * np.exp(-t * dec)
        * np.minimum(t / att, 1)
        * np.minimum((d - t) * 23, 1)
    )


def noise(d, lo, hi):
    x = rng.standard_normal(round(d * sr))
    y = signal.sosfilt(signal.butter(2, [lo, hi], fs=sr, btype="band", output="sos"), x)
    return y / np.std(y)


def place(track, start, sound, g=0.1, pan=0):
    a = round(sr * start)
    k = max(0, -a)
    a = max(0, a)
    n = min(len(sound) - k, len(track) - a)
    if n < 1:
        return
    track[a : a + n, 0] += sound[k : k + n] * (g * (1 - pan) ** 0.5)
    track[a : a + n, 1] += sound[k : k + n] * (g * (1 + pan) ** 0.5)


def echo(track, size, wet):
    # stereo room decay with distinct early reflections
    x = track.mean(axis=1)
    for k in range(2):
        t = time(size)
        response = rng.normal(size=len(t)) * np.exp(-6 * t / size)
        response[: round(0.028 * sr)] = 0
        response = signal.sosfilt(
            signal.butter(2, [131, 4230], fs=sr, btype="band", output="sos"), response
        )
        response *= wet / np.sqrt((response**2).sum())
        track[:, k] += signal.oaconvolve(x, response, mode="full")[: len(x)]


def note(n):
    return 440 * 2 ** ((n - 69) / 12)


def keys(s, n, g, p=0, dec=1):
    f = note(n)
    t = time(3.6)
    w = 0
    for i, r in enumerate([1, 2.001, 3.002, 4.011, 5.014, 6.028]):
        w += tone(f * r, 3.6, (0.91 + 0.44 * i) * dec, 0.007) * (1 / (i + 1) ** 1.42)
    w += tone(f * 1.004, 3.6, 1.24 * dec, 0.01) * 0.28
    place(mx, s, w, g, p)


def strings(s, n, d, g, p):
    f = note(n)
    t = time(d)
    phase = f * t + 0.021 * np.sin(2 * pi * t * 4.53)
    x = np.zeros_like(t)
    for i in range(1, 6):
        a = phase * 2 * pi * i
        x += (np.sin(a) + 0.34 * np.sin(a * 0.997) + 0.25 * np.sin(a * 1.0038 + 0.64)) / (i**1.73)
    x *= np.minimum(1, t / 0.69) * np.minimum(1, (d - t) / 0.91) * (0.9 + 0.1 * np.sin(t * 3.14))
    place(mx, s, x, g, p)


def bass(s, g=0.1):
    t = time(1.9)
    phase = 2 * pi * (42 * t + 2.32 * (1 - np.exp(-37 * t)))
    place(
        fx,
        s,
        (np.sin(phase) + 0.43 * np.sin(phase * 2)) * np.exp(-3.62 * t) * np.minimum(1, t / 0.004),
        g,
    )
    place(fx, s, noise(1.9, 72, 318) * np.exp(-7.9 * t), g * 0.37)


def metal(s, g=0.04, f=466, pan=0):
    t = time(1.76)
    w = noise(1.76, 1400, 8600) * np.exp(-93 * t) * 0.91
    for i, rat in enumerate([1, 1.48, 2.29, 3.58, 4.798, 5.437]):
        w += tone(f * rat, 1.76, 3.4 + 0.85 * i, 0.001) * (
            0.74 if i == 1 else 0.91 / (1 + i * 0.39)
        )
    place(fx, s, w, g, pan)


def air(s, d, g, lo=117, hi=820, pan=0):
    t = time(d)
    place(fx, s, noise(d, lo, hi) * np.maximum(0, np.sin(t * pi / d)) ** 2.9, g, pan)


def ping(s, ns, g=0.037):
    for j, n in enumerate(ns):
        place(
            fx,
            s + 0.108 * j,
            tone(note(n), 1.52, 3.28, 0.008) + 0.19 * tone(note(n) * 2.01, 1.52, 6),
            g,
            (-1) ** j * 0.355,
        )


def ambience(a, b, fire=False):
    d = b - a
    t = time(d)
    for pan in [-0.73, 0.73]:
        w = noise(d, 77, 468) * (0.74 + 0.26 * np.sin(t * 1.65 + pan * 2)) + 0.15 * noise(
            d, 570, 2570
        )
        place(
            fx,
            a,
            w * np.minimum(1, t * 3) * np.minimum(1, (d - t) * 4),
            0.009 if fire else 0.004,
            pan,
        )
    if fire:
        for j in range(int(9 * d)):
            z = time(0.08)
            place(
                fx,
                a + d * rng.random(),
                noise(0.08, 1205, 7280) * np.exp(-z * 83),
                rng.uniform(0.004, 0.023),
                rng.uniform(-0.67, 0.67),
            )


def steps(s, count, dt, g=0.047):
    for i in range(count):
        t = time(0.45)
        w = (
            noise(0.45, 91, 343) * np.exp(-22 * t)
            + noise(0.45, 1363, 4212) * np.exp(-35 * t) * 0.325
        )
        place(fx, s + i * dt, w, g, 0.222 * (-1) ** i)


def write(path, x):
    if not np.isfinite(x).all() or np.max(abs(x)) >= 1:
        raise ValueError(f"nonfinite or clipped stem {path}")
    wavfile.write(path, sr, (np.clip(x, -1, 1) * 32766).astype("<i2"))


def whoosh(s, g=0.065, pan=0.0):
    t = time(0.42)
    env = np.sin(np.pi * np.clip(t / 0.42, 0, 1)) ** 1.6
    w = noise(0.42, 220, 2600) * env
    place(fx, s, w, g, pan)


def impact(s, g=0.19, hz=52):
    t = time(0.75)
    f = hz * (1.0 + 1.4 * np.exp(-18 * t))
    sub = np.sin(2 * np.pi * np.cumsum(f) / sr) * np.exp(-5.2 * t)
    crack = noise(0.75, 500, 4200) * np.exp(-38 * t) * 0.45
    place(fx, s, sub + crack, g, 0.0)


def ui_chime(s, g=0.055):
    t = time(0.48)
    w = (
        np.sin(2 * np.pi * 1046.5 * t) * np.exp(-11 * t) * 0.6
        + np.sin(2 * np.pi * 1568.0 * t) * np.exp(-14 * t) * 0.4
    )
    place(fx, s, w, g, 0.0)


def magic_swell(s, g=0.07, pan=0.0):
    t = time(1.1)
    env = np.minimum(1.0, t / 0.16) * np.exp(-2.6 * t)
    w = np.zeros_like(t)
    for f, amp in [(523.25, 0.35), (659.25, 0.30), (783.99, 0.25), (1046.5, 0.22), (1318.5, 0.15)]:
        w += np.sin(2 * np.pi * (f + 8 * np.sin(6 * t)) * t) * amp
    shimmer = noise(1.1, 2400, 6800) * np.exp(-3.4 * t) * 0.18
    place(fx, s, (w * env + shimmer), g, pan)


def horn_blast(s, g=0.16, hz=73.42):
    # V3.2: Realistic ominous medieval kingdom war-horn (deep brass formant stack + pitch scoop + air blast + valley tail)
    dur = 2.35
    t = time(dur)
    # Initial brass lip-buzz scoop (-5.5% -> 0%) + slow tense vibrato
    f_inst = hz * (1.0 - 0.055 * np.exp(-9.5 * t) + 0.007 * np.sin(2 * np.pi * 4.2 * t) * np.minimum(1.0, t / 0.5))
    ph = 2 * np.pi * np.cumsum(f_inst) / sr
    # Rich brass harmonic stack (fundamental + fifth + 2..9th partials with soft brass saturation)
    w = np.zeros_like(t)
    weights = [0.68, 0.52, 0.44, 0.34, 0.26, 0.18, 0.13, 0.08, 0.05]
    for k_idx, amp in enumerate(weights, start=1):
        det = 1.0 + 0.0022 * ((k_idx % 3) - 1)
        w += np.sin(ph * k_idx * det) * amp
    # Secondary ominous fifth drone for massive watchtower horn resonance
    w += 0.24 * np.sin(ph * 1.498)
    # Soft brass tube clipping & formant shaping (warm low-end + 420-1250 Hz horn bell bark)
    w = np.tanh(w * 1.45)
    bell = signal.sosfilt(signal.butter(2, [340, 1380], fs=sr, btype="band", output="sos"), w)
    sub = signal.sosfilt(signal.butter(2, 190, fs=sr, btype="low", output="sos"), w)
    breath = noise(dur, 480, 2200) * np.exp(-4.2 * t) * 0.18
    env = np.minimum(1.0, t / 0.22) * np.minimum(1.0, np.maximum(0.0, (dur - t) / 0.65))
    out = (0.62 * sub + 0.78 * bell + breath) * env
    place(fx, s, out, g, -0.06)
    # Distant valley reflection
    place(fx, s + 0.28, out * 0.34, g, 0.14)


def chicken_cluck(s, g=0.14, pan=0.0):
    # V3.2: Realistic barnyard chicken cluck ("bawk-bawk-BAWK!") via formant-filtered glottal chirps
    syllables = [(0.0, 0.11, 1.0, 0.72), (0.14, 0.10, 1.08, 0.78), (0.29, 0.17, 1.18, 1.0)]
    for off, dur, pitch_mul, amp in syllables:
        t = time(dur)
        # Rapid pitch contour rising then dropping sharply like a real hen cluck
        f0 = (260.0 * pitch_mul) * (1.0 + 0.55 * np.sin(np.pi * np.clip(t / dur, 0, 1)) - 0.32 * (t / dur))
        ph = 2 * np.pi * np.cumsum(f0) / sr
        # Glottal pulse train (harmonics 1..6)
        raw = sum(np.sin(ph * k) / (k ** 0.85) for k in range(1, 7))
        # Two nasal avian vocal-tract formants (F1 ~780 Hz, F2 ~2100 Hz) + dry beak click
        f1 = signal.sosfilt(signal.butter(2, [620, 980], fs=sr, btype="band", output="sos"), raw)
        f2 = signal.sosfilt(signal.butter(2, [1750, 2550], fs=sr, btype="band", output="sos"), raw)
        click = noise(dur, 1200, 4800) * np.exp(-65 * t) * 0.22
        env = np.minimum(1.0, t / 0.012) * np.exp(-14.0 * np.maximum(0.0, t - dur * 0.35))
        cluck = (0.75 * f1 + 0.65 * f2 + click) * env * amp
        place(fx, s + off, cluck, g, pan)


def wood_crack(s, g=0.16, pan=0.0):
    # V3.2: Realistic axe bite + hollow timber thud + fibrous wood-split crackle
    t = time(0.52)
    axe_bite = noise(0.52, 1600, 6200) * np.exp(-75 * t) * 0.65
    snap = noise(0.52, 650, 3600) * np.exp(-26 * t) * 0.82
    splinter = noise(0.52, 1100, 4800) * np.exp(-18 * np.maximum(0.0, t - 0.035)) * (t >= 0.035) * 0.45
    body = np.sin(2 * np.pi * (148 * t + 1.8 * (1 - np.exp(-28 * t)))) * np.exp(-15 * t) * 0.68
    place(fx, s, axe_bite + snap + splinter + body, g, pan)


def stone_shatter(s, g=0.16, pan=0.0):
    t = time(0.85)
    crunch = noise(0.85, 220, 4800) * np.exp(-9.5 * t) * 0.7
    thud = np.sin(2 * np.pi * 68 * t) * np.exp(-8 * t) * 0.65
    place(fx, s, crunch + thud, g, pan)


def armor_thud(s, g=0.14, pan=0.0):
    metal(s, g * 0.55, 280, pan)
    bass(s, g * 0.7)


def pathetic_ding(s, g=0.06, pan=0.0):
    t = time(0.55)
    w = (np.sin(2 * np.pi * 2349 * t) + 0.35 * np.sin(2 * np.pi * 4710 * t)) * np.exp(-11 * t)
    place(fx, s, w, g, pan)


def heartbeat_sfx(s, g=0.18):
    for off, amp in [(0.0, 1.0), (0.24, 0.7)]:
        t = time(0.22)
        w = np.sin(2 * np.pi * (55 * t + 0.4 * (1 - np.exp(-22 * t)))) * np.exp(-18 * t)
        place(fx, s + off, w * amp, g, 0.0)


def shape_voice(x):
    # Phone-speaker voiceover chain: 85 Hz HPF, gentle 300 Hz mud dip, subtle 3.2 kHz presence.
    x = signal.sosfilt(signal.butter(2, 85, fs=sr, btype="high", output="sos"), x)
    mud = signal.sosfilt(signal.butter(2, [240, 360], fs=sr, btype="band", output="sos"), x)
    pres = signal.sosfilt(signal.butter(2, [2600, 4200], fs=sr, btype="band", output="sos"), x)
    x = x - 0.22 * mud + 0.16 * pres
    return x / (np.sqrt((x * x).mean()) + 0.00001)


def direct_voice(line):
    """Post direction uses the original timeline and never rewrites dry takes."""
    cfg = line.get("performance", {})
    x = shape_voice(line["x"])
    tone = cfg.get("tone", "natural")
    if tone == "radio":
        x = signal.sosfilt(signal.butter(2, [320,3400], fs=sr, btype="band", output="sos"), x)
    elif tone == "warm":
        x = .76*x + .24*signal.sosfilt(signal.butter(1,1800,fs=sr,output="sos"),x)
    elif tone == "clear":
        x += .25*signal.sosfilt(signal.butter(2,[1800,4500],fs=sr,btype="band",output="sos"),x)
    return np.tanh(x * .34) * .49


def mix(p, out):
    global mx, fx, rng
    rng = np.random.default_rng(p.p.get("seed", 79))
    vo = np.zeros((p.samples, 2), dtype=np.float32)
    mx = np.zeros_like(vo)
    fx = np.zeros_like(vo)
    for line in p.cues:
        cfg = line.get("performance", {})
        place(vo, line["start"]/sr, direct_voice(line),
              line["gain"] * 10**(cfg.get("gainDb",0)/20), cfg.get("pan",0))
    attenuation = p.p.get("speechQC", {}).get("duckEffectsDb", 0)
    if attenuation and p.cues:
        # Detect direct sound before the room response to release cleanly in pauses.
        power = np.mean(vo**2, axis=1).reshape(-1, 80).mean(axis=1)
    echo(vo, 0.81, 0.118)
    ambience(0, p.samples / sr, p.p["set"] == "forge")
    # Subtle continuous room tone bed so pauses never sound digitally dead.
    rt = noise(p.samples / sr, 90, 520) * 0.0045
    place(fx, 0, rt, 1.0, 0.0)
    for idx, cue in enumerate(p.p.get("sounds", [])):
        k, s = cue["type"], cue["at"]
        g = float(cue.get("gain", 1.0))
        jitter = 1.0 + 0.04 * ((idx % 5) - 2)
        pan = float(cue.get("pan", 0.0))
        if k == "strike":
            air(s - 0.218, 0.24, 0.038 * g, 401, 2191)
            metal(s, 0.108 * g, cue.get("hz", 392) * jitter, -0.06 + pan)
            bass(s, 0.138 * g)
        elif k == "step":
            steps(s, 1, 0.33, 0.047 * g)
        elif k == "cloth":
            air(s, 0.659, 0.011 * g, 351, 3060, 0.13 + pan)
        elif k == "bell":
            ping(s, [79, 86], 0.032 * g)
        elif k == "whoosh":
            whoosh(s, 0.065 * g, pan)
        elif k == "impact":
            impact(s, 0.19 * g, cue.get("hz", 52) * jitter)
        elif k == "ui":
            ui_chime(s, 0.055 * g)
        elif k == "magic":
            magic_swell(s, 0.072 * g, pan)
        elif k == "horn":
            horn_blast(s, 0.11 * g, cue.get("hz", 130.8))
        elif k == "wood_crack":
            wood_crack(s, 0.14 * g, pan)
        elif k == "stone_shatter":
            stone_shatter(s, 0.16 * g, pan)
        elif k == "metal_clang":
            metal(s, 0.11 * g, cue.get("hz", 520) * jitter, pan)
        elif k == "armor_thud":
            armor_thud(s, 0.14 * g, pan)
        elif k == "magic_burst":
            magic_swell(s, 0.09 * g, pan)
            impact(s, 0.15 * g, 62 * jitter)
        elif k == "pathetic_ding":
            pathetic_ding(s, 0.065 * g, pan)
        elif k == "heartbeat":
            heartbeat_sfx(s, 0.18 * g)
        elif k == "chicken_cluck":
            chicken_cluck(s, 0.15 * g, pan)
    music_file = p.p.get("musicFile")
    used_ext_music = False
    if music_file:
        from pathlib import Path as _Path
        mf_path = _Path(music_file)
        if not mf_path.is_absolute():
            mf_path = p.root / mf_path
        if mf_path.exists():
            m_sr, m_data = wavfile.read(mf_path)
            if m_data.dtype == np.int16:
                m_f = m_data.astype(np.float32) / 32768.0
            elif m_data.dtype == np.int32:
                m_f = m_data.astype(np.float32) / 2147483648.0
            else:
                m_f = m_data.astype(np.float32)
            if m_f.ndim == 1:
                m_f = np.stack([m_f, m_f], axis=1)
            elif m_f.shape[1] > 2:
                m_f = m_f[:, :2]
            if m_sr != sr:
                from math import gcd
                g_sr = gcd(int(sr), int(m_sr))
                m_f = np.stack([
                    signal.resample_poly(m_f[:, 0], int(sr) // g_sr, int(m_sr) // g_sr),
                    signal.resample_poly(m_f[:, 1], int(sr) // g_sr, int(m_sr) // g_sr),
                ], axis=1).astype(np.float32)
            off = max(0, int(float(p.p.get("musicOffset", 0.0)) * sr))
            m_f = m_f[off:]
            if len(m_f) > 0:
                n_copy = min(len(mx), len(m_f))
                m_gain = float(p.p.get("musicGain", 0.24))
                mx[:n_copy] += m_f[:n_copy] * m_gain
                used_ext_music = True
    if not used_ext_music or p.p.get("musicLayerSynth"):
        music = p.p.get("music", [])
        for i, ch in enumerate(music):
            s = ch[0]
            duration = (music[i + 1][0] if i + 1 < len(music) else p.duration) - s
            for j, n in enumerate(ch[1:]):
                strings(s, n, duration + 0.67, 0.024 if not j else 0.011, (-1) ** j * 0.29)
                keys(s + 0.149 * j, n + 12, 0.022 if j == 3 else 0.014, 0.15 * (-1) ** j, 1.18)
            if i % 2 == 0:
                keys(s + 1.1, ch[-1] + 7, 0.016, -0.29)
        echo(mx, 2.15, 0.26)
    echo(fx, 1.31, 0.21)
    # 3-layer mobile ducking: duck music strongly under speech (~14 dB) and gently under major SFX.
    step = sr // p.fps
    vo_env = np.sqrt((vo[:, 0].reshape(-1, step) ** 2).mean(axis=1))
    fx_env = np.sqrt((fx[:, 0].reshape(-1, step) ** 2).mean(axis=1))
    win = np.hanning(max(5, p.fps // 2))
    win = win / win.sum()
    vo_duck = 1.0 - 0.80 * signal.convolve(np.minimum(1.0, vo_env * 14.0), win, mode="same")
    fx_duck = 1.0 - 0.42 * signal.convolve(np.minimum(1.0, fx_env * 8.0), win, mode="same")
    duck = np.minimum(vo_duck, fx_duck)
    mx *= np.repeat(duck, step)[:, None]
    for dip in p.p.get("musicDips", []):
        s0 = max(0, int(float(dip["start"]) * sr))
        s1 = min(len(mx), int(float(dip["end"]) * sr))
        if s1 <= s0:
            continue
        gain = 10.0 ** (max(-60.0, min(0.0, float(dip.get("db", -18.0)))) / 20.0)
        ramp = min((s1 - s0) // 2, max(1, int(float(dip.get("rampMs", 60)) * sr / 1000.0)))
        env = np.full(s1 - s0, gain, dtype=np.float32)
        env[:ramp] = 1.0 - (1.0 - gain) * (0.5 - 0.5 * np.cos(np.linspace(0, np.pi, ramp)))
        env[-ramp:] = gain + (1.0 - gain) * (0.5 - 0.5 * np.cos(np.linspace(0, np.pi, ramp)))
        mx[s0:s1] *= env[:, None]
    for sil in p.p.get("silence", []):
        s0 = max(0, int(float(sil["start"]) * sr))
        s1 = min(len(mx), int(float(sil["end"]) * sr))
        if s1 > s0:
            ramp = min((s1 - s0) // 2, int(0.04 * sr))
            env = np.zeros(s1 - s0, dtype=np.float32)
            if ramp > 0:
                env[:ramp] = np.linspace(1.0, 0.0, ramp)
                env[-ramp:] = np.linspace(0.0, 1.0, ramp)
            mx[s0:s1] *= env[:, None]
            fx[s0:s1] *= env[:, None]
    t_cur = 0.0
    for sh in p.p.get("shots", []):
        end = sh.get("end")
        if not isinstance(end, (int, float)):
            continue
        persp = sh.get("soundPerspective", "normal")
        s0, s1 = max(0, int(t_cur * sr)), min(len(mx), int(float(end) * sr))
        if persp == "muffled" and s1 - s0 > 64:
            sos = signal.butter(2, 480, fs=sr, btype="low", output="sos")
            fx[s0:s1] = signal.sosfilt(sos, fx[s0:s1], axis=0) * 0.75
            mx[s0:s1] = signal.sosfilt(sos, mx[s0:s1], axis=0) * 0.65
        elif persp == "flashback" and s1 - s0 > 64:
            sos = signal.butter(2, [280, 2800], fs=sr, btype="band", output="sos")
            vo[s0:s1] = signal.sosfilt(sos, vo[s0:s1], axis=0) * 0.92
            mx[s0:s1] = signal.sosfilt(sos, mx[s0:s1], axis=0) * 0.78
        elif persp == "heartbeat" and s1 - s0 > 64:
            mx[s0:s1] *= 0.25
            for hb_t in np.arange(t_cur + 0.1, float(end) - 0.3, 0.95):
                heartbeat_sfx(float(hb_t), 0.16)
        t_cur = float(end)
    if attenuation and p.cues:
        speech = np.minimum(1., np.sqrt(power)*22)
        win = np.hanning(97)
        envelope = signal.convolve(speech, win/win.sum(), mode="same")
        fx *= np.repeat(10**(-attenuation*envelope/20), 80)[:,None]
    for name, stem in [("dialogue", vo), ("music", mx), ("effects", fx)]:
        if name != "dialogue":
            r = min(len(stem) // 2, int(0.43 * sr))
            stem[-r:] *= np.linspace(1, 0, r)[:, None]
        write(out / (name + ".wav"), stem)
    total = vo + mx + fx
    write(out / "mix.wav", np.tanh(total * 1.39) * 0.931)
