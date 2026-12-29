# Rendering in limited workspaces

[Quick start](../START_HERE.md) · [Agent interface](../AGENT_WORKFLOW.md) · [Performance measurements](RELEASE_48.md)

## Choosing an action

| Action | Default | Result |
|---|---|---|
| doctor | No project | Installation checks, detected CPU capacity, estimated memory, disk and archive integrity |
| inspect | Project sources | IDs, files and a handoff digest. Works without third-party Python packages |
| plan | 540p preview, 30 fps | Production cache hits, expected misses, pixel work and worker schedule |
| draft | 270p animatic, 12 fps | Adaptive preview under output/ID-draft. A complete film includes sound and subtitles. A single shot is a silent camera check |
| cache | 270p animatic, 12 fps | Prepared production clips only. Select the profile that the next run will need |
| run | Next editorial stage | Verified edit and review artifacts using the production renderer |

The short edge sets the resolution. Use --profile animatic with plan to match the default cache command. Draft supports animatic and preview. Production profiles continue to use full shading, including the production animatic. Draft cannot issue approvals or populate the production cache.

## Working through short sessions

Run commands in the extracted folder or use the absolute path to agent.py. The following examples assume a fresh starter project. Substitute the source_sha256 returned by inspect for DIGEST. Avoid simultaneous writers on one project.

```sh
python agent.py plan -p starter --profile animatic --workers 2 --memory-mb 512 --expect DIGEST
python agent.py cache -p starter --budget 20 --memory-mb 512 --expect DIGEST
python agent.py cache -p starter --budget 20 --memory-mb 512 --expect DIGEST
python agent.py run -p starter --budget 0 --memory-mb 512 --expect DIGEST
```

- Cache and draft take complete shots that fit the remaining uncached frame count, in source order. A large shot can be deferred while a later smaller one fits. The next call rechecks previous outputs and continues. Already verified clips cost zero frames.
- Read result.remaining and next_action. If the next action is increase_budget, choose at least result.minimum_next_budget or select a different shot. A zero budget inspects misses without generating new frames. A completed draft can also be assembled from existing verified clips.
- For a single-shot pass add --shot with an existing shot ID. Completion refers to the requested scope. A whole-film run still needs all its clips. Run keeps its original all-or-nothing uncached frame budget.
- Use --strict to return exit 3 on findings. For adjust_resources, lower the profile or increase the worker memory allowance within the host limit. For stale_source, stop and reconcile changes before using a new digest.
- Checkpoints are shot-level. A terminated worker may leave temporary files and the unfinished shot must restart. Keep the installation folder and cache on persistent local storage to resume. The cache is local to the installation. A new workspace should extract clean sources and rebuild the required clips.
- Optional warm-up commands never replace approved exports. Only run and the existing human review flow can advance the production. Technical checks cannot confer editorial approval.

## Resource planning

The scheduler considers process affinity, available CPUs, Linux cgroup v2 cpu.max and memory limits when present. It uses 75% of detected available memory for render planning. On hosts without memory telemetry it uses a 1,024 MiB scheduling budget. A user limit via --memory-mb can only reduce the estimate.

For each uncached shot, the planner budgets raster buffers, shadow maps, supersampling, shutter accumulation, projected geometry, scene packets and video encoding. It uses the largest shot estimate to restrict simultaneous renders. The requested worker count is an upper bound. Remaining CPU slots can shade row groups within each active worker, up to eight shading lanes. FFmpeg and the runtime also use CPU threads. Multiple independent projects do not share a global reservation.

This estimate is a scheduling guard, not an operating-system memory cap. Project loading, native compilation, validation, audio mixing and delivery can consume additional memory. For a constrained workspace, start with one worker, short projects and an animatic. A small frame budget limits new video work. It does not guarantee a time limit. Free disk reported by doctor is a snapshot. No automatic deletion occurs.

## Quality and fallback

- On Linux x86-64, when NumPy reports AVX2 support, the local compiler can build a vectorized kernel for eight neighboring pixels on one surface. Different faces, unsupported radii and boundaries use the scalar kernel. Set VOXEL_SIMD to 0 in the process environment to force portable compilation. If the optimized compilation fails, the build attempts a portable worker. CMake also supports the portable path.
- When FFmpeg burns subtitles, its font cache uses build/xdg inside the installation. A writable home folder is optional.
- The renderer runs on CPUs. Device-node detection is advisory. It neither installs a driver nor selects an untested GPU implementation. No GPU hardware was exposed in the test workspace.
- Shading, tone mapping and antialiasing operate in independent 16-row groups. Each downsampled bloom cell belongs to one group. Built-in home and guild rooms reuse immutable geometry within the worker. Animated particles and foreground objects update every sample.
- Static shadow reuse requires matching light projection, texture size, transforms and extents of the set's shadow casters. Foreground casters are drawn again. The map stays local to the current shot process. A changed projection forces a fresh pass.
- Draft reuses shading inside small two-by-two groups of the same visible face or sky. The projected head bounds of actors and dogs retain full shading plus a 40-pixel guard. Post-processing can introduce small differences. Judge subtle motion, shading and text on the production review.
- Segment cache keys include worker, mode, project, dimensions, sampling, frame rate, encoder settings and packet. Clips are hashed before reuse. Draft assembly checks source revision, clip keys, video bytes and caption bytes. A sound-only change can reuse picture clips while rebuilding the mix.

## Reproduce the benchmarks

Use a trusted worker from 4.7. Prepare the Midnight example with the same takes from the 4.8 review kit or follow the [speech guide](SPEECH.md) to generate local alternatives. Different takes can change exact pixels. Run the benchmark from the installation folder.

```sh
python -m tools.check_render /path/to/4.7/worker --edge 720 --rounds 3 --output render-check.json
python -m unittest discover -s tests -p test_v48.py
```

The benchmark samples the same 12 output times per scene in each mode. Every measured packet starts a new worker. It rotates mode order and rejects mismatched production RGB or unstable repeats. It also exercises the experimental draft kernel at the benchmark resolution. Normal draft commands are limited to 270p and 540p. Raw native measurements exclude compilation, scene preparation, audio and encoding. See [the results](RELEASE_48.md) for the scope and caveats.
