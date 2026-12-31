"""Voxel Studio v1. One JSON response per command."""

import argparse
import json
import sys
from pathlib import Path

from core.store import ROOT, Store, need, path_checked


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def run(argv):
    parser = Parser()
    parser.add_argument("--store", type=Path, default=ROOT / ".v1-state")
    sub = parser.add_subparsers(required=True, dest="cmd")
    from core import pilot, review, rig_cli, voice_cli, workspace, story

    workspace.options(sub)
    story.options(sub)

    rig_cli.options(sub)
    pilot.options(sub)
    review.options(sub)
    voice_cli.options(sub)
    sub.add_parser("doctor")
    sub.add_parser("digest").add_argument("file", type=Path)
    audit = sub.add_parser("audit")
    audit.add_argument("folder", type=Path)
    audit.add_argument("--expect", required=True)
    asset = sub.add_parser("intake")
    asset.add_argument("file", type=Path)
    asset.add_argument("--policy", required=True, type=Path)
    asset.add_argument("--out", type=Path)
    f = sub.add_parser("freeze")
    f.add_argument("folder", type=Path)
    f.add_argument("--expect")
    f.add_argument("--budget", type=int, default=360)
    for name in ("status", "verify", "export", "rollback"):
        p = sub.add_parser(name)
        p.add_argument("project")
        if name == "verify":
            p.add_argument("--against", type=Path)
            p.add_argument("--budget", type=int, default=360)
        if name == "rollback":
            p.add_argument("--expect", required=True)
            p.add_argument("--target")
        if name == "export":
            p.add_argument("parent", type=Path)
            p.add_argument("--revision")
        if name == "status":
            p.add_argument("--deep", action="store_true")
    for cmd in (
        "rig-check",
        "pose",
        "preview",
        "fight-check",
        "fight-pose",
        "fight",
        "speech",
        "picture-scout",
    ):
        sub.choices[cmd].add_argument(
            "--style", choices=("block", "cinematic"), default="block"
        )
    for cmd in ("speech", "fight", "picture-scout"):
        sub.choices[cmd].add_argument("--guard-look")
        sub.choices[cmd].add_argument("--scout-look")
    a = parser.parse_args(argv)
    if a.cmd == "story":
        return story.perform(a)
    if a.cmd in ("workspace", "pack-check"):
        return workspace.perform(a)
    if hasattr(a, "guard_look"):
        a.looks = {}
        if a.guard_look is not None or a.scout_look is not None:
            from core.block import LOOKS

            need(a.style == "block", "wardrobes need block style")
            for role, look in (("guard", a.guard_look), ("scout", a.scout_look)):
                if look is not None:
                    need(look in LOOKS, "unknown wardrobe")
                    a.looks[role] = look
    if a.cmd in ("picture-plan", "picture-check", "picture-scout", "skin-study"):
        return review.perform(a)
    if a.cmd.startswith("speech"):
        return voice_cli.perform(a)
    if a.cmd in ("fight", "fight-check", "fight-pose"):
        return pilot.perform(a)
    if a.cmd in ("rig-check", "pose", "preview", "lineup"):
        return rig_cli.perform(a)
    if a.cmd == "digest":
        from core.store import file_hash

        file = path_checked(a.file)
        need(file.is_file(), "regular file required")
        return dict(sha256=file_hash(file), bytes=file.stat().st_size)
    if a.cmd == "audit":
        from core.intake import audit

        return audit(a.folder, a.expect)
    if a.cmd == "intake":
        from core.intake import intake

        return intake(a.file, a.policy, a.out)
    if a.cmd == "doctor":
        import importlib.util as util
        import shutil

        from core.native import package

        return dict(
            phase="M8.5",
            story=dict(schema=story.SCHEMA, max_frames=story.MAX, fps=30),
            workspace=dict(
                schema="voxel.workspace/1",
                pack="voxel.wardrobe/1",
                maximum_checkpoint_frames=30,
                default_frame_budget=30,
            ),
            body_styles=["block", "cinematic"],
            default_style="block",
            optional_speech={
                name: bool(util.find_spec(name)) for name in ("pocketsphinx", "vosk")
            },
            rig_profiles=["tall", "field"],
            intake=["VOX", "GLB"],
            legacy_files=len(package()),
            schema_read=[2],
            python=sys.version.split()[0],
            modules={
                name: bool(util.find_spec(name)) for name in ("numpy", "scipy", "PIL")
            },
            tools={
                name: bool(shutil.which(name))
                for name in ("g++", "clang++", "ffmpeg", "ffprobe", "blender")
            },
        )
    if a.cmd == "freeze":
        folder = path_checked(a.folder)
        return Store(a.store, folder.name).freeze(folder, a.expect, a.budget)
    state = Store(a.store, a.project)
    head = state.head()
    need(head, "project has no published revision")
    if a.cmd == "rollback":
        return state.rollback(a.expect, a.target)
    if a.cmd == "export":
        return state.export(a.parent, a.revision)
    if a.cmd == "verify":
        return state.verify(a.budget, a.against)
    rec = state.read(head["revision"], a.deep)
    return dict(
        **head,
        source_sha256=rec["source_sha256"],
        files=len(rec["files"]),
        object_check=a.deep,
        parent=rec["parent"],
        rgb_sha256=rec["rgb"]["sha256"],
        frames=rec["rgb"]["frames"],
        rendered_frames=0,
        worker_sha256=rec["environment"].get("worker_sha256"),
    )


if __name__ == "__main__":
    response = dict(schema="voxel.v1.agent/1", paid_calls=0)
    try:
        response.update(ok=True, result=run(sys.argv[1:]))
    except Exception as exc:
        response.update(
            ok=False, error=dict(kind=type(exc).__name__, message=str(exc)[:500])
        )
    print(json.dumps(response, separators=(",", ":"), allow_nan=False))
    sys.exit(0 if response["ok"] else 1)
