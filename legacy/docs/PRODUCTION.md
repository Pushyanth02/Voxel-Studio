# Multi-aspect production in Voxel Studio 5.0

[First run](../START_HERE.md) · [Agent interface](../AGENT_WORKFLOW.md) · [Verification](RELEASE_50.md)

## Use one project per film

Extract a new installation. Leave your 4.8 installation and approved outputs in place. Use a separate project ID for each story. Create it with `python agent.py init -p Signal`, or copy the complete source folder of an existing schema 2 production under projects. Keep local voice takes, scripts, identity locks, objects and world settings with the project. Exclude generated files, cached clips and review receipts from a migration. Recheck the migrated sources before rendering.

Agent commands print one JSON envelope on stdout. Logs go to stderr. Run from the installation directory or pass an absolute path to agent.py from your workspace. Returned artifact paths are relative to the installation. An input passed to --file is relative to the caller. Quote paths containing spaces.

## 1. Establish the cut

```sh
python agent.py inspect -p Signal
python agent.py checkpoint -p Signal
python agent.py board -p Signal
```

The board lives in output/boards/Signal. Open index.html to review a real middle frame for each shot and jump between beats. The page shows the cast, dialogue, resolved state, camera paths, shot times, script checks and flags. Edit beats, casting, spoken lines or timing. Download the JSON and keep the original until import succeeds. Only the downloaded file contains your edits. If the host blocks local HTML, use board.json directly.

A board is a structured script exchange. Its schema is voxel.board.v1. The project field and the source_sha256 identify the original project. The script field contains the complete [schema 2 project](SCHEMA.md), including scene objects, shots, continuity, dialogue events, camera keys and delivery settings. The lines field holds the [voice script](SPEECH.md) as an array of seven-field rows. Agents can import an existing structured script by filling these fields on a board made for the destination ID. Keep that ID in script.id. Use the existing script format for markers and camera paths. A prose screenplay needs to be mapped to the shot schema first.

For new recordings, put the matching local takes and timing evidence under projects/Signal/takes before generating the source digest for import. When replacing dialogue, prepare matching recordings in a working copy, inspect again and transfer the new script and lines into a board with that current digest. Check pronunciation and casting separately. Existing identity locks still apply. No automatic voice service is called.

```sh
python agent.py apply -p Signal --file Signal-board.json --expect DIGEST
python agent.py board -p Signal
python agent.py scout -p Signal --boards
```

Substitute the current source_sha256 for DIGEST. Apply checks both the command digest and the embedded board digest. It compiles the proposed sources at 12 and 30 fps in a staging folder, checks the project and configured aspects, and takes an undo checkpoint before replacing the active source. A stale board must be reconciled against the current edit. A thumbnail, timing or marker readout stays tied to the compiled version until the board is regenerated. A text change to a beat describes its intent. It does not generate actor motion.

Use the existing [dialogue checks](SPEECH.md), [shot direction](CAMERA.md), [contact constraints](STAGING.md) and [room continuity](WORLD.md) on the same project. Use `python agent.py audio -p Signal --strict` when the film has dialogue.

## 2. Set the output formats

In the script object, the optional deliveries map lists default variants in processing order. maxMB uses decimal megabytes and applies to each master separately. The following settings suit the short starter film.

```json
{
  "delivery": "compact",
  "deliveries": {
    "portrait": {"maxMB": 1.4},
    "square": {"maxMB": 1.2},
    "landscape": {"maxMB": 1.5}
  }
}
```

Without deliveries, produce uses the authored aspect. The --aspects list selects a subset or overrides the defaults. The original project aspect stays unchanged. An aspect without an explicit cap inherits the project's maxMB if present. Longer films need a realistic allowance. The encoder checks a minimum viable rate before rendering, accounts for audio and container overhead, and checks actual bytes before publishing.

The renderer uses a separate camera projection for each aspect. When moving to a narrower view the camera height expands by the ratio of authored width-to-height to output width-to-height. A wider view keeps the authored vertical coverage. Inspect the composition of newly exposed areas. To override this automatic scale on one shot, set a variant's heightScale to an object such as `{"resolve":1.15}`. Multipliers from 0.25 through 6 are relative to the authored camera height. Larger values reveal more of the scene. The camera direction, world and animation still come from the original project.

## 3. Adapt a draft to the workspace

```sh
python agent.py produce -p Signal --profile adaptive --aspects portrait square landscape --workers 2 --memory-mb 320 --budget 108 --strict
```

Adaptive mode uses 12 fps. It tries a 540-pixel short edge with at least four CPU slots and at most 180 total frames across the requested variants. It otherwise tries 270 and then 180 if the estimated render memory is tight. If none fits, read adjust_resources. The estimate controls simultaneous native workers. It does not cap total process memory. Compilation, preflight, mixing and assembly also use resources. A different host allowance can select a different resolution and corresponding cache.

The frame budget is shared by every aspect in this call. A budget of 108 can render the 36-frame starter in three aspects. Repeat a smaller budget to complete work in sessions. Whole shots are the smallest resumable unit. Read result.variants for each output's remaining shots, minimum_next_budget when provided, and next_action. Retry with at least that many frames for the next pending shot. Cached clips cost zero. A zero budget still permits assembly from verified clips. Older draft and cache commands remain available for one-shot iteration.

## 4. Advance through human review

```sh
python agent.py produce -p Signal --aspects portrait square landscape --memory-mb 512 --workers 2 --budget 108 --strict
```

Omit --profile for automatic stage selection. Each aspect advances independently. Animatics use 270p at 12 fps, previews use 540p at 30 fps and masters use 720p compact or 1080p final at 30 fps. Each number refers to the short edge. Adaptive drafts stay outside the approval sequence. To request a single stage explicitly, use --profile animatic, preview, compact or final. A master must match the project's delivery setting.

Open each available film.html alongside its film.mp4. Review flags, faces, caption clearance, sound, motion and cut continuity. Stop when next_action is human_review. After a real decision, the reviewer records it with the exact video_sha256 from that variant.

```sh
python studio.py approve -p Signal --aspect portrait --profile animatic --video-sha256 VIDEO_DIGEST --note "Reviewer and decision"
```

Repeat for reviewed aspects only. Run produce again with a budget appropriate for the 30 fps timeline. Record preview approval separately before master delivery. The signal example needs 270 uncached frames to render all three 30 fps variants of one stage. Flags require review. Automated diagnostics cannot issue a human decision. A change to the project, engine or upstream review can invalidate later stages. Review records are local integrity checks and assume trusted workspace writers.

Outputs are grouped under output/production/ID/REVISION/ASPECT/STAGE. Stage folders include the video, review desk, JSON report, captions and audit evidence. Keep related files together. The legacy run command continues to manage its original single-aspect workflow separately. Use produce throughout a multi-aspect film.

## 5. Resume or roll back

- For an interrupted render, keep the installation and rerun the same command. Completed shot receipts and published media are verified. A partial shot restarts. A damaged published package is set aside before replacement. Check each variant even when another one is complete.
- Checkpoint before manual edits. Each distinct snapshot copies the project's source files, including recordings. Reserve space for the full copy. Generated data, history, media and approvals live outside the snapshot. Avoid concurrent manual edits during an agent operation.
- List local checkpoint IDs with `python agent.py checkpoints -p Signal`. The response includes the current source digest even if project.json cannot be parsed. Use `python agent.py rollback -p Signal --checkpoint TARGET --expect CURRENT` to restore a verified snapshot of that project. The previous working source is saved as result.undo. On the next agent command an interrupted swap is reconciled using the previous directory. This covers process interruption on one filesystem. Keep an independent backup for disk or workspace loss.
- A rollback changes source only. Prior exports remain grouped by revision. Returning to the identical revision can reuse its still-valid reviews. If the engine changed, review the new revision. To roll back the application, reopen the preserved 4.8 installation.
- Project locks operate within a workspace. Do not use one live installation across unsynchronized machines. Keep one writer per project and avoid symbolic links. For a new machine transfer source files, extract the workflow ZIP and rebuild locally.

