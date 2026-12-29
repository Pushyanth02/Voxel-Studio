# Voxel Studio 4.6 | Light, motion and materials

[Environment guide](ENVIRONMENT.md) · [Reproduce checks](VERIFICATION.md) · [Timings and RGB digests](performance46.json) · [Agent handoff](../AGENT_WORKFLOW.md) · [Roadmap](UPGRADE.md)

The implementation is ready for technical evaluation. Human preference and readability remain open. Keep 4.5 available for approved projects. New controls are optional in schema 2.

## What changed

- Animate key, fill, rim, sky and fog from shared presets. Override individual shots. Keep lighting and motion consistent during camera scouting and direct frame seeks.
- Place repeated sets with stable IDs. Add capped zones for background walkers, drift and rain. Use a water grid with beat-driven ripples and material-specific fragments on verified impacts.
- Inspect per-shot environment costs under result.stats in agent validation and planning. Generate matched offline comparisons with the new compare action in voxel.agent.v1. The existing project locks, source checks and editorial gates remain in place.

## Technical verification

| Check | Result |
|---|---|
| Baseline | 4.5 ran 187 tests with 185 passes and two skips. |
| Regression | 4.6 ran 210 tests with 208 passes, including 23 new cases. The external Part 2 fixtures and vengi tools were unavailable for the two optional tests. |
| Preflight | All 13 bundled projects passed 720p planning and blocking checks across 29 shots and 1,365 timeline frames at 30 fps. This measures preflight coverage. Only selected films were fully encoded. |
| Reproducibility | Four repeated renders of five harbor frames produced identical RGB for each configuration. Reverse-order rendering matched the forward sequence after reordering. All nine control frames agreed pixel for pixel with a separate 4.5 worker. |
| Review page | Headless Chromium exercised 320, 390, 820, 980 and 1,360 pixel widths, caption toggling, back navigation and ballot export across nine pairs. Synthetic answers were used only to test the interface and scoring. |
| Workspace | Local Linux command-line testing covered JSON responses and source checks. Gemini and other external agent hosts were not directly exercised. |

### Cost on this CPU workspace

Four alternating rounds timed worker launch and RGB output. The two rows measure different workloads. Audio, encoding, cache and editorial time are outside these timings.

| Sample | Median control | Median candidate | Change |
|---|---:|---:|---:|
| Ten legacy catch frames at 1280 × 720, 4.5 worker versus 4.6 | 3.673 s | 3.537 s | −3.7% |
| Five harbor frames at 640 × 360, legacy controls versus full environment on 4.6 | 0.551 s | 0.587 s | +6.6% |

Legacy RGB matched exactly. Elapsed times varied substantially across runs, so these measurements do not establish a general speedup. The harbor includes six background walkers, 42 drift particles and 1,156 water cells. Reduce the water grid and zone counts first on a constrained machine.

## Review examples

| Film | Technical output | Encoded audio | File size |
|---|---|---|---:|
| The Last Lantern | 135 frames, 1280 × 720 at 30 fps, 4.5 seconds | −15.2 LUFS, −2.9 dBTP | 2,293,914 bytes |
| The Three Presses | 42 frames, 480 × 270 at 12 fps, 3.5 seconds | −15.2 LUFS, −2.2 dBTP | 543,613 bytes |

Both delivery reports have empty blocking flag lists. The raw frame scanner marked a uniform black final frame in each film. The delivery audit identified the intended fade endpoint at frames 134 and 41 respectively. Both examples remain unapproved. The workshop shows stylized fragmentation and the harbor shows an opaque animated water surface.

## Outstanding acceptance check

The roadmap calls for at least 70% preference in blind review with no face or subtitle readability losses. The provided harbor board uses nine pairs and a sample caption. No human votes have been recorded. Use the matching key to tally responses and watch the moving cut with any final captions before judging production readiness. The next planned stage covers speech and mix verification.
