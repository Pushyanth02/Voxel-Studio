# Voxel Studio v1 · Phase 1

This development build adds project snapshots and asset intake (M0 and M1) to an intact Voxel Studio 5.0 installation. Use the same commands in Codex, Gemini or another workspace with local file and process access. Every operation runs locally. No account, network access, GPU, Blender or service credentials are needed.

## Start here

Unzip into a new directory. From the directory containing v1.py, run these commands on Python 3.10 or newer.

```sh
python v1.py doctor
python v1.py freeze legacy/projects/starter --budget 36
python v1.py status starter --deep
python v1.py export starter "working copy"
python v1.py verify starter --against "working copy/starter" --budget 36
```

The first freeze compiles the trusted 5.0 worker. New freezes and verification need a writable installation, C++20 compiler, NumPy, SciPy and Pillow (see legacy/requirements.txt). FFmpeg and ffprobe are used by 5.0 delivery. Doctor reports module and tool discovery. Status, export, rollback, intake, digest and audit use just the standard library. Prefix an operation with `--store PATH` to select a persistent local state directory outside the imported tree and legacy installation.

The 5.0 entry point is still `python legacy/agent.py`. Its normal release and review gates continue to apply. This build works with trusted local projects. Only run software from an installation you control. Keep personal state outside shared repositories, and back it up before recycling a workspace.

## Agent contract

Read stdout as one JSON object with schema `voxel.v1.agent/1`. Exit 0 gives `ok=true` and a result. Any failed operation exits nonzero with `ok=false` and error details. Read stderr separately for compiler output. CLI help is plain text.

* Freeze imports the supplied schema 2 folder by copying source files. Match the folder name to project.json's id. Only the root generated/ directory is excluded. Do not include credentials, private files or unrelated output in the source directory.
* Keep the returned revision token. Edit a separate exported copy. To publish a new revision, use `python v1.py freeze "working copy/starter" --expect CURRENT_REVISION`. A stale token blocks publication. Identical sources reuse the previous revision, including with `--budget 0`. This shortcut checks storage integrity. Use verify to check the runtime and pixels again.
* Read `python v1.py status starter` for revision, parent, undo, source and worker hashes. Add `--deep` to rehash all stored files. After a process stop, run deep status before retrying. A first write interrupted before publication has no HEAD and can be retried as a new freeze.
* `python v1.py rollback starter --expect CURRENT_REVISION` restores the previous HEAD. Specify `--target EARLIER_REVISION` for a particular snapshot. Rollback moves the stored pointer only. Export to a fresh parent to get a working copy of that revision. Exports refuse to replace a directory.
* Under .v1-state/PROJECT, HEAD selects a digest-checked revisions/ID/manifest.json file with parent, hashes, tool pins and RGB evidence. Immutable objects are reused inside that project. Locks are local OS advisory locks. Data is flushed before HEAD changes. Directory sync is used on POSIX. Orphaned staged files can remain after interruption. Network filesystems and simultaneous external modification are outside the tested scope.

### Comparison limits

Freeze and verify render every legacy frame at 12 fps, short edge 180 px, one native thread. Budget defaults to 360 frames, with an upper limit of 1,440 and a maximum of 360 per shot. Source limits are 1 GiB and 10,000 files. The comparison covers exact source files, packets and native RGB24, before encoding and sound. Conversion via vengi is excluded. Pins cover the legacy manifest and library, per-project files, Python executable, installed distributions, CPU identity, compiler executable and compiled worker. System libraries and drivers are outside the lock. A different machine may need a new baseline in a fresh store.

## Local asset intake

Inspect without writing by omitting --out. Use the included policy files only for the exact control editions. The external models are excluded. For your own model use `python v1.py digest MODEL` and a separate JSON policy based on controls/knight.json. Set its actual digest, title, author, source, evidence, license, local_use, metres_per_unit and source up axis. The VOX controls use an illustrative 5 cm cell pitch. GLB uses metres. The available license identifiers are owned, CC0-1.0, CC-BY-4.0 and custom. Confirm applicable rights and supply evidence yourself. The importer checks declarations and digests. It cannot adjudicate licenses or grant distribution rights.

```sh
python v1.py intake Knight.glb --policy controls/knight.json --out "working copy/starter/v1-assets/knight"
python v1.py audit "working copy/starter/v1-assets/knight" --expect LOCK_SHA256
```

Use the lock_sha256 from intake. Each output directory stores an unchanged original and assets.lock.json with a detailed inventory and rights record. A repeat audit checks the lock, resource and coverage. Set require to expected coverage fields, e.g. actions, joints, morph_targets, sockets or clip_names, to catch a changed edition. Each child of a project's reserved v1-assets directory is audited during a new freeze. Swap a model in a separate working copy, freeze it, then use rollback and export to recover the previous model.

Supported inputs are a single opaque VOX with RGBA or a self-contained GLB 2.0 with one BIN chunk, dense accessors and embedded PNG textures. Maximum input size is 32 MiB. Validation checks structure, references, animation dimensions, key times and declared coverage. It does not fully validate PNG decoding, bind poses or skin weights. Other formats, external resources, sparse accessors and glTF extensions need a separate adapter. Source axes, scales, pivots, joints, clips and materials stay in the original file. Socket names are candidates inferred from node names. No retargeting, rig playback, new renderer or speech synthesis is included. M2 will connect these inputs to the shared rig.

## Repeat the tests

```sh
python -m unittest discover -s tests -v
cd legacy
python -m unittest discover -s tests -v
```

Optional 5.0 tests require the separate Part 2 projects and vengi. Keep the original distribution, source projects and approved media backed up independently.
