# Camera direction and visual review

[Agent commands](../AGENT_WORKFLOW.md) · [Example scene](../projects/encore/project.json) · [Results](RELEASE_45.md)

Use `python agent.py scout -p encore --boards` for all shots or add `--shot suspend` to inspect a selected shot on its own. Open the index.html returned in artifacts. The pictures compare identical frames. Select an option to inspect its findings and save a JSON fragment. The file is self-contained. In a managed browser that disallows local files, use the workspace's local HTML preview. The human-facing equivalent is `python studio.py scout -p encore`.

## Mark the subject

Add one of these review objects to a shot in project.json. The first example keeps a two-shot legible. The second leaves a close-up of hands or an object free from automatic face selection.

```json
{"review":{"hero":"pip","partner":"mira","side":"left","subtitles":true}}
```

```json
{"review":{"insert":true}}
```

Use actor or dog IDs. The partner, side and subtitles fields are optional. Side accepts left, right or any. Subtitles defaults to true. Use false only when the lower part of the image is available. Review supplements protectFaces, which remains a hard validation gate. The scout command can inspect a shot with a blocked protected face before native preflight. Script validation and existing evidence requirements still apply when loading the project.

The ordinary plan and validate paths review explicitly marked shots, protected humans and marked contacts. Scout additionally infers the first visible human or dog on unmarked shots. It labels inferred results. Mark inserts explicitly to avoid inappropriate hero checks. Use a complete pass to compare screen order and cut variety with preceding shots. An isolated --shot run has no preceding camera context. The full render audit and review desk surface the findings of the normal preflight. A standalone audit of an existing video does not regenerate native camera checks.

## What gets measured

- The CPU renderer measures the position of each eye, the mouth and an approximate head-top point. It projects those coordinates with the authored camera, bank, punch and shake. A depth pass at a short edge of 180 pixels checks the eyes and mouth against scene geometry. A dog carrying an object is checked at its eyes. Eye and mouth probes tolerate 0.075 local units of depth variation.
- The report checks the first shutter sample on every output frame. Cropping uses a 2.5% margin. Small faces have projected eye spacing below 0.036 in normalized screen coordinates. A mouth below 78% of frame height enters the reserved subtitle zone. Side checks allow a two-percentage-point overlap at the center. The screen order of a named pair is compared across the shot and adjacent reviewed shots.
- Beat contacts, hammer strikes and knockback hits get frame-specific checks. The impact probe uses the authored contact surface or a torso proxy for a wall hit. A foreground gap above 0.13 scene units or an edge margin below 3.5% triggers a finding. A sound cue by itself has no spatial contact. Playback still requires review for timing and intelligibility.
- When a room ID repeats, the report includes its previous shot, the base layout hash comparison, IDs with changed persistent state and changes to the visibility mask. This detects state differences, including intentional changes. It cannot infer narrative intent or detect every pixel difference.
- Each finding includes a subject, first and last frame and affected count. Gaps are possible within that range. Resolution, small occluders, hair, unusual rigs and transparent effects can affect depth checks. The subtitle zone is a framing guide, not recognition of rendered text.

## Choosing a camera

The system follows the average face position at the beginning, middle and end of the shot. A close path and two offset angles use the primary face direction. The group span, scale and aspect ratio determine framing. The worker checks each candidate on every frame. If a subject goes missing, the report keeps the original finding and omits proposals.

Scores start at 100 and subtract composition, shot similarity and visibility penalties. The highest-ranked alternative without findings becomes a suggestion only if it scores above the authored path. Scores are heuristic. Check image quality, performance, props and narrative intent visually. The thumbnails sample one frame. They omit composited captions, overlays, shutter blending and final encoding.

Saving a proposal creates a direct fragment. To adopt one, compare its source digest with the current project, retain the original, then replace that shot's camera or direct field with the new direct object. Keep one camera representation. Only edit a reviewed camera with explicit authorization. Re-run validation, review the adjacent cuts and confirm the new revision. No CLI command automatically applies a suggestion.

## Delayed reaction holds

Use the project-level reactions list for a timed performance. Set a beat marker or an absolute time in seconds. The following example waits 0.46 seconds after pop, blends into deadpan, holds for 0.66 seconds, then blends back to the underlying performance.

```json
{"reactions":[{"actor":"mira","pose":"deadpan","at":"@pop","delay":0.46,"hold":0.66,"blend":0.16}]}
```

Choose an existing non-neutral acting pose. Delay defaults to 0.18 seconds, hold to 0.42 and blend to 0.12 per side. The window must fit the timeline. Windows on the same actor cannot overlap. Explicit character channels take precedence. Attention cues may also affect the final gaze and expression. A hold affects the acting channels, leaving the shot duration, playback speed and audio unchanged.
