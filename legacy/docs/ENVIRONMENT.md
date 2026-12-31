# Lighting and environments in 4.6

[Harbor scene](../projects/lanterns/project.json) · [Reusable market](../projects/lanterns/world.json) · [Press timing](../projects/workshop/project.json) · [Results](RELEASE_46.md)

Use schema 2. Keep the original installation and project for approved work. Start with a copy and change one shot. An older project without the new fields retains its existing look. A 4.5 installation cannot consume the new fields directly.

## Set the light

Add these fields to project.json. The example assumes a beat named rise. Use a numeric time in seconds if there is no beat.

```json
{
  "lighting": {"keys": [[0,"dusk"],["@rise","blueHour"],[4.5,"wish"]], "motes": 0.1},
  "lightPresets": {
    "wish": {
      "sun": [38,21],
      "key": ["#FFBE72",1.06],
      "fill": ["#98B2F7",0.54],
      "rim": ["#6CDAFF",1.65],
      "fog": "#735890", "sky": "#363472", "haze": 0.14
    }
  }
}
```

- Use a single preset name for a held look. Built-ins are day, dusk, blueHour and hearth. A shot's lighting replaces the project track. Set it to legacy to switch off the new rig for that shot. Existing look and grade controls still apply.
- Keys use absolute project time in strictly increasing order inside the film. Values hold before and after the track and ease between keys. Azimuth takes the shortest path. A preset's sun is [azimuth, elevation] in degrees, with azimuth from −360 to 360 and elevation from 2 to 85. Zero azimuth points along +Z.
- Key sets directional light, fill controls the ambient color, and rim separates edges from the background. Each uses a six-digit hex color and gain from 0 to 3. Haze and motes range from 0 to 1. Motes defaults to 0.18 and scales built-in ambient particles. Fire and authored zones are separate. Supply every preset field and use a new name.

Try a weak fill first. Pause on the face at the darkest transition, check the silhouette against the sky and test the intended subtitle area. Lower background glow or shorten the track before adding a local light.

## Build once, place by ID

Define a local collection in world.json, then place it in a room. The example is a fragment to merge into a world.

```json
{
  "interiors": {
    "shelf": {
      "top": {"type":"box","pos":[0,1.1,0],"size":[1.5,0.1,0.4],"color":"#965332"}
    }
  },
  "rooms": {
    "shop": {
      "modules": [
        {"id":"west","interior":"shelf","at":[-2,0,0],"turn":1},
        {"id":"east","interior":"shelf","at":[2,0,0],"turn":3}
      ]
    }
  }
}
```

Use fixed local pos and rot vectors. Turn is 0–3 quarter turns about Y. The expanded IDs west_top and east_top participate in normal room checks. Keep IDs unique and stable. A room accepts up to 256 placements. Supported parts are box, light, volume, activity, water, brazier, book, bottle and statue. See the [workshop](../projects/workshop/world.json) for repeated shelves with individual books.

## Control background cost

Place these members inside objects in a project or room. Position is the center of the zone floor or the nominal waterline. Dimensions are local X, Y, Z in scene units. Use a fixed project seed and object IDs for repeatable motion when seeking through an edit.

```json
{
  "walk": {"type":"activity","style":"walkers","pos":[0,0,-2.44],"size":[12,1.37,0.74],"count":6,"speed":0.72},
  "dust": {"type":"activity","style":"drift","size":[6,3,3],"count":42,"density":[[0,0],[1,0.6]]},
  "lake": {"type":"water","pos":[0,-0.19,1],"size":[11,0.32,9],"grid":[34,34],"speed":2.35,"amplitude":0.041,"at":"@rise"}
}
```

| Control | Behavior | Budget |
|---|---|---|
| walkers | Simplified background figures cross local X. Zone height sets scale. | 16 per zone, 24 per shot |
| drift or rain | Motes rise or drops fall along local Y. Density from 0 to 1 selects a stable subset. | 256 per zone, 512 total per shot |
| water | Opaque columns with moving highlights and an optional radial ripple from the center at a beat or time. Y sets depth. | Each axis of the grid 2–64, at most 2,048 cells per surface and 4,096 per shot |

All three support color and constant speed from 0 to 20. Speed controls traversal or wave phase. Keep amplitude below 40% of depth. Budget checks use declared counts, even at low density. Lower count or grid resolution to save work. Hide unused objects in a shot to free its budget. These effects are stylized. Walkers have no navigation logic and water does not simulate buoyancy or fluid interactions.

## Fracture an object on contact

In a volume, set material to wood, stone or metal, fracture to a beat ID, and impulse to the desired launch strength. The beat must have a contact targeting this volume and a supported impact sound. The workshop pairs wood_crack, stone_shatter and metal_clang with press contacts. The generic impact and strike sounds also work. Release follows any beat hold. Place the contact on a visible part of the touching surfaces.

Wood splits along local X, stone produces compact pieces and metal produces larger sections. The fragments follow material-specific launch and rebound paths to the floor. There are no fragment-to-fragment collisions. Omit material or use auto to retain the prior behavior.

## Compare matched frames

```sh
python agent.py validate -p lanterns --profile compact --strict
python agent.py compare -p lanterns
```

Add `--shot harbor` to compare only one shot. Validate first because compare only renders samples. At approximately 22%, 52% and 80% of each eligible shot, the renderer keeps the same room layout, cast, camera and timing. The control uses legacy light, flat water, automatic volume materials and no activity zones. Identical pairs are omitted. The comparison evaluates the combined change. It cannot isolate individual controls or test motion.

1. Record the run ID and source digest. Each invocation creates an independently shuffled page and key under output/PROJECT-compare/RUN. Give reviewers **only review.html** before showing the demos. Keep key.json with the project owner.
2. Open the downloaded page in a browser with JavaScript. Review depth and focus, face visibility and the sample caption, then export one JSON file per reviewer. Reloading clears unsaved choices. The caption is an overlay for comparison. Check actual subtitles and motion separately on the encoded cut.
3. From the installation folder, use the matching key and the exported files. Replace the example paths with local paths.

```sh
python -m tools.score_review output/lanterns-compare/RUN/key.json vote-one.json vote-two.json
```

The score is candidate wins divided by all responses, including ties. A face or caption readable only in the earlier version counts as a loss. The target requires at least 70% wins and zero such losses. Without ballots, preference and meets_target stay null. The scorer rejects repeated ballot IDs, other runs and incomplete answers. Organizers must still ensure one ballot per reviewer. Scoring never approves a project.
