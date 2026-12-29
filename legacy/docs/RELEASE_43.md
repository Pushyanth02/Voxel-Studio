# Voxel Studio 4.3 | Acting and contact

**Recommendation** — pilot 4.3 on a short interaction sequence before migrating an entire film. The controlled acting and contact checks passed. The speed comparison is mixed. Keep 4.2 available for existing productions and retain approved outputs. No production approvals are distributed.

[Authoring guide](PERFORMANCE.md) · [Test commands](VERIFICATION.md) · [Benchmark data](performance43.json) · [Roadmap](UPGRADE.md)

## What changed

The same object transform now drives the prop, grip point and palm through a timed reach, carry and release. A hinge preserves a fixed point while a prop rotates. Explicit steps keep feet in world space through stance. Eye targets use the native head transform. Temporary reaction poses blend over acting. Timed ARPAbet phonemes retain closures through jaw smoothing. The CLI records per-stage wall time in export JSON and the review desk.

The worker can emit joint coordinates for offline tests. It precomputes constant diffuse lighting terms per voxel face and retains per-pixel shadow and lamp calculations. The build key includes compiler flags. Workers now compile with -fno-math-errno on GCC and Clang. No GPU, network service or new Python dependency is required.

## Roadmap checks

| Check | Acceptance criterion | Observed on the fixtures |
| --- | --- | --- |
| Grasp and transfer | 20 marked grips with no missed grab or double ownership | 20 consecutive grips, 19 transfers. Exactly one held hand on all 600 frames. Maximum palm error below 0.001 mm. |
| Planted foot | Less than 20 mm displacement | 151 planted-foot samples over three steps. Maximum native sole error below 0.001 mm against the authored anchor. |
| Speech | At least 95% of marked closures within two frames on 30 lines | 108 of 108 P/B/M closures within two frames at 30 fps. All 57 sampled long vowels opened. |
| Compatibility | Keep unchanged example imagery and catch invalid input | Identical hashes on 25 raw 720p frames and all three encoded catch animatic segments. All eight projects passed compact preflight. |
| Invalidation | Only a changed shot needs a new native check | Synthetic 61-shot, 5,235-frame plan. 61 checks cold, zero warm, one after editing cut31 and zero on targeted warm replay. |

Motion measurements come from native joint traces. They measure anchor agreement, not contact surface penetration or naturalness. The speech fixture uses Flite's own synthetic utterances and segment annotations. It checks a closed jaw within the marked interval allowing half a frame for quantization, and requires a closure within two frames of onset. It also checks vowel openings so a permanently closed jaw fails. These results do not establish accuracy on human recordings. The new input consumes time-aligned phonemes. Automatic alignment remains separate.

The 4.2 reference ran 126 tests. The 4.3 suite ran 150, including 24 new cases. 148 passed and two skipped due to missing external Part 2 projects and optional vengi binaries. Tests include overlapping intervals shorter than one frame, hidden props, stale speech metadata, exact release boundaries, sampling across shutter and frame-rate changes, hand reach, hinge axes and cache integrity. The three new examples each completed an animatic production run. In headless Chromium, shot selection, thumbnail seeking, note retention and horizontal layout passed at 320, 390, 820, 980 and 1360 pixels.

## Timing results

Linux CPU environment, g++ 14.2 and FFmpeg 7.1.5. The baseline and candidate used the same benchmark harness. Renders exclude building the worker, editorial work and final assembly. The table shows three-run medians unless specified. The cold segment run has a single observation. See the raw JSON for all repetitions, including the earlier build before lighting changes.

| Operation | 4.2 | 4.3 |
| --- | ---: | ---: |
| Native 25-frame 720p sequence | 7.324 s | 8.173 s |
| Image metrics for 10 pairs | 0.033 s | 0.038 s |
| Warm three-shot plan | 0.187 s | 0.242 s |
| Cold animatic segments, one run | 3.189 s | 3.196 s |
| Warm animatic segments | 0.205 s | 0.194 s |

A second test alternated the workers in four pairs on the same ten 720p frames. Median elapsed time increased from 3.617 to 3.695 seconds (+2.2%). Median worker CPU time increased from 3.401 to 3.509 seconds (+3.2%). All eight RGB streams matched. For reproduction on Linux, run `python -m tools.paired PATH_TO_TRUSTED_4_2_WORKER` from 4.3. Wall times varied considerably. There is no demonstrated overall speedup. Profile the longer native and planning times before a production-wide rollout.

## Demonstration and next decision

The four-second relay technical master passed the assembly and delivery APIs at 1280 × 720, 120 frames at 30 fps, AAC stereo 48 kHz, −15.0 LUFS, −1.7 dBTP and 2,032,378 bytes against a 2.4 MB ceiling. The planned fade is recorded separately. No unplanned delivery flags remained. This was a technical export independent of the human approval chain. Inspect frame 60 for the transfer. The examples are staged tests, not source material from the reported films.

**Next milestone** — 4.4 covers persistent rooms, prop state, reusable assets and a quadruped rig. Before broad deployment, replay a real 45–65 shot edit with the same hardware, sources and review settings, compare the stage timings, and review hand motion and speech with a human editor. The original seven editable film projects were unavailable. The synthetic scale test covers planning and cache isolation only.
