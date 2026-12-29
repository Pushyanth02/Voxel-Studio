# Voxel Studio 5.0 in a new workspace

Use the source ZIP for production work. The separate demonstration is optional. This release runs on a CPU and needs no account, API key, GPU, background server or voice model for the starter project.

## Extract once

Choose a new writable folder with permission to run local programs. The archive contains one VoxelStudio-5.0 directory. Preserve the entire tree, including the hidden .agents folder. Keep earlier versions and live projects separate.

```sh
python -m zipfile -e VoxelStudio-5.0.zip "studio work"
cd "studio work/VoxelStudio-5.0"
python agent.py doctor
```

Use the host's Python 3.10+ executable. Full rendering needs NumPy, SciPy, Pillow, a C++20 compiler with thread support, FFmpeg with libx264 and libass, and ffprobe. Install missing Python packages with `python -m pip install -r requirements.txt` in your chosen environment. For offline machines, supply the system tools and compatible Python wheels beforehand. The first render or validation compiles a local worker. Later commands reuse it.

Doctor returns one JSON object. On a fresh extraction, check ok, result.package.state equal to intact, and result.writable. It reports available CPU slots, a memory estimate and free disk space. If dependencies are missing, inspect still reads a project using the Python standard library.

## Try a short render

```sh
python agent.py inspect -p starter
python agent.py draft -p starter --workers 1 --memory-mb 512 --budget 36
```

Open the MP4 listed in artifacts. The starter is a three-second film with two shots. A draft has no effect on production approvals. To avoid any uncached rendering, repeat with --budget 0. When the video, captions and inputs still match, result.assembly_cached is true.

For shorter sessions, use the following sequence with a fresh project cache. The first two calls split the production render into the two shots. The third assembles the animatic for human review.

```sh
python agent.py cache -p starter --profile animatic --memory-mb 512 --budget 20
python agent.py cache -p starter --profile animatic --memory-mb 512 --budget 20
python agent.py run -p starter --workers 1 --memory-mb 512 --budget 0
```

Read state, issues and next_action on each call. Available memory may vary. The scheduler estimates native rendering and encoder memory. Planning, compilation, sound and assembly use additional resources. Keep the extracted folder between sessions to resume. On a different machine, transfer project sources and build a fresh local cache.

## Test the 5.0 workflow

```sh
python agent.py board -p starter
python agent.py produce -p starter --profile adaptive --aspects portrait square landscape --memory-mb 320 --budget 108 --strict
```

The board is output/boards/starter/index.html. Each requested aspect gets its own rendered frames. Use the paths in artifacts to open the three draft videos and their review pages. Repeat the same command with --budget 0 to verify reuse. The first draft command above may already have prepared the portrait shots.

For production, omit --profile adaptive and check result.variants for each stage. The production path uses separate approval records per aspect. The [5.0 guide](docs/PRODUCTION.md) covers script exchange, editable beats, size caps, workspace limits, interrupted jobs and rollback.

## Work on your own film

Create a separate ID with `python agent.py init -p MyFilm`. Edit projects/MyFilm. Keep recordings and media inside that project. From another directory, run the same commands with a quoted absolute path to agent.py. Resolve returned artifact paths from the installation folder. Use --expect with the latest source_sha256 for handoffs.

- [Shared commands for Codex, Gemini CLI and other agents](AGENT_WORKFLOW.md)
- [Resource limits, cache recovery and CPU fallback](docs/RENDER.md)
- [Full production workflow](WORKFLOW.md)
- [Measured results and limits](docs/RELEASE_50.md)
