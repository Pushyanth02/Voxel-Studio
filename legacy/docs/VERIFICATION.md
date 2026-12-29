# Verification and migration

The workflow archive is source only. The supplied films, voice recordings, cache, local reviewer decisions, history database, old project installers and compiled workers are excluded. The CPU renderer, templates, example scene descriptions, fonts with license, voxel library, tools, test suite and project guide are included.

## Repeatable checks

```sh
python studio.py doctor
python -m unittest discover -s tests
python studio.py validate -p starter --profile compact
python studio.py validate -p range --profile compact
python studio.py validate -p duel --profile compact
python studio.py validate -p catch --profile compact
python studio.py bundle -p range
```

For a new project run init and follow [the review sequence](../WORKFLOW.md). The tests cover phase continuity, stance, local sockets, invalid reach, conflicting props, shot-level occlusion, stale mouth data, exact cast IDs, offscreen speech, ballistic handoff, square rendering, other output geometries and review gates. The legacy Part 2 suite requires four external scene directories. The vengi interoperability test requires optional external tools. Both are skipped when unavailable.

## 5.0 checks

Run `python -m unittest discover -s tests -p test_v50.py`. Perform the [workspace examples](../START_HERE.md) in a clean installation. Check that a limited frame budget resumes without changing earlier clips. During review, compare each aspect against its own video digest. Attempt a master before review and check that it is refused. Test rollback using a separate scratch project. See [the release record](RELEASE_50.md).

## 4.8 checks

Run `python -m unittest discover -s tests -p test_v48.py`. See [the workspace smoke test](../START_HERE.md) and [the renderer benchmark](RENDER.md) for the clean-install, cache and timing procedures. Test a portable CPU build in a fresh folder with VOXEL_SIMD set to 0. Reuse an unchanged draft with --budget 0 and check result.assembly_cached. A damaged or missing caption sidecar should trigger reassembly from verified clips.

## 4.7 checks

Run `python -m unittest discover -s tests -p test_v47.py`. For end-to-end checking, first prepare the [Midnight example](SPEECH.md). Run `python -m tools.check_audio -p midnight` to replay three mix and decode passes and inject faults in temporary copies. The check requires distinct, non-overlapping recordings. See [4.7 verification results](RELEASE_47.md).

## 4.6 checks

```sh
python -m unittest discover -s tests -p test_v46.py
python agent.py validate -p lanterns --profile compact --strict
python agent.py validate -p workshop --profile compact --strict
python -m tools.check_environment
python agent.py compare -p lanterns
```

To check the control frames with an existing 4.5 installation, append `--reference /path/to/trusted/4.5/worker` to the environment checker. On Linux run `python -m tools.paired /path/to/trusted/4.5/worker` to compare the legacy catch scene. The default environment check needs only the 4.6 installation. See [results and limitations](RELEASE_46.md) and [ballot handling](ENVIRONMENT.md).

## 4.5 checks

```sh
python agent.py doctor
python agent.py inspect -p encore
python agent.py validate -p encore --profile compact --strict
python agent.py scout -p encore --boards
python -m tools.check_direction
```

The camera challenge uses tests/coverage45.json. Run it twice to compare native requests and cache hits. Read the [4.5 results](RELEASE_45.md) and the [portable agent contract](../AGENT_WORKFLOW.md).

## 4.4 checks

Read the [release results](RELEASE_44.md) and the [authoring guide](WORLD.md). The canine tool reads the two bundled fixtures in their original object order. The timing tool compares the same parcel designs with and without template packing.

```sh
python studio.py validate -p fetch --profile compact
python studio.py validate -p return --profile compact
python -m tools.check_canine
python -m tools.bench_assets
python -m tools.scale_check
```

## 4.3 checks

See [release results](RELEASE_43.md) for the measured comparison and fixture coverage. Also run the following from the source root.

```sh
python studio.py validate -p afterglow --profile compact
python studio.py validate -p phone --profile compact
python studio.py validate -p door --profile compact
python studio.py validate -p relay --profile compact
python -m tools.check_motion
python -m tools.benchmark
python -m tools.scale_check
```

The optional Linux speech benchmark uses libflite.so.1 and libflite_cmu_us_slt.so.1. Run `python -m tools.check_speech`. The regular suite uses self-contained signal fixtures and requires neither library.

## 4.1 checks

The scene compiler and the C++ worker were tested on Linux with Python 3.12, g++ 14.2 and FFmpeg 7.1.5. The unit suite ran 111 tests with 109 passing and two optional skips. Test coverage includes time-sampled frame counts, the first frame of a shot, deterministic surface marks, a changing forearm anchor, hand occupancy, unreachable poses, stride offsets, trail rotation, file budgets and template isolation.

The catch fixture passed the staged animatic, preview and compact runs. The 720p export has 120 frames at 30 fps, 1,182,821 bytes, −15.3 LUFS and −1.5 dBTP. The first shot used three time samples, with single samples for the other two. The 1.25 MB cap was checked on disk. A subsequent zero-budget run identified the existing compact export. Exact sizes and levels can change with tool versions. The archive contains no local review decisions.

## Earlier 4.0 checks

Tested with Python 3.12, g++ 14.2 and FFmpeg 7.1 on Linux. The suite ran 98 tests, with 96 passing and the two optional checks skipped. No approval receipts are distributed.

| Exercise | Dimensions | Rate | Frames | Integrated LUFS | True peak dBTP |
| --- | --- | --- | --- | --- | --- |
| Starter, staged compact export | 720 × 1280 | 30 | 90 | −16.0 | −2.3 |
| Range, staged compact export with 2× sampling | 1280 × 720 | 30 | 45 | −15.0 | −1.8 |
| Temporary square test, direct assembly, captions, overlay and synthetic test tone | 1080 × 1080 | 30 | 90 | −15.0 | −8.9 |

All three master audits returned an empty flag list. The square test also reused both cached shots with a zero-frame budget. Short tests exercise the code paths. Production-length memory use, all hardware, and every possible pose remain unverified.

The delivery audit decodes the video, checks timestamps, track duration and AAC stereo at 48 kHz, and measures loudness and true peak. At 720 and 1080 it checks BT.709 metadata, two-second keyframe intervals, −16.2 to −13.8 LUFS and ≤ −1 dBTP. Additional image heuristics sample at one-second intervals. Review warnings separately. Color metadata alone does not calibrate a monitor. Automatic checks cannot assess every lip shape, hand contact, voice identity or story decision.

## Migrating existing work

1. Keep the previous installation and exports. Copy one trusted schema-2 project folder into projects/ with a matching folder name and ID. Include its local recordings, voice and mouth data, model files and referenced WAVs. Keep original project inputs outside generated/. Remove stale generated assets from the copy. Use different IDs for independent cuts.
2. Select aspect and delivery explicitly. Existing projects without them use portrait and compact. The inputs, compiler, shared engine and font hashes determine revision identity. Rebuild all approvals here. Avoid editing shared presets for an individual film.
3. Keep manual step tracks or replace them with locomotion. Never author both. Inspect local hand targets under the new reach check. Evaluate old cut transitions and deliberate occlusions before enabling protectFaces. Use a new line ID after replacing synthesized audio. Re-align cues and compare the new edit against the approved reference.
4. Port bespoke C++ scenes by translating shot timing, keys and props into scene JSON or keeping them in a separate native project. This release does not convert existing video or arbitrary C++ into editable scenes. Story-specific designs and choreography remain project work.
5. Use studio.py as the production entry point. Legacy utilities such as v34_director_audit.py target their original vertical / 1080p conventions and may use different fields. They are optional diagnostics. The current format-aware checks run through validate and audit. tools/motion_physics.py provides authoring helpers. Review and convert their keys before importing them.
