"""Optional local two-take synthesis. Does not overwrite recorded performances."""

import sys, json, wave, re
from pathlib import Path
import numpy as np
import onnxruntime as ort
from kokoro_onnx import Kokoro

project, models = map(Path, sys.argv[1:3])
options = ort.SessionOptions()
options.intra_op_num_threads = 3
model = ort.InferenceSession(
    str(models / "kokoro-v1.0.int8.onnx"),
    sess_options=options,
    providers=["CPUExecutionProvider"],
)
synth = Kokoro.from_session(model, str(models / "voices-v1.0.bin"))
(project / "takes").mkdir(exist_ok=True)
for key, actor, voice, a, b, words, direction in json.loads((project / "lines.json").read_text()):
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,63}", key):
        raise ValueError("Invalid voice line ID")
    for take, speed in enumerate([a, b], 1):
        target = project / "takes" / f"{key}{take}.wav"
        if target.exists():
            continue
        x, sr = synth.create(
            words, voice=voice, speed=speed, lang="en-gb" if voice.startswith("b") else "en-us"
        )
        ix = np.flatnonzero(abs(x) > 0.004)
        x = x[max(0, ix[0] - 800) : ix[-1] + 1900]
        print(key, take, len(x) / sr, flush=True)
        with wave.open(str(target), "wb") as f:
            f.setparams((1, 2, sr, 0, "NONE", "NONE"))
            f.writeframes((np.clip(x, -1, 1) * 32000).astype("<i2").tobytes())
