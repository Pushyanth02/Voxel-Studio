# 4.3 • Directing movement and dialogue

All controls are optional in schema 2. Times are global seconds, including across cuts. The examples below are fragments of project.json. Use the example projects for complete scenes. The actor faces local +Z. Distances are metres and angles are radians unless a camera control specifies otherwise.

## Reach, grasp, carry and release

Key the moving prop first. Add an **interactions** array at project level. Give each reach a start, grasp, release and end. Use a beat such as @pass to share timing with animation, camera and sound.

```json
"interactions": [
  {"actor":"scout","hand":"right","prop":"ember","anchor":[-0.55,0,0],
   "start":0,"grasp":0,"release":"@pass","end":2.69},
  {"actor":"guide","hand":"left","prop":"ember","anchor":[0.55,0,0],
   "start":1.1,"grasp":"@pass","release":4,"end":4}
]
```

The [relay](../projects/relay/project.json) uses two contact points. The anchor is an unscaled prop-local coordinate and defaults to the prop origin. Position, rotation and scale move the contact point. Before grasp the palm eases from its existing track toward that point. During contact the wrist follows the object and adopts its orientation. After release the palm withdraws from the last contact location. Give the reach and recovery enough time for the distance traveled.

Ownership begins at grasp and ends just before release. Both hands may touch on the same frame. One prop has at most one owner, even between frames. Adjacent owners can transfer it at exactly the same time. Keep a reach on a hand free of attachments, second grips, body links or bracing. For a permanent tool driven by a hand, keep using attachments. For a two-handed permanent prop, keep using secondGrip. This release does not infer mass, finger pressure, grasp points or collisions from a mesh.

The compiler checks visibility and reach at the grip endpoints and 60 Hz. For new grips, use a shoulder-to-palm distance above 0.01 and at most 0.4858 rig units to stay within the two arm segments. The worker checks exposure samples too. The output contact metric is peak normalized reach. If the check fails, move the actor, adjust the object's trajectory or change the handle anchor. Inspect the contact and release buttons on the review desk.

## Fixed pivots and door pulls

```json
"hinges": {"door":[0.32,0,0]}
```

For a box or volume with constant initial position and uniform scale, specify the local hinge point and animate rot. The compiler adjusts the centre so the specified point stays fixed in world space. The [door](../projects/door/project.json) has its pivot at the positive X edge. A second anchor near the opposite edge is the handle. This supports rotation about a fixed point, with the axis chosen by the authored rotation. It cannot be combined with a hand attachment or fracture.

## Steps with planted feet

```json
"steps": [
  {"actor":"reader","foot":"right","start":0,"end":0.36,"to":[0.123,0,-0.09]},
  {"actor":"reader","foot":"left","start":0.36,"end":0.72,"to":[-0.123,0,0]}
]
```

Key the actor's root path independently. Each **to** is a world-space floor point directly below the ankle. The initial anchors sit at ±0.123 rig units across the root. The foot stays at the last landing between steps. During a swing it eases to the next point with a smooth lift, default 0.085 m, maximum 0.25 m. The knee is solved by the native two-segment rig at each exposure. Enable autoSteps to add landing sounds during the timeline.

Use one moving foot at a time and order steps by start time. The actor needs a constant upright yaw and scale. Do not combine steps with automatic locomotion, manual step, sitting, kneeling or knockback. Use the existing gait for long walks and running. The solver rejects out-of-reach ankles. It does not infer floors or align soles to sloping terrain. See [phone](../projects/phone/project.json).

## Eyes and listener reactions

```json
"attention": [
  {"actor":"guide","target":"scout","start":"@greeting.start","end":"@greeting.end",
   "reaction":"doubt","strength":0.7,"blend":0.15}
]
```

Look at an actor's upper face or a prop's position. Optional offset uses world axes. The pupils track both axes in head space, independent of head rotation. Supply a matching yaw for large turns. A target can be off camera. Attention eases in and out, returning to the previous gaze. Strength ranges from 0 to 1. Blend is in seconds on each side of the interval. Do not overlap intervals on one actor.

Choose an optional [acting pose](UPGRADE.md) for a temporary reaction. The eyes lead the expression. The reaction layers over acting on the relevant facial and head channels. Explicit authored expression tracks take priority. The gaze track is the baseline for target blending. Listen through the beat and tune the delay against the actual take.

## Phoneme-aligned speech

Put an alignment next to the WAV, for example takes/greeting1.json. Replace the digest with the SHA-256 of the exact selected file. Use uppercase or lowercase ARPAbet symbols. Stress suffixes 0–2 are accepted.

```json
{
  "audio_sha256":"replace-with-the-digest-of-greeting1.wav",
  "phonemes":[
    {"start":0,"end":0.08,"value":"M"},
    {"start":0.08,"end":0.28,"value":"AE1"},
    {"start":0.28,"end":0.36,"value":"P"}
  ]
}
```

These are dry recording seconds. Keep the intervals ordered, non-overlapping and inside the recording. Pauses inserted during editing shift the later cues. Gaps, SIL, PAU, SP and the P/B/M closures keep the jaw shut even through smoothing. See [the symbol table](../pipeline/phonemes.py). Remove any competing mouthCues from the same file. Authored talk and round keys still override speech. A mismatched WAV digest requires realignment.

The compiler consumes existing alignment data. It does not transcribe or automatically align arbitrary recordings. Without a phoneme sidecar, the older mouthCues and acoustic estimate paths remain available. The optional Flite test creates temporary synthetic reference utterances for measurement only.

## Measuring costs

The render report and review page record wall seconds for voice preparation, loading and revision checks, preflight, render and segment encoding, mix and assembly, and delivery audit. The first compile may be included in loading. Cached input checks and final publication have costs too. These fields do not measure creative decisions or the time spent reviewing.

For low-cost iteration run `python studio.py plan -p relay --profile compact --shot cross`. Use the full plan and validation before publishing. Rebuild reviews when you migrate. Changes to the worker invalidate previous video cache keys.
