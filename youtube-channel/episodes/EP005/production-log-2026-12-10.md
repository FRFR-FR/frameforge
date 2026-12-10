# EP005 production log — 10 December 2026

## Episode
**EP005 — The Ocean's Hidden Water Factory: How Desalination Works**

EP005 remains the active production. No new episode was created because EP005 is still incomplete. EP001 remains the submarine-cable pilot and is not release-approved.

## Work completed today
- Added `narration.md` as the Kokoro English / `am_echo` narration source, based on the existing original script. This is text only; no audio file was synthesized.
- Added `render_episode.py`, a guarded FFmpeg final assembler. It requires an explicit timeline, verified clip rights, human visual approval, an approved narration WAV and reviewed SRT. It refuses to render below 70% relevant moving B-roll and refuses to exceed 1280x720.
- Corrected the video filter chain so 720p scaling and subtitle rendering are applied in one filter graph.
- Existing storyboard and B-roll plan remain unchanged. The Pexels wastewater-treatment footage is not to be misrepresented as desalination footage.

## Research and footage leads
- Frank Vincentz, Wikimedia Commons, Lapsi Reverse Osmosis Plant, 64 seconds; CC BY-SA 3.0 / GFDL 1.2+ listed on the file page. Verify the full license and attribution before use: https://commons.wikimedia.org/wiki/File:Malta_-_Siggiewi_-_Triq_Lapsi_-_Ghar_Lapsi_-_Lapsi_Reverse_Osmosis_Plant_01_%280%29_ies.webm
- Tom Fisk / Pexels, wastewater treatment facility clips: https://www.pexels.com/video/drone-footage-of-water-treatment-facility-5131188/ and https://www.pexels.com/video/drone-footage-of-water-treatment-facility-5131190/. Context only; not desalination evidence.
- SA Water and Water Corporation videos remain research references only; reuse permission has not been established.

## Narration
- Required provider: Kokoro English.
- Required voice: `am_echo`.
- WAV: not generated; size not applicable.
- MP3: not generated; size not applicable.
- SRT: not generated/reviewed.
- No fallback provider used.

## Footage and timeline
- Acquired clips: 0 confirmed in the episode workspace.
- Human-approved clips: 0.
- Timeline: not yet created.
- Measured B-roll coverage: unavailable (no assembled timeline).
- Release gate: not met. The 70% minimum has not been demonstrated.

## Render and QC
- Final MP4: not created.
- Runtime / FPS / codec / resolution / file size: not applicable.
- ffprobe / full decode / representative-frame inspection / freeze detection: not run on a final master.
- Thumbnail: concept only.
- Captions: pending.
- Shorts: not created.
- Auto-publishing: disabled; human approval remains mandatory.

## GitHub and Actions
- Branch: `youtube-docs/hidden-worlds-blueprint`.
- Narration source commit: `48a0444e06a8dfdf7ca81f2b243bbbb688e4d7d0`.
- Initial assembler commit: `bc589a4cedf089ee8c0a16e1a71a2ca3277b9eab`.
- Filter correction commit: `c7d25fbde30a9c371f3879a185c7167255f53dbd`.
- Package validation for the initial assembler commit passed: https://github.com/FRFR-FR/frameforge/actions/runs/48485407798
- Render workflow run for the initial assembler commit was cancelled after the subsequent update: https://github.com/FRFR-FR/frameforge/actions/runs/48485407840
- An earlier render workflow run was still in progress at the time of this log: https://github.com/FRFR-FR/frameforge/actions/runs/48485402560
- No successful render artifact is verified.

## Exact blockers / next steps
1. Acquire the source-led moving clips sequentially and inspect each clip.
2. Complete rights manifest fields and human visual approval for every clip.
3. Create `assets/timeline.json` with accurate shot durations and B-roll classification.
4. Synthesize the narration with Kokoro English `am_echo`, then review WAV, MP3 and SRT.
5. Run the assembler only after the timeline proves at least 70% relevant moving B-roll and human release approval is explicitly recorded.
6. Run final technical and visual QC and record measured metadata.

**Status:** production package advanced; release remains blocked. No final video or approved audio is claimed.
