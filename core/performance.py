"""Speech preparation and frame-independent performance channels for story shots."""

from . import speech
from .store import digest, need, stable

GESTURES = ("nod", "shake", "offer", "halt")
# Same inventory as legacy.pipeline.phonemes. Keep planning free of NumPy.
GROUPS = {
    "A": "P B M",
    "B": "CH D DH G HH JH K N NG R S SH T TH Y Z ZH DX NX Q",
    "C": "AE EH EY IH IY IX AX AH AXR ER AY",
    "D": "AA AW",
    "E": "AO OW OY",
    "F": "UH UW UX W",
    "G": "F V",
    "H": "L EL",
}
SHAPES = {s: g for g, row in GROUPS.items() for s in row.split()}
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


def identity(shot, files):
    from .story import takes

    raw = files[shot["take"]]
    text = shot.get("spoken", shot.get("text", ""))
    need(
        type(text) == str and 0 < len(text) <= 480 and speech.WORD.search(text.lower()),
        "missing spoken transcript",
    )
    return dict(
        schema="voxel.phones/1",
        samples=len(takes(raw)) // 2,
        role=shot["speaker"],
        text=text,
        audio_sha256=digest(raw),
    )


def validated(shot, files):
    from .store import decode

    ident = identity(shot, files)
    timing = decode(files[shot["timing"]])
    need(
        stable(timing["identity"]) == stable(ident),
        "timing does not match take, speaker or transcript",
    )
    need(
        isinstance(timing["engine"], str) and timing["engine"], "timing needs a source"
    )
    words = timing["words"]
    need(
        [w["word"] for w in words] == speech.WORD.findall(ident["text"].lower()),
        "wrong words in timing",
    )
    end = 0
    for word in words:
        need(word["phones"], "empty timing word")
        for symbol, a, b in word["phones"]:
            need(
                symbol in SHAPES
                and type(a) == type(b) == int
                and end <= a < b <= ident["samples"],
                "invalid aligned phone",
            )
            end = b
    return words


def align(src, out):
    from .story import snapshot, takes, validate

    doc, files = snapshot(src)
    made = used = 0
    for shot in doc["shots"]:
        if "speaker" not in shot or "take" not in shot:
            continue
        if "timing" in shot:
            used += 1
            continue
        ident = identity(shot, files)
        name = "phones_" + digest(stable(ident))[:32] + ".json"
        if name not in files:
            try:
                import numpy as np
                import pocketsphinx  # noqa: F401
            except ImportError as e:
                raise ValueError(
                    "English story alignment needs NumPy, SciPy and pocketsphinx 5"
                ) from e
            pcm = takes(files[shot["take"]])
            samples = np.frombuffer(pcm, "<i2").astype(float) / 32768
            need(np.max(abs(samples)) > 0.001, "silent take")
            need(
                len(speech.WORD.findall(ident["text"].lower())) > 0
                and not any(
                    c.isdigit() or (c.isalpha() and not c.isascii())
                    for c in ident["text"]
                ),
                "spell out English words for alignment",
            )
            raw = stable(speech.align(samples, ident))
            need(len(raw) <= 1024**2, "timing file too large")
            files[name] = raw
            made += 1
        else:
            used += 1
        shot["spoken"] = ident["text"]
        shot["timing"] = name
    need(made + used, "no voiced actors to align")
    need(
        sum(map(len, files.values())) <= 128 * 1024**2 and len(stable(doc)) <= 2**21,
        "aligned project too large",
    )
    validate(doc, files)
    from .story import write_source

    folder = write_source(doc, files, out)
    return dict(folder=folder, generated=made, reused=used, rendered_frames=0)


def track(shot, files):
    """Triangular anticipation by 48 kHz sample, with forced bilabial closures."""
    words = validated(shot, files)
    n = shot["frames"]
    start = shot.get("offset", 0)
    step = speech.STEP
    values = [[0.0] * 5 for _ in range(n)]
    closed = set()
    for word in words:
        for symbol, a, b in word["phones"]:
            shape = SHAPES[symbol]
            if shape == "A":
                closed.add(start + (a + b) // (2 * step))
            for i in range(max(0, a // step - 1), min(n - start, b // step + 2)):
                mid = i * step + step // 2
                w = max(0, 1 - max(a - mid, mid - b, 0) / (0.94 * step))
                if shape == "A" and a <= mid < b:
                    closed.add(start + i)
                row = values[start + i]
                for j, v in enumerate(SHAPE[shape]):
                    row[j] += v * w
                row[4] += w
    return [
        [0.0, 0.0, 0.0, 0.0]
        if i in closed
        else [round(v / max(1, row[4]), 4) for v in row[:4]]
        for i, row in enumerate(values)
    ]
