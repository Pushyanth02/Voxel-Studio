"""Local casting and post. No automatic cloning, cloud fallback or overwrites."""

import http.client, json, os, subprocess, tempfile, re
from pathlib import Path
from .timeline import need, read, label, audio
from .jobs import digest


def request(port, route, data, content="application/json"):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=180)
    headers = {"Content-Type": content}
    if port == 3900 and os.getenv("OMNIVOICE_API_KEY"):
        headers["Authorization"] = "Bearer " + os.environ["OMNIVOICE_API_KEY"]
    try:
        conn.request("POST", route, data, headers)
        reply = conn.getresponse()
        need(reply.status == 200, f"{route} returned {reply.status}")
        payload = reply.read(32000001)
        need(len(payload) <= 32000000, "split long takes")
        return payload
    finally:
        conn.close()


def synth(provider, words, voice, profile, folder):
    raw = folder / "raw.wav"
    if provider == "flite":
        need(voice in ("slt", "awb", "kal", "kal16", "rms"), "choose a flite voice")
        (folder / "input.txt").write_text(words, encoding="utf8")
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-nostdin",
                "-f",
                "lavfi",
                "-i",
                f"flite=textfile=input.txt:voice={voice}",
                raw,
            ],
            cwd=folder,
            check=True,
        )
    elif provider == "coqui":
        raw.write_bytes(request(8001, "/synthesize", json.dumps(dict(text=words))))
    elif provider == "voicestudio":
        need(
            profile.get("authorization", "").strip() and profile.get("model"),
            "record voice license/consent reference and model first",
        )
        raw.write_bytes(
            request(
                3900,
                "/v1/audio/speech",
                json.dumps(
                    dict(model=profile["model"], voice=voice, input=words, response_format="wav")
                ),
            )
        )
    else:
        raise ValueError("unsupported provider")
    return raw


def make(root, provider="takes", asr=False):
    from .continuity import coverage
    script = read(root / "project.json")
    coverage(script)
    if not script.get("dialogue"):
        return []
    cast = read(root / "voices.json") if (root / "voices.json").exists() else {}
    lines = {l[0]: l[1:] for l in read(root / "lines.json")}
    take_dir = root / "takes"
    take_dir.mkdir(exist_ok=True)
    report = []
    for e in script["dialogue"]:
        key = label(e["line"])
        actor, voice, a, b, words, _ = lines[key]
        if (root / "casting.json").exists():
            from tools.audio_director import expected_voice_for_actor

            need(
                expected_voice_for_actor(actor, read(root / "casting.json")) == voice.casefold(),
                key + " voice mismatch for " + actor,
            )
        take = e["take"]
        need(take in (1, 2), "choose take 1 or 2")
        target = take_dir / f"{key}{take}.wav"
        cfg = cast.get(actor, {})
        side = target.with_suffix(".source.json")
        speed = [a, b][take - 1]
        spec = dict(actor=actor, voice=voice, text=words, speed=speed, settings=cfg)
        if side.exists() and target.exists():
            meta = read(side)
            need(
                meta["source"] == spec and meta["sha256"] == digest(target),
                f"{key}: take changed or stale, version line or take",
            )
            need(
                provider in ("takes", meta["provider"]),
                key + " provider mismatch, version line or take",
            )
        if not target.exists():
            need(provider != "takes", f"place {target} or select --voice")
            need(0.65 <= speed <= 1.6, "speed outside range")
            with tempfile.TemporaryDirectory(dir=take_dir) as td:
                folder = Path(td).resolve()
                raw = synth(provider, words, voice, cfg, folder)
                filters = ["highpass=f=70"]
                if cfg.get("denoise"):
                    filters += ["afftdn=nf=-35"]
                filters += [
                    "acompressor=threshold=0.18:ratio=2:attack=8:release=90",
                    f"atempo={speed}",
                    "alimiter=limit=0.88:level=false:latency=true",
                ]
                result = folder / "dry.wav"
                subprocess.run(
                    [
                        "ffmpeg",
                        "-v",
                        "error",
                        "-nostdin",
                        "-protocol_whitelist",
                        "file,pipe",
                        "-f",
                        "wav",
                        "-i",
                        raw,
                        "-af",
                        ",".join(filters),
                        "-ar",
                        "48000",
                        "-ac",
                        "1",
                        "-c:a",
                        "pcm_s16le",
                        result,
                    ],
                    check=True,
                )
                audio(result)
                side.write_text(
                    json.dumps(
                        dict(provider=provider, source=spec, sha256=digest(result)), indent=2
                    )
                )
                result.replace(target)
        x = audio(target)
        item = dict(
            id=key,
            take=take,
            seconds=len(x) / 48000,
            sha256=digest(target),
            peak=float(abs(x).max()),
            provider=read(side)["provider"] if side.exists() else "supplied",
        )
        need(item["peak"] < 0.9999, key + " full-scale recording, inspect source")
        if asr:
            boundary = "vs" + item["sha256"][:20]
            body = (
                f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="check.wav"\r\nContent-Type: audio/wav\r\n\r\n'.encode()
                + target.read_bytes()
                + f"\r\n--{boundary}--\r\n".encode()
            )
            item["heard"] = json.loads(
                request(8000, "/transcribe", body, "multipart/form-data; boundary=" + boundary)
            )["text"]
            norm = lambda s: re.findall(r"\w+", s.casefold())
            item["match"] = norm(item["heard"]) == norm(words)
        report.append(item)
    return report
