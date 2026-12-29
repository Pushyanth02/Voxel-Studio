# Voxel Studio 4.4 | Rooms, props and dogs

[Measured results](RELEASE_44.md) · [Scene contract](SCHEMA.md) · [Roadmap](UPGRADE.md)

Run the two examples from the installation root. Both use schema 2. Each directory contains its own identical copies of world.json and assets.json, so either project can travel independently.

```sh
python studio.py assets -p fetch
python studio.py validate -p fetch --profile compact
python studio.py run -p fetch --workers 2
python studio.py run -p return --workers 2
```

Open **output/fetch-animatic/fetch.html**. Click **arrival** to see Pip carrying the parcel into the hall. Select **taDa** to see it released. The room panel shows the baseline layout fingerprint and persistent changes. Expand **State after the cut** to compare story facts and physical changes. The full audit JSON includes world and contacts. Shot-local hide lists apply separately.

## Place an object once

Save a world.json beside project.json. All object IDs share one namespace with project objects, arrays and other rooms. Keep the top-level set in project.json as the default. With named rooms, set room on the first shot. Subsequent shots inherit the last room. Project objects appear everywhere until assigned to a room. The room fingerprint includes the base set, authored room objects and model geometry, pivot and unit. It excludes subsequent shot changes and the global cast.

```json
{
  "costumes": {"courier": {"collar": "#cc234f"}},
  "rooms": {
    "shop": {
      "set": "home",
      "objects": {
        "gift": {"type":"box","size":[0.3,0.16,0.15],"pos":[0,0.08,0.7],"color":"#cf2651"}
      }
    },
    "hall": {"set":"guild","objects":{}}
  }
}
```

Add Pip to project.json under objects. The following track needs a duration of at least three seconds.

```json
{
  "pip": {
    "type":"dog", "gait":"trot", "pos":[[0,0,0,-1],[3,0,0,1.2]],
    "wag":0.8, "perk":[[0,0.2],[1,1]], "tilt":[[0,0],[2,0.18]]
  }
}
```

Merge one of the following fragments into each of three successive complete shots. The new fields complement the camera, end time and dramatic beats.

```json
[
  {"room":"shop","changes":{"gift":{"owner":["pip","mouth"]},"pip":{"costume":"courier"}}},
  {"room":"hall"},
  {"changes":{"gift":{"owner":null,"pos":[0,0.094,1.9],"rot":[0,-0.2,0]}}}
]
```

The placement changes on the first frame of each shot. Direct seeks, previews and out-of-order jobs read the same compiled state. A room change leaves placed objects in the old room. A carried object travels with its owner. Release it with an explicit position. The active room becomes its new home unless you specify a different room. The pivot tracks the socket, while the prop keeps its authored orientation. Keyframe a precise approach or handoff with [interaction clips](PERFORMANCE.md) on a separately controlled prop.

| Change | Behavior |
|---|---|
| visible | Boolean, persistent across cuts. Use shot hide for a single cut. Hiding an owner masks the prop. |
| room | Place a free object in another named room. |
| pos and rot | Replace the fixed position or rotation of a box or volume. Use radians, ordered X, Y, Z with Y applied as the outer rotation. |
| owner | A box or volume can follow a dog's mouth or a human left or right hand. Use one occupant per socket. Do not combine with a hinge, fracture, attachment, keyed transform or interaction on the same prop. |
| costume | A named shirt and/or hair color for a person, or collar color for a dog. Use null for the original appearance. Identity locking covers scheduled costumes. |
| damage | Human damage from 0 to 1. Use a constant base value if changing this at cuts. |

## Build a family of props

In assets.json, templates take integer or text defaults. A model can override declared parameters of the same type. Whole $name tokens substitute values inside the recipe. There is no script execution, path expansion or evaluation of expressions.

```json
{
  "templates": {
    "brick": {
      "params": {"width": 6, "paint":"#437cab"},
      "recipe":{"op":"box","size":["$width",3,4],"color":"$paint"}
    }
  },
  "models": {
    "indigo":{"template":"brick","unit":0.04},
    "ochre":{"template":"brick","params":{"width":9,"paint":"#cc8536"},"unit":0.04}
  }
}
```

Use a volume with model set to indigo or ochre. Unit sets the width of one voxel in scene units. Pivot is in voxel coordinates from the minimum corner, defaulting to the bottom center. For a parcel, place the pivot at the bite point. Inspect generated/index.json, the .vox files and thumbnails. The worker packs adjacent same-color spans into larger boxes for templates. Fracturing models retain individual strips. Flat-color surfaces can shade differently after merging. For the original subdivision, use an ordinary expanded recipe.

## Check motion before approval

The four-legged rig supports a forward, level path along local +Z, fixed scale and fixed yaw. It rejects reverse travel, turns along the path and vertical movement. Walk offsets the four feet. Trot pairs the diagonals. The stride follows distance. The head accepts pitch, yaw and tilt in radians. Use wag, perk and blink from 0 to 1. Override coat, bib, earColor and collar with hex colors. A human attention clip targeting a dog tracks its muzzle.

Every visible carried box or volume is checked against Y = 0 at each output frame. For nearby props, list intact box and volume IDs in the optional obstacles array in world.json. The test uses oriented bounding boxes and skips hidden objects. The obstacle metric is a conservative separating-axis gap. Empty space inside irregular models can cause false positives. Built-in scenery, bodies, motion between frames, physical pickup and terrain adaptation need visual review. See the two complete [fetch](../projects/fetch/project.json) and [return](../projects/return/project.json) projects for examples.
