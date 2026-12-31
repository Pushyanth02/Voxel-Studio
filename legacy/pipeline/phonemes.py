"""Aligned ARPAbet segments in seconds on the selected, unpaused WAV."""
import math
import re

from .timeline import need

GROUPS = {
    "A": "P B M",
    "B": "CH D DH G HH JH K N NG R S SH T TH Y Z ZH DX NX Q",
    "C": "AE EH EY IH IY IX AX AH AXR ER AY",
    "D": "AA AW",
    "E": "AO OW OY",
    "F": "UH UW UX W",
    "G": "F V",
    "H": "L EL",
    "X": "SIL SP PAU",
}
SHAPES = {symbol: key for key, group in GROUPS.items() for symbol in group.split()}


def convert(data, key, seconds):
    need("audio_sha256" in data and "mouthCues" not in data,
         key + " aligned phonemes require audio_sha256 and no competing mouthCues")
    segments = data["phonemes"]
    need(isinstance(segments, list) and segments, key + " empty phoneme alignment")
    cues = []
    end = 0.
    for item in segments:
        start, stop = item["start"], item["end"]
        symbol = re.sub(r"[012]$", "", str(item["value"]).upper())
        need(symbol in SHAPES, key + " unknown phoneme " + symbol)
        need(all(type(x) in (int, float) and math.isfinite(x) for x in (start, stop))
             and end <= start < stop <= seconds + 1/48000,
             key + " invalid phoneme interval")
        cues.append(dict(start=start, end=stop, value=SHAPES[symbol]))
        end = stop
    return cues
