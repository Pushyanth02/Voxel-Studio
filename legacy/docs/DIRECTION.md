# Directing action and building the world

Use [duel](../projects/duel/project.json) for an attached shield and [range](../projects/range/project.json) for a two-handed release.

## Block the exchange

At 30 fps give the viewer one clear question per shot. Start with both fighters, preserve their screen direction, show the decision to attack, then cut to the collision and its consequence. A shot can cross the action axis if a neutral angle or visible move first establishes the new geography.

### Lock before keyframing

The first clock is 48,000 audio samples per second. The delivery clock is 30 frames per second, or 1,600 samples per frame. The 12 fps animatic resamples the same timeline. It may omit a brief pose. Use the 30 fps preview to assess exact contact.

```json
{
  "id": "hit",
  "at": "@watch.end+0.63",
  "hold": 2,
  "shake": 0.024,
  "sound": {"type":"strike","gain":1.35},
  "freeze": ["smith.right","maul.rot"],
  "contact": {
    "tool":"maul","tip":[-0.2075,0.36,0],
    "target":"block","surface":[0,0.6,0]
  }
}
```

Place this entry in the top-level `beats` list. Dialogue creates `@watch.start` and `@watch.end` after resampling and any inserted pause. A beat rounds once to the delivery grid and defines `@hit` and `@hit.release`. Reference earlier markers with optional signed offsets in seconds in key times, shot ends, effects and overlays. For example, place a windup at `@hit-0.23`, a cut at `@hit-0.2` and a burst at `@hit.release`. Keep literal numeric shot fractions inside camera paths. In these timeline sections a string beginning with @ is reserved for time references.

- A frozen channel needs an explicit contact key followed by room for the hold. Hold 0–6 intervals. Leave dialogue, eyes, score and ambient motion running. Key any root motion that would pull the body away from the grip.
- `shake` is an aim offset in metres up to 0.08, decaying over seven delivery frames. Try 0.01 for a light contact, 0.02 for a heavy one and zero for a quiet realization. Inspect an insert for excessive displacement before increasing the value.
- The two local anchors use metres. The compiler applies scale and Y-X-Z rotation, resolves hand sockets and requires a distance of at most 15 mm. The projected point needs a 2% frame margin. This is a test of your anchors. Check the real silhouette, occlusion, weapon path and wrist clearance at contact and on each adjacent frame.
- `fracture` is a beat ID on a volume. The beat must name it as the target of a strike or impact. At release its world transform freezes and a single native instance replaces intact runs with separate cells. Motion uses seeded velocity, gravity and a horizontal floor. Set `floor` in metres and `impulse` as a launch speed scale from 0 to 50. Do not add a second copy of the shield. Use a separate small breakable inset when only a crystal should shatter. This system has no fragment stacking, inter-fragment collision or structural stress model.

## Camera paths

Keep the original `camera` keys for absolute eye and aim positions in metres with bank in radians. Alternatively give the shot a `direct` object. Its path uses **degrees** for angles. Each key is `[fraction, azimuth, elevation, distance, visibleHeight, bank, targetX, targetY, targetZ]`. Use at least two keys from 0 to 1. Target offsets are world-relative to the optional followed object's position. An attached prop uses its socket.

```json
{"direct":{"follow":"block","path":[
 [0,32,8,1.6,1.55,7,0.10,0.66,0],
 [1,15,22,1.9,1.95,0,0.10,0.54,0]
]}}
```

| Intent | Starting values to try | Review |
| --- | --- | --- |
| Establish a route | Elevation 35° to 18°, azimuth 35° to 15°, height 6 to 4 m | Keep departure and destination visible before tightening. |
| Track a dodge | Follow the actor with a 0.25 m lead along travel. Hold elevation near 6°. | Preserve negative space for the incoming weapon. |
| Show authority | Elevation −8°, distance 3 m, visible height 2.4 m | Keep the chin above the foreground shield. |
| Reveal a trap | Elevation 72° to 84°, bank near zero | Keep the support rock and landing zone distinct. Avoid the vertical singularity. |
| Dolly zoom | Move from 4 to 2 m with fixed target and visible height | Subject size stays stable as background perspective changes. |
| Impact insert | Height 1.5 to 2 m, bank 4° to 0°, then settle | Prevent rolling horizons during speech. Keep the impact clear of captions. |

Use unwrapped angles for a long arc. The path uses shape-preserving cubic interpolation. It is not constant-speed. Add intermediate keys for a deliberate ease, or use the Python interface to sample a prescribed curve.

```python
from pipeline.jobs import ROOT, build, plan
from pipeline.timeline import Project

film = Project(ROOT / "projects" / "duel", 30)
for sid, first, end, camera, state in film.shots:
    print(sid, first, end, camera(0.5), state)
plan(film, build())
print(film.profile, film.metrics, film.evidence)
```

For a clean review, watch the silent sequence first. Can a viewer explain who struck what, which object changed and why the next cut follows? Then add speech, impacts and score. In 9:16 keep the decisive gesture left of the right 15% gutter, reserve the lower area for captions, and move status cards away from the face. The panel fits its title or stops with a request to shorten it. Inspect type against the actual platform UI before release.

## Editable assets

Author `assets.json` beside the script. Run `python studio.py assets -p duel` independently of casting. Generated files are disposable. Copy a generated VOX into a separate source folder before editing in a voxel editor. Replace its recipe with a relative `file` reference when the edit becomes authoritative.

```json
{
  "cast":{"scout":{"type":"actor","rig":"archer","choices":{"shirt":["#417277","#205465"],"scale":[0.98,1.02]}}},
  "models":{
    "gate":{"unit":0.25,"recipe":{"op":"hall","size":[9,12,8],"colors":["#54465F","#AF8656"]}},
    "relic":{"unit":0.04,"file":"source/relic.vox","pivot":[3,0,3],"size":[6,8,6],"palette":["#C59346","#275C54"]}
  },
  "arrays":{"keeps":{"model":"gate","count":[3,1],"step":[2.25,0],"at":[-2.25,0,-4]}}
}
```

This fragment assumes an existing scout object and your own matching relic file. Each cast key refers to an object with motion fields in `project.json`. Keep the identity attributes in one place. Seeded choices can vary rig, shirt, skin, hair or scale. Preserve approved characters by replacing choices with explicit values from `generated/cast.json`. Place a model with `{"type":"volume","model":"relic","pos":[0,0,0]}`. Give an attached prop a world hand binding and omit its independent position.

| Operation | Parameters and behavior |
| --- | --- |
| group | Local integer `at` offset and ordered `children`. Later stamps replace earlier cells. |
| box | Integer XYZ `size` and hex `color`. A null color subtracts a cutout. |
| hall | Stone and trim `colors`, minimum 5 cells per dimension. Hollow interior, open entry and crenellations. Compose rooms by grouping translated halls and carving aligned openings. |
| tree | Trunk and foliage `colors`, branching grammar with `depth` 0–4. |
| land | Soil and surface `colors`, bounded seeded height walk across a grid. Bake foundations and check foot placement manually on uneven land. |
| arrays | Repeat one model on an X/Z lattice with count, spacing and origin. Static volumes without keyed transforms, visibility, sockets or fractures use a single shot-level batch. |

### Import and QA

The native path reads one flattened opaque VOX with an explicit RGBA palette. Bake rotations, layer transforms and model instances in the editor first. The importer maps MagicaVoxel Z-up to Studio Y-up, trims empty bounds, centers the floor pivot by default and merges same-color X runs. A custom pivot uses grid units measured from the trimmed minimum corner. `unit` is metres per voxel. Require the intended `size` and palette when continuity matters. Empty, duplicate, malformed, transparent and oversized volumes fail intake.

With vengi on PATH the same stage can convert QB, OBJ, STL, PLY, GLB, glTF and schematic inputs when supported by the installed build. Set `convert: true` to pass VOX through the converter and `vengiThumb: true` for an additional renderer thumbnail. Inspect front, profile and handedness before approving any new format. A converter cannot infer a weapon grip.

Open `generated/index.json` with its same-name PNG, middle slice and normalized VOX. Review missing floors, filled openings, palette drift and scale next to the cast. To lock a baseline paste the two hashes from `snapshots` into the model specification. Subsequent mismatches stop compilation. These are a horizontal section and an isometric projection of the grid. They cannot prove navigability or identify hidden internal gaps. Use the full VOX hash for exact comparisons.

The worker accepts up to 65,536 dynamic commands and a separate static batch of up to 65,536 instances, with a combined ceiling of one million expanded boxes and 512 lamps. Each model has at most 256 cells per axis, 500,000 occupied cells and 100,000 runs. These are safety limits. Estimate cost with `validate`, benchmark one approved shot and bound parallel workers before a long job. The CPU still rasterizes visible surfaces and shadows every frame.
