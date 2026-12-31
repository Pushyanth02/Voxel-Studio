# Voxel Studio 4.7 | Speech and mix

[Speech guide](SPEECH.md) · [Measured results](performance47.json) · [Agent handoff](../AGENT_WORKFLOW.md) · [Roadmap](UPGRADE.md)

This build is ready for listening review. Preserve the previous installation and its verified exports. The updated code changes the release revision. Copy projects into a separate installation and review the new render.

## New workflow

1. Inspect the script inventory and select dry takes. Offscreen speech can now use a narrator or caller with no visible rig.
2. Add line direction, equalization, level and pan. Check timing from local word evidence or clearly labeled estimates. Choose phrase captions to break on punctuation and pauses.
3. Run the audio command before rendering. Its listening page and WAV exports support review without a native build. The 48 kHz stereo tracks start at sample zero.
4. Check the encoded signal against each scheduled performance. Optionally run offline recognition against the final edit and listen to the cut. Use reference balance comparisons only with authorization.

## Verification record

| Check | Result |
|---|---|
| Clean installation | 235 tests ran in 97.27 seconds on the Linux workspace. 233 passed, including all 25 new cases. Two optional tests skipped because the external Part 2 projects and vengi binaries were unavailable. |
| Script and audio fault injection | All 12 deliberate defects were detected on The Midnight Call. Each of four lines was removed from the schedule, muted and replaced in a temporary copy. Only the modified line was flagged in each affected mix. The clean mix had no findings. |
| Reproducibility | Three runs produced identical PCM file digests. The stem ZIP was byte-identical across two runs and a fresh local installation with the same recordings and toolchain. |
| Timing | Median mix time was 0.914 seconds and median premix signal audit time was 0.846 seconds for nine seconds of audio. Timings cover the mix and audio checks independently. They exclude scene compilation, recognition, packaging and video rendering. |
| Agent handoff | Verified JSON schema, unchanged digest, stale-source refusal, strict findings and execution from another working directory with spaces in the installation path. Live Gemini and other external hosts remain untested. |
| Listening page | Headless Chromium checked track playback and line selection for all four tracks, and page width at 320, 390, 820, 980 and 1,360 pixels. |
| Captions | Five phrase cues for four script lines. The closing performance splits at the pause after “Wait for me.” Tests cover inserted silence, rapid word captions, stale timing, omitted words and drift. |

## The Midnight Call

The test uses two Flite voice presets for three roles. The narrator and telephone caller share the same preset. These synthetic voices are fixtures for checking the pipeline. There is no score in the example. The music stem is silent and ready for an authorized track.

Two first takes had recognition mismatches. Alternate takes of the caller and the closing line matched the script. Vosk 0.3.45 with the small US English 0.15 model recognized all 18 words from the selected takes and both encoded edits. The maximum word-boundary difference between isolated and mixed recognition was 60 ms on the 12 fps animatic and 40 ms on the 30 fps technical cut. This measures agreement between recognizer runs. It does not establish absolute word timing against human labels.

| Technical cut | Measurement |
|---|---|
| Video | 1,280 × 720, 30 fps, 270 frames, 1,681,019 bytes |
| Audio | −15.0 LUFS integrated, −7.2 dBTP |
| Estimated signal margin | 12.54 to 17.04 dB across four lines |
| Decoded speech | Four lines present, zero detected dropouts, no extra recognized words |
| Frame review | No blocking flags. The raw uniform-frame warning at frame 269 matches the intended fade to black. |

The technical cut was generated separately from the approval workflow. No production approval was issued. The 720p audit retained the existing loudness, peak and video checks. The optional offline recognizer and model are excluded from the source archive. The example project under examples/midnight contains text only. The separate review package includes synthetic recordings and their word evidence.

## Limits and outstanding review

Detection results describe this controlled fixture. Signal correlation cannot identify a speaker, judge acting quality or validate an already incorrect selection without independent evidence. The authorized reference check compares spectral balance and can flag changes in pronunciation or recording conditions. Word recognition remains language- and model-dependent.

Human listening on headphones and a phone speaker remains open. Pay particular attention to the filtered reply and the last pause. The previous 4.6 visual preference study also remains open. The next planned work covers rendering performance and caching.
