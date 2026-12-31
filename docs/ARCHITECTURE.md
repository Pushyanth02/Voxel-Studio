# Render architecture

```mermaid
flowchart LR
    A[Story and assets] --> B[Validate and commit]
    B --> C[Shot specifications]
    C --> D[Stage and camera]
    D --> E[CPU rasterizer]
    E --> F[Storyboard tiles]
    E --> G[Verified H.264 parts]
    G --> H[MP4 assembly]
    C --> I[Speech, effects and captions]
    I --> H
    H --> J[Delivery receipt]
```

| Boundary | Implementation | Invariant |
| --- | --- | --- |
| Source | `core/story.py`, `core/store.py` | Store only validated references. Reject stale edits. Rollback records a new revision. |
| Direction | `core/staging.py`, `core/duel.py`, `core/occlusion.py` | Sample poses by frame number. Apply a single camera correction per shot. |
| Picture | `core/lighting.py`, `core/picture.cpp` | Build a CPU worker from a pinned rasterizer. Keep lighting ramps continuous across chunks. |
| Scheduling | `core/sequence.py`, `core/checkpoints.py` | Bound work by the frame budget. Hash segment content before publication. |
| Review | `core/storyboard.py` | Verify the image and metering receipt together. Review flags need human inspection. |
| Sound and delivery | `core/speech.py`, `core/media.py` | Use 48 kHz audio, 30 fps video and verified presentation timestamps. |

## Build boundaries

The source tree includes the full 5.0 control and its regression tests. The packager validates that inventory before building a separate runtime manifest. The root guide is copied to README.md inside that distribution. The animated repository landing page and the development tests stay outside the agent runtime.

Each store contains private sources and history. A build fingerprint change may invalidate cached frames. Export the source, import into a fresh store, and keep the previous environment with its receipts for reproduction. See the [guide](../GUIDE.md) for supported formats, limits and known approximations.
