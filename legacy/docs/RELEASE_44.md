# Voxel Studio 4.4 | Continuity and reusable assets

[Authoring guide](WORLD.md) · [Test commands](VERIFICATION.md) · [Raw measurements](performance44.json) · [Roadmap](UPGRADE.md)

Use this build for a pilot involving a recurring location, a carried prop or a canine character. Keep the previous version and its approved work. Copy one project at a time. Schema 2 remains supported. Review its render, voice takes and framing before moving a production. No approval receipts ship with this build.

## What the pilot demonstrated

| 4.4 acceptance check | Evidence |
|---|---|
| Return to the same room across ten cuts | Eleven shots alternate two rooms. Six shop visits share the original layout fingerprint. A moved and rotated box persists, temporary hiding clears, and damage and wardrobe survive changes of location. Reverse-order and sequential packets match. |
| Keep edits local | Moving the shop prop on cut6 changed only cut6, cut8 and cut10. The intervening hall packets stayed identical. |
| Reuse assets without editing C++ | Special Delivery and One More Trip compile from independent copies of the same world and template files. All three voxel hashes, model definitions and the shared room hash match. Both animatics rendered and passed audit. |
| Check the rig | The native worker traced 240 frames at 30 fps. Each paw lifted and at least two paws were planted per frame. Maximum displacement across 45 multi-frame stance intervals was 0.00000567 scene units or less. |
| Check the carry | Across 161 carried frames, maximum native mouth-to-serialized-pivot error was below 0.00000018 scene units. The lowest parcel corner cleared the Y = 0 plane by 0.244623 units. Selected obstacles had at least 0.369547 units of separation. Tests deliberately intersect a rotated obstacle and the floor to check that validation stops. |

The rig supports level, straight travel at fixed scale and yaw. Carry state changes are discrete cuts. Measurements cover the chosen object bounds, obstacles and output frames. Review terrain, bodies, occlusion, curved travel and in-between motion separately. These examples establish repeatability on the fixtures. They do not establish realism on arbitrary footage.

## Stability and delivery

The 4.3 baseline ran 150 tests. The 4.4 suite ran 166 tests, with 164 passes and two optional skips for vengi executables and four legacy Part 2 projects. All ten sample projects passed 720p planning and native checks with no blocking flags. The 61-shot, 5,235-frame synthetic plan performed 61 native checks cold, zero on unchanged replay, one after changing cut31 and zero on a scoped warm replay. This tests planning and invalidation, with no full-length encode.

The five-second, 150-frame Special Delivery technical preview is 1280 × 720 at 30 fps, 2,553,534 bytes under a 3.5 MB cap. Its first AAC encode reached −0.8 dBTP, triggering the existing −1 dBTP limit. More headroom on the size-capped 96 kb/s path brought the decoded result to −2.5 dBTP at −15.1 LUFS with zero audit flags. The uncapped path keeps the previous limiter. All three segments passed a zero-frame-budget cache replay. This is a technical export without editorial approval.

Headless Chromium passed shot selection, thumbnail seeking, room and owner readout and note retention. Layout checks at 320, 390, 820, 980 and 1360 pixels found no horizontal overflow or script errors.

## Performance

Linux CPU tests used alternating execution order. Values are medians of four runs per condition. These are scene-specific results. Timing on shared hardware varied significantly.

| Workload | Reference | 4.4 | Change |
|---|---:|---:|---:|
| Parcel model boxes, three designs | 380 strips | 21 cuboids | 94.5% fewer |
| Opening scene packet, 19 frames | 26,116 bytes | 10,577 bytes | 59.5% smaller |
| Same opening, 480 × 270 native render | 1.367 s | 1.115 s | 18.4% faster |
| Legacy catch, ten 720p frames, first run | 3.880 s | 4.286 s | 10.4% slower |
| Legacy catch, ten 720p frames, repeat | 3.554 s | 3.774 s | 6.2% slower |

The parcel comparison uses the same 4.4 worker and an expanded ordinary recipe as the reference. The exported voxels match exactly and random-grid tests reconstruct every color and cell. Rasterizing fewer faces changes the pixel hash. Use ordinary recipes where existing subdivision matters. The legacy comparison uses the 4.3 worker on the same packet and produced identical RGB across both series. It shows a remaining regression risk. Recheck on the production machine before committing to a render schedule.

## Following milestone

4.5 remains a separate direction and visual review phase. Annotate 50 cuts, establish clean and deliberately occluded examples, then test detection and false alarms before enabling camera suggestions. Existing camera paths must remain unchanged unless approved.
