# Release history

The v1 milestones follow the original Voxel Studio 5.0 baseline. Each heading links to the tagged build and its checksums.

## M9 source build

Adds continuous gait cycles, handling and fall poses, contact timing helpers, explicit box materials, a working linear-light fade and smooth optics. Adds paged scout samples, dialogue warnings and face review details. Locally evaluated mouth tracks can reuse unaffected chunks. See the README for flags, cache boundaries and motion conventions.

## [M8.5 maintenance build](https://github.com/Pushyanth02/Voxel-Studio/releases/tag/m8.5)

The lightweight runtime separates the full development tests from production. Shared assembly, subtitle timing, storyboard caching and integrity checks preserve the original Passage render.

**Start with Voxel-Studio-v1-Phase-8-Maintenance-Workspace.zip.** Extract it into a fresh folder and follow START.md. The runtime alone is for existing projects. The development ZIP is the original efc3fe8 maintenance snapshot. The tag also includes GitHub documentation, automation and the example files. Use a separate store when changing builds.

The maintenance audit passed 438 tests with two optional integration skips on Linux. The 606-frame demo and storyboard matched the Phase 8 originals byte for byte.

## [Phase 8 · Complete production workflow](https://github.com/Pushyanth02/Voxel-Studio/releases/tag/phase-8)

The original Phase 8 release with M8.5 camera planning optimizations, reusable storyboard tiles and the Passage example. The maintenance release supersedes this build.

## [M8.4 · Atmospheric light](https://github.com/Pushyanth02/Voxel-Studio/releases/tag/m8.4)

Depth-limited light scattering, animated sun direction and directional shadow control.

## [M8.3 · Camera visibility](https://github.com/Pushyanth02/Voxel-Studio/releases/tag/m8.3)

Check sampled face sightlines and plan one consistent camera offset for each shot.

## [M8.2 · Paired choreography](https://github.com/Pushyanth02/Voxel-Studio/releases/tag/m8.2)

Story-local blade exchanges, contact checks, impact reactions and frame-synchronized Foley.

## [M8.1 · Performance direction](https://github.com/Pushyanth02/Voxel-Studio/releases/tag/m8.1)

Timed speech, joint-driven gestures, mutual gaze and grounded follow shots.

## [M7 · Story and lighting](https://github.com/Pushyanth02/Voxel-Studio/releases/tag/m7)

Multi-shot stories, reusable environments, selective rendering, animated exposure and bloom. Includes the sparse-caption mux fix.

## [M6 · Portable workspaces](https://github.com/Pushyanth02/Voxel-Studio/releases/tag/m6)

Isolated agent projects, data-only wardrobe packs and verified render checkpoints.

## [M5.1 · Block rig](https://github.com/Pushyanth02/Voxel-Studio/releases/tag/m5.1)

Articulated 32-unit block bodies, switchable wardrobe and a studio lineup.

## [M5 · Adaptive rendering](https://github.com/Pushyanth02/Voxel-Studio/releases/tag/m5)

Adaptive CPU rendering, storyboard scouting and per-view review evidence.

## [M4 · Speech and narration](https://github.com/Pushyanth02/Voxel-Studio/releases/tag/m4)

Local speech alignment, facial performance, audio stems and selectable captions.

## [M3 · Combat and cameras](https://github.com/Pushyanth02/Voxel-Studio/releases/tag/m3)

Two-character blade contact with recoil, synchronized effects and aspect-aware camera angles.

## [M2 · Character motion](https://github.com/Pushyanth02/Voxel-Studio/releases/tag/m2)

Shared articulated rigs, upper-body retargeting and CPU motion previews.

## [M1 · Asset intake](https://github.com/Pushyanth02/Voxel-Studio/releases/tag/m1)

Preserve VOX and GLB sources with integrity checks, feature inventories and handoff metadata.

## [M0 · Reproducible projects](https://github.com/Pushyanth02/Voxel-Studio/releases/tag/m0)

Project snapshots, pinned dependencies, verified native renders and atomic rollback. Includes the original architecture plan.

## [Voxel Studio 5.0 · Legacy baseline](https://github.com/Pushyanth02/Voxel-Studio/releases/tag/v5.0.0)

Original 5.0 distribution preserved under legacy/ as the comparison baseline for the v1 architecture.
