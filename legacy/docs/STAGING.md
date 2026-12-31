# Staging, contact and image quality

The [catch example](../projects/catch/project.json) uses a four-second landscape scene to demonstrate the controls. The [range example](../projects/range/project.json) covers supported bow grips and the [duel example](../projects/duel/project.json) covers verified impacts. These are independent scenes. Start your own production with `python studio.py init -p Sample`.

Use seconds, metres and Y-up coordinates. An upright actor faces local +Z. Rotations are radians except for the knockback pitch and the shutter angle, which are degrees. Timed controls accept [beat and voice markers](DIRECTION.md). Changing a beat retimes the linked events.

## Block the movement

1. Give each actor a path, travel direction and stopping distance. For multiple runners, change their start times, speeds, lanes and `stridePhase` independently. Phase is a fraction of a stride in [0, 1). Values of 0, 0.24 and 0.58 provide three different opening poses. It moves footsteps and arm swing together.
2. Key `twist` for the torso relative to the hips, up to ±1.6 radians. Use opposite wind-up and follow-through angles. Set `kneel` from 0 to 1 to drop onto the knees. Keep `sit + kneel` at most 1. Aim the gaze before moving the torso.
3. Place the dominant palm, orient the prop and use [secondGrip](ANIMATION.md) for a supporting hand. A trail can take a local `tip` vector, scaled and rotated with the prop. The generated attacks use tip defaults for hammer, dagger, sword, infernal and woodsword. Set `attacks[].tip` to override a default. Check a marker against the actual striking surface separately. A visible trail proves no collision.
4. Give a hit an approach, contact, response and recovery. Use the same marker for the sound, the state change and the start of any visible damage. Establish the obstacle and the exit before a retreat. In a rescue, show the danger, the decision, the crossing and the moment the second actor takes the weight.

## Tie visible changes to the story

Add this fragment inside an actor. No marks are applied by default.

```json
{
  "wear": [
    {"id":"work","at":0,"marks":["dust","tear"],"strength":0.6},
    {"id":"collision","at":"@wall","side":"left","marks":["bruise","sleeve"]},
    {"id":"plate","at":"@wall+0.1","marks":["crack"],"ramp":0.4}
  ]
}
```

| Placement | Mark names |
| --- | --- |
| Face | brow, chin, nose, bruise, temple, jaw, mouth |
| Forehead and clothing | dust |
| Shoulders, arms and knees | scorch, sleeve, knee |
| Torso and clothing | crack, tear, stain, hem |

Each layer has a unique ID within its actor. The seed, actor ID and layer ID stabilize placement across shots. Optional `side` is left or right in rig coordinates. Set `strength` above 0 and at most 1. A ramp grows the mark over seconds. With no ramp, the mark appears on the first sampled frame at or after the event. The optional `until` time is exclusive. Otherwise it persists to the end. Use up to 64 marks per actor. Pick locations that have geometry on the selected costume, such as hem on a cloak and scorch on pauldrons. These are surface details. They do not simulate cloth tearing. The legacy numeric `damage` and wooden sword `wear` tracks remain available.

## Direct a fall

Add these fields at the project root. The example uses a 0.7 s flight with a 0.45 m apex, a three-frame compression at 30 fps and a 0.4 s slide.

```json
{
  "beats":[{"id":"wall","at":1,"sound":{"type":"impact"},"shake":0.03}],
  "knockbacks":[{
    "actor":"mason","start":"@wall-0.7","hit":"@wall","settle":"@wall+0.5",
    "distance":1.5,"height":0.45,"pitch":30,"recoil":0.1,"brace":"left","dust":true
  }]
}
```

The solver takes the actor's origin, scale and facing at launch. It moves backwards by distance in metres. For flight fraction q, vertical displacement is 4 × height × q × (1 − q). This is a directed parabolic arc with acceleration set by the timing and height. The torso pitches back, compresses and slides. Horizontal position stays fixed at the wall. Choose either hand for the optional brace. Setting dust to false suppresses the puff.

Place the wall yourself, accounting for the character’s back, hair and clothing. Test the silhouette side-on. The solver assumes a level floor at launch height, an upright root, one landing per actor and a seated finish. It owns position, root rotation, scale and lean from launch to the end. Remove competing step, sit and kneel tracks. For a later stand-up, tumbling or multiple collisions, author explicit curves and use the motion helpers. The engine does not infer room geometry, momentum or injury from video.

## Maintain contact through a cut

Add `handLinks` at the project root. This example uses the same two actors as the fall. The helping hand supports the shoulder first. The injured actor then takes the helper’s wrist.

```json
{
  "handLinks":[
    {"actor":"partner","hand":"left","target":"mason","anchor":"rightShoulder",
     "start":2.11,"end":4,"blendIn":0.31,"blendOut":0},
    {"actor":"mason","hand":"right","target":"partner","anchor":"leftWrist",
     "offset":[-0.06,0.065,0.075],"start":2.48,"end":3.81,"blendIn":0.26,"blendOut":0.23}
  ]
}
```

Available anchors are chest, collar, upperBack, neck, leftShoulder, rightShoulder, leftWrist, rightWrist and torso. The optional offset is in the target torso's local coordinates and follows its scale, twist, lean and translation. With torso, the offset supplies the entire body-local point. Wrist anchors follow the solved forearm. Inspect fingers and glove thickness in the shot. Adjust the offset for the costume.

The interval includes start and excludes end. Blend times default to 0.1 s each and must leave time for a hold. Blending returns to the underlying hand track. Key that track to catch a slipping hand or reach for another person. To lift somebody, key the supported actor's position or lean during the hold. The helper follows the anchor. The link does not move the other actor. For a second supporting hand, add another link with a separate hand and anchor. Keep wrist links acyclic.

Validation checks occupancy, visibility of targets, overlapping links, reach and competing braces. A hand may extend 0.492 rig units from its shoulder. If the pose fails, move the root or adjust the offset. A reach check cannot judge interpenetration or emotional timing.

## Control the cost and quality

| Situation | Suggested settings |
| --- | --- |
| Blocking | Run the animatic and preview. Both skip extra samples. |
| Fine edges or small props | Use `"supersample":2` for four times the pixels, then Lanczos reduction. |
| Fast action | Add `"shutter":{"samples":3,"degrees":180}` to that shot. |
| Readable close-ups | Use a single time sample and list the actors in protectFaces. |
| Small download | Set `"delivery":"compact","maxMB":24` for a three-minute film. |
| High resolution | Use `"delivery":"final"` for 1080 pixels on the short edge. Omit maxMB to prioritize quality. |

Shutter settings at shot level replace the project default. Samples range from 1 to 8. The shutter angle is above 0 and at most 360. The worker evaluates geometry, lights and camera at multiple times within the trailing shutter interval, clamps the first exposure to the shot boundary and combines display samples in linear light. This is a post-tone-map approximation. A high sample count costs additional CPU and can soften fast facial acting. Keep it low on holds. Twofold spatial sampling with three time samples processes about twelve times the pixels. Use one worker initially on memory-constrained systems.

At 720 and 1080, maxMB sets the maximum MP4 size in decimal MB. The encoder reserves space for AAC stereo at 96 kb/s and container overhead. It runs two passes and checks actual bytes before publication. It retries at a lower rate on overshoot. A setting below the minimum 320 kb/s video budget fails validation. Raise the limit or shorten the cut. A tight limit can soften fine details. A limit does not apply to caches, stems, ZIPs or low-resolution drafts.

## Inspect and deliver

```sh
python studio.py validate -p catch --profile compact
python studio.py plan -p catch --profile compact
python studio.py run -p catch
```

Open output/catch-animatic/catch.html. Use the frame buttons for the launch, wall hit, seated pose, grip and release. Slow the player to ½ or ¼ speed. Check the before and after frames, including occlusion and wardrobe continuity. The buttons are review cues. They do not certify a collision. Follow [the review sequence](../WORKFLOW.md) to produce the MP4. Use the Save MP4 link on the local review page to copy only the film. The size shown comes from the rendered file.
