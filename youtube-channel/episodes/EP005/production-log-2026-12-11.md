# EP005 production log — 11 December 2026

## 2026-12-11 production audit — EP005

The latest render run is **48485479752**:
https://github.com/FRFR-FR/frameforge/actions/runs/48485479752

It selected EP005 correctly and dependency installation completed. The render job failed at step **“Render and validate the ten Three.js engineering cutaways”** before Kokoro or B-roll acquisition ran.

Exact runner error:
`BLOCKED: missing assets/timeline.json; no approved edit timeline exists`

Root cause confirmed by source inspection:
- `youtube-channel/episodes/EP005/render_episode.py` is a final FFmpeg assembler, not a Three.js cutaway renderer. It does not implement `--cutaways-only`; the workflow calls it with that flag in the Three.js step.
- That assembler expects `assets/timeline.json`, `audio/narration.wav`, and `captions/captions.srt`.
- The current workflow's Kokoro step produces files under `output/` (including `output/narration_echo_kokoro.wav`, MP3 and SRT), and the B-roll step produces a CSV manifest and per-section media. No workflow step currently converts the reviewed manifest/audio outputs into the assembler's expected timeline/audio/caption inputs.
- EP005 currently has no timeline JSON in `assets/`; only `broll_plan.json` and the rights-manifest template exist.
- The Pexels and DVIDS credentials are empty in this runner; Pixabay and Coverr are configured. This is not yet the immediate failure because footage acquisition never started.

Validation workflow succeeded, but this is package validation only. The render uploaded a 279-byte status-only artifact; it contains no usable video or approved narration.

Required repair before another full render:
1. Separate the optional Three.js cutaway renderer from the final assembler. Do not call the assembler with `--cutaways-only`.
2. Add a deterministic staging step that maps Kokoro WAV/SRT outputs and the human-reviewed B-roll manifest into the assembler's declared inputs, or update the assembler to consume the workflow's actual output contract.
3. Preserve a hard human visual/rights approval gate; no automatic approval.
4. Only then run assembly and QC.

No Kokoro synthesis occurred, no footage was downloaded, no B-roll percentage is measurable, and no MP4 master exists. EP005 remains active; do not create EP006 yet.
