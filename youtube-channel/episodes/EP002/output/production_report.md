# EP002 production report — current audit

**Episode:** EP002 — *The Machine That Prints the World's Most Advanced Chips*  
**Audit date:** 29 November 2026  
**Branch:** `youtube-docs/hidden-worlds-blueprint`  
**Latest render attempt:** [GitHub Actions run 46135578667](https://github.com/FRFR-FR/frameforge/actions/runs/46135578667)  
**Run commit:** `1e2881938501a82940174192bbf77e594e655034`  
**State:** BLOCKED — no final MP4, no release candidate, no public approval.

## Research package

The episode has an original 10-section English narration and research ledger dated 27 November 2026. Primary technical sources include ASML, ZEISS, Intel Foundry and imec. The fact-check distinguishes vendor specifications from general process facts, does not treat process-node names as physical feature dimensions, and limits High-NA production claims to the named products/layers and the scope stated by the sources.

## Narration

- Provider: Kokoro-82M English pipeline.
- Voice: Echo, `am_echo`, American English male.
- Measured duration: **699.25 seconds (11:39.25)**.
- WAV: `narration_echo_kokoro.wav` — **33.56 MB**.
- MP3: `narration_echo_kokoro.mp3` — **16.78 MB**.
- Sample rate: 24 kHz mono source narration.
- Sections: 10; sentence timings: 109.
- Kokoro generated a timed SRT sidecar (15,110 bytes), but the previous workflow artifact omitted it. The workflow has now been corrected to include the SRT in the artifact.

## Three.js explanatory scenes

All ten original Three.js cutaways passed technical encoding checks: 1280×720, 24 fps, H.264, 12 seconds each; 2,880 frames total. Combined explanatory-scene duration is **120 seconds**. The render report and collision report exist. These are conceptual reconstructions, not recordings of proprietary ASML, ZEISS or Intel machinery. Technical checks are not visual approval.

## B-roll and rights audit

The latest attempt stopped during B-roll acquisition:

- Section 06 required 9 relevant clips but acquired only 2.
- Candidate 1: Pixabay LED / multicolour lighting footage. It does not show a reticle, wafer or photolithography exposure.
- Candidate 2: Pixabay motherboard / circuit-board macro footage. It does not show a reticle, photoresist wafer or lithography process.
- Human-approved clips: **0**.
- Usable subject-specific clips: **0**.
- The latest run has no eligible B-roll timeline. **B-roll coverage percentage is not measurable**; no percentage is inferred from downloaded files or contact sheets.
- The previous acquisition script stopped at the first section gap, so it did not finish searching the remaining sections. The acquisition logic has been changed to continue through all sections and produce a complete partial report rather than stopping at the first gap.
- Search matching has been tightened so broad tags such as “technology”, “chip” or “semiconductor” cannot qualify a clip by themselves.
- Shot length has been increased to 12 seconds, with a target of five unique clips per section, reducing unnecessary downloads while preserving one-use-per-source enforcement.
- Every source remains subject to human review of moving frames, licence scope, creator credit, people, trademarks and property rights. No automated approval is fabricated.

## Export and QC

- Final master: **not created**.
- Required release export remains exactly 1280×720, 16:9, H.264 video + AAC stereo 48 kHz, measured 24 fps only if verified.
- Burned-in captions: not rendered.
- Thumbnail PNG: not rendered; only the concept exists.
- Final QC contact sheet, full decode, audio-level QC and freeze detection: not run because no master exists.
- Shorts: concepts only; no vertical export.
- Auto-publish: disabled; human approval remains mandatory.

## Artifact from the latest failed attempt

The 66.35 MB workflow artifact (ID `15261451254`) contains the Kokoro WAV/MP3, 10 Three.js MP4 cutaways, cutaway contact sheet, collision report, partial B-roll manifest and acquisition report. It does **not** contain a final documentary MP4.

## Exact blocker and next gate

The missing dependency is enough relevant, rights-documented, moving footage for the constrained semiconductor scenes. The revised acquisition run must complete all ten section searches and publish its partial/full manifest and contact sheets. A human must then review every candidate and explicitly approve real moving footage before final assembly can run. If the approved timeline cannot reach at least 70% relevant moving B-roll, the episode remains blocked rather than being padded with slides or unrelated stock.
