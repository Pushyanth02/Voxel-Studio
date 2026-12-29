# Voxel Studio 5.0

A local CPU workflow for directing, rendering and checking voxel films. Create a separate project for each production. The standard entry point is **studio.py**. The engine ships as C++20 source and builds on the first validation or render.

## New in 5.0

[Quick start](START_HERE.md) · [Beat board and multi-aspect delivery](docs/PRODUCTION.md) · [Measured results](docs/RELEASE_50.md)

Use `python agent.py board -p starter` to generate an editable beat board. Apply a checked JSON edit with a source digest, make reversible checkpoints, and render portrait, square and landscape versions from the same timeline. Each aspect has its own review sequence. Adaptive drafts use a shared frame allowance across all requested formats.

## Start in an agent workspace

Codex, Gemini CLI and other agents can use the [shared operating guide](AGENT_WORKFLOW.md). Run `python agent.py doctor` for a JSON environment check. The entry point works from other working directories and accepts project digests for handoffs.

## First run

Use Python 3.10 or newer with pip, a recent g++ or clang++ on PATH, FFmpeg with libx264, libass, alimiter and ebur128, and ffprobe. Set CXX to a compiler executable if necessary. Run these commands in the extracted folder, preferably in a virtual environment.

```sh
python -m pip install -r requirements.txt
python studio.py doctor
python studio.py init -p Lantern
python studio.py validate -p Lantern
python studio.py run -p Lantern
```

Open **output/Lantern-animatic/Lantern.html**. The new project starts with an editable three-second signal scene. Replace the example in **projects/Lantern/project.json** with your own cast, action, shots, sound and camera keys. No network service, external voice model or GPU is needed for these examples once dependencies are installed.

[Follow the staged workflow](WORKFLOW.md) for review, recovery and delivery. The default downloadable master is **output/Lantern-compact/Lantern.mp4** after both reviews. Set delivery to final for a 1080p master. During production use `python studio.py status -p Lantern` to find the next step.

## Introduced in 4.8

[Start in a fresh workspace](START_HERE.md) · [Rendering and recovery](docs/RENDER.md) · [Measurements](docs/RELEASE_48.md)

Use `python agent.py draft -p starter --budget 36` to render the example with adaptive shading. Use `cache` to prepare production-quality shots across bounded jobs. Both accept `--memory-mb`, `--workers`, `--budget`, `--shot` and `--expect`. The CPU worker uses parallel row bands and optional AVX2, and reuses checked static shadows. A draft has a separate cache and no editorial approval.

## Introduced in 4.7

Audit dialogue, including offscreen narration, before rendering. Direct individual lines, time phrase captions from local transcripts and export a listening page with synchronized WAV stems. The encoded edit is checked against the scheduled performances. Existing projects keep the standard settings.

- [Speech and audio guide](docs/SPEECH.md) with a nine-second example
- [Test results and limits](docs/RELEASE_47.md)
- [Workspace handoff](AGENT_WORKFLOW.md)

For a project with selected takes, run `python agent.py audio -p ID --strict`. Extract the returned ZIP and open index.html. The basic audio pass uses the existing Python and FFmpeg installation. Timed speech recognition is optional.

## Introduced in 4.6

Direct key, fill and rim light across story beats. Place reusable room modules, background walkers, rain and drifting motes. Animate a water surface or fracture wood, stone and metal at a verified impact. These additions are opt-in for schema 2.

```sh
python agent.py validate -p lanterns --profile compact --strict
python agent.py compare -p lanterns
python agent.py run -p workshop --workers 1 --budget 42
```

Start with [the environment guide](docs/ENVIRONMENT.md) and [4.6 verification results](docs/RELEASE_46.md). For blind review, distribute only the comparison page. Retain its scoring key separately.

## Introduced in 4.5

- [Camera direction](docs/CAMERA.md) compares the original with three alternatives, checks visible faces, screen order, subtitle space and marked impacts, and reports recurring-room changes. Existing shots keep their authored paths.
- Try `python agent.py scout -p encore --boards` and open **output/encore-scout-30/index.html**. Select a camera and save its path for review.
- Try `python agent.py run -p encore --workers 1 --budget 48` for a four-second performance with a delayed reaction hold. Render stages continue to require genuine review decisions.
- [Measured results](docs/RELEASE_45.md) include a 50-cut challenge, performance data and limitations. Keep 4.4 alongside this installation.

## Introduced in 4.4

- [Reuse rooms and props](docs/WORLD.md) across cuts. Change ownership, placement, visibility, costumes or damage by ID. The review page displays the current room and carried items.
- Render a walking or trotting dog, check carried items against the floor and selected obstacles, and generate prop variants from local templates.
- Try `python studio.py run -p fetch --workers 2` and open **output/fetch-animatic/fetch.html**. Run the same command with `-p return` for a second short sharing the asset designs.
- Read the [test results and limitations](docs/RELEASE_44.md). Keep 4.3 alongside this release and copy projects into the new installation for testing.

## Introduced in 4.3

- [Direct contact and performance](docs/PERFORMANCE.md) with object-led reach, carry, release and handoff clips, hinged props, finite steps with planted feet, two-axis eye targets and timed listener reactions.
- Import aligned ARPAbet speech data tied to a take. Preserve bilabial closures. Read the stage timings in the review page and export JSON.
- Try `python studio.py run -p relay --workers 2` and open **output/relay-animatic/relay.html**. Inspect both hands at the two-second transfer. The [phone](projects/phone/project.json) and [door](projects/door/project.json) projects demonstrate foot placement and fixed pivots.
- Read the [test results](docs/RELEASE_43.md) before migrating. Keep 4.2 alongside this installation. Existing schema 2 projects can use the new controls selectively.

## Introduced in 4.2

- [Upgrade guide and plan](docs/UPGRADE.md) covers the six project reports, new JSON options, measured performance and remaining production tests.
- Run `python studio.py run -p afterglow` for a five-second acting demonstration. Open **output/afterglow-animatic/afterglow.html**. Choose a shot or jump to its opening, middle or final frame. The review desk shows the shot's look, protected faces, cache status and checks.
- Add timed acting cues, hide unwanted objects at cuts, check required lines and lock the cast and recordings. Existing schema 2 projects can keep their manual animation.
- Use `python studio.py plan -p afterglow --profile compact` for the missing frame and pixel counts. Add `--shot wake` to focus native checks. Run `python -m tools.benchmark` to repeat performance checks locally.

## Introduced in 4.1

- [Stage a fall, a handoff or a rescue](docs/STAGING.md) with timed contact and surface changes. Use different stride phases for groups and aim weapon trails from the blade tip. The examples share no recordings, narrative state or approval files.
- Set a shutter per shot for motion blur. Combine it with spatial supersampling where detail matters. Run `python studio.py plan -p Lantern --profile compact` to see the work by shot.
- Set an optional `maxMB` for checked two-pass delivery. The review page shows the file size, frame number, action markers and slow playback controls. Repeating run reuses a valid compact or final export.
- Try `python studio.py run -p catch` and open **output/catch-animatic/catch.html**. The four-second [example](projects/catch/project.json) shows how to stage a knockback, a planted hand and a wrist hold in three shots. Follow the workflow to review and export.

## Existing production features

- A separate template restores project creation. Local casting, media and project-specific shot keys isolate productions. New projects inherit no prior story, feedback, recordings or approvals.
- Facial animation uses timing from each selected take, optionally with mouth cues. The rig supports independent blink phases and continuous jaw, teeth and lip shapes.
- Movement follows traveled distance. Local or world hand sockets drive wrists and props. Secondary grips, projectile release, impact proof, seated recovery and visible-face checks are available from scene JSON.
- Portrait, landscape and square frames render natively. Optional 2× supersampling, per-pixel lighting and verified color tags are integrated with the shot cache and delivery checks.
- Use `bundle` to move one project between installations. The source ZIP includes the selected project's media and a checksum manifest. Keep it private when your source media is private.

## Reference

| File | Use |
| --- | --- |
| [Workflow](WORKFLOW.md) | Production order and exact commands |
| [Staging and quality](docs/STAGING.md) | Contact, falls, event-based wear, shutter and file size |
| [Animation controls](docs/ANIMATION.md) | Motion, prop handling, expressions and camera visibility |
| [Schema](docs/SCHEMA.md) | Base project format and tracks |
| [Direction](docs/DIRECTION.md) | Contact markers, fracture, camera paths and asset recipes |
| [Verification](docs/VERIFICATION.md) | Reproducible checks, limits and migration |
| [Sources](docs/SOURCES.md) | Original dependency and attribution notes |

The [starter](projects/starter/project.json), [range](projects/range/project.json) and [duel](projects/duel/project.json) projects are independent technical fixtures. Each is separate from the template. The .agents folder contains a portable production guide for compatible assistants. All commands also work without an assistant.
