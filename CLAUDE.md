# Voxel Studio v1 agent entry

Phase 8.1 adds actor gesture, hand, look_at and camera follow. Run story align SOURCE --out FOLDER for new recorded English lines. Reuse existing timing files. Read result.lip_sync in story plan. The Lumen example needs no aligner. See README.md for limitations.

Stories use python -S v1.py story library, then --store PATH story import PROJECT SOURCE and story plan PROJECT. Use a private persistent store. For existing projects, check story status first and pass the current --expect revision for edits, scout, render and result. See README.md for the schema. Use regular Python for frames. Inspect the scout sheet and metering before a full render. Repeat paused renders with the same view and sufficient budget. Use story export for portable sources.

For Phase 6 use python -S v1.py --store PATH workspace status PROJECT and workspace plan PROJECT. See README.md for init and restore. Pass the current result.revision as --expect. Use regular Python for rendering. Repeat a paused render in the same persistent store with a sufficient frame budget. Read workspace result for verified outputs. Handoffs contain recordings and exclude caches and history.

Use README.md and python v1.py doctor. Read stdout JSON and exit status. Check status before edits, supply the latest revision to freeze or rollback and export only to a fresh destination. The default state directory is private to this installation. The legacy subtree is a pinned 5.0 control. Keep assets, recordings, credentials, caches and approvals out of the distribution. Human approval remains required by the legacy release workflow.

For M2 use python v1.py rig-check and python v1.py preview --out work/PROJECT. Keep a separate output directory per project. An unchanged verified preview can be requested with --budget 0. See README.md for clip and pose limits.

For M3 start with python v1.py fight-check. Review the 120-frame action with python v1.py fight --out work/PROJECT --start 120 --end 240 --budget 120. Read result.movie, result.effects and result.receipt. See README.md for verification scope, range limits and delivery angles.

For M4 run python v1.py speech-plan PROJECT/script.json and speech-check before rendering. Align only new takes with speech-align. Optional speech-draft creates scratch audio locally. Use speech PROJECT/script.json --out work/PROJECT --audio-only --budget 0 for the mix, then render a small view first. Inspect transcript_check, files, audio_receipt, receipt and rendered_frames. Keep voices and timing with the separate project. See README.md for dependencies and limits.

For M5 run picture-plan before committing a frame budget. Use picture-scout PROJECT/script.json --out work/PROJECT/stills --budget 6 to inspect six stills. Use speech with a separate output directory for the full view. Repeat unchanged verified requests with --budget 0. Run picture-check with the exact movie, speech receipt, aspect, short edge and resolved quality. Inspect automatic_pass and human_review independently. Never infer human approval from a technical pass. See README.md for memory estimates, score limits, optional skin-study and the decision format.

Phase 5.1 uses the block body by default in v1 character commands. Use --style cinematic for earlier projects with the Phase 5 cast. Run python v1.py lineup --out work/PROJECT/cast --budget 1 for a nine-character still. Inspect result.available and select --look for single-character previews or --guard-look and --scout-look for paired scenes. Keep style and wardrobe consistent between picture-scout and speech. Use preview --studio for a single block turntable. See README.md for proportions and checks.
