"""Assemble cached video, timed captions and audio. Inspect the actual deliverable."""

import subprocess as sp, json, numpy as np, re, textwrap, math
from .timeline import need
from .jobs import ROOT, verify_video, probe
from .format import dimensions, sampling, bitrate
from .sound import mix
from . import qc


def stamp(i):
    m = round(i / 48)
    return f"{m // 3600000:02d}:{m // 60000 % 60:02d}:{m // 1000 % 60:02d},{m % 1000:03d}"


def srt_time(seconds):
    m = max(0, round(float(seconds) * 1000))
    return f"{m // 3600000:02d}:{m // 60000 % 60:02d}:{m // 1000 % 60:02d},{m % 1000:03d}"


def wrap(words):
    words = " ".join(words.split())
    if len(words) <= 26 or len(words) > 52:
        return textwrap.wrap(words, width=26)
    candidates = [
        (words[:i], words[i + 1 :])
        for i, k in enumerate(words)
        if k == " " and max(i, len(words) - i - 1) <= 26
    ]
    if not candidates:
        return textwrap.wrap(words, width=26)
    return min(
        candidates,
        key=lambda pair: abs(len(pair[0]) - len(pair[1])) - (6 if pair[0][-1] in ".,!?" else 0),
    )


def caption_text(cues):
    rows = []
    for cue in cues:
        lines = wrap(cue["words"])
        need(lines, "empty subtitle")
        chunks = ["\n".join(lines[i : i + 2]) for i in range(0, len(lines), 2)]
        weight = sum(map(len, chunks))
        start = cue["start"]
        used = 0
        for text in chunks:
            used += len(text)
            end = cue["start"] + round((cue["end"] - cue["start"]) * used / weight)
            need(end - start >= 480, "empty subtitle span")
            rows.append(f"{len(rows) + 1}\n{stamp(start)} --> {stamp(end)}\n{text}\n\n")
            start = end
    return "".join(rows)


def measure(file):
    log = sp.run(
        [
            "ffmpeg",
            "-nostdin",
            "-hide_banner",
            "-xerror",
            "-i",
            file,
            "-vn",
            "-af",
            "ebur128=peak=true",
            "-f",
            "null",
            "-",
        ],
        check=True,
        capture_output=True,
        text=True,
    ).stderr.split("Summary:")[-1]
    loud = float(re.search(r"I:\s+([-+.0-9]+) LUFS", log)[1])
    peak = float(re.search(r"Peak:\s+([-+.0-9]+|\-inf) dBFS", log)[1])
    need(math.isfinite(peak), "silent master")
    return loud, peak


def _hex_rgb(code, fallback=(255, 196, 64)):
    if not code or not re.fullmatch("#[0-9a-fA-F]{6}", code):
        return fallback
    return (int(code[1:3], 16), int(code[3:5], 16), int(code[5:7], 16))


def render_overlays(p, w, out):
    """Render safe-zone-clamped PNG cards for project overlays (system displays, titles, callouts)."""
    overlays = p.p.get("overlays", [])
    if not overlays:
        return []
    from PIL import Image, ImageDraw, ImageFont

    w, h = dimensions(p, w)
    font_path = ROOT / "fonts" / "BarlowCondensed_700Bold.ttf"
    scale = min(w, h) / 1080.0
    cards = []
    for idx, ov in enumerate(overlays):
        img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        style = ov.get("style", "system")
        accent = _hex_rgb(ov.get("accent"), (255, 196, 64))
        y_frac = min(0.70, max(0.10, float(ov.get("y", 0.20))))
        # Respect 9:16 mobile safe zone (clear of rightmost 15% UI gutter)
        left = int(w * 0.06)
        right = int(w * (0.84 if w < h else 0.94))
        box_w = right - left
        cy = int(h * y_frac)
        title = ov["title"].strip()
        subtitle = str(ov.get("subtitle", "")).strip()
        badge = str(ov.get("badge", "SYSTEM DISPLAY" if style == "system" else "")).strip()

        def fit(text, px):
            for size in range(max(6, round(px * scale)), max(4, round(20 * scale)) - 1, -1):
                font = ImageFont.truetype(str(font_path), size)
                if draw.textlength(text, font=font) <= box_w - 32 * scale:
                    return font
            raise ValueError("shorten overlay: " + text)

        f_badge = fit(badge.upper(), 26)
        f_title = fit(title, 58 if style == "title" else 48)
        f_sub = fit(subtitle, 34)
        pad_y = round(16 * scale)
        card_h = round(
            (
                42
                + (34 if badge else 0)
                + (68 if style == "title" else 58)
                + (44 if subtitle else 0)
            )
            * scale
        )
        top = max(int(h * 0.10), min(int(h * 0.70) - card_h, cy - card_h // 2))
        bot = top + card_h
        rad = max(6, int(16 * scale))

        # Translucent dark panel + accent border + top highlight bar
        draw.rounded_rectangle(
            [left, top, right, bot],
            radius=rad,
            fill=(14, 16, 26, 218),
            outline=(*accent, 235),
            width=max(2, int(4 * scale)),
        )
        draw.rectangle(
            [left + rad, top + max(2, int(4 * scale)), right - rad, top + max(5, int(10 * scale))],
            fill=(*accent, 240),
        )
        cx = left + box_w // 2
        cur_y = top + pad_y
        if badge:
            draw.text((cx, cur_y), badge.upper(), font=f_badge, fill=(*accent, 255), anchor="ma")
            cur_y += int(34 * scale)
        draw.text((cx, cur_y), title, font=f_title, fill=(248, 250, 255, 255), anchor="ma")
        if subtitle:
            cur_y += int((62 if style == "title" else 54) * scale)
            draw.text((cx, cur_y), subtitle, font=f_sub, fill=(*accent, 255), anchor="ma")

        png = out / f"overlay_{idx:02d}.png"
        img.save(png)
        cards.append((png, float(ov["start"]), float(ov["end"])))
    return cards


def assemble(p, parts, w, out, captions, trim=0):
    out.mkdir(parents=True, exist_ok=True)
    rate = bitrate(p, w)
    mix(p, out)
    listing = out / "edit.txt"
    listing.write_text(
        "".join(
            "file '../../cache/"
            + s["key"]
            + ".mp4'\nduration "
            + format(s["frames"] / p.fps, ".9f")
            + "\n"
            for s in parts
        )
    )
    qc.scan(p, out)
    loud, peak = measure(out / "mix.wav")
    need(-65 < loud < 0 and peak < 0, "clipped or invalid premaster")
    subs,burn_srt,cap_mode = subtitles(p,out)
    return encode(p,parts,w,out,captions,trim,rate,loud,peak,subs,burn_srt,cap_mode)


def subtitles(p,out):
    from .speech import phrases
    cap_mode = p.p.get("captions", "lines")
    cues = [row for c in p.cues for row in phrases(c)] if cap_mode=="phrase" else p.cues
    subs = caption_text(cues)
    (out / "dialogue.srt").write_text(subs, encoding="utf8")
    emphasis = [str(k) for k in p.p.get("emphasis", []) if k]
    burn_srt = "dialogue.srt"
    if cap_mode == "word_pop" and p.cues:
        pop_rows = []
        idx_c = 1
        for c in p.cues:
            for span in c["wordSpans"]:
                word = span["word"]
                ws,we = span["start"]/48000,span["end"]/48000
                need(round(ws*1000)<round(we*1000),"word caption shorter than 1 ms")
                txt = word.upper() if any(e.lower() in word.lower() for e in emphasis) else word
                pop_rows.append(f"{idx_c}\n{srt_time(ws)} --> {srt_time(we)}\n{txt}\n")
                idx_c += 1
        if pop_rows:
            (out / "pops.srt").write_text("\n".join(pop_rows), encoding="utf8")
            burn_srt = "pops.srt"
    elif emphasis and subs:
        emph_subs = subs
        for kw in emphasis:
            emph_subs = re.sub(
                r"(?<![A-Za-z0-9_])(" + re.escape(kw) + r")(?![A-Za-z0-9_])",
                lambda m: "{\\c&H40D7FF&}" + m.group(1) + "{\\c}",
                emph_subs,
                flags=re.IGNORECASE,
            )
        (out / "dialogue.srt").write_text(emph_subs, encoding="utf8")
        subs = emph_subs
    return subs,burn_srt,cap_mode


def caption_environment():
    """Keep Fontconfig writes local even with a read-only home directory."""
    import os
    cache = ROOT / "build" / "xdg"
    cache.mkdir(parents=True, exist_ok=True)
    return dict(os.environ, XDG_CACHE_HOME=str(cache.resolve()))


def encode(p,parts,w,out,captions,trim,rate,loud,peak,subs,burn_srt,cap_mode):
    cards = render_overlays(p, w, out)
    margin_v = int(p.p.get("captionSafeY", 62 if p.inverse_aspect > 1 else 24))
    mode_styles = {
        "lines": f"FontName=Barlow Condensed,Bold=1,FontSize=13,Outline=1.35,Shadow=0.6,PrimaryColour=&H00EFFBFF,OutlineColour=&H00241013,MarginV={margin_v},MarginL=18,MarginR=28,Alignment=2",
        "phrase": f"FontName=Barlow Condensed,Bold=1,FontSize={15 if p.inverse_aspect>1 else 19},Outline=1.6,Shadow=0.6,PrimaryColour=&H00EFFBFF,OutlineColour=&H00241013,MarginV={margin_v},MarginL=18,MarginR=28,Alignment=2",
        "word_pop": f"FontName=Barlow Condensed,Bold=1,FontSize=17,Outline=1.8,Shadow=0.8,PrimaryColour=&H00FFFFFF,OutlineColour=&H00121018,MarginV={max(margin_v, 36)},MarginL=18,MarginR=28,Alignment=2",
        "impact": f"FontName=Barlow Condensed,Bold=1,FontSize=18,Outline=2.0,Shadow=0.9,PrimaryColour=&H0040D7FF,OutlineColour=&H00100820,MarginV={max(margin_v, 32)},MarginL=18,MarginR=28,Alignment=2",
        "whisper": f"FontName=Barlow Condensed,Italic=1,FontSize=11,Outline=1.1,Shadow=0.4,PrimaryColour=&H00D8DCE6,OutlineColour=&H001A1420,MarginV={margin_v},MarginL=16,MarginR=16,Alignment=2",
        "system": f"FontName=Barlow Condensed,Bold=1,FontSize=14,Outline=1.5,Shadow=0.6,PrimaryColour=&H00FFE56E,OutlineColour=&H00201008,MarginV={max(margin_v, 28)},MarginL=18,MarginR=28,Alignment=2",
    }
    style = mode_styles.get(cap_mode, mode_styles["lines"])
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-y",
        "-nostdin",
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        "edit.txt",
        "-i",
        "mix.wav",
    ]
    for png, _, _ in cards:
        cmd += ["-i", png.name]

    has_subs = bool(captions and subs)
    if cards or has_subs or w >= 720:
        filters = []
        v_in = "[0:v]"
        for idx, (_, t0, t1) in enumerate(cards):
            v_out = f"[ov{idx}]"
            filters.append(
                f"{v_in}[{idx + 2}:v]overlay=0:0:enable='gte(t,{t0:.8f})*lt(t,{t1:.8f})'{v_out}"
            )
            v_in = v_out
        if has_subs:
            filters.append(
                f"{v_in}subtitles={burn_srt}:fontsdir=../../fonts:force_style='{style}'[vfinal]"
            )
            v_in = "[vfinal]"
        if filters:
            cmd += ["-filter_complex", ";".join(filters)]
        else:
            v_in = "0:v"
        cmd += [
            "-map",
            v_in,
            "-map",
            "1:a",
            "-c:v",
            "libx264",
            "-profile:v",
            "high",
            "-level:v",
            "4.0",
            "-pix_fmt",
            "yuv420p",
            "-colorspace",
            "bt709",
            "-color_primaries",
            "bt709",
            "-color_trc",
            "bt709",
            "-b:v" if w == 720 or rate else "-crf",
            f"{rate}k" if rate else ("1250k" if w == 720 else "18"),
            "-maxrate",
            f"{2*rate}k" if rate else ("2500k" if w == 720 else "8M"),
            "-bufsize",
            f"{4*rate}k" if rate else ("5M" if w == 720 else "16M"),
            "-g",
            "60",
            "-keyint_min",
            "60",
            "-sc_threshold",
            "0",
            "-bf",
            "2",
            "-flags",
            "+cgop",
            "-x264-params",
            "colorprim=bt709:transfer=bt709:colormatrix=bt709:b-pyramid=none:open-gop=0:scenecut=0:keyint=60:min-keyint=60",
            "-vsync",
            "cfr",
            "-threads",
            "4",
            "-preset",
            "medium",
        ]
    else:
        cmd += ["-map", "0:v", "-map", "1:a", "-c:v", "copy"]

    # The 96 kb/s AAC path needs extra headroom for decoded transients.
    ceiling = .64 if rate else .76
    gain = min(18, -15 + trim - loud)
    for attempt in range(3):
        af = (
            f"volume={gain:.3f}dB,aresample=192000,"
            f"alimiter=limit={ceiling}:attack=4:release=50:level=false:latency=true,"
            f"aresample=48000,apad=whole_len={p.samples},atrim=end_sample={p.samples},asetpts=N/SR/TB"
        )
        sp.run(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-y",
                "-i",
                out / "mix.wav",
                "-af",
                af,
                "-c:a",
                "pcm_s24le",
                out / "master.wav",
            ],
            check=True,
        )
        measured, tp = measure(out / "master.wav")
        error = -15 + trim - measured
        if abs(error) <= 0.25 or attempt == 2:
            break
        gain = min(18, gain + error)
    need(-16.2 <= measured <= -13.8 and tp <= -1, "premux level gate: " + str((measured, tp)))
    cmd[cmd.index("mix.wav")] = "master.wav"
    cmd += [
        "-metadata",
        "title=" + p.p["title"],
        "-c:a",
        "aac",
        "-ar",
        "48000",
        "-b:a",
        "96k" if rate else ("144k" if w == 720 else "192k"),
        "-movflags",
        "+faststart",
        "pending.mp4",
    ]
    video = out / "pending.mp4"
    env = caption_environment() if has_subs else None
    if rate:
        # Run the same overlay and caption graph on both passes. Stats stay in staging.
        import os, tempfile
        from pathlib import Path

        limit = int(p.p["maxMB"] * 1_000_000)
        with tempfile.TemporaryDirectory(dir=out) as tmp:
            stats = ["-passlogfile", str((Path(tmp) / "rate").resolve())]
            for _ in range(3):
                cmd[cmd.index("-b:v") + 1] = f"{rate}k"
                first = cmd[: cmd.index("-metadata")]
                first += [*stats, "-pass", "1", "-an", "-f", "null", os.devnull]
                sp.run(first, check=True, cwd=out, env=env)
                sp.run(cmd[:-1] + [*stats, "-pass", "2", cmd[-1]], check=True, cwd=out, env=env)
                actual = video.stat().st_size
                if actual <= limit:
                    break
                rate = int(rate * limit / actual * 0.94)
                need(rate >= 320, "maxMB exceeded, raise the file budget")
            need(actual <= limit, "size gate failed, previous master preserved")
    else:
        sp.run(cmd, check=True, cwd=out, env=env)
    verify_video(video, dimensions(p, w)[0], p.fps, p.frames, True, dimensions(p, w)[1])
    return video, dict(
        video_target_kbps=rate,
        premux_frames=p.frames,
        input_lufs=loud,
        audio_filter=af,
        input_peak=peak,
        master_gain_db=round(gain, 2),
        expected_lufs=measured,
        premux_peak=tp,
        history_trim_db=trim,
    )


def audit(p, video, w):
    verify_video(video, dimensions(p, w)[0], p.fps, p.frames, True, dimensions(p, w)[1])
    pts = sp.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v",
            "-show_entries",
            "packet=pts_time",
            "-of",
            "csv=p=0",
            video,
        ],
        text=True,
    )
    stamps = sorted(float(x.split(",")[0]) for x in pts.splitlines() if x.strip())
    need(
        len(stamps) == p.frames and max(abs(v - i / p.fps) for i, v in enumerate(stamps)) < 0.0001,
        "inconsistent timestamps",
    )
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-xerror",
        "-threads",
        "3",
        "-i",
        video,
        "-an",
        "-filter_threads",
        "1",
        "-vf",
        "scale=90:160,format=gray",
        "-f",
        "rawvideo",
        "pipe:1",
    ]
    flags = p.flags.copy()
    context = []
    holds = {s["id"] for s in p.p["shots"] if s.get("plannedHold")}
    results = []
    prev = None
    count = 0
    longest = 0
    with sp.Popen(cmd, stdout=sp.PIPE) as proc:
        for sid, a, b, _, _ in p.shots:
            values = []
            still = 0
            maxstill = 0
            dark = 0
            for j in range(a, b):
                raw = proc.stdout.read(14400)
                need(len(raw) == 14400, "partial decoded frame")
                small = np.frombuffer(raw, np.uint8).astype(np.int16)
                count += 1
                if j > a:
                    diff = float(abs(small - prev).mean())
                    values.append(diff)
                    still = still + 1 if diff < 0.08 else 0
                    maxstill = max(still, maxstill)
                if small.mean() < 4:
                    dark += 1
                prev = small
            peak = max(values, default=0)
            median = float(np.median(values)) if values else 0
            if peak > max(18, median * 6) and (a + values.index(peak) + 1) < p.frames - round(
                p.fps * p.p.get("fadeOut", 0.2)
            ):
                flags.append(
                    f"{sid} review motion or flash at {(a + values.index(peak) + 1) / p.fps:.2f}s"
                )
            if maxstill >= p.fps * 0.4:
                (context if sid in holds else flags).append(sid + " possible freeze")
            if dark >= p.fps * 0.4:
                flags.append(sid + " check dark hold")
            longest = max(longest, maxstill)
            results.append(
                dict(id=sid, peak=round(peak, 3), median=round(median, 3), static_frames=maxstill)
            )
        need(not proc.stdout.read(1) and proc.wait() == 0, "unexpected stream end")
    speech_check = None
    if p.cues:
        from .audio_review import audit as audio_audit
        speech_check = audio_audit(p,video)
        for issue in speech_check["issues"]:
            flags.append(issue["line"]+" "+issue["code"])
        if w >= 720 and "speechQC" in p.p:
            failures = [x for x in speech_check["issues"] if x["code"]!="review_timbre"]
            need(not failures,"decoded speech gate failed "+str(failures))
    loud, peak = measure(video)
    if loud < -16.2 or loud > -13.8:
        flags.append("review mix loudness")
    if peak > -1:
        flags.append("review true peak")
    from tools import frame_audit as _fa

    _proj = video.parent / "resolved.json"
    _proj.write_text(json.dumps(p.p, indent=2))
    board = {i: None for _, a, b, *_ in p.shots for i in (a, (a + b) // 2, b - 1)}
    _rep = _fa.audit_video(
        video_path=video,
        grid=(p.fps, p.frames, board),
        project_path=_proj,
        step=1.0,
        report_path=video.parent / "frame_audit.json",
        sheet_path=video.parent / "frame_audit_flags.png",
    )
    (video.parent / "storyboard.json").write_text(json.dumps(board))
    for _iss in _rep.get("issues", []):
        for issue in _iss["flags"]:
            t, sid = _iss["t"], _iss["shot"]
            planned = (sid in holds and issue.startswith("FROZEN_FRAME")) or (
                issue.startswith(("WHITEOUT_FLASH", "BLACKOUT_FRAME"))
                and any(lo <= t < hi for lo, hi in p.p.get("intentionalBlank", [])))
            # The renderer forces the last sample to zero for a positive fade.
            endpoint = (_iss["frame"] == p.frames - 1 and p.p.get("fadeOut", .2) > 0
                        and _iss["metrics"]["dark_frac"] >= .998
                        and issue.startswith("CAMERA_BLOCKAGE"))
            if endpoint:
                context.append(f"{sid} fade to black at frame {p.frames - 1}")
            else:
                (context if planned else flags).append(f"frame_audit t={t:.3f}s ({sid}): {issue}")
    for _si in _rep.get("script_issues", []):
        flags.append(f"script_audit: {_si}")
    if w >= 720:
        if bitrate(p, w):
            need(video.stat().st_size <= p.p["maxMB"] * 1_000_000, "file exceeds maxMB")
        stream = next(s for s in probe(video) if s["codec_type"] == "video")
        need(
            all(
                stream.get(k) == "bt709"
                for k in ("color_space", "color_transfer", "color_primaries")
            ),
            "incorrect output color tags",
        )
        keys = sp.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_entries",
                "packet=pts_time,flags",
                "-of",
                "csv=p=0",
                video,
            ],
            text=True,
        )
        frames = sorted(
            round(float(row.split(",")[0]) * p.fps) for row in keys.splitlines() if "K" in row
        )
        need(frames == list(range(0, p.frames, 2 * p.fps)), "irregular keyframe interval")
        need(
            -16.2 <= loud <= -13.8 and peak <= -1,
            "final loudness/peak gate failed: " + str((loud, peak)),
        )
    return dict(
        audio_review=speech_check,
        frames=count,
        storyboard_samples=len(board),
        planned_findings=context,
        audit_samples=_rep["frames_checked"],
        bytes=video.stat().st_size,
        fps=p.fps,
        seconds=count / p.fps,
        width=dimensions(p, w)[0],
        height=dimensions(p, w)[1],
        supersample=sampling(p, w),
        true_peak_dbtp=peak,
        lufs=loud,
        flags=flags,
        motion=results,
        max_static_frames=longest,
        contacts=p.metrics,
        world=p.world,
        visual=p.visual,
        environment=p.environment,
        evidence=p.evidence,
    )
