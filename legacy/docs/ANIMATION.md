# Animation controls for schema 2

These controls run through studio.py. The [starter](../projects/starter/project.json) shows movement and grip alignment. The [range](../projects/range/project.json) shows an archer. The [duel](../projects/duel/project.json) tests a measured anchor, strike hold and fragment release.

## Face and voice

Use one actor ID for each performer. A line points to a speaker, selected take and time. Optional casting.json is a dictionary such as `{"pilot":{"voice":"slt"}}`. When present every listed line must match its actor's voice ID. This checks labels. Listen for the intended identity, age, delivery and emotion.

- Put a mono PCM16 take in takes/lineID1.wav. Match the take number. Adjacent .json mouthCues may include audio_sha256 with the lowercase digest of that WAV. The compiler rejects a mismatched digest. Refresh older cue files manually when audio changes.
- Five weighted samples spaced 1/60 second apart smooth the jaw over about 67 ms. Individual cues take priority over the energy estimate. Speaking motion ends at the clip boundary. Set offscreen to true in a dialogue entry for a silent visible narrator. Explicit talk and round tracks override automatic lip controls.
- Key closed, tear, shock, sit and draw within 0–1. Use mood around −0.5 for concern and 0.6 for a restrained smile. Use subtle gaze and jaw motion with a stable head. Shock suppresses incidental blinks. Set closed explicitly for a deliberate blink. Check a tight crop over several consecutive frames.
- Separate eyes, cheeks and mouth from nearby props. Look at both quiet listeners and the speaker. Inspect captions and lighting after compositing.

## Feet, posture and scale

Use a positive uniform scale and metres. +Y is up. Actors face +Z. Author the actor's pos and yaw rotation in rot to match the path. A head yaw alone does not turn the body.

```json
{
  "type":"actor", "rig":"nico", "locomotion":"run",
  "pos":[[0,0,0,-2.5],[1.1,0,0,-0.45],[1.6,0,0,0],[3,0,0,0]],
  "rightLocal":[0.35,0.7,0.23]
}
```

Select walk or run. Do not combine locomotion with the older step channel. The compiler samples planar path length at 60 Hz, compensates for rig size and uses the same phase across cuts and frame rates. Contact occupies 58% of the walk cycle and 35.5% of the run cycle. The worker solves the knee, ankle lift and foot roll. Weight blends toward rest when speed falls. The free arm counters the stride. An authored hand overrides its swing. Optional autoSteps schedules level-ground contacts. Remove duplicate hand-placed step sounds.

For turns, slopes, ledges or attacks review ground contact manually. Split teleports across separately visible actors or reblock the path. The solver assumes forward travel on level ground. For a wall fall, use [knockbacks](STAGING.md). For custom tumbling, use tools/motion_physics.py to generate poses, flatten [time,[x,y,z]] into [time,x,y,z], and key floor contact, lean, sit and recovery explicitly. A seated actor needs room in front for the legs.

## Weapons and contact

```json
{
  "objects":{
    "worker":{"type":"actor","rig":"guard","rightLocal":[0.32,0.84,0.32]},
    "tool":{"type":"hammer","rot":[[0,0,0,-0.4],[1,0,0,0.8],[2,0,0,0.1]]}
  },
  "attachments":{"tool":["worker","right"]}
}
```

This is a fragment. Merge with a project containing a camera and shots of sufficient duration. Use right or left for a world-space target. Use rightLocal or leftLocal relative to the moving torso. Attachments share the palm pivot, including sit, torso lean, height, scale and step motion. Supply the tool's rotation in world radians as [x,y,z], applied Y–X–Z. Key it through turns and follow-through. The palm follows the held prop's orientation. Keep the wrist anatomically plausible. The native reach limit is 0.492 rig units from the shoulder. Move the elbow line, body or grip if it fails. Avoid stretching.

For a second hand, add secondGrip with the prop name mapped to its second local anchor, for example `{"staff":[0,-0.22,0]}`. Make sure both shoulders can reach the chosen positions. The other hand's authored track resumes when the prop is hidden or released. The nock option follows the frostbow's string.

```json
{
  "attachments":{"bow":["archer","right"]},
  "secondGrip":{"bow":"nock"},
  "flights":[{"id":"bolt","bow":"bow","at":0.75,"speed":8.4,"end":1.12}]
}
```

The arrow starts at the current nock, travels on the bow's local +X axis and falls under 9.81 m/s². Animate draw returning to zero and match the free hand to the release position. Use one flight per bow. Set end to the authored impact or exit and add matching sound. For manual launches omit flights and key loaded from 1 to 0. For a dagger throw hide the attached instance and continue with an independent prop at the exact release transform. Inspect the adjacent frames. The system does not find arbitrary collision targets for you.

Use [beat contacts](DIRECTION.md) for precise strikes. The two supplied anchors must agree within 15 mm. Check the real edge against the visible target, including a ground strike. Use [handLinks](STAGING.md) to drive contact in moving torso space or holds to audit manually keyed world hand positions. Layer damage and cloth motion after reading the primary action.

## Camera and finishing

Add `"protectFaces":["pilot","guide"]` inside a shot when those actors must be readable throughout. The native preflight rasterizes scene geometry at 180 pixels on the short edge, then projects both eyes and the mouth. It rejects missing, turned-away, clipped and depth-blocked anchors. The 0.075 rig-unit depth tolerance allows shallow facial detail. The error names the shot, time and ordered face index. Reframe, lower a foreground prop or split the shot when a face should enter later. The test ignores post-process glare and captions. Leave it off for deliberate silhouettes and profiles.

Tune camera paths for the chosen aspect. Keep essential hand gestures on screen. Review at phone size and at full size. The renderer combines shadow filtering, ambient occlusion, material response, per-pixel light, bloom, tone mapping and edge filtering. Supersampling uses a larger native raster and a Lanczos downscale before titles. It increases CPU and memory use. It cannot correct a misplaced camera, weak acting or missed physical contact.
