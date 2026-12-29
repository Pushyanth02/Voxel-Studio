# Voxel Studio 4.5 | Direction and workspace handoffs

[Shared agent guide](../AGENT_WORKFLOW.md) · [Camera controls](CAMERA.md) · [Measurements and per-cut labels](performance45.json) · [Roadmap](UPGRADE.md)

Keep 4.4 available for approved work. Start with a separate copy of one project and compare its output. Schema 2 remains supported. The sample project and camera suggestions are unapproved technical examples.

## Verification

| Test | Result |
|---|---|
| Regression and new coverage | The 4.4 baseline ran 166 tests. Version 4.5 ran 187, with 185 passing and two optional skips. The legacy Part 2 projects and the vengi binaries were unavailable. |
| Authored camera challenge | 50 labeled cuts, 600 output frames. All ten blocked heroes detected. All 25 planted error categories matched at the shot level. Zero false alarms on 25 clean cuts. |
| Timing and geometry | Additional cases cover a one-frame occlusion, four shutter samples, camera punch, screen order, three aspect ratios, missing heroes, protected faces, offscreen and obstructed impacts, reaction windows and room state. |
| Source integrity | Proposal generation preserved the project digest and the original shot packet. A recommended path cleared a deliberately blocked view when replayed in a separate fixture. |
| Preflight | All eleven bundled projects passed 720p native checks with no blocking flags. |
| Agent integration | Tested JSON parsing from unrelated working directories, project locks, invalid commands, stale digests, strict findings and setup diagnostics. Tested inspect with site packages disabled. |
| Board and delivery | Chromium tested all twelve camera/shot selections, a camera JSON download and widths of 320, 390, 820, 980 and 1360 pixels. One More Trick passed the 120-frame, 1280 × 720, 30 fps technical audit at −15.3 LUFS and −3.5 dBTP. The MP4 is 2,024,305 bytes under a 3.2 MB cap. |

The camera challenge is synthetic. The labels in tests/coverage45.json describe deliberate geometry and framing changes in a controlled set. Each planted shot passes if the expected code is present. Each clean shot fails if any code appears. This checks the roadmap thresholds on these fixtures. Results on independent productions, dense crowds, subtitles, fine occluders and final composited footage still require review. Do not interpret the scores as accuracy estimates for arbitrary scenes.

## Performance

Four alternating 4.4 and 4.5 native runs produced matching raw RGB on the same ten 720p frames of catch. Median wall times were 4.521 and 4.271 seconds respectively, about 5.5% lower in this sample. Shared CPU timing varies. The comparison excludes camera analysis, compilation, encoding and editorial review.

The 50-cut challenge took 2.288 seconds cold and 1.246 seconds on repeat. The repeat reused 50 native traces. This measures analysis of the original cameras only. Full proposals also run depth checks for the alternatives. A comparison board renders one thumbnail per view. Select --check-only without --boards when a workspace needs just the findings. Cached data is rebuildable and excluded from distribution.

## Portability and limits

The shared entry point uses standard Python for project inspection and dependency discovery. Rendering still needs the dependencies listed in README.md. Agent instructions are installed locally in AGENTS.md, GEMINI.md, CLAUDE.md and AGENT_WORKFLOW.md. The command contract and browser tests ran on Linux in the Codex workspace. Live Gemini, Claude, Windows and macOS sessions were not tested. The browser test used local HTTP because this environment blocks direct file navigation. The comparison board embeds its media and makes no external service calls.

Feedback and approval remain separate from agent automation. A project lock coordinates local agent.py invocations. It cannot prevent outside edits or coordinate independent copies. Verify the source digest before resuming work.

The next planned milestone is 4.6 environments and lighting, with matched-shot readability checks and blind preference testing.
