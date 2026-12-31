# Voxel Studio 5.0 production workflow

For 5.0 use [the production guide](docs/PRODUCTION.md). The board command exports an editable beat board and script JSON. Checkpoint before manual edits. Apply and rollback require the current --expect digest. Use produce --profile adaptive for resource-aware drafts. For multi-aspect releases use produce without a profile, read each variant's next_action, and stop for an actual human decision at both review stages. The legacy run sequence is separate.

See [4.5 camera review and reaction timing](docs/CAMERA.md). Use the [shared agent commands](docs/../AGENT_WORKFLOW.md) for structured handoffs and source checks.

[4.4 continuity and assets](docs/WORLD.md) covers room definitions, cut changes, templates and dog motion. Compare the layout fingerprint and carried items on the review page before approving a return to a familiar set.

For 4.3, see [contact clips, gaze, steps and phoneme inputs](docs/PERFORMANCE.md). Set object motion first, then animate the reach and put release and pickup on the same marker. Revalidate at the delivery frame rate. Open the stage timings under the review video to inspect the cost of the last render.

For acting cues, cut visibility, missing lines, the optional identity lock and interpreting QA, see the [4.2 guide](docs/UPGRADE.md). Set requiredLines from the script before scheduling. After selecting and listening to takes, use `python studio.py lock -p Lantern` if you want to freeze cast and selected lines before reviews. Use `plan --shot` for a focused cost estimate. Run the full validation before release.

Use one stable ID per production. The commands below use **Lantern**. Substitute your own ID consistently. IDs begin with a letter and permit digits, hyphens and underscores. Keep a backup when migrating a previous project.

For first-time setup and bounded renders, use [the workspace guide](START_HERE.md). Check [the rendering guide](docs/RENDER.md) before starting concurrent jobs or moving between workspaces.

## 1. Establish the delivery brief

Choose audience, platform, duration, language, audio, framing and delivery size before blocking. Keep names, reference material, creative decisions and exceptions inside that project. Distinguish reference content from directions. Use only authorized assets, voices and music. A prior episode supplies continuity only when explicitly selected.

```sh
python studio.py doctor
python studio.py init -p Lantern
```

Set these top-level fields in projects/Lantern/project.json. Every stage uses the same framing.

| Field | Values | Result |
| --- | --- | --- |
| aspect | portrait, landscape, square | 9×16, 16×9, 1×1 |
| delivery | compact, final | 720 or 1080 pixels on the short edge, 30 fps |
| supersample | 1 or 2 | Native resolution or twice each dimension before Lanczos reduction at 720 and above |
| shutter | Optional object with samples and degrees | Time samples at 720 and 1080, with per-shot overrides |
| maxMB | Optional positive decimal number | Two-pass delivery with a hard MP4 size check |
| seed | Nonnegative integer | Repeatable cast choices, effects and ambience |
| autoSteps | true or false | Generate Foley from walk and run phases at ground level |

Choose 1 for fast iteration. Rendering at 2 produces four times as many source pixels. Begin with one worker for large scenes. The template supplies a demonstration. Replace its objects, attachments, sounds, shots and facts together.

## 2. Build the timed story

Write the opening facts, goals and one cause, action and reaction per shot. Give each shot a cumulative end time. Use requires and effects to carry inventory, injury and location through cuts. Attach evidence to decisive visual changes. Duration comes from the last shot. Plan entrances, exits, changes of direction and holds before detailing the set. No genre, runtime, dialogue density or cliffhanger is required.

## 3. Lock speech and contact time

Use [5.0 speech and mix checks](docs/SPEECH.md) before committing to camera or mouth animation. Schedule each line, review the timed transcript, then inspect the premix with `python agent.py audio -p ID --strict`. After encoding, check audio_review and listen on headphones and a phone.

For speech, add lines.json and dialogue entries using the [schema](docs/SCHEMA.md). Add mono PCM16 files under takes/. Use casting.json for exact speaker-to-voice ID validation. Optional voices.json holds provider settings. Leave dialogue absent for a silent cast. Run the first command when using recordings.

```sh
python studio.py takes -p Lantern
python studio.py plan -p Lantern --profile compact
```

For missing scratch takes only, use `takes -p Lantern --voice flite` with an installed Flite filter and a supported voice ID. Explicitly review the text, speaker, breaths, silence and peak levels. Compare each line with its recording. Mark narration over a visible silent actor with offscreen. Refresh mouth cues whenever a take changes. Link cuts and actions to @line.end and named beats. Freeze only the intended channels through impact. Avoid overlapping speech on the single dialogue track. Run plan again after blocking.

## 4. Prepare cast, set and lighting

For 4.6, block out one room with [reusable modules and lighting](docs/ENVIRONMENT.md). Check a held face and a moving contact before adding activity. Compare matched views with `python agent.py compare -p ID` and recheck the moving sequence after a lighting edit.

Lock each recurring actor's rig, scale, palette, clothes and prop dimensions. Inspect the lineup in the selected aspect. Use project-local assets.json for cast and editable volumes. Export scene assets with `python studio.py assets -p Lantern`. Generated files are disposable. Place source VOX and WAV files elsewhere inside this project. Keep a clean lane between camera and actor. Use background contrast and a rim light to separate silhouettes. Check glowing props against skin and windows.

## 5. Animate and constrain

Apply the [animation controls](docs/ANIMATION.md). Block root motion first, then feet, hips, torso, hand targets, prop orientation, eye line and speech. Add anticipation, force transfer and recovery around each contact. Connect sound, fracture, shake and trails to the same beat. Inspect one frame before, at and after each release. For falls, establish the floor, trace the path to it and settle body and hands before the recovery. Use the [staging guide](docs/STAGING.md) for a wall impact and seated landing, or author your own sit track. Assign persistent wear at its cause. Block both actors before linking their hands. Use the review desk to inspect the moments before and after each contact.

## 6. Validate the scene and frame the camera

```sh
python studio.py validate -p Lantern --profile compact
python studio.py plan -p Lantern --profile compact
```

Check shot intervals, facts, measured contacts, warnings, peak boxes and worker errors. Use protectFaces for must-read faces. Adjust camera, root or prop keys if depth checks fail. Use motivated close-ups and preserve screen direction. Reserve interface margins for the destination platform. Check captions, cards, fast pans, occlusion and bright effects again in the finished frame. A valid scene can still need creative revision.

## 7. Review in sequence

Run each approval command only after the named review is complete. Replace the sample note with the actual reviewer and decision. Calling run again while waiting for review reuses the existing verified result.

```sh
python studio.py run -p Lantern
```

Open output/Lantern-animatic/Lantern.html. Review the 12 fps composition pass muted. Confirm pacing, silhouette, framing, gestures and outgoing story facts. When satisfied, record the decision and render the 30 fps preview.

```sh
python studio.py approve -p Lantern --profile animatic --note "Reviewer name and decision"
python studio.py run -p Lantern
```

Open output/Lantern-preview/Lantern.html. Check speaking and listening characters side by side. Step through blinks, grips, footfalls, falls, fast cuts and the contact frames. Listen for clipping, dialogue intelligibility, Foley timing and music balance on small speakers. Check the first and last frame of every shot. Fix the source and rerun when needed. Input changes invalidate approvals.

```sh
python studio.py approve -p Lantern --profile preview --note "Reviewer name and decision"
python studio.py run -p Lantern --workers 2
```

## 8. Verify the delivery

```sh
python studio.py status -p Lantern
python studio.py audit -p Lantern --profile compact
```

For 1080p use final in place of compact. The 720p reference profile review remains available after animatic approval. For a caption-free version add --clean to each run, approval, status and audit. Graphic cards remain. Keep the two review chains separate.

The deliverable is output/Lantern-compact/Lantern.mp4. The neighboring JSON records timing, motion, loudness, frame flags, cache activity, inputs and the MP4 hash. Inspect flagged times and the complete master at its delivery size. Retain the report, subtitle file and mix stems with the approved revision. Only deliver the requested files. The HTML desk and source archive have different purposes from the playable MP4.

## 9. Resume, revise or transfer

- After interruption use status and run. Cached shots are checked against their content hashes. A changed camera affects only the shots whose packets change. Reapprove any changed revision.
- To limit cost use `python studio.py render -p Lantern --profile animatic --shot approach --budget 48`. This caches one named shot. Use the full run to assemble the sequence. The budget counts uncached frames. Use the actual shot ID.
- Log a specific correction with `python studio.py feedback -p Lantern --shot approach --note "Lower the foreground prop"`. View project-local notes with history. Keep feedback about one cast or story in its project.
- To transfer a project use `python studio.py bundle -p Lantern`. Review the project directory first. The ZIP contains all project source files and recordings except generated files and Python caches. Remove unrelated files or secrets first. Extract under projects/ in a matching installation with no conflicting ID. Check the SHA-256 manifest and validate. Render and review afresh.
- Keep approved masters until replacements pass verification. The versions directory preserves snapshots. Use `python studio.py prune` to preview cleanup before deciding whether to apply it.
