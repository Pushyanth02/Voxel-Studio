"""Optional, isolated adapter for ETH Zurich's artificial-but-natural-voices preprocessing."""

import argparse, json, subprocess, re, shutil, tempfile
from pathlib import Path

STAGES = [
    ("demucs", "split_audio"),
    ("demucs", "track_separation"),
    ("denoiser", "denoising"),
    ("demucs", "diarization"),
    ("tts", "speaker_embedding"),
]


def plan(repo, source, dataset, out):
    if not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_-]*", dataset):
        raise ValueError("invalid dataset id")
    if not (repo / "preprocess.py").is_file():
        raise ValueError("expected upstream repository root")
    for p in (repo, source, out):
        if not re.fullmatch(r"[a-zA-Z0-9_./-]+", str(p)):
            raise ValueError("use simple local POSIX paths for the external preprocessing tools")
    return [
        [
            "conda",
            "run",
            "-n",
            env,
            "python",
            "preprocess.py",
            str(source),
            dataset,
            str(out),
            stage,
        ]
        for env, stage in STAGES
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ["repo", "source", "out"]:
        parser.add_argument(field, type=Path)
    parser.add_argument("--authorization", required=True)
    parser.add_argument("--execute", action="store_true")
    a = parser.parse_args()
    if not a.authorization.strip():
        parser.error("consent and rights record required")
    repo, source, out = [p.resolve() for p in [a.repo, a.source, a.out]]
    files = sorted(p for p in source.glob("*.wav") if p.is_file() and not p.is_symlink())
    if not files or out.exists():
        parser.error("provide WAV inputs and a new private output directory")
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp)
        commands = plan(repo, stage, "recordings", out)
        if not a.execute:
            print(json.dumps(commands, indent=2))
            return
        (stage / "recordings").mkdir()
        out.mkdir(parents=True, mode=0o700)
        for i, p in enumerate(files):
            shutil.copyfile(p, stage / "recordings" / f"clip{i:05d}.wav")
        meta = dict(
            authorization=a.authorization, sourceNames=[p.name for p in files], completed=[]
        )
        for cmd in commands:
            subprocess.run(cmd, check=True, cwd=repo)
            meta["completed"].append(cmd[-1])
            (out / "processing.json").write_text(json.dumps(meta, indent=2))
        print("Review separated voices and speaker identity before enrollment.")


if __name__ == "__main__":
    main()
