# Voxel Studio 4.2 | Upgrade plan through 5.0

The [5.0 production workflow](PRODUCTION.md) and [verification record](RELEASE_50.md) describe the implemented milestones and open targets.

**Start with one pilot.** Rehearse the difficult acting, contact and cut transitions at low cost, lock the recordings, then spend the full-resolution budget on the reviewed edit. This first update keeps the CPU renderer, schema 2, separate project folders and both human approvals. It adds acting direction, dialogue and appearance safeguards, cut-specific visibility, faster checks and a visual review desk.

[Try the example](../projects/afterglow/project.json) · [Workflow](../WORKFLOW.md) · [Raw measurements](benchmark.json) · [Migration](VERIFICATION.md)

## Decisions from six production reports

The reports describe seven films. Their scores reflect the authors' judgments. They are useful for prioritizing changes, but averaging them would imply a shared scoring method. The supplied archive contains technical examples. The film projects and footage were unavailable for independent scoring or rerendering.

| Production | Evidence from the report | Response in 4.2 and next test |
| --- | --- | --- |
| The Boy Who Was Born With the Wrong Key | Voice drift and false alarms. A second encode took 96.09 MB to 39.59 MB. | Lock selected takes and appearance. Review declared holds separately. Use the existing size cap at the first master encode. Test a tender reunion with and without the acting layer. |
| The World's Smartest Bank Robber | Two missing narration lines, brief unwanted appearances and obstructed shots. A roughly two-minute film took about an hour. | Declare expected lines independently, hide actors at cuts and inspect boundary frames. Test against a hand-marked script and a one-frame intrusion. |
| The Man Who Couldn't Die and The Last Voice of Mom | Similar manual work across comedy and drama. One reported 47-shot, 4,090-frame run used 14.70 minutes of stage processing, excluding creative work, voice generation and reviews. | Reusable timed acting cues and shared markers. Separate acting tests for comedic delay and restrained grief. Reuse props and motion next. |
| The Phone Call That Changed Everything | Manual review caught issues after automated checks on 64 shots and 5,760 frames. Compression reduced about 89.5 MB to 38.1 MB. | Show openings, middles, endings and face-check settings together. Keep human review. Test hand contact and object continuity before extending automatic direction. |
| The Dog Who Loved Everyone | Bespoke animal programming, repetitive gestures, changing house geometry and costly revisions. | Isolate shot inputs now. Follow with reusable room layouts, persistent prop state and a quadruped rig built around foot contacts. |
| The Town Where Nobody Could Say No | 174.5 s, 61 shots, 5,235 frames, 44 recordings, 30.37 MB and approximately 57 minutes on two CPUs. | Reproduce the timeline scale synthetically, measure invalidation and track end-to-end pilot time separately. The suggested 15–25 minute target still needs a matched production test. |

All six reports emphasize performance, direction, environments, voice or sound, and iteration cost. Missing lines and unintended appearances are release risks. Fix those before adding more render detail. Version 4.1 already had shot caching, optional casting checks, recorded mouth cues, grip constraints, protected face checks, looks and two-pass size targeting. This update builds on those features.

## What to use today

### 1. Establish the script and cast

Add a top-level **requiredLines** list to project.json using the line IDs from the approved script. For example, use `"requiredLines": ["intro", "answer", "exit"]`. Missing scheduled IDs fail even if the entire dialogue list disappears. An unused alternate in lines.json is allowed. The check only knows the IDs you declare. Each scheduled cue needs take 1 or 2 and positive gain.

Run `python studio.py takes -p Lantern` to inspect the selected files. Use the existing local `--asr` option when a transcription service is configured. Listen for wording, timbre and emotion before locking. Run `python studio.py lock -p Lantern` to create **identity.lock.json** once. This snapshots resolved actor rigs, hair, skin, shirt and scale, voice and provider per speaker, casting and voice settings files, line order, text, selections, audio bytes and source metadata. A mixed voice/provider for one actor prevents locking. Keep the lock with the project. It is a consistency check, not an acoustic speaker classifier. It cannot catch a wrong performance that was already present when locked or a line masked by the final mix.

Pose, camera, lighting and dialogue timing can still change. For intentional recasting or a script change, archive the old lock outside the active project, review the new takes, lock again and repeat approvals. The command refuses to overwrite the old lock. Leave locking off for intentional multi-voice characters. Existing revision checks still apply.

### 2. Direct a reaction and stage the cut

Use an actor's **acting** array with absolute seconds or existing markers. This example assumes a beat named spark.

```json
"acting": [
  {"at": 0, "pose": "doubt", "blend": 0, "strength": 0.7},
  {"at": "@spark", "pose": "alarm", "blend": 0.19},
  {"at": "@spark+0.55", "pose": "hope", "blend": 0.55}
]
```

Choose neutral, curious, doubt, alarm, grief, hope, relief, resolve, delight or deadpan. Strength is 0–1 and defaults to 1. Blends default to 0.32 seconds and must finish before the next cue and by the end of the film. Eyes and brows lead, followed by expression, head angle and torso. The pose persists across edits until another cue changes it. Manual tracks win for their entire channel. Dialogue controls the mouth opening independently. Recheck reach and face visibility after adding lean or tilt.

On a shot, use `"hide": ["extra", "cart"]` for a hard cut. Attached props and dependent trails follow a hidden actor. Hidden actors cannot be protected in that shot. Mark intentionally unseen speech with `"offscreen": true` on its dialogue cue. Hiding affects the visual staging. Independently authored lights, sounds and world facts still need direction. Use requires, effects and evidence for persistent narrative state.

For an intentionally still shot set `"plannedHold": true`. Only freeze warnings move to planned findings. Existing intentionalBlank intervals classify sampled whiteouts and blackouts. A nearly black last frame with positive fadeOut is recorded as a fade if flagged as blockage. Raw findings remain in frame_audit.json. Other obstructions, clipping, unexpected blank frames, missing contacts and technical release checks still require attention.

### 3. Estimate cost and review

```sh
python studio.py doctor
python studio.py validate -p afterglow --profile compact
python studio.py plan -p afterglow --profile compact --shot wake
python studio.py run -p afterglow --workers 2
```

Open output/afterglow-animatic/afterglow.html. Choose a shot and click a thumbnail to inspect its exact frame. Check the star's clearance from the face, the recoil, eye movement and the delayed smile. Compare the motion at full and half speed. Notes stay in page memory until you run the displayed feedback command. Follow the [review sequence](../WORKFLOW.md) for approvals and export.

**Cache interpretation.** Native checks reuse successful results keyed to worker bytes, check dimensions and the compiled shot. The video cache also includes geometry, encoding, project and tool inputs. A matching checksum and stream receipt avoid repeated probes. Missing or damaged proof triggers a new probe. Corrupt video counts against the render budget. All export candidates still pass premux and master checks. Plan shows estimated missing frames and source pixels. A targeted --shot limits packet and native work while global timeline checks still run. Full plans still compile Python packets. Changes to timing, light, camera or visible dependencies can legitimately affect many shots.

For delivery, set the project’s decimal **maxMB** explicitly, for example 40 for a 40 MB upload limit. Only 720 and 1080 profiles enforce this. Confirm the final bytes, inspect fast motion for compression artifacts and preserve the previous release. A very small cap can fail the minimum bitrate check.

## Measurements and limits

Linux, two CPU quota, 8 GiB memory, g++ 14.2 and FFmpeg 7.1.5. Same benchmark harness on separate 4.1 and 4.2 trees. Worker compilation, project loading, reviews, assembly and full QA are excluded from these timings. Medians of three repetitions except cold runs. Wall time fluctuates on shared CPUs.

| Timed operation | 4.1 | 4.2 | Observed change |
| --- | ---: | ---: | ---: |
| 25 raw 1280 × 720 frames of catch / release | 9.257 s | 7.767 s | 16% less time |
| 10 pairs of image-metric evaluations and frame differences | 1.033 s | 0.055 s | 18.9× faster |
| Warm plan for three catch shots | 0.394 s | 0.279 s | 29% less time |
| Animatic segments, 48 frames, two workers, empty cache, one run | 4.163 s | 3.711 s | 11% less time in this run |
| Same segments, fully cached, zero-frame budget | 0.680 s | 0.159 s | 4.3× faster |

The raw frame stream and all three encoded clip hashes matched across versions. The sampled metric values matched. The image test measures calculation cost only. Actual audits now inspect additional cut frames. No full-film speed multiplier is established.

**Scale test.** `python -m tools.scale_check` repeats three camera paths on a simplified set with one actor over 61 shots and 5,235 frames at 30 fps. A first test in the vault reported a face occlusion at 42.067 s. The controlled cache test uses the custom set to remove drifting background particles and retains face protection. It checks packet hashes and native validations, without encoding a full film or reproducing the 44 recordings. The cold pass checked 61 shots, the unchanged pass checked zero, the single look change checked only cut31 and the scoped warm plan compiled 85 frames. Timings for these passes were 12.901, 9.496, 6.753 and 0.118 seconds. Check counts are the repeatable result.

**Release evidence.** 126 tests ran, 124 passed and two optional cases skipped for missing external Part 2 projects and vengi tools. All five example projects passed compact validation. The separate Afterglow technical export used the assembly and audit APIs without recording human approvals. It has 150 frames at 30 fps, 1280 × 720, 1,900,981 bytes under 2 MB, −15.2 LUFS and −1.7 dBTP. Thirteen detailed samples included nine storyboard frames. The last fade was classified separately. Browser checks covered five widths from 320 to 1360 px. This example has sound effects and no dialogue.

```sh
python -m unittest discover -s tests
python -m tools.benchmark
python -m tools.scale_check
```

## Proposed release sequence

These milestones are recommendations. Completion depends on the tests below. Each stage keeps the CPU path, approved versions and project-local inputs as a fallback.

| Stage | Build next | Proposed acceptance test |
| --- | --- | --- |
| 4.2 pilot | Instrument project loading, voice generation, validation, drawing, encoding, mixing, audit and human revision separately. Record elapsed time, peak memory, cache misses, warnings and rework. | Replay one real 45–65 shot edit on matched hardware. Compare three runs each. For a single camera edit, only the expected shot rerenders. An audio-only gain change reuses every video segment. |
| 4.3 acting and contact | Add reusable reach, grasp, carry, release, step and reaction clips. Solve elbows, wrists and foot plants against the same anchors used by QC. Start with phone, door and handoff fixtures. Add aligned phoneme cues, listening reactions and independent eye targets. | Across 20 marked contacts, no missed grab or double ownership. Target under 2 cm planted foot drift at human scale. On 30 annotated lines, at least 95% of marked lip closures land within two 30 fps frames. |
| 4.4 continuity and assets | Store room layout, prop ownership, visibility, damage and costume variants by stable ID. Add parametric prop recipes, a dog skeleton, gait cycles and ear and tail layers. Extend the library via project-local definitions. | Revisit a room across ten cuts with unchanged geometry and persistent moved objects. Build a second short with the same assets and no C++ changes. Verify paw contacts and carried-object clearance. |
| 4.5 direction and visual review | Generate alternative camera paths from face anchors and screen direction. Rank for clear sightlines, subtitle space and cut variety. Add reaction holds and delayed comedy beats. Check every marked impact and compare recurring rooms. | On 50 annotated cuts detect every deliberately blocked hero and at least 95% of planted visual errors. Keep false alarms below 10% of clean cuts. Never silently change approved camera paths. |
| 4.6 environments and light | Add controllable key, fill and rim transitions, background activity zones, restrained particles, reusable interiors and material-aware fracture and water tests. | Blind review of matched shots for readability and depth. Aim for at least 70% preference over the earlier version with no lost face or subtitle readability. Retain fixed-seed repeatability. |
| 4.7 speech and mix | Add timed transcript verification, speaker-reference comparisons with consent, line-level performance direction, dialogue audibility checks after mix, phrase-aware captions and exportable stems. | Account for every script line. Detect inserted missing, muted and swapped takes, including narration. Confirm by listening on headphones and phone speakers. Preserve the master loudness and true-peak gates. |
| 4.8 rendering | Profile before choosing CPU tiles or GPU acceleration. Cache immutable geometry and static shadows only when dependencies match. Bound concurrent jobs by memory. Prototype lower-cost previews with full-quality face regions. | Measure median and slowest decile across action, dialogue and dense sets. Aim for at least 2× cold throughput on a declared reference machine. Compare frames against CPU references and test fallback without a GPU. |
| 5.0 integration | Join script import, editable beat board, casting, continuity, shot direction, adaptive previews and multi-aspect masters with shared evidence and approval history. | Deliver portrait, square and landscape versions under their specified caps. Run interrupted-job recovery, version rollback and project isolation tests. Evaluate the Town report's 15–25 minute goal with equivalent scene complexity and scope. |

### Pilot review protocol

1. Pick one dialogue-heavy sequence, one physical interaction and one quiet ending from a production with editable sources. Keep source takes, output settings, hardware, review stages and timing boundaries fixed.
2. Run untouched 4.1 and migrated 4.2 in separate folders. Measure an empty cache, a repeat, a one-shot camera change and an audio gain change. Count actual misses and bytes alongside wall time. Report human review minutes separately.
3. Before showing version labels, have two reviewers score eye focus, expression readability, physical contact, camera clarity, continuity, line intelligibility and emotional timing on the same five-point scale. Record timecodes and resolve disagreements against the script.
4. Ship only with zero missing required lines, no unresolved critical occlusion or contact issue, both human reviews, and an audited file inside budget. If a change fails, retain the previous verified export and revise the smallest affected unit. Keep the 4.1 installation until the pilot is accepted.
