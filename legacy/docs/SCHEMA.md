# Scene contract for schema 2

See [4.5 camera review and reaction timing](CAMERA.md). Use the [shared agent commands](../AGENT_WORKFLOW.md) for structured handoffs and source checks.

[4.4 continuity and assets](WORLD.md) covers room definitions, cut changes, templates and dog motion. Compare the layout fingerprint and carried items on the review page before approving a return to a familiar set.

[4.1 field guide](STAGING.md) covers optional actor fields wear, stridePhase, twist and kneel, project lists handLinks and knockbacks, project or shot shutter, trail tip, and the maxMB delivery limit. These additions retain schema version 2.

Start a new project with `python studio.py init -p project_name`. Use the starter as a complete example. The central file is `projects/project_name/project.json`, with optional `lines.json` and a `takes/` directory beside it. Keep a stable project ID and avoid changing actor IDs when a costume changes.

## 1 · Story and continuity

Set `version` to 2, `id` to the folder name, a title, a set and an ordered list of shots. IDs begin with a letter and use letters, numbers, underscores or hyphens. Use `initial` for the opening facts and `goals` for the required final facts. Every shot has an ID, a cumulative end time in seconds, a cause, action, reaction, a map of required facts, effects and camera keys. The compiler verifies requirements against the preceding state, merges effects and checks the ending. A continuing episode should start with the relevant facts from the prior approved report's final `states` entry. Check time, place, character knowledge and inventory manually.

The first shot begins at zero. Each cut rounds once to the nearest frame. Intervals include the first frame and exclude the next shot's first frame. Use `plan` to inspect boundaries. Frame numbers are zero-based. Keep one time origin for objects and sound across the whole edit.

### Make a plot change testable

A story fact alone cannot prove that the audience sees it. Add `evidence` inside the shot where the change becomes readable. The example below uses the forge blade.

```json
"evidence": [
  {
    "at": 22.23, "fact": {"iron": "straight"},
    "object": "blank", "channel": "bend", "range": [0, 0.002],
    "worldOffset": [0, 0.04, 0]
  }
]
```

At the nearest frame the studio checks the declared fact against the shot's outgoing state, the scalar animation channel, visibility and perspective projection of the object's position plus an optional world-space offset. The marked point needs a 2% margin inside the frame. Mark a face near its eyes, a blade near the point of contact. A point can still be hidden behind another object. Inspect the linked frame in the review page.

## 2 · Assets, animation and cinematography

Schema 2 supports optional project and shot lighting, project lightPresets, world interiors and room modules, activity and water objects, and volume material. See [environment fields, units and limits](ENVIRONMENT.md).

Select `forge`, `dungeon`, `guild`, `home`, `vault` or `custom`. Use one set per timeline. The object dictionary maps each ID to a type and parameters. Positions use metres with +Y up. Actors face +Z by default. Common fields are `pos`, `rot` as XYZ radians, `scale` as a positive uniform factor, and `visible` with a threshold of 0.5. For transforms the worker constructs Y, X, then Z rotation matrices. Colors are static `#RRGGBB` values.

| Type | Additional fields |
| --- | --- |
| actor | `rig` from nico, felix, lucy, elder, daren, emperor, extra, guard, mother, archer, priest. Optional shirt, skin, hair. |
| actor motion | yaw, pitch, tilt, mood, talk, closed, tear, step, lean, gaze, brows, round, pack and hand targets |
| box, light | box needs positive size XYZ and color, optional glow. A light takes color, radius and gain. |
| blade, sword, bottle, seal | bend in metres, power, full, open respectively |
| hammer, anvil, ingot, fire, brazier | Common transforms |
| crystal, sparks | color and glow for a crystal. A spark burst takes color, at and positive life in seconds. |
| knight | knee, pitch, yaw, power, angle |

Use constants such as `[0,1,0]` for a position or `0.5` for a scalar. Keyframes use `[[seconds,value...],[seconds,value...]]` with strictly increasing times. Tracks hold preceding and following endpoint values outside their keyed interval. PCHIP interpolation smooths changes and avoids overshoot on monotone spans. Author unwrapped angles. Separate anticipation, contact and recovery in time. See [the duel](../projects/duel/project.json) for an example.

Each shot defines its own `camera` track with keys `[fraction, eyeX, eyeY, eyeZ, targetX, targetY, targetZ, visibleHeight, bank]`. The first and last fractions must be 0 and 1. Height measures vertical coverage at the target in metres. Bank is in radians. Avoid vertical sights. Check screen direction after cuts. Object tracks continue across shots.

### Grip and collision checks

A rig accepts world-space `left` and `right` hand targets, or `leftLocal` and `rightLocal` for local motion. Choose one space per side. Unreachable arm targets stop the worker. Attach a tool by setting `"attachments":{"tool":["felix","left"]}` and giving the tool a rotation track without a separate position. This shares its pivot with the hand. An optional `holds` entry checks the difference between two world hand targets over a range. Use [4.1 animation controls](ANIMATION.md) for additional grip options.

`contacts` supports a hammer with a planar Z swing on a level blade. Set `tool`, `target` and `at` plus a synchronized strike sound within one frame. The compiler checks a 15 mm tolerance against the modeled face and blade center. This is a specific geometric constraint. Other props can use the beat contact test described in [Direction](DIRECTION.md).

## 3 · Dialogue, music and effects

See [speech, transcripts and stems](SPEECH.md) for speechQC, dialogue performance, narration without a visible actor and timed word sidecars in schema 2.

Each row in `lines.json` contains line ID, actor ID, voice ID, speed for take 1, speed for take 2, spoken text and performance direction. Store mono PCM16 WAV files as `takes/look1.wav` and `takes/look2.wav` for line `look`. The engine resamples to 48 kHz. Add `{"line":"look","at":4.32,"take":1,"gain":0.91,"pause":[0.57,0.19]}` to the ordered `dialogue` array. Optional pause values give the position in the raw recording and added silence, in seconds. Choose natural breath gaps. Dialogue must fit and cannot overlap.

Two candidate speeds are supported per line. The direction text guides review. The optional synthesizer varies speed and voice, and has no direct acting control. Compare performances in context and use human recordings for precise emotional delivery. After changing speech, check timing, pauses and subtitles. A sibling `takes/look1.json` may contain Rhubarb-style `mouthCues` with start, end and value (A–H or X) on the source recording. Without it, mouth opening and rounding follow the recording's energy and spectral changes. Avoid overriding `talk` or `round` if using automatic motion.

To generate missing English takes locally, provision Kokoro ONNX separately in a compatible environment. Use `python -m pip install kokoro-onnx==0.6.1 onnxruntime` and supply `kokoro-v1.0.int8.onnx` and `voices-v1.0.bin`. Run `python studio.py voices -p myfilm --models /path/to/models`. Existing recordings are skipped. If you change the text, version the line ID or back up the previous takes before regenerating. Only use voices you are authorized to use.

`sounds` entries have an `at` time and a `type` of strike, cloth, step or bell. Optional strike `hz` changes the fundamental. `music` is a time-ordered list of arrays containing the start in seconds and one or more MIDI note numbers. The engine synthesizes keys, strings, room sound, transients and reflections, then ducks music under dialogue. The mix uses floating-point arrays and writes PCM16 stems. The delivery stage measures and normalizes a separate 24-bit master before AAC encoding. The mix WAV precedes final gain.

## Voxel Studio 2.5 Engine & Pipeline Additions

- **Character Rigs (`11`):** `nico`, `felix`, `lucy`, `elder`, `daren`, `emperor`, `extra`, `guard`, `mother`, `archer`, `priest` (distinct silhouettes, armor/clothing layers, iris colors, and dual eye catchlights).
- **Sculpted Asset Types (`24`):** `actor`, `hammer`, `anvil`, `blade`, `box`, `light`, `fire`, `sword`, `bottle`, `ingot`, `sparks`, `knight`, `seal`, `crystal`, `brazier`, `bell`, `woodsword`, `infernal`, `dagger`, `frostbow`, `book`, `dragon`, `statue`, `monster`.
- **Complexity & Lighting:** Up to `65,536` dynamic commands per frame and a separate static batch, `1536×1536` shadow maps at 1080p (`final`), normalized Fresnel rim lighting, Blinn-Phong sun+lamp specular glints, and clamped emissive bloom.
- **Audio & SFX (`9` types):** `strike`, `cloth`, `bell`, `step`, `whoosh`, `impact`, `ui`, `magic`, `horn`, plus 85 Hz HPF + 300 Hz mud-dip + 3.2 kHz presence voiceover EQ, continuous room tone, and dual voice/SFX music ducking.
- **Native 9:16 Safe-Zone Overlays (`overlays` in `project.json`):**
  ```json
  "overlays": [
    {
      "start": 1.5,
      "end": 3.8,
      "badge": "SYSTEM DISPLAY",
      "title": "INFERNAL GREATSWORD",
      "subtitle": "LEGENDARY",
      "style": "system",
      "accent": "#FF6A00",
      "y": 0.22
    }
  ]
  ```
  Supported styles: `"system"`, `"title"`, `"callout"`. Clamped automatically to the 9:16 mobile safe zone (`y` in `0.08..0.72`, horizontal `6%..84%`).



The [2.6 extensions](DIRECTION.md) add volume instances, fracture, cast choices, named beats, measured dialogue placement and procedural cameras.
