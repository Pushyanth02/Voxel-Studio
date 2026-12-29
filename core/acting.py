"""Compile dialogue into independent caption and 30 Hz facial tracks."""

import math

import numpy as np

from legacy.pipeline.phonemes import SHAPES

from .speech import STEP, TOTAL, WORD
from .store import need

# jaw aperture, rounding, teeth exposure, cheek lift
SHAPE = {
    "A": (0, 0, 0, 0),
    "B": (0.23, 0.08, 0.82, 0.1),
    "C": (0.71, 0, 0.42, 0.68),
    "D": (1, 0.14, 0.24, 0.24),
    "E": (0.81, 0.82, 0.10, 0.16),
    "F": (0.43, 1, 0, 0),
    "G": (0.16, 0.06, 1, 0.32),
    "H": (0.48, 0.17, 0.78, 0.15),
    "X": (0, 0, 0, 0),
}


def captions(row, words):
    # Keep punctuation from the script. End lines at natural pauses or length limits.
    text = row["text"]
    spans = list(WORD.finditer(text.lower()))
    offset = row["start"] * STEP
    groups = []
    first = 0
    for i, w in enumerate(words):
        end = w["phones"][-1][2]
        last = i == len(words) - 1
        if (
            not last
            and spans[i + 1].end() - spans[first].start() <= 39
            and words[i + 1]["phones"][0][1] - end < 19200
        ):
            continue
        stop = len(text) if last else spans[i + 1].start()
        caption = text[spans[first].start() : stop].strip()
        start = words[first]["phones"][0][1]
        limit = (row["end"] - row["start"]) * STEP if last else words[i + 1]["phones"][0][1]
        groups.append(
            dict(
                role=row["role"],
                start=offset + start,
                end=offset + min(limit, max(end + 2400, start + 31200)),
                text=caption,
            )
        )
        first = i + 1
    return groups


def compile_tracks(lines):
    faces = [{} for _ in range(TOTAL // STEP)]
    cues = []
    closures = []
    for row, x, data in lines:
        words = data["words"]
        cues.extend(captions(row, words))
        role = row["role"]
        if role == "narrator":
            continue
        a, b = row["start"], row["end"]
        phones = [(s, t, SHAPES[p], p) for w in words for p, s, t in w["phones"]]
        forced = {}
        for s, t, shape, symbol in phones:
            if shape == "A":
                f = (s + t) // (2 * STEP)
                forced[f] = True
                closures.append(
                    dict(
                        line=row["id"],
                        role=role,
                        phone=symbol,
                        center_sample=a * STEP + (s + t) // 2,
                        frame=a + f,
                    )
                )
        for f in range(a, b):
            need(
                (role == "guard" and (f < 240 or f >= 312)) or (role == "scout" and 120 <= f < 312),
                "speaker outside pilot shot",
            )
            i = f - a
            center = i * STEP + STEP // 2
            # Triangular overlap eases transitions. The nearest frame always closes on P/B/M.
            shape = np.zeros(4)
            weight = 0.0
            closed = i in forced
            for s, t, viseme, _ in phones:
                dist = max(0, s - center, center - t)
                if viseme == "A" and s <= center < t:
                    closed = True
                w = max(0, 1 - dist / (STEP * 0.94))
                shape += w * np.asarray(SHAPE[viseme])
                weight += w
            shape /= max(1, weight)
            if closed:
                shape[:] = 0
            section = x[max(0, center - 1200) : center + 1200]
            energy = min(1, float(np.mean(section**2)) ** 0.5 * 12) if len(section) else 0
            shape[0] *= 0.78 + 0.22 * energy
            if energy < 0.012:
                shape[:] = 0
            u = i / max(1, b - a - 1)
            pulse = math.sin(math.pi * u)
            lift, look = {
                "urgent": (-0.42, 0.26),
                "concern": (0.58, -0.38),
                "resolve": (0.24, 0.19),
                "neutral": (0, 0),
            }[row.get("emotion", "neutral")]
            faces[f][role] = dict(zip(("open", "round", "teeth", "cheek"), map(float, shape)))
            faces[f][role].update(
                brow_delta=lift * pulse, gaze_delta=look * math.sin(2 * math.pi * u) * pulse
            )
    need(
        all(
            0 <= c["start"] < c["end"] <= TOTAL and (not j or cues[j - 1]["end"] <= c["start"])
            for j, c in enumerate(cues)
        ),
        "caption collision",
    )
    return dict(cues=cues, faces=faces, closures=closures)


def acting(sampler, faces):
    def pose(frame):
        result = {}
        for role, p in sampler(frame).items():
            face = dict(p["face"], open=0.0, round=0.0)
            delta = faces[frame].get(role)
            if delta:
                for key in ("open", "round", "teeth", "cheek"):
                    face[key] = delta[key]
                for key in ("gaze", "brow"):
                    face[key] = max(-1.0, min(1.0, face[key] + delta[key + "_delta"]))
            result[role] = dict(p, face=face)
        return result

    return pose


def subtitles(cues):
    def stamp(s):
        ms = (s + 24) // 48
        return f"00:00:{ms // 1000:02},{ms % 1000:03}"

    return "".join(
        f"{i + 1}\n{stamp(c['start'])} --> {stamp(c['end'])}\n{c['text']}\n\n"
        for i, c in enumerate(cues)
    ).encode()
