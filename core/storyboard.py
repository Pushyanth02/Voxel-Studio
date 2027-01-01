"""On-demand contact sheets, individual tile receipts and image metering."""

import io
import math
import subprocess as sp
from .media import worker_command
from .store import decode, digest, file_hash, key, need, path_checked, publish, stable


def meter(image):
    """Cheap feedback from the unscaled frame, before contact-sheet resampling."""
    import numpy as np

    pixels = np.asarray(image)
    y = np.asarray(image.convert("L"))
    p05, p50, p95 = np.percentile(y, (5, 50, 95))
    hot = float(np.mean(y >= 235))
    dark = float(np.mean(y <= 12))
    flags = []
    if hot > 0.08:
        flags.append("broad_highlights")
    if dark > 0.4:
        flags.append("deep_shadows")
    if p95 - p05 < 48:
        flags.append("low_contrast")
    return dict(
        luma_p05=round(float(p05), 2),
        luma_median=float(p50),
        luma_p95=round(float(p95), 2),
        bright_fraction=round(hot, 6),
        shadow_fraction=round(dark, 6),
        near_peak_channel_fraction=round(float(np.mean(pixels.max(axis=2) >= 245)), 6),
        review=flags,
    )


def cached(path):
    proof = path_checked(path.with_suffix(".json"))
    if path.is_file() and proof.is_file():
        try:
            data = decode(proof.read_bytes())
            rec = data["record"]
            if (
                key(rec) == data["checksum"]
                and rec["id"] == path.stem
                and rec["sha256"] == file_hash(path)
            ):
                return rec["metering"]
        except (KeyError, TypeError, ValueError):
            pass
    return None


def save(path, image, readings):
    buf = io.BytesIO()
    image.save(buf, "PNG", compress_level=2)
    payload = buf.getvalue()
    rec = dict(id=path.stem, sha256=digest(payload), metering=readings)
    publish(path, payload)
    publish(path.with_suffix(".json"), stable(dict(checksum=key(rec), record=rec)))


def scout(sequence, worker=None, profile=None):
    """Reuse identical shots, even across revisions, without trusting damaged tiles."""
    page = getattr(sequence.args, "page", 1)
    sample = getattr(sequence.args, "sample", "middle")
    pages = math.ceil(len(sequence.shots) / 48)
    need(1 <= page <= pages, "invalid scout page")
    first = (page - 1) * 48
    shots = sequence.shots[first : first + 48]
    n = len(shots)

    def index(shot):
        if sample == "impact" and shot.get("duel"):
            return shot["duel"][0]["frame"]
        return {"start": 0, "end": shot["frames"] - 1}.get(sample, shot["frames"] // 2)

    folder = path_checked(sequence.root / "scouts")

    ids = [
        key([sequence.view, sequence.runtime, spec, index(shot)])
        for spec, shot in zip(sequence.specs[first : first + n], shots)
    ]
    path = path_checked(folder / (key([first, ids]) + ".png"))
    readings = cached(path)
    if readings is not None:
        return dict(
            sheet=str(path),
            page=page,
            pages=pages,
            sample=sample,
            rendered_frames=0,
            cached=True,
            metering=readings,
            runtime_rechecked=worker is not None,
        )
    need(
        worker is not None,
        "no verified scout for this view, request a positive budget",
    )
    from PIL import Image

    tiles = {k: path_checked(folder / "tiles" / (k + ".png")) for k in ids}
    records = {k: cached(p) for k, p in tiles.items()}
    missing = sum(r is None for r in records.values())
    need(sequence.args.budget >= missing, f"scout needs {missing} new frames")
    w, h = profile["width"], profile["height"]
    ratio = min(1, 560 / w, 480 / h)
    tw, th = round(w * ratio), round(h * ratio)
    cols = math.ceil(math.sqrt(n * th * 1.75 / tw))
    cols = n if n <= 3 and tw >= th else min(cols, n)
    readings = []
    sheet = Image.new(
        "RGB",
        (cols * (tw + 6) - 6, math.ceil(n / cols) * (th + 6) - 6),
        (12, 18, 27),
    )
    for i, k in enumerate(ids):
        if records[k] is None:
            stage = sequence.stage(first + i)
            idx = index(shots[i])
            raw = sp.check_output(
                worker_command(worker, profile),
                input=(stage.header + stage.frame(idx)).encode(),
                timeout=60,
            )
            need(len(raw) == w * h * 3, "incomplete still")
            frame = Image.frombytes("RGB", (w, h), raw)
            reading = dict(frame=idx, **meter(frame))
            if stage.visibility:
                reading["visibility"] = stage.visibility
                if stage.visibility["missed_after"]:
                    reading["review"].append("face_visibility")
            tile = frame.resize((tw, th), Image.Resampling.LANCZOS)
            records[k] = reading
            save(tiles[k], tile, reading)
            sheet.paste(tile, (i % cols * (tw + 6), i // cols * (th + 6)))
        else:
            with Image.open(tiles[k]) as tile:
                sheet.paste(tile, (i % cols * (tw + 6), i // cols * (th + 6)))
        readings.append(dict(index=first + i, **records[k]))
    save(path, sheet, readings)
    return dict(
        sheet=str(path),
        page=page,
        pages=pages,
        sample=sample,
        rendered_frames=missing,
        cached=False,
        metering=readings,
        runtime_rechecked=True,
    )
