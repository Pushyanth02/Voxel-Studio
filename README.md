<div align="center">

# Voxel Studio

**Direct a voxel film from a script. Render it on a CPU. Resume from the last verified shot.**

[![Tests](https://github.com/Pushyanth02/Voxel-Studio/actions/workflows/ci.yml/badge.svg)](https://github.com/Pushyanth02/Voxel-Studio/actions/workflows/ci.yml)
[![M8.5 maintenance](https://img.shields.io/badge/M8.5-maintenance-087e79)](https://github.com/Pushyanth02/Voxel-Studio/releases/tag/m8.5)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-30517b)](legacy/requirements.txt)

<img src="docs/media/passage.gif" width="720" alt="Passage preview. A traveler crosses a rainy station, clashes blades with a guard, then joins him at a glowing library gate and in a garden.">

*Passage · 7 shots · 606 frames · 20.2 seconds*

[Watch the full film](https://github.com/Pushyanth02/Voxel-Studio/releases/download/m8.5/Passage-Phase-8.mp4) · [Download the workspace](https://github.com/Pushyanth02/Voxel-Studio/releases/download/m8.5/Voxel-Studio-v1-Phase-8-Maintenance-Workspace.zip) · [Read the guide](GUIDE.md)

</div>

Voxel Studio is a local animation toolkit for artists and coding agents. A JSON story defines the cast, props, dialogue, camera and lighting for each shot. The command line returns a JSON result with revision IDs, frame budgets and paths to rendered files. Planning works offline with the Python standard library.

## M9 source build

Use branch `m9` for the current source build. The previous release downloads below remain pinned to M8.5. Start with a separate store when switching versions.

- Story actors now support `walk`, `run`, `kneel`, `rise`, `equip`, `hold`, `attack` and `fall`. A gait covers two cycles. For looping in a custom scene, accumulate the completed displacement or subtract the linear displacement from the sampled joints and drive the actor along your own path. Equip and attack use the right palm socket. Kneel and rise use the existing lowered sit pose.
- Use `story scout` with `--page 1` through the last page (48 shots each). Use `--sample start|middle|end|impact`. Impact picks the first duel contact or falls back to the midpoint. A scout still samples a single instant per shot. Look at `visibility.issues` for sampled occlusions and turned faces. Intentional rear shots can leave visibility off.
- Read `story plan` → `dialogue.warnings` for missing takes and captions shorter than 0.75 seconds or above 20 characters/second. Set shot field `caption_only` to true for an intentionally unvoiced caption. These checks do not transcribe recordings.
- Custom animation code can call `core.staging.impact` and `pickup` in seconds. Drive sound and debris from the same contact time. Pass `material="metal"` to `Boxes.box` or `Boxes.local` when targeting the M9 picture worker. The optional prefix is `-9 <kind> 4` for default, metal, wood, skin, cloth or water (0–5). The original unprefixed palette path is unchanged. The packet fade now scales linear light before tone mapping.
- The renderer blends across mirror and defocus thresholds. Close and medium camera side follows the initial blocking. Expression edits reuse unaffected 30-frame chunks except under automatic visibility, where a change may alter the entire camera path.

### Optional online voice pass

Install `edge-tts` from [rany2/edge-tts](https://github.com/rany2/edge-tts) and FFmpeg. Only this explicit command sends missing dialogue to Microsoft’s online speech service. It leaves existing takes and intentionally silent captions alone, extends short shots and writes a fresh portable story. Use `--voice ActorName=en-US-AvaNeural` for per-actor casting. The default also covers narration. Generated recordings need human review. Edge TTS produces speech only. Mix effects and music separately.

```sh
python -m pip install edge-tts
edge-tts --list-voices
python v1.py story edge-voice draft.json --out voiced --default en-US-AndrewNeural
```

The props `shelter`, `banner`, `rubble` and `brazier` are also available in Story. The brazier adds a warm local light.

## Pick a download

| M8.5 maintenance build | Contents |
| --- | --- |
| [Agent workspace](https://github.com/Pushyanth02/Voxel-Studio/releases/download/m8.5/Voxel-Studio-v1-Phase-8-Maintenance-Workspace.zip) | Start here. Includes the editable film, four recordings, timed dialogue, two props, START.md and example.json. |
| [Runtime](https://github.com/Pushyanth02/Voxel-Studio/releases/download/m8.5/Voxel-Studio-v1-Phase-8-Runtime.zip) | Run an existing project with the smaller engine and integrity checks. |
| [Development kit](https://github.com/Pushyanth02/Voxel-Studio/releases/download/m8.5/Voxel-Studio-v1-Phase-8-Development.zip) | Original maintenance source snapshot with regression suites and packaging tools. |

For the ZIP, extract into a writable folder and follow START.md. For a source checkout, use the steps below.

## Render your first storyboard

On Linux, install Python 3.10 or newer, a C++20 compiler and FFmpeg with ffprobe, libx264 and AAC. The first render compiles the worker. No GPU or paid API is required.

```sh
git clone -b m9 https://github.com/Pushyanth02/Voxel-Studio.git
cd Voxel-Studio
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r legacy/requirements.txt
python v1.py doctor
```

Import the example once into a fresh store. Use the same directory for subsequent calls.

```sh
python -S v1.py --store ../jobs story import Passage examples/Passage/story.json
python -S v1.py --store ../jobs story plan Passage --edge 540
REV=$(python -S v1.py --store ../jobs story status Passage | python -c 'import json,sys; print(json.load(sys.stdin)["result"]["revision"])')
python v1.py --store ../jobs story scout Passage --expect "$REV" --edge 540 --quality film --budget 7
```

Open `result.sheet` and check `result.metering`. To render the movie, run the next command in the same shell. Repeat if the response says `paused`. The budget counts new frames only.

```sh
python v1.py --store ../jobs story render Passage --expect "$REV" --edge 540 --budget 606
python -S v1.py --store ../jobs story result Passage --expect "$REV" --edge 540
```

Read `result.movie` and enable the subtitle track. For short sessions use `--budget 30`. Preserve your store across restarts. Existing projects require the current revision on edits. A different engine build can invalidate cached views.

## What to try next

- **Block a fight.** Set strike frames for high, low and crossing exchanges. The paired solver drives grips, recoil, sparks, camera shake and sound together.
- **Light a scene.** Animate exposure, bloom, volume and sun direction. Turn on `visibility` checks to flag obstructions at sampled frames.
- **Direct a conversation.** Combine timed mouth shapes with gestures and gaze. Narration stays separate from actor speech.
- **Change one shot.** Use `story plan` to inspect the pending frames, then reuse verified tiles and segments. Export the story to transfer its sources.

[Story format and limits](GUIDE.md) · [Architecture](docs/ARCHITECTURE.md) · [Agent instructions](AGENTS.md) · [Release history](CHANGELOG.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md)
