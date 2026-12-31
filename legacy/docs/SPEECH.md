# Speech, captions and mix review

[Example scene](../examples/midnight/project.json) · [Example script](../examples/midnight/lines.json) · [Checks](RELEASE_47.md) · [Agent commands](../AGENT_WORKFLOW.md)

## Try the nine-second scene

From a fresh installation, create a separate working project. The copy command stops if the destination already exists. The demo uses the optional FFmpeg Flite filter and two local synthetic voice presets. Generated audio stays in the working copy.

```sh
python -c "import shutil; shutil.copytree('examples/midnight','projects/midnight')"
python studio.py takes -p midnight --voice flite
python agent.py inspect -p midnight
python agent.py audio -p midnight --strict
```

Extract the ZIP in artifacts and open index.html. Jump to the narrator, question, caller or closing promise. Switch between the premix, dialogue, effects and music at the same time position. Music is intentionally silent in this example. If a browser restricts playback from local files, open the WAV files directly or serve only the extracted directory on localhost.

The first pass estimates word boundaries. For measured timing, follow the next section before rendering. Check the change in source_sha256 after adding evidence. Without Flite, supply authorized mono PCM16 WAVs under takes using the selected recording IDs. Timing and performance will vary with the recordings.

## Verify recorded words locally

For local recognition install the optional Python package with `python -m pip install vosk==0.3.45` in the active environment. Use a compatible unpacked speech model for the language of the film. Testing used [vosk-model-small-en-us-0.15](https://alphacephei.com/vosk/models). The model and optional dependencies are separate from the source archive. No automatic download or audio upload occurs. Replace MODEL_DIR with its local directory.

```sh
python -m tools.transcribe -p midnight --model MODEL_DIR
python -m tools.transcribe -p midnight --model MODEL_DIR --write
python agent.py audio -p midnight --strict
python agent.py validate -p midnight --profile compact --strict
python agent.py run -p midnight --workers 1 --budget 108
python -m tools.transcribe -p midnight --model MODEL_DIR --video output/midnight-animatic/midnight.mp4
```

The first command checks the selected recordings. The second creates missing word timing files only for matching takes. It never overwrites evidence. Review mismatches in context. In particular the recognizer can mishear contractions, proper names, accents and quiet speech. A partial run can write matches and return 3 for the remaining lines. Retake or manually align the recording against the actual words. Preserve the old evidence separately before replacing a take.

The video command decodes the audio track, assigns words by midpoint to scheduled line windows and compares the heard sequence with the script. It reports extra words outside those windows. With matching word counts and timed cues, a boundary difference over 0.20 seconds fails the check. Exit 3 means review the transcript, timing or unmatched words. This command is separate from the automatic signal check and never approves a film.

For a manual or external alignment, place a UTF-8 takes/greeting1.words.json beside greeting1.wav. Use a recording digest from studio.py takes. Times are in seconds on the dry recording, before any inserted silence. Use one entry per whitespace-separated word, matching the script after case, punctuation and apostrophe normalization. Retain the original punctuation in lines.json.

```json
{
  "source": "manual",
  "audio_sha256": "REPLACE_WITH_WAV_DIGEST",
  "words": [
    {"word":"Wait","start":0.12,"end":0.38},
    {"word":"here","start":0.41,"end":0.72}
  ]
}
```

Missing evidence uses estimated timings unless requireWords is true. Supplied evidence must match the recording, script and ordered dry spans. Never label estimated boundaries as recognized words. A digest binds the evidence to a recording. It cannot prove the quality of the transcription.

## Direct each performance

Keep the existing seven fields in each lines.json row. Use a distinct line ID for every scripted line. Set at or gap on the dialogue event, choose a take and add direction as needed. A second use of one line needs a distinct event id. Dialogue events must fit on the single non-overlapping speech timeline.

```json
{
  "line":"greeting", "take":1, "at":0.3, "offscreen":true,
  "pause":[0.4,0.35],
  "performance":{"tone":"warm","gainDb":-1,"pan":0.12,"note":"Hold the breath before here."}
}
```

Use offscreen for a narrator or remote caller without a visible rig. Put pauses between words. The performance note and script direction guide a human or a voice provider. Tone is a playback filter with natural, warm, clear and radio options. Pan ranges from −0.9 to 0.9 and gainDb from −36 to +6 dB, in addition to the existing positive linear gain. Actual acting choices require a suitable take. The mix never edits the original WAV.

Set captions to phrase for breaks at punctuation, pauses of 300 ms or longer, the two-line width limit or seven words. The last word can hold up to 120 ms inside the available gap. The word_pop setting uses individual word boundaries. Retiming follows the sample clock through inserted pauses. The ordinary lines mode remains available.

## Set production checks

Add these fields to project.json after timing files exist. Enable allLines as soon as the script is authoritative.

```json
{
  "captions":"phrase",
  "speechQC":{
    "allLines":true,
    "requireWords":true,
    "minMarginDb":3,
    "duckEffectsDb":9
  }
}
```

- **Coverage.** allLines blocks unscheduled rows, including a completely missing dialogue array. Without it, the audio command reports unused lines and requiredLines still applies. Generated source metadata, word evidence and optional identity locks bind selections to reviewed files. For unmarked supplied files, listen first and run studio.py lock after review. A misplaced file with no trusted evidence can pass the signal check if it was already selected before mixing.
- **Audibility.** The audit compares each processed direct voice with the mono decoded mix at the same samples. Margin estimates coherent voice energy against the residual, including echo and distortion. The default minimum is 3 dB, adjustable from −12 to 30. Low correlation or level flags missing_or_changed. Active 80 ms windows flag sustained partial dropouts. These measures depend on alignment and cannot establish intelligibility or emotional quality. Unusual processing can trigger a warning.
- **Ducking.** duckEffectsDb ranges from 0 to 24 dB. Its smoothed detector follows direct speech across both channels before adding room reflections. Zero preserves prior effects levels. Check that impacts still read in the mix.
- **Release.** Speech findings appear in audio_review on the encoded video report. Projects with speechQC block publication at 720p and higher on missing, changed, masked or partially dropped speech. Review profiles below 720p retain findings for correction. The master gate remains −16.2 to −13.8 LUFS and at most −1 dBTP.
- **Optional reference.** With permission, add `"references":{"reader":{"file":"refs/reader.wav","authorization":"consent-record-ID","warnDb":6}}` under speechQC. Use a local mono PCM16 WAV with similar phrasing and recording conditions. This compares relative energy in 16 frequency bands and flags large timbre differences for listening. It cannot determine identity or verify consent. The score is advisory. Use a non-sensitive authorization ID. Project bundles can include reference recordings and project settings, so confirm transfer permission separately.

## Export and listen

Run `python agent.py audio -p ID --strict` to generate an offline premix package without compiling the renderer. The default preview profile uses 30 fps. Match the target profile for projects whose frame rate affects the sound envelope. Source changes invalidate earlier checks. Share selected outputs only with permission.

The WAVs are 48 kHz stereo PCM16, aligned at sample zero with identical lengths. Dialogue includes the room response. Effects include ambience. Music includes ducking. Mix is a saturated premaster, so adding the three stems at unity does not exactly reproduce it. Final normalization, limiting and AAC encoding are separate. The ZIP includes WAV hashes, a source digest, line findings, captions and a listening page. It excludes raw reference and take files.

After render, compare the quietest line with its dry take and the final mix. Check every speaker, breaths, effects, captions and offscreen speech on headphones and a phone speaker. Record actual reviewer findings in the normal approval workflow. The optional stress test `python -m tools.check_audio -p midnight` repeats the mix and injects deletions, mutes and swaps in temporary copies.
