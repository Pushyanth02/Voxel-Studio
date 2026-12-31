# Voxel Studio 4.8 | Rendering in agent workspaces

[Quick start](../START_HERE.md) · [Agent commands](../AGENT_WORKFLOW.md) · [Reproduce the benchmark](RENDER.md) · [Measurements](performance48.json) · [Roadmap](UPGRADE.md)

## Using the release

Extract the source ZIP into a fresh writable folder. Keep 4.7, its cache and any signed-off exports together for rollback. Copy your project sources and recordings into the new installation under a unique ID. Render again before review. Changing the engine changes the revision that an approval covers.

1. Run `python agent.py doctor` to check the extracted files, toolchain, CPU allocation, available memory and disk. The ZIP contains one directory and a SHA-256 inventory. This detects changes relative to the enclosed list. It does not authenticate the publisher.
2. Run `python agent.py inspect -p starter` with the Python standard library. Other commands share a versioned JSON response and relative artifact paths across local agents. Use the source digest for a handoff.
3. Run `python agent.py draft -p starter --budget 36` to check the edit cheaply. Repeat with `--budget 0` to verify reuse. Use `cache` to prepare full-quality shots in short sessions, then `run` to assemble a production review. Draft and production use distinct clip keys.
4. Keep the working folder to resume. Recovery happens at shot boundaries. Unfinished shots restart. The work budget counts uncached output frames. It does not include compilation, validation, audio, assembly or time spent checking the cache.

The source distribution excludes compiled workers, cache files, live project media and approval history. The optional review kit includes the Midnight recordings for local playback and reproduction. The installation needs no remote rendering service. Dependency installation may require a network or preloaded packages.

## Why CPU rendering changed

A 360p phase probe across three scenes attributed 62–65% of measured native work to shading. The renderer now distributes independent bands across CPU threads, uses AVX2 when supported on Linux x86-64 and retains a portable build. It reuses immutable room geometry and checks shadow dependencies before reusing a static shadow map. The draft mode shares shading on small regions of the same visible surface and retains full shading around projected heads.

The scheduler considers CPU affinity, Linux cgroup v2 limits and the largest pending shot. The memory allowance guides concurrent rendering. It is an estimate, and additional memory is needed for setup, sound and assembly. In a 320 MiB scheduling test with eight requested workers, one worker used two CPU threads to render the 108-frame dialogue draft. No GPU was exposed. The current renderer is CPU-only.

## Cold renderer results

The test workspace ran Linux x86-64 on an AMD EPYC 7763 with two CPU slots, an 8 GiB cgroup limit and GCC 14.2.0. Each case used 12 sampled output frames in a new worker, repeated three times with rotating mode order. All three modes used identical scene packets. Elapsed times include worker launch and RGB transfer. They exclude compilation, scene preparation, audio and video encoding. Aggregate speedup divides the sum of per-scene median 4.7 times by the corresponding 4.8 sum.

| Sample set | 4.7 seconds | 4.8 production seconds | Draft seconds | Production speedup | Draft speedup |
|---|---:|---:|---:|---:|---:|
| 360p action | 1.032 | 1.180 | 0.537 | 0.87× | 1.92× |
| 360p dialogue | 0.997 | 0.641 | 0.543 | 1.56× | 1.84× |
| 360p harbor | 1.379 | 1.083 | 0.753 | 1.27× | 1.83× |
| **360p total** | **3.408** | **2.904** | **1.833** | **1.17×** | **1.86×** |
| 720p action | 5.795 | 3.019 | 2.217 | 1.92× | 2.61× |
| 720p dialogue | 4.136 | 2.508 | 2.284 | 1.65× | 1.81× |
| 720p harbor | 3.903 | 4.013 | 2.364 | 0.97× | 1.65× |
| **720p total** | **13.834** | **9.541** | **6.864** | **1.45×** | **2.02×** |

The 2× cold production target remains open. At 720p the harbor took 2.8% longer in production. At 360p the action packet took 14.4% longer. Shared CPU timing varied across trials. The 720p draft measurement exercises the experimental renderer directly. Normal draft commands offer 270p and 540p. These figures do not predict end-to-end film delivery times.

### 720p latency in milliseconds per frame

Each cell shows median, 90th percentile and mean of the slowest tenth of frames, respectively. The slowest harbor frames warrant further profiling.

| Scene | 4.7 | Production | Draft |
|---|---:|---:|---:|
| Action | 444 / 798 / 1,068 | 223 / 443 / 716 | 159 / 291 / 392 |
| Dialogue | 270 / 444 / 1,111 | 222 / 346 / 455 | 163 / 405 / 451 |
| Harbor | 312 / 576 / 606 | 202 / 495 / 845 | 160 / 332 / 470 |

## What was verified

- Production RGB matched the 4.7 worker byte for byte across 72 sampled frame and resolution pairs. The portable CPU build separately matched the 36 samples at 360p with AVX2 disabled.
- After draft post-processing, 16 of 2,114,275 head-region pixel samples changed at 360p and 150 of 8,419,347 changed at 720p. Maximum absolute channel error in these regions was one level out of 255. Regions can overlap. Whole-frame mean absolute channel error at 720p was 0.08 for action, 0.14 for dialogue and 0.56 for the harbor. Inspect final detail in production.
- A fresh extraction in a path with spaces and Unicode ran from a different working directory. The smoke test checked the JSON schema, a stale source digest, refusal of a 1 MiB render allowance, zero-budget recovery, damaged caption recovery and verified reuse. Two 20-frame allowances prepared the 19- and 17-frame starter shots. A zero-budget run assembled the production animatic and stopped for human review.
- The test suite includes 23 new checks for the scheduler, workspace, rendering and cache. The external legacy Part 2 projects and optional vengi interoperability tools are separate dependencies.
- Host testing used a Linux Codex workspace. Other operating systems and live Gemini sessions remain unverified. Human visual, performance and listening reviews remain open. No approval was issued.

## Before 5.0

Repeat the slow cases with longer packets and record peak memory through compilation, rendering and final encoding. Preserve exact production RGB while targeting 2× throughput. Exercise cross-session recovery and rollback on a multi-aspect film before combining the editing, casting, continuity and delivery steps in 5.0.
