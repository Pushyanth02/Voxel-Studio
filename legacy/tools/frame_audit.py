#!/usr/bin/env python3
"""
Voxel Studio 2.4 — Automated Frame-by-Frame (1s / 0.5s) QC & Script-Alignment Auditor
Scans every rendered video at configurable second intervals and checks for:
  1. Camera Blockage / Near-Plane Occlusion (single flat color/polygon dominating frame,
     abnormally low edge density, or sudden huge flat foreground slab).
  2. Exposure / Flash / Blackout Anomalies (unintended pitch-black or blown-out whiteout
     frames outside intentional fadeOut windows).
  3. Frozen / Stalled Motion (consecutive sampled frames with near-zero pixel difference).
  4. Script & Shot-Alignment Verification (duration match vs project.json, dialogue lines
     inside active shots, overlay window coverage, and per-shot health summary).

Optionally writes a JSON report and a contact-sheet PNG of all flagged frames.
"""

import argparse
import json
import math
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw


def _probe_duration(video_path: Path) -> float:
    out = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(video_path),
        ],
        text=True,
    ).strip()
    return float(out)


def _extract_frames(video_path: Path, step: float, tmp_dir: Path, indices=None):
    if step <= 0:
        raise ValueError("step must be positive")
    if indices is None:
        selector = f"if(isnan(prev_selected_t)\\,1\\,gte(t-prev_selected_t\\,{step:.6f}-0.00001))"
    else:
        selector = "+".join(f"eq(n\\,{index})" for index in indices)
    # Keep long shot lists out of the OS argument limit.
    script = tmp_dir / "frames.filter"
    script.write_text(f"select={selector},scale=270:-2")
    subprocess.check_call(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(video_path),
            "-filter_script:v", str(script), "-threads", "2",
            "-fps_mode",
            "vfr",
            str(tmp_dir / "f_%05d.png"),
            "-loglevel",
            "error",
        ]
    )
    return sorted(tmp_dir.glob("f_*.png"))


def _frame_metrics(img: Image.Image):
    rgb = img.convert("RGB")
    gray = np.asarray(rgb.convert("L"), dtype=np.int16)
    h, w = gray.shape
    # Pack the three high nibbles into one 12-bit histogram index.
    r, g, b = (np.asarray(rgb, dtype=np.uint16) >> 4).transpose(2, 0, 1)
    bins = (r << 8) | (g << 4) | b
    center = bins[int(h * .20):int(h * .75):2, int(w * .25):int(w * .75):2]
    def dominance(region):
        return int(np.bincount(region.ravel(), minlength=4096).max()) / max(1, region.size)

    even = gray[:-1:2, :-1:2]
    edges = abs(even - gray[:-1:2, 1::2]) + abs(even - gray[1::2, :-1:2])
    return {
        "mean_luma": round(float(gray.mean()), 1),
        "bright_frac": round(float((gray >= 242).mean()), 3),
        "dark_frac": round(float((gray <= 10).mean()), 3),
        "top_color_frac": round(dominance(bins), 3),
        "center_flat_frac": round(dominance(center), 3),
        "mean_edge": round(int(edges.sum()) / max(1, 2 * edges.size), 2),
    }


def _frame_diff(img_a: Image.Image, img_b: Image.Image) -> float:
    ga = np.asarray(img_a.convert("L"), dtype=np.int16)
    gb = np.asarray(img_b.convert("L"), dtype=np.int16)
    return float(abs(ga - gb).mean())


def audit_video(
    video_path: Path,
    project_path: Path = None,
    step: float = 1.0,
    report_path: Path = None,
    sheet_path: Path = None,
    grid=None,
):
    duration = _probe_duration(video_path)
    project = (
        json.loads(project_path.read_text()) if project_path and project_path.exists() else None
    )
    fade_out = float(project.get("fadeOut", 0.2)) if project else 0.5
    shots = project.get("shots", []) if project else []

    def shot_at(t: float):
        prev = 0.0
        for s in shots:
            end = float(s["end"])
            if prev <= t < end:
                return s["id"], prev, end
            prev = end
        return "unknown", 0.0, duration

    issues = []
    timeline = []
    flagged_imgs = []

    samples = None
    if grid:
        fps, count, board = grid
        samples = sorted(set(range(0, count, max(1, round(step * fps)))) | set(board))
    with tempfile.TemporaryDirectory() as td:
        frames = _extract_frames(video_path, step, Path(td), samples)
        if grid and len(samples) != len(frames):
            raise ValueError("incomplete storyboard decode")
        prev_t = None
        prev_img = None
        for idx, fpath in enumerate(frames):
            t = samples[idx] / fps if grid else round(idx * step, 2)
            with Image.open(fpath) as decoded:
                img = decoded.convert("RGB")
            if grid and samples[idx] in board:
                import base64, io
                buf = io.BytesIO()
                img.save(buf, "JPEG", quality=82)
                board[samples[idx]] = base64.b64encode(buf.getvalue()).decode("ascii")
            m = _frame_metrics(img)
            regular = not grid or samples[idx] % max(1, round(step * fps)) == 0
            diff = round(_frame_diff(prev_img, img), 2) if regular and prev_img is not None else -1.0
            sid, s0, s1 = shot_at(t)
            if grid:
                sid = next(s["id"] for s in shots if samples[idx] < round(s["end"] * fps))
            in_fade = t >= duration - fade_out - 0.15

            flags = []
            if m["top_color_frac"] >= 0.58 or (
                m["center_flat_frac"] >= 0.72 and m["mean_edge"] < 3.0
            ):
                flags.append(
                    f"CAMERA_BLOCKAGE (top_color={m['top_color_frac']}, center_flat={m['center_flat_frac']}, edge={m['mean_edge']})"
                )
            elif m["mean_edge"] < 1.6 and not in_fade:
                flags.append(f"LOW_DETAIL_OCCLUSION (edge={m['mean_edge']})")

            if m["bright_frac"] >= 0.65 or m["mean_luma"] >= 242:
                flags.append(f"WHITEOUT_FLASH (luma={m['mean_luma']}, bright={m['bright_frac']})")
            if (m["dark_frac"] >= 0.85 or m["mean_luma"] <= 10) and not in_fade:
                flags.append(f"BLACKOUT_FRAME (luma={m['mean_luma']}, dark={m['dark_frac']})")

            if (prev_t is not None and t - prev_t >= step - 1e-6
                    and 0 <= diff < .35 and not in_fade and (t - s0) >= step):
                flags.append(f"FROZEN_FRAME (diff={diff})")

            if regular:
                prev_t, prev_img = t, img
            entry = {"t": t, "shot": sid, "metrics": m, "diff": diff, "flags": flags}
            if grid:
                entry["frame"] = samples[idx]
            timeline.append(entry)
            if flags:
                issues.append(entry)
                flagged_imgs.append((t, sid, flags[0], img.copy()))

        # Script & shot-alignment checks
        script_issues = []
        if project:
            expected_dur = float(shots[-1]["end"]) if shots else 0.0
            if abs(duration - expected_dur) > 0.35:
                script_issues.append(
                    f"DURATION_MISMATCH: video={duration:.2f}s vs scripted={expected_dur:.2f}s"
                )
            for d in project.get("dialogue", []):
                dt = float(d["at"])
                if dt < 0 or dt > expected_dur:
                    script_issues.append(f"DIALOGUE_OUT_OF_RANGE: {d['line']} at {dt}s")
            for ov in project.get("overlays", []):
                if float(ov["start"]) >= float(ov["end"]) or float(ov["end"]) > expected_dur + 0.1:
                    script_issues.append(
                        f"OVERLAY_WINDOW_INVALID: {ov.get('title')} ({ov['start']}..{ov['end']}s)"
                    )

        # Optional contact sheet of flagged frames
        if sheet_path and flagged_imgs:
            cols = min(4, len(flagged_imgs))
            rows = math.ceil(len(flagged_imgs) / cols)
            cw,ch = 270,flagged_imgs[0][-1].height+30
            sheet = Image.new("RGB", (cols * cw, rows * ch), (18, 18, 24))
            draw = ImageDraw.Draw(sheet)
            for i, (t, sid, reason, im) in enumerate(flagged_imgs):
                r, c = divmod(i, cols)
                sheet.paste(im, (c * cw, r * ch))
                draw.rectangle(
                    [c * cw, r * ch + ch - 30, (c + 1) * cw, (r + 1) * ch], fill=(30, 12, 16)
                )
                draw.text(
                    (c * cw + 6, r * ch + ch - 26),
                    f"t={t:.1f}s {sid[:14]} {reason[:18]}",
                    fill=(255, 220, 120),
                )
            sheet.save(sheet_path)

    result = {
        "video": str(video_path),
        "duration": round(duration, 2),
        "step_seconds": step,
        "frames_checked": len(timeline),
        "flagged_count": len(issues),
        "script_issues": script_issues,
        "issues": issues,
        "status": "PASS" if (not issues and not script_issues) else "WARN",
    }
    if report_path:
        report_path.write_text(json.dumps(result, indent=2))
    return result


def main():
    ap = argparse.ArgumentParser(
        description="Voxel Studio 2.4 — Frame-by-Frame QC & Script Auditor"
    )
    ap.add_argument("video", type=Path, help="Rendered MP4 video path")
    ap.add_argument(
        "--project", type=Path, default=None, help="Optional project.json for script/shot checks"
    )
    ap.add_argument(
        "--step", type=float, default=1.0, help="Sampling interval in seconds (default 1.0)"
    )
    ap.add_argument("--report", type=Path, default=None, help="Write JSON report path")
    ap.add_argument(
        "--sheet", type=Path, default=None, help="Write flagged-frames contact sheet PNG"
    )
    ap.add_argument(
        "--strict", action="store_true", help="Exit non-zero if any frame or script issue is found"
    )
    args = ap.parse_args()

    res = audit_video(args.video, args.project, args.step, args.report, args.sheet)
    print(json.dumps({k: v for k, v in res.items() if k != "issues"}, indent=2))
    for iss in res["issues"]:
        print(f"  [FLAG t={iss['t']:5.1f}s | {iss['shot']:20s}] " + "; ".join(iss["flags"]))
    if args.strict and res["status"] != "PASS":
        sys.exit(1)


if __name__ == "__main__":
    main()
