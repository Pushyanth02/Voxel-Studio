# Voxel Studio v1 · Phase 8

This M8.5 maintenance build separates the agent runtime from the development kit. The workspace ZIP contains Passage, a seven-shot example, plus START.md and example.json. The runtime omits tests and carries an integrity manifest for its 165 legacy files. The development kit retains the full 185-file control and both regression suites. Keep the original installation with old receipts. Each build has a distinct engine fingerprint, so existing cached views can require a fresh render. Use story export and import to move source files between builds.

## Direct a paired exchange

Use the following shot in a story that declares the station place, Orin with the tall profile and Lea with the field profile. Each actor has scale 1.

```json
{
  "id":"duel", "place":"station", "frames":156, "camera":"orbit",
  "actors":[{"id":"Orin"},{"id":"Lea"}],
  "duel":[{"frame":23,"move":"high"},{"frame":74,"move":"low"},{"frame":125,"move":"cross"}],
  "visibility":"auto",
  "lighting":{"sun_angle":[-19,24],"volume":[0.12,0.24],"shadow_strength":[0.81,1.17],"bloom":[0.39,0.56],"intensity":[0.91,1.03]}
}
```

- Choose wide or orbit. The solver controls both actors’ positions, poses, grips and swords. Use only the two IDs in this order. Hand attachments disappear for this shot. Wardrobe, back and head accessories persist.
- Schedule 1–24 contacts from local frame 20 through the shot length minus 31. Space them at least 51 frames apart. The moves are high, low and cross. Each strike has an approach, a three-frame bind, sparks, camera vibration, recoil, a swish and an impact sound. Use the plan’s `impacts` list to locate events.
- These are staged blade exchanges. Check prop clearance and the cut to the next shot. The solver does not avoid arbitrary set geometry or create new fight styles.

## Keep faces visible

Use `visibility` on shots with actors. The default `off` preserves the authored camera. Choose `check` for measurement or `auto` to search nine combinations of angle and height, including the original view. The engine minimizes misses and uses one correction throughout the shot. It samples endpoints, quarter points and scheduled contacts. A clear baseline skips the search.

Each sample checks the eyes and mouth against the frame margin, other actors and set boxes. Wide and orbit include all actors. A closer or follow shot checks its focus. M9 checks face direction and includes the actor’s geometry whose center falls more than 4.5 cm ahead of the mouth plane. This is a heuristic. Large objects can still cross the face between probes. Review the affected actor and frame in the issues list. Check `metering[].visibility` for frame numbers, probe counts, misses, yaw in degrees and lift in metres. A `face_visibility` review flag means some probes remain blocked or outside the margin. Inspect intervening frames, head orientation and self-occlusion manually.

## Iterate cheaply

Run a scout with a positive budget covering all new, distinct stills. A verified tile survives shot reordering, caption changes and edits to unrelated shots in the same project. A new view, engine build or runtime can invalidate tiles. Cached tiles and sheets stay under the private store.

For an existing sheet run `python -S v1.py --store ../jobs story scout Passage --expect "$REV" --edge 540 --quality film --budget 0`. This verifies the sheet bytes and stored metadata against the current shot inputs, engine and last recorded runtime. It skips the installed runtime check and returns `runtime_rechecked=false`. If no valid sheet exists, use regular Python and a positive budget. The engine can rebuild a missing sheet from valid tiles.

## Direct a performance

The example below shows a shot in a story that defines Lea and Orin in its cast and archive in its places. No new dependencies are required for gestures or the camera.

```json
{
  "id": "offer",
  "place": "archive",
  "frames": 78,
  "camera": "follow",
  "focus": "Lea",
  "actors": [
    {"id":"Lea","motion":"step","yaw":0.65,"look_at":"Orin"},
    {"id":"Orin","gesture":"offer","hand":"right","look_at":"Lea"}
  ]
}
```

- Use `gesture` with `nod`, `shake`, `offer` or `halt`. Gestures use the local duration of a shot. Arm gestures use a right or left hand, default right. They work with idle, reaction or turn. Keep the same hand as an attached prop when presenting it. An offer leaves ownership unchanged.
- Use `look_at` to target a different visible actor. Head rotation is limited and eyes move toward the target. Position bodies facing roughly toward one another. Check the line of sight and any props manually.
- Set `camera` to `follow` for a moving full-body view. It follows the focus actor, then the speaker, then the first actor. The camera uses floor position, heading, scale and aspect. It does not solve scenery occlusion.

## Time recorded dialogue

Use a 48 kHz mono PCM16 take, a visible speaker, and the exact words in `spoken`. If omitted, initial alignment uses the caption in `text`. Spell numbers as words. For new English timings, install PocketSphinx 5 with NumPy and SciPy locally. Alignment runs offline. Use a fresh output folder.

```sh
python v1.py story align ../scene/story.json --out ../aligned
python -S v1.py --store ../jobs story import Performance ../aligned/story.json
python -S v1.py --store ../jobs story plan Performance
```

The aligner writes a portable copy with sample-indexed word and phone timing files. It skips narration. Each timing binds to the speaker ID, transcript, audio hash and sample count. The story plan reports `lip_sync` by shot. Timed lines drive jaw, rounding, teeth and cheek controls, including closures on P, B and M. Untimed lines retain the Phase 7 amplitude fallback. Alignment estimates timing against a supplied transcript. It does not certify that the actor spoke the correct line.

For caption-only changes edit `text` and keep `spoken` and the timing file. For a new take or speaker update the transcript and remove just that shot's `timing` field before running align again. Valid existing files are reused. Reuse, import, plan and export work with Python -S. The workspace’s Passage project is already aligned. Keep the files together. Inspect voice consent and distribution rights before sharing.

## Phase 7 · Story foundation

Use `story` to build original multi-shot films on the block rig. Each shot can have its own camera, cast, lights, props, caption and voice take. The Phase 6 `workspace` commands below continue to run the fixed pilot. Their original lighting, lip-sync and mix are preserved.

## Quick start

Extract into a fresh writable directory. Run from the directory containing v1.py. The command line returns one JSON object per call. Check the process exit code and `ok`, then read `result`. For planning and source management, Python 3.10+ and the standard library are sufficient. Use a persistent private store outside the installation.

```sh
python -S v1.py story library
python -S v1.py story draft examples/short.txt --out ../short.json
python -S v1.py --store ../jobs story import Short ../short.json
python -S v1.py --store ../jobs story plan Short
```

For the next commands set REV to the full `result.revision` from import or status. This example uses a POSIX shell. For rendering use regular Python with NumPy, SciPy and Pillow, a C++20 compiler, FFmpeg with libx264, AAC and mov_text, and ffprobe. Check `python v1.py doctor` first. The native renderer compiles on first use. No GPU, account or online service is required at runtime.

```sh
export OPENBLAS_NUM_THREADS=1
REV=$(python -S v1.py --store ../jobs story status Short | python -c 'import json,sys; print(json.load(sys.stdin)["result"]["revision"])')
python v1.py --store ../jobs story scout Short --expect "$REV" --edge 540 --quality film --budget 3
python v1.py --store ../jobs story render Short --expect "$REV" --budget 180
python -S v1.py --store ../jobs story result Short --expect "$REV"
```

Use the same view for plan, render and result. Defaults are landscape, 270 and fast. Available aspects are landscape, square and portrait. Short edges are 270, 360, 540, 720 and 1080. Film uses four coverage samples per pixel. Set `--memory-mb` for a picture planning estimate. This does not enforce an OS limit or include every source document. Leave space for uncompressed audio, segment cache, temporary assembly and movies. When a long film has widely spaced subtitles, FFmpeg may buffer encoded packets between cues. Keep additional memory available during assembly.

## Lighting and bloom

The platform starts with a cool night key and warm lanterns. The vault has amber shelves with cooler fill. The garden has a daylight key with softer emission. Lamps and gates illuminate nearby surfaces. A soft luminance threshold limits halos on saturated materials. Emissive objects such as lamps contribute more to bloom. Filtering runs on quarter-resolution buffers, using the shorter view dimension to scale the blur. Setting bloom to zero skips its filtering.

Add a `lighting` object to a place or shot. A shot overrides individual fields of its place. Values can be constants or two endpoints. Ramps ease between the first and last frame of the shot, even across checkpoint boundaries. A single frame uses the first value. Run `story library` for names, ranges and presets. Omitted gains default to 1.

```json
{
  "lighting": {
    "exposure": [-0.25, -0.05],
    "intensity": 0.95,
    "lamps": 0.85,
    "emission": 1.0,
    "bloom": 0.28,
    "threshold": 0.98,
    "radius": 0.9
  }
}
```

| Control | Range | What it changes |
|---|---|---|
| exposure | −3 to +3 EV | Entire view before bloom and tone mapping |
| intensity | 0–3 | Surface light and atmospheric scattering, excluding self-emission and background haze |
| key, fill, rim | 0–3 each | Directional light, ambient light with bounce, and edge highlights |
| lamps | 0–3 | Nearby light cast by the practical sources |
| emission | 0–3 | Self-light of luminous surfaces |
| bloom | 0–1.5 | Strength of the halo |
| threshold | 0.25–2 | Higher values restrict bloom to brighter sources |
| radius | 0.25–3 | Relative spread of the halo |
| volume | 0–1 | Scattered directional and lamp light in air, default 0 |
| sun_angle | −75 to +75 degrees | Horizontal rotation relative to the set’s key direction, default 0 |
| shadow_strength | 0–1.25 | Directional shadow attenuation, default 1 |

Volume uses twelve samples per ray at quarter width and height. Integration stops at visible geometry or 13 metres of view depth. Directional light uses the current shadow map. Local lamps use distance falloff without dedicated shadow maps. Some light may bleed near sharp depth changes. For readable faces, start near 0.2 and check exposure before raising bloom. With volume at zero the worker skips the integration. Sun rotation moves the surface shadows and the shafts together. These three controls also accept eased endpoint pairs.

Use `story scout --page 1` for the first 48 shots. Repeat with later pages up to the reported page count. Use `--sample start`, `middle` (default), `end` or `impact` to change the frame choice. Impact uses the first duel contact, falling back to the midpoint. The budget must cover all uncached stills. Read `sheet` and `metering` in shot order. Luma percentiles use 8-bit values. Bright and shadow fractions count luma ≥235 and ≤12. Near-peak measures any channel ≥245. Review flags indicate more than 8% bright pixels, more than 40% deep shadows, or a 5th–95th percentile span below 48. These are inspection prompts. Review the entire film for fades, movement, continuity and framing.

## Write a story

In plain text use `@platform Uma Teo` to set the location and visible actors. Each following `Uma/step: Dialogue` or `Narrator: Caption` creates one cut. Names persist across cuts. Lines beginning with # are ignored. Use the generated JSON for precise blocking, duration, sound and lighting. Drafting creates captions and silent audio. It does not call a speech generator.

- A `voxel.story/1` document has `cast`, `places`, `shots` and optional `models`. IDs use an ASCII letter followed by up to 63 letters, digits, underscores or hyphens. Frame rate is 30. The compiler accepts 1–512 shots, 1–1,800 frames each, up to 54,000 frames total. Long-form limits are validation ceilings.
- Each cast entry needs `look`, a built-in name or a wardrobe object with base and colors. Optional `profile` is tall or field. Uniform `scale` ranges from 0.7 to 1.3. Use `gear` with coat, pack, scarf, cap and goggles. To mount a baked model use `"attach":{"id":"key","socket":"right","scale":0.84}`. Sockets are left, right, back and head. Check combinations and grip clearance visually.
- Each place names a `set` from platform, vault or garden. Add reusable `props` here and shot-specific props in a shot. Example prop entry is `{"id":"lamp","x":-2,"z":-1.3}`. Use metres, Y up, +Z forward, radians for yaw. Optional scale defaults to 1. Prop count, geometry and placement limits are checked on import.
- Each shot needs a unique `id`, `place`, `frames` and `actors`. Actors are an ordered list of up to six entries such as `{"id":"Uma","motion":"turn"}`. Omit x, z and yaw for automatic placement. Choose idle, step, walk, run, turn, reaction, block, sit, equip, hold, attack, kneel, rise or fall. Use the right hand attachment for equip and attack. A step walks forward. Stage a bench for sit if needed. Scenes are independent cuts. For paired combat, use the duel format above.
- Camera choices are wide, orbit, medium, close and follow. Close and medium follow `focus`, then `speaker`, then the first actor. Set a visible speaker for on-screen speech. Omit speaker for narration. Use a single line of printable `text` up to 480 characters as an optional subtitle.
- Optional `take` is one mono PCM16 48 kHz WAV per shot. Place files beside story.json. An optional `offset` delays speech and caption by that many frames. A take must fit its shot. Without timing data, motion uses a smoothed voice amplitude envelope for mouth opening. The story output has an AAC track with optional duel effects and optional selectable subtitles. The render command does not add a score or run the optional aligner.
- Asset filenames use one portable ID with a .json or .wav suffix. The script limit is 2 MiB, each prop is at most 1 MiB and the referenced assets total at most 128 MiB.

## Bake assets

The example key and prism are original CC0 assets supplied with intake policies. Run intake on a new destination. Obtain LOCK from the returned `lock_sha256`.

```sh
python -S v1.py intake examples/props/key.vox --policy examples/props/key.policy.json --out ../key-lock
python -S v1.py story bake ../key-lock --expect "$LOCK" --out ../key.json
```

Use the prism.glb and prism.policy.json pair the same way with a different destination and lock. Run GLB bake with regular Python and optionally `--resolution 18` for the longest dimension (4–48). In story.json add `"models":{"key":"key.json"}` and reference the key by ID. VOX baking merges same-color opaque cells from one flattened volume. GLB baking approximates the surface of a static opaque triangle mesh with flat base colors. Node transforms, indices and unit scale are applied. Textures, skinned meshes, animation, extensions and morph targets require separate conversion. The output is limited to 4,096 cuboids per model. Preserve original assets and permission records. Check rights before distributing derivatives.

## Revision and render loop

1. Import a new story without `--expect`. Subsequent imports require the current revision. To edit an installed story run `story export Short --out ../edit --expect "$REV"` under the same store. Edit the exported copy and run `story import Short ../edit/story.json --expect "$REV"`. Read the new revision. A stale write fails. Review status before retrying.
2. Plan the desired view. `pending_by_shot` contains local start-inclusive, end-exclusive ranges. Earlier edits can shift cuts without changing their pixels. Repeated identical shots share encoded segments. Planning uses the last known runtime signature. Rendering checks the installed runtime again.
3. Render up to the requested number of new frames. Default budget is 30. A paused result reports `next_budget`. Repeat in the same store after a pause or interruption. Each part spans at most 30 frames within a shot. Hash-verified parts survive restarts. A changed shot rebuilds its own parts. A recurring cast or set change affects all shots using it.
4. A published result returns `movie`, `sha256` and `receipt`. An existing published view supports standard-library verification with `story result` or `story render --budget 0`. Assembly after a caption-only edit still needs the media tools. Release review is manual.
5. Use `story rollback Short --expect "$REV"` to record the parent content in a new revision. Specify `--target` for an older local revision. For a different workspace, transfer just the exported folder and import there. Review recordings, model data and rights metadata before sharing. Export excludes cache, movies, prior revisions and unreferenced neighboring files. Keep the store private. Project locks coordinate local agents and do not isolate untrusted users.

## Phase 6 · Move a project between agents

Extract the engine into a fresh writable directory. Run the examples from beside v1.py with Python 3.10+. Choose a persistent, private directory outside the engine for `--store`. Use a distinct store for each independent copy of a project. No service credentials are needed.

To reproduce the supplied example, place Night-Shift-Phase-6.zip beside the engine directory. Keep the project archive zipped. These checks run without installed Python packages.

```sh
REV=ad1724c5b5e22da5df8b7256883c799e606631a12045902f329f13ab80abc318
python -S v1.py --store ../jobs workspace restore NightShift ../Night-Shift-Phase-6.zip --expect "$REV"
python -S v1.py --store ../jobs workspace plan NightShift
```

For frames, install NumPy, SciPy and Pillow, g++ with C++20, ffprobe and FFmpeg with libx264, loudnorm, AAC and mov_text. The first render builds local workers. Limit numerical library threads on small hosts. The following renders a six-frame film contact sheet and a 480×270 draft with dialogue, effects and selectable captions.

```sh
export OPENBLAS_NUM_THREADS=1
python v1.py --store ../jobs workspace scout NightShift --expect "$REV" --edge 720 --quality film --budget 6
python v1.py --store ../jobs workspace render NightShift --expect "$REV" --budget 360
python -S v1.py --store ../jobs workspace result NightShift --expect "$REV"
```

### Agent loop and recovery

* Read JSON stdout and check the exit code and `ok`. Start with `workspace status NightShift`. Use its `result.revision` for edits and renders. After a change, read the new revision. On a stale write, inspect status before acting again.
* Plan first. `pending_frames` and `next_budget` reflect locally verified segments. The renderer checks runtime compatibility again. Use the same `--edge` (270, 360, 540, 720, 1080), `--aspect` (landscape, square, portrait) and `--quality` (fast, film) for plan, render and result. The defaults are 270, landscape and fast. Optional `--memory-mb` on scout and render is a planning limit, not an OS cap.
* Render budgets count **new frames**. The default is 30. Fourteen checkpoints of up to 30 frames respect shot boundaries. On `result.stage=paused`, repeat with enough budget for the next complete segment. After an interruption the last journal may still show running. Repeat the render with the same revision, store and view. Completed segments are verified before reuse. An unfinished segment may need rendering again.
* On `published`, use `result.movie` and `result.receipt`. A published view can be fetched with hash verification via `workspace result` or `workspace render --budget 0` using just the standard library. A zero frame budget on an unpublished view can still require assembly and audio work if all frames are present.
* Keep the store private and on a local filesystem. Project locks and revision checks protect coordinating agents within that store. They do not provide access control for hostile users. Retain the store for history and cache reuse.

### Create, change and transfer

Use `workspace init Demo` for the built-in action with effects. Add `--script ../Night-Shift-M4/script.json` for prepared speech. In the following examples set REV to the current Demo revision before each command. Each change that updates the content produces a new revision.

```sh
python -S v1.py --store ../jobs workspace init Demo
python -S v1.py --store ../jobs workspace status Demo
python -S v1.py --store ../jobs workspace swap Demo guard plum --expect "$REV"
python -S v1.py pack-check ../Aurora-1.0.0.json
PACK_SHA=ad326e30840556557e03f8deb83867fa857946535b6e6a45cc7bba72a79f8b42
python -S v1.py --store ../jobs workspace swap Demo scout runner --pack ../Aurora-1.0.0.json --pack-sha "$PACK_SHA" --expect "$REV" --dry-run
```

Check `visible_ranges` (end exclusive) and remove `--dry-run` to apply. Packs use the data-only `voxel.wardrobe/1` schema. Each look selects a built-in block32 base and overrides palette colors. A pack cannot add geometry or code. Check the file hash against a trusted source. The project pins a private copy. The scout appears in frames 120–311, so a scout-only recolor can preserve 168 frames.

```sh
python -S v1.py --store ../jobs workspace checkout Demo --out ../edit --expect "$REV"
python -S v1.py --store ../jobs workspace script Demo --script ../edit/script.json --expect "$REV"
python -S v1.py --store ../jobs workspace rollback Demo --expect "$REV"
python -S v1.py --store ../jobs workspace handoff Demo --out ../Demo.zip --expect "$REV"
python -S v1.py --store ../receiver workspace restore Demo ../Demo.zip --expect "$REV"
```

Use checkout on a voiced project to edit a fresh copy. For changed recordings regenerate timings using the speech workflow below before importing the script. Rollback records a new revision of the previous content or of a local `--target` revision. Review the handoff before sharing. It contains workspace.json, current linked packs and any script, timings and recordings. It omits caches, movies, approvals and prior revisions. Obtain the expected revision independently from the sender. A digest checks integrity but does not authenticate the sender. Restore accepts a new project, the same revision or a direct child of the current revision in the same lineage. For divergent histories choose a fresh store.

## Earlier workflows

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

## Phase 5.1 · Block characters

The v1 CLI now defaults to the **block** rig. Choose `--style cinematic` to restore the Phase 5 proportions and layered costume. This switch applies to pose, rig-check, preview, fight-pose, fight-check, fight, speech and picture-scout. The Python functions keep their previous default for existing callers. Pass `style="block"` explicitly when calling them. The legacy 5.0 installation, stored projects and third-party GLB files remain unchanged.

### First render

Run inside the extracted folder with the M4 picture dependencies below. No external models, recordings or paid services are needed for the studio.

```sh
python v1.py lineup --out work/cast --edge 720 --budget 1
python v1.py lineup --out work/cast --look fern --profile field --budget 1
python v1.py preview --studio --profile tall --look denim --height 540 --fps 24 --budget 72 --out work/spin
python v1.py preview --studio --profile field --look fern --angle -36 --motion step --height 540 --fps 24 --frames 48 --budget 48 --out work/walk
python v1.py rig-check --samples 61
python v1.py fight-check
```

Read result.image for a lineup PNG and result.movie for an MP4. Keep the corresponding receipt. Replay with --budget 0 for verified reuse. The lineup uses one frame, two CPU lanes at most and film quality. It supports the same short edges and memory estimate as picture-plan. With no look selected it stages nine actors and scales the field performers by 1.075 for similar group heights. Individual poses and pilot scenes use the measured heights below.

Studio previews show one block character. They default to a three-second rotation with the tall profile. Choose --motion spin, step, idle, turn, reaction, sit or block. The last motion raises a blade. Use standard preview without --studio for a station background, imported animation or custom controls.

### Change the cast

Choose a look from **denim, plum, honey, lagoon, fern, poppy, frost, amber, grove, guard, scout**. The lineup returns available IDs. Single-actor previews use --look. Paired commands accept --guard-look and --scout-look separately. These change appearance and keep the motion tracks and voice assignment. Use the same options for the scout and final movie.

```sh
python v1.py fight --out work/swap --guard-look poppy --scout-look frost --start 154 --end 166 --budget 12
python v1.py picture-scout ../Night-Shift-M4/script.json --out work/look --guard-look poppy --scout-look frost --budget 6
python v1.py speech ../Night-Shift-M4/script.json --out work/voiced --guard-look poppy --scout-look frost --edge 720 --quality film --budget 360
```

Picture receipts include style and wardrobe overrides. A style or wardrobe change needs new picture frames. The audio master can still be reused within this build. Picture-check reads the body style from the linked receipt. The picture quality flag controls shading and coverage independently of body style.

### Proportions and movement

One unit equals the selected height divided by 32. The tall rig is 1.88 m with four-unit arms. The field rig is 1.70 m with 3.25-unit arms. These widths and the hidden pivots are estimates from a single image. The head is an 8-unit cube. The torso measures 8 × 12 × 4. Each leg is a 4 × 12 × 4 column at rest. Flat clothing, hair and expression tiles sit just above these surfaces. See core/rig.json for measurements and core/block.py for the wardrobe.

Arms hang straight and swing from the shoulders. During combat, elbows and knees bend with recessed inserts. The paired stance uses 78% of the previous fore-aft foot offsets to fit shorter legs. Wrist targets and the blade contact schedule are shared with cinematic mode. Mouth and eye anchors move with the head. The rig preserves blinks, gaze and audio-driven mouth timing. Contact checks cover selected joints, soles, hands, blades and a torso proxy. Custom poses may need adjustment for costume overlap. This is a procedural rigid rig, with no skeletal mesh export step.

## M5 · Picture and visual review

Night Shift has a second CPU renderer with filtered shadows, material shading, reflections on the wet platform, rain ripples, focus falloff, lantern glow, layered costumes and a deeper station set. The wide camera holds the clock above the blade contact. Film mode samples four coverage positions per pixel and shares lighting on the same face. The original 5.0 source is unchanged. These controls apply to the staged Night Shift sequence.

### Render six frames first

Extract Night-Shift-M4-Project.zip beside this installation. The same English takes and timings drive this phase. Use the dependencies in M4 below. The first render builds local workers. Keep each project's output in its own folder.

```sh
python v1.py picture-plan --aspect landscape --edge 720 --memory-mb 768
python v1.py picture-scout ../Night-Shift-M4/script.json --out work/stills --edge 720 --quality film --memory-mb 768 --budget 6
python v1.py speech ../Night-Shift-M4/script.json --out work/night --edge 720 --quality film --memory-mb 768 --budget 360
```

Read result.sheet for the scout and result.files["performance.mp4"] for the complete movie. The scout covers frames 36, 105, 160, 212, 281 and 335 in a single worker run. It skips mixing and encoding. It cannot test motion or audio. It has its own cache. Both commands verify cached outputs with --budget 0. A new full view still costs 360 frames. Keep the complete speech output directory including picture, audio and all receipts.

| Mode | Use |
|---|---|
| classic | Earlier art and single-lane legacy worker |
| fast | New art with one coverage sample for drafts |
| film | New art with 2×2 coverage for close inspection |
| auto | Choose film from 540 pixels when memory allows, otherwise fast |

The default quality for fight, speech and picture-plan is auto. Scout and check take a specific mode and default to film. Use result.picture.mode from speech for review. Set --aspect to landscape, portrait or square. The edge is the shorter image dimension. The planner admits work against the smaller of estimated host headroom and --memory-mb in MiB. The estimate includes a 512 MiB minimum, allows up to two raster threads and cannot enforce an OS memory ceiling. Explicit modes fail if they exceed the allowance. The planner needs the numerical dependencies and renders zero frames. It reports the full uncached pilot cost. It cannot predict a cache hit.

### Check an export

Replace MOVIE and RECEIPT with the paths from result.files["performance.mp4"] and result.receipt of the same speech run. Use a fresh report filename for each check.

```sh
python v1.py picture-check MOVIE --receipt RECEIPT --aspect landscape --edge 720 --quality film --out work/check.json
```

The check verifies the linked local receipts, movie and caption bytes, stream clocks, audio level and 360 decoded frames. It examines luminance at a 270-pixel short edge and projects selected landmarks. Inspect result.automatic_pass even when the process exits normally. A failed check requires investigation. Thresholds are a 2% minimum anchor margin, under 10% bright clipping, frame standard deviation ≥6, eye span ≥10 pixels, 5th percentile mouth-region contrast ≥25 and 95th percentile transient area ≤5%. A transient is a one-frame luminance reversal exceeding 18 levels on both sides within one shot. Sparks and rain also trigger this measure.

A human reviewer must play each export at delivery resolution with captions enabled. Inspect silhouette separation, facial and costume detail, shimmer along edges and reflections, and readability. Inspect frames 155–165 and the tightest frame in stats. A still sheet alone cannot establish stability. Keep human_review pending until an actual decision is supplied. To record one, repeat the check with --decision FILE and a new --out. The JSON object must have schema "voxel.picture.decision/1", identity copied exactly from the matching report, a nonempty reviewer, decision "approved" or "changes_requested" and four boolean fields named silhouettes, detail, stability and readability. Approval requires all four true. The local record is self-reported and has no signature. Only a matching approval and all technical checks set ready_for_release_review. This never publishes anything.

### Optional skin comparison

With Blender 4.3 and the exact licensed Knight.glb identified in controls/knight.json, run intake and substitute its lock_sha256 for LOCK. Use fresh destinations.

```sh
python v1.py intake Knight.glb --policy controls/knight.json --out work/knight
python v1.py skin-study work/knight --expect LOCK --out work/study --size 540 --samples 32 --budget 9
```

The study measures vertex displacement at 18%, 46% and 73% of the chop action. The first six stills hold camera, mesh and lighting fixed in Cycles CPU and compare original skin weights against one dominant joint per vertex. The remaining three show upper-body motion transferred to the rigid voxel guard using the legacy renderer. The guard uses a different mesh, camera and lower-body stance. Compare its poses separately. This experiment covers one control asset. Full skinned character playback in the paired fight remains outside this build.

See the test commands at the end of this guide in the development kit.

## M4 · Speech and facial performance

The speech workflow uses the 12-second Night Shift pilot. It accepts one English line at a time on a shared 30 fps, 48 kHz clock. The guard is visible in frames 0–239 and 312–359. The scout is visible in frames 120–311. The narrator has no face. All frame ranges in scripts are half-open. Speech projects live in their own directory alongside the installation. Preserve that folder separately from disposable output. The legacy freeze command expects a 5.0 project and does not manage speech project revisions.

### Replay the pilot

Extract the separate Night-Shift-M4 project beside the Voxel-Studio-v1 folder. Run from Voxel-Studio-v1. It includes selected, edited voice performances and locked timings. The software ZIP excludes recordings and language models.

```sh
python v1.py doctor
python v1.py speech-plan ../Night-Shift-M4/script.json
python v1.py speech-check ../Night-Shift-M4/script.json
python v1.py speech ../Night-Shift-M4/script.json --out work/night --audio-only --budget 0
python v1.py speech ../Night-Shift-M4/script.json --out work/night --edge 270 --budget 360
python v1.py speech ../Night-Shift-M4/script.json --out work/night --edge 720 --budget 360
```

Use Python 3.10+ with NumPy and SciPy for checks. Audio needs FFmpeg with loudnorm. Picture also uses Pillow, a writable installation, C++20 compiler, ffprobe and FFmpeg with libx264, AAC and mov_text. See legacy/requirements.txt. Use --aspect portrait or square and --edge 270, 360, 540, 720 or 1080. Start with a small image. Reuse the same --out directory within one project, even when changing aspect. A verified picture hit allows --budget 0. A fresh view needs 360 frames. The audio master is shared across views. Changing gain_db or replacing narration can reuse the picture, provided the visible facial controls are unchanged. Inputs and cached outputs are hashed. Failed builds publish no partial delivery. Use a fresh --out if corruption is detected.

### Create a performance

1. Copy controls/speech.json to a fresh project as script.json. Edit the profiles and lines. Keep IDs unique, use English words and spell out numbers. Set start and end in frames without overlaps. The optional gain_db range is −12 to +6. Emotion accepts neutral, concern, resolve and urgent.
2. Run speech-plan with the path. The standard library command emits each speaker, direction, wording, exact file name, availability and sample limit for a local actor or authorized provider. A present file still needs verification. Never put provider credentials in this file. No command sends text or recordings to a service.
3. Place one dry mono 48 kHz PCM16 WAV named ID.wav alongside script.json. Preserve originals outside the project. Trim only silence. If a line is too long, revise the recording or schedule. For an offline English timing draft instead, use the following optional command with a build of FFmpeg containing the flite filter. It writes to a new folder and may speed up the draft to fit the slot.

```sh
python v1.py speech-draft controls/speech.json --out work/draft
python v1.py speech-align work/draft/script.json
python v1.py speech-check work/draft/script.json
python v1.py speech work/draft/script.json --out work/draft-output --edge 270
```

4. New recordings require the optional pocketsphinx package for speech-align. Tested with 5.1.1. The aligner runs a word pass and a phoneme pass. Only missing timing records require the package. Unknown words require dictionary coverage or reviewed timing records. Copy the project before editing. Keep the timing folder with the project. Its filenames hash the recording identity, text, sample count and role. Editing any of those fields requires new timing. Timing records store word objects with phones as [ARPAbet, local start sample, exclusive end sample]. Review them before release. Forced alignment assumes the supplied text.
5. For a second check, install vosk and supply a trusted local English model directory to speech-check using --asr-model PATH. Inspect result.transcript_check.all_match and individual transcriptions even if the command exits successfully. Listen to the final mix too. Recognition is approximate and never edits the script.

### Results

Read result.files for the MP4 with selectable English captions, captions.srt, tracks.json, mix.wav and four aligned stereo WAVs. The narration, dialogue, ambience and effects stems sum to the master in integer PCM. tracks.json contains per-frame controls and absolute closure and caption timing in samples. The audio receipt records script, timings, tools, levels and hashes. The video receipt records the linked master key, picture digest, encoded levels and stream checks. Master and decoded AAC must be within −16.2 to −13.8 LUFS and at most −1 dBTP. The mouth models use ARPAbet groups, jaw, lip width, teeth and tongue with independent brow and eye motion. P, B and M receive a closed frame even for very short phones. These checks assess rig timing. They do not establish perceptual accuracy on other speakers, languages or scenes.

## M3 · Night Shift

Run the pilot with a local CPU from the extracted source directory. Use Python 3.10+, NumPy, SciPy, Pillow, a C++20 compiler, FFmpeg with libx264 and AAC, and ffprobe. The pilot uses original voxel geometry and locally synthesized effects. No downloads or media packs are needed. Use a separate output folder per project.

```sh
python v1.py doctor
python v1.py fight-check
python v1.py fight-pose 160
python v1.py fight --out work/night-shift --start 120 --end 240 --budget 120
python v1.py fight --out work/night-shift --edge 720 --budget 360
python v1.py fight --out work/night-shift --edge 720 --budget 0
python v1.py fight --out work/night-shift --aspect portrait --edge 540
python v1.py fight --out work/night-shift --aspect square --edge 540
python v1.py fight --out work/night-shift --angle oblique --start 120 --end 240
```

- **fight-check** computes both performers' poses and checks geometry, timing and all six camera variations without invoking the renderer. **fight-pose** returns the 48 kHz tick, joints, planted feet, face, weapon owner and grip for an absolute frame numbered 0 to 359. Both commands require NumPy and SciPy.
- **fight** defaults to the full 360-frame, 30 fps landscape pilot at a 270 pixel short edge. Choose 270, 360, 540, 720 or 1080 with --edge, landscape, square or portrait with --aspect, and main or oblique with --angle. The two angles use the same performance. The preview action is fixed to Night Shift. This command does not migrate existing projects to a combat schema.
- --start is inclusive and --end is exclusive. Ranges retain the original clock, so a 120–240 excerpt contains the impact at local frame 40. The generated effects WAV is an exact slice of the full stereo PCM mix. The --budget argument caps new frames. A new request requires enough budget for the whole range. Identical verified requests reuse the result. Partially overlapping ranges do not reuse frames. A zero frame budget still permits worker preparation and integrity checks.
- Read result.movie, result.effects and result.receipt. The receipt records camera and range, source and environment digests, checked media hashes, frame counts, timing and checks. The renderer writes to a temporary directory before publishing the complete directory. Keep the files together. If a cached file fails verification use a fresh output directory. Do not delete a previous release to retry a preview.

### How to read the action test

The event schedule and the two local motion tracks are in core/fight.json. All frame indices start at zero. The guard approaches and turns during 0–119. The scout steps into the exchange at 120–239. The camera cuts to the scout at 240 and the guard's reaction at 312. The final exchange of looks is silent except for the environmental effects. Use speech for the voiced edit and aligned mouth motion.

| Event | Frame | Seconds |
|---|---:|---:|
| Windup | 140 | 4.667 |
| Commitment | 153 | 5.100 |
| Contact, sparks and sound onset | 160 | 5.333 |
| Recoil | 163 | 5.433 |
| Release | 171 | 5.700 |
| Recovery | 200 | 6.667 |

At contact the hands hold separate practice swords. The 4 cm blade depth determines the centre-line spacing between touching flats. Core checks require contact on frames 160–162, a bind error within 2 cm, timing within one frame, and planted sole and grip errors within 1 cm. The continuous check uses finite capsule axes moving linearly between consecutive sampled poses. A conservative distance bound catches possible contacts even if both endpoints are separated. It also checks a broad opposing pelvis-to-head capsule. These checks do not cover arbitrary mesh deformation, limb collisions or every point of a rotating blade. A possible extra contact fails validation.

Camera checks project eyes and mouths for visible performers plus blade endpoints, hands and foot markers during the exchange. The minimum normalized margin is 2 percent of each screen dimension. This test checks framing only. Inspect the actual movie for occlusion, cloth intersections and readability before release.

## M2 · Preview the two adult rigs

Run the following from the unzipped root. Pose and rig-check use NumPy and SciPy. Preview additionally needs the freeze dependencies, FFmpeg with libx264 and ffprobe. Use an output directory specific to your project, outside the imported source. Generated media, installed libraries, caches, external packs and compiled workers are excluded from this ZIP.

```sh
python v1.py rig-check --samples 61
python v1.py pose --motion block --phase 0.5 --profile field
python v1.py preview --out work/night-shift
python v1.py preview --out work/night-shift --budget 0
python v1.py preview --out work/night-shift --height 720 --fps 24 --budget 192
python v1.py preview --out work/study --profile tall --motion block --controls controls/grip.json --angle 35
```

The default reel is an eight-second silent study of a step sequence, a facial reaction and a two-handed guard. The two actors demonstrate the same motion separately. Use the M3 fight command for paired blade contact. Output is the path in result.movie. Keep the adjacent JSON receipt to reuse an unchanged preview. A zero frame budget permits verified reuse only. Checking or compiling the local worker may still take time.

* Use --profile tall (1.88 m) or field (1.70 m). Height is measured from sole to skull in the neutral pose. Both profiles are available together in preview. Choose idle, turn, sit, step, reaction or block with --motion. Use a single profile for a custom pose. Preview uses a preset stage and dedicated cameras. Schema 2 story projects still use their original renderer and rigs.
* The short edge is 270, 360, 540 or 720. The frame rate can be 12, 24 or 30. Single motions default to two seconds. Specify --frames for 1 to 360 samples, spanning the whole motion. The default uncached budget is 96 frames. --angle changes the camera azimuth by up to 75 degrees. Extreme angles and custom transforms need a framing check.
* Pose returns world coordinates in metres at --phase 0 to 1, 3×3 basis matrices, planted feet, face controls and an optional weapon axis. The shared definition in core/rig.json uses right-handed coordinates with Y up, forward +Z and actor right at negative X. Dotted .r and .l identify the actor's sides. Hair and accessories extend outside the skull measurement.
* --controls accepts one JSON record with optional origin and platform translation vectors, heading in radians, face and grip. Face accepts blink, open and round in [0,1], brow and gaze in [-1,1]. Grip accepts center and axis in actor coordinates and a lead hand of -1 for right or 1 for left. It selects two-hand IK. Each sample runs independently. Use the JSON pose API for per-frame controls. The movie command applies a single override record to every sample.
* rig-check measures reconstructed soles, stance drift and grip centres in metres. A 1 cm violation fails the command. Numerical joint error is distinct from pixel accuracy, costume clearance and deformation quality. The sit study lowers into a seated pose without a chair collision solver. Platform support covers translation. There is no automatic lip sync in this release.

### Use an imported action

First import an authorized, compatible GLB (see Local asset intake). Use the lock digest returned by intake, and keep the original filename in the imported directory.

```sh
python v1.py pose --asset work/knight --expect LOCK_SHA256 --clip Block --profile tall --phase 0.5
python v1.py preview --asset work/knight --expect LOCK_SHA256 --clip Block --out work/knight-preview --profile field
```

This adapter reads named dense float TRS channels, including STEP, LINEAR with shortest-arc quaternion interpolation and CUBICSPLINE. It reconstructs world transforms and uses chest and head orientation changes and arm directions on the two rigid profiles. It expects the named .l and .r chains listed in core/rig.json, tested with the Knight control. It rejects missing or ambiguous actions and unsupported mapped transforms. Use an idle base for imported motion. Feet stay in the v1 stance. The adapter does not transfer the original mesh, skin weights, lower-body motion, morph animation or automatic weapon attachment. Uploaded source media and third-party character packs stay local.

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

Supported inputs are a single opaque VOX with RGBA or a self-contained GLB 2.0 with one BIN chunk, dense accessors and embedded PNG textures. Maximum input size is 32 MiB. Validation checks structure, references, animation dimensions, key times and declared coverage. It does not fully validate PNG decoding, bind poses or skin weights. Other formats, external resources, sparse accessors and glTF extensions need a separate adapter. Source axes, scales, pivots, joints, clips and materials stay in the original file. Socket names are candidates inferred from node names. The optional M2 motion reader below uses a subset of the inventoried data.

## Package a workspace from the development kit

Use a fresh destination. The release tool validates the original control before removing its test files from the runtime inventory. It also generates identical agent instructions from AGENTS.md. Maintain maintenance/runtime-files.txt when adding modules or fixtures. The optional story must use portable flat filenames. Only its referenced assets are copied, including voice recordings. Check their distribution rights.

```sh
python -S maintenance/release.py ../runtime.zip
python -S maintenance/release.py ../workspace.zip --example ../Passage/story.json --name Passage
```

## Repeat the tests in the development kit

```sh
python -m unittest discover -s tests -v
cd legacy
python -m unittest discover -s tests -v
```

Optional 5.0 tests require the separate Part 2 projects and vengi. Keep the original distribution, source projects and approved media backed up independently.
