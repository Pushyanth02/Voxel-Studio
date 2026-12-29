# Voxel Studio 5.0 | Production and workspace verification

[Start in a fresh workspace](../START_HERE.md) · [Production guide](PRODUCTION.md) · [Machine-readable measurements](performance50.json) · [Original roadmap](UPGRADE.md)

## What changed

The shared agent interface now connects a structured script and beat board, casting, continuity checks, shot direction, workspace-aware drafts and a per-aspect review workflow. An agent can inspect, checkpoint, list checkpoints and restore sources with the Python standard library. Generating thumbnails, applying an edit and rendering require the full local toolchain.

The three new operations for creative work are board, apply and produce. Each shot on the board has a rendered thumbnail, its cause, action, reaction, timing and resolved state. A downloaded JSON edit is bound to its project and starting digest. A staged compile checks the new project before replacing the original. The board imports schema 2 scripts and voice-line arrays. It does not convert a prose screenplay into animation.

Produce renders separate camera projections. Each aspect can have its own cap and shot-specific camera height. One frame allowance covers the entire request. Verified production videos can be returned without regenerating native shot packets. The native renderer is the 4.8 CPU renderer. Repeated tool-version queries are cached during a command. New workspace checks cover path collisions, local source snapshots, handoffs and interrupted edits.

## Technical cut

The test used a separate SignalQA project derived from starter, with a three-second timeline, two shots, one actor and a carried light. Synthetic review receipts were created only in a disposable QA installation to exercise the full sequence. The distributable archives contain no approval receipts. No human editorial approval was issued.

| Format | Dimensions | Encoded bytes | Target ceiling | Spare bytes |
|---|---|---:|---:|---:|
| Portrait | 720 × 1,280 | 1,319,920 | 1,400,000 | 80,080 |
| Square | 720 × 720 | 1,119,671 | 1,200,000 | 80,329 |
| Landscape | 1,280 × 720 | 1,413,765 | 1,500,000 | 86,235 |

All masters decoded as 90-frame, 30 fps H.264 videos with AAC audio. Each measured −16.1 LUFS and −3.4 dBTP. No unresolved audit flags remained. The last black frame was classified as the planned fade. The test film has no spoken lines. Review a dialogue film independently for caption clearance and speech quality.

### Timing and constraints

The Linux x86-64 workspace had two CPU slots and an 8 GiB memory limit. An eight-worker request used a 320 MiB render scheduling allowance. The portrait master estimate selected one worker and two CPU threads. More than one test process competed for CPU during the run. These are observed times for a single three-aspect integration test. They are unsuitable for estimating the duration of an unrelated film.

| Command | New frames across three variants | Elapsed seconds |
|---|---:|---:|
| Animatics | 108 | 40.83 |
| Full-rate previews | 270 | 158.32 |
| Compact masters | 270 | 282.09 |
| Verify and reuse all three masters | 0 | 14.58 |

Times include command startup, checks, assembly and audit when required. Worker compilation, creative work and review time are excluded. Per-variant estimates, hashes and observed stage timings are in the JSON report. Tests used the same render engine and project as the packaged examples. The final workflow also uses relative audit filenames and checks the audit and storyboard during reuse.

## Verification record

- The first extracted build ran 286 tests with two optional skips. The subsequent audit fix added two tests. The full rerun took 65.858 seconds. Of 288 tests, 286 passed and two optional checks were skipped. All 30 new tests passed.
- A fresh installation in a Unicode path with spaces ran commands from another directory. Standard-library inspection, snapshot, restoration, stale digest refusal, wrong-project refusal and JSON schema validation passed. Board edits preserved a second project and restored the original source digest.
- Two independent process exits around the directory swap recovered the old source before commit and the new source after commit. The undo snapshot remained available. These tests cover process exit on a persistent filesystem, not disk loss or sudden power failure.
- With a shared frame budget of 20 the first adaptive call rendered 19 frames. A second session rendered the remaining 89. A zero-budget call verified all three assemblies. A request for an unreviewed master was rejected. Changing the video, caption, audit, format or prior approval invalidated the relevant review in the tests.
- The editable board was exercised in headless Chromium at widths of 320, 390, 960 and 1,440 pixels. Shot navigation, thumbnail loading, form edits and downloading the JSON passed. The three-format viewer also passed frame seeking and playback checks. The test browser blocked direct file URLs, so test HTML and media were loaded in memory. Direct MP4 and JSON files are included for restricted viewers.
- The revised audit points to film.mp4. A rebuilt portrait package and a subsequent zero-budget reuse both passed checksum verification for the film, desk, captions, resolved project, audit and storyboard.

## Open measurements

The two skipped checks need external legacy Part 2 projects and optional vengi binaries. Live Gemini sessions, Windows, macOS, GPU rendering and three-format 1080p delivery were outside this test. The 4.8 target of 2× cold production throughput and the earlier 15–25 minute long-film target remain unverified. A timed, matched-complexity production with dialogue is still needed to evaluate the latter. Workspace performance depends on CPU contention, available memory, compiler startup and encoder speed.

