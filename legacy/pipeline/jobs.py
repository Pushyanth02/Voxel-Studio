"""Compile once, render changed shots, verify artifacts, then publish atomically."""

from pathlib import Path
from functools import lru_cache
import math, sys, os, subprocess as sp, shutil, hashlib, json, time, concurrent.futures, tempfile, platform
from .timeline import need
from .format import dimensions, sampling, shutter
from .resources import schedule

ROOT = Path(__file__).resolve().parents[1]


def sha(x):
    return hashlib.sha256(x).hexdigest()


def digest(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1024**2), b""):
            h.update(chunk)
    return h.hexdigest()


def version(cmd):
    return _version(tuple(cmd))


@lru_cache(maxsize=12)
def _version(cmd):
    return sp.check_output(cmd, stderr=sp.STDOUT).decode(errors="replace").splitlines()[0]


def compiler():
    return os.environ.get("CXX") or shutil.which("g++") or shutil.which("clang++")


def doctor():
    for name in ["ffmpeg", "ffprobe"]:
        need(shutil.which(name), name + " missing")
        print(version([name, "-version"]))
    need(
        "libx264" in sp.check_output(["ffmpeg", "-hide_banner", "-encoders"], text=True),
        "FFmpeg needs libx264",
    )
    need(
        " subtitles " in sp.check_output(["ffmpeg", "-hide_banner", "-filters"], text=True),
        "FFmpeg needs libass for captions",
    )
    filters = sp.check_output(["ffmpeg", "-hide_banner", "-filters"], text=True)
    for item in ("alimiter", "ebur128", "aresample", "overlay"):
        need(" " + item + " " in filters, "FFmpeg needs " + item)
    need(compiler(), "Install g++ or clang++")
    print(version([compiler(), "--version"]), platform.system(), platform.machine())


BUILD_FLAGS = ["-std=c++20", "-O3", "-fno-math-errno", "-Wno-narrowing"]


if os.name != "nt":
    BUILD_FLAGS.append("-pthread")


def wide_available():
    if (os.getenv("VOXEL_SIMD")=="0" or platform.system()!="Linux"
            or platform.machine() not in ("x86_64","amd64")):
        return False
    try:
        import numpy as np
        core=getattr(np,"_core",None) or np.core
        return bool(core._multiarray_umath.__cpu_features__.get("AVX2"))
    except (ImportError,AttributeError):
        return False


def build(*, portable=False):
    c = compiler()
    need(c, "Install a C++20 compiler or set CXX")
    engine = ROOT / "engine"
    flags = BUILD_FLAGS + (["-mavx2","-ffp-contract=off"] if not portable and wide_available() else [])
    keys = [
        version([c, "--version"]), *flags,
        platform.machine(),
        platform.system(),
        *[digest(p) for p in sorted(engine.glob("*")) if p.is_file()],
    ]
    out = (
        ROOT
        / "build"
        / ("cpu-" + sha(str(keys).encode())[:20] + (".exe" if os.name == "nt" else ""))
    )
    out.parent.mkdir(exist_ok=True)
    if not out.exists():
        tmp = out.with_name("pending-" + str(os.getpid()) + out.name)
        try:
            sp.run([c, *flags, str(engine / "main.cpp"), "-o", tmp], check=True)
        except sp.CalledProcessError:
            if "-mavx2" not in flags:
                raise
            print("AVX2 compilation failed. Trying portable CPU build.",file=sys.stderr)
            return build(portable=True)
        tmp.replace(out)
    return out


def probe(file):
    return json.loads(
        sp.check_output(["ffprobe", "-v", "error", "-show_streams", "-of", "json", file])
    )["streams"]


def verify_video(file, w, fps, count, with_sound=False, height=None):
    streams = probe(file)
    v = next(s for s in streams if s["codec_type"] == "video")
    need(
        (
            v["codec_name"],
            v["pix_fmt"],
            v["width"],
            v["height"],
            v["avg_frame_rate"],
            int(v["nb_frames"]),
        )
        == ("h264", "yuv420p", w, height or w * 16 // 9, f"{fps}/1", count),
        "invalid video " + str(file),
    )
    if with_sound:
        a = next(s for s in streams if s["codec_type"] == "audio")
        need(
            a["codec_name"] == "aac"
            and a["sample_rate"] == "48000"
            and a["channels"] == 2
            and abs(float(a["duration"]) - count / fps) <= 1 / fps + 0.000001
            and abs(float(a["start_time"])) < 0.001,
            "audio format or duration mismatch",
        )


def check_packet(worker, fingerprint, project, spec, edge, data):
    """One replaceable native check receipt per shot/profile. Never cache failures."""
    w, h = dimensions(project, 180)
    key = sha(f"{fingerprint}:{w}:{h}:".encode() + data)
    folder = ROOT / "build" / "checked" / project.id
    receipt = folder / f"{spec['id']}-{w}x{h}-{edge}.json"
    try:
        stored = json.loads(receipt.read_text())
        stats = stored["stats"]
        if (stored["key"] == key and isinstance(stats, list) and len(stats) == 4
                and all(type(v) is int and v >= 0 for v in stats)
                and stored["digest"] == sha((key + str(stats)).encode())):
            return stats, True
    except (OSError, ValueError, TypeError, KeyError):
        pass
    result = sp.run([worker, str(w), "check", str(h)], input=data, capture_output=True)
    need(result.returncode == 0,
         f"{spec['id']} {spec.get('protectFaces', [])}: " + result.stderr.decode(errors="replace"))
    stats = list(map(int, result.stderr.split()))
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        pending = Path(temp) / "check"
        pending.write_text(json.dumps(dict(key=key, stats=stats, digest=sha((key + str(stats)).encode()))))
        pending.replace(receipt)
    return stats, False


def plan(project, worker, edge=720, only=None):
    jobs = []
    project.profile = {}
    project.visual = {}
    fingerprint = digest(worker)
    for sh, spec in zip(project.shots, project.p["shots"]):
        if only is not None and sh[0] != only:
            continue
        data = project.packet(sh, edge)
        temporal, _ = shutter(project, spec, edge)
        stats, hit = check_packet(worker, fingerprint, project, spec, edge, data)
        frames, peak, baked, models = stats
        need(frames == sh[2] - sh[1], "bad worker frame count")
        project.profile[sh[0]] = dict(
            frames=frames,
            check_cached=hit,
            temporal_samples=temporal,
            source_pixels=frames
            * temporal
            * sampling(project, edge) ** 2
            * math.prod(dimensions(project, edge)),
            peak_boxes=peak,
            static_boxes=baked,
            models=models,
            packet_bytes=len(data),
        )
        if sh[0] in project.environment:
            project.profile[sh[0]]["environment"]=project.environment[sh[0]]
        if sh[0] in project.reviews:
            from .scout import check
            check(project,sh,spec,worker,data)
        jobs.append((sh[0], sh[2] - sh[1], data))
    need(jobs, "no matching shot")
    return jobs


def encoding(project, worker, w, draft=False):
    need(not draft or w<=540,"draft mode is limited to preview sizes")
    factor = sampling(project, w)
    w, h = dimensions(project, w)
    codec = [
        "-filter_threads",
        "1",
        "-vf",
        f"scale={w}:{h}:flags=lanczos+accurate_rnd:out_color_matrix=bt709,format=yuv420p",
        "-colorspace",
        "bt709",
        "-color_trc",
        "bt709",
        "-color_primaries",
        "bt709",
        "-c:v",
        "libx264",
        "-x264-params",
        "colorprim=bt709:transfer=bt709:colormatrix=bt709",
        "-preset",
        "veryfast",
        "-crf",
        "14",
        "-threads",
        "2",
    ]
    signature = json.dumps(
        [
            project.id,
            "draft" if draft else "production",
            digest(worker),
            w,
            h,
            factor,
            project.fps,
            version(["ffmpeg", "-version"]),
            codec,
        ]
    ).encode()
    return factor, w, h, codec, signature


def inspect_cache(jobs, signature):
    rows = []
    for sid, count, data in jobs:
        key = sha(signature + data)
        file = ROOT / "cache" / (key + ".mp4")
        receipt = file.with_suffix(".sha256")
        try:
            checksum = receipt.read_text() if receipt.is_file() else ""
            reuse = bool(checksum) and file.is_file() and digest(file) == checksum
        except (OSError, UnicodeError):
            reuse = False
        rows.append((sid, count, data, key, file, receipt, checksum if reuse else "", reuse))
    return rows


def estimate(project, worker, jobs, edge, workers=1, memory_mb=None, *, draft=False):
    rows = inspect_cache(jobs, encoding(project, worker, edge, draft)[-1])
    return dict(schedule=schedule(project,rows,edge,workers,memory_mb),
                quality="draft" if draft else "production",
                cached=[row[0] for row in rows if row[-1]],
                render=[row[0] for row in rows if not row[-1]],
                uncached_frames=sum(row[1] for row in rows if not row[-1]),
                source_pixels=sum(project.profile[row[0]]["source_pixels"] for row in rows if not row[-1]))


def render(project, worker, jobs, w, workers, budget=None, memory_mb=None, *, draft=False):
    edge=w
    cache = ROOT / "cache"
    cache.mkdir(exist_ok=True)
    factor, w, h, codec, signature = encoding(project, worker, w, draft)
    rows = inspect_cache(jobs, signature)
    if budget is not None:
        missing = sum(row[1] for row in rows if not row[-1])
        need(missing <= budget, f"{missing} uncached frames exceed budget {budget}")

    plan=schedule(project,rows,edge,workers,memory_mb)
    project.schedule=plan
    need(plan["fits"], f"render needs about {plan['peak_worker_mb']} MiB per worker, "
         f"budget is {plan['memory_budget_mb']} MiB. Reduce preview size or raise memory-mb.")
    env=dict(os.environ,VOXEL_CPU_THREADS=str(plan["threads_per_worker"] or 1))
    env.pop("VOXEL_RENDER_STATS",None)

    def segment(job):
        sid, count, data, key, file, receipt, checksum, reuse = job
        proof = file.with_suffix(".verified")
        start = time.monotonic()
        if not reuse:
            with tempfile.TemporaryDirectory(dir=cache) as temp:
                scene = Path(temp) / "packet"
                scene.write_bytes(data)
                video = Path(temp) / "clip.mp4"
                cmd = [
                    "ffmpeg",
                    "-nostdin",
                    "-v",
                    "error",
                    "-f",
                    "rawvideo",
                    "-pix_fmt",
                    "rgb24",
                    "-s",
                    f"{w*factor}x{h*factor}",
                    "-framerate",
                    str(project.fps),
                    "-i",
                    "pipe:0",
                    *codec,
                    video,
                ]
                with (
                    scene.open("rb") as feed,
                    sp.Popen(
                        [worker, str(w * factor), "draft" if draft else "render", str(h * factor)],
                        env=env,
                        stdin=feed,
                        stdout=sp.PIPE,
                    ) as raw,
                ):
                    try:
                        result = sp.run(cmd, stdin=raw.stdout)
                    finally:
                        raw.stdout.close()
                    need(raw.wait() == 0 and result.returncode == 0, sid + " render failed")
                verify_video(video, w, project.fps, count, height=h)
                video.replace(file)
                checksum = digest(file)
                pending = Path(temp)/"receipt"
                pending.write_text(checksum)
                pending.replace(receipt)
        # The key includes worker, codec, fps, geometry and packet. Bind the
        # successful stream probe to both it and the bytes rehashed above.
        verified = sha(f"probe1:{key}:{count}:{checksum}".encode()).encode()
        if not reuse or not proof.is_file() or proof.read_bytes() != verified:
            if reuse:
                verify_video(file, w, project.fps, count, height=h)
            with tempfile.TemporaryDirectory(dir=cache) as temp:
                staged = Path(temp) / "verified"
                staged.write_bytes(verified)
                staged.replace(proof)
        dt = round(time.monotonic() - start, 2)
        print(sid, "hit" if reuse else "rendered", dt, flush=True)
        return dict(id=sid, key=key, frames=count, seconds=dt, cached=reuse)

    with concurrent.futures.ThreadPoolExecutor(max(1,plan["workers"])) as pool:
        return list(pool.map(segment, rows))
