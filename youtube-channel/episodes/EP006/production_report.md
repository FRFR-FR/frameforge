# EP006 production report — 13 December 2026

**Title:** The Invisible Clock in Your Pocket: How GPS Knows Where You Are  
**Status:** Research-led package committed; not rendered and not release-approved.

## Research and fact-check
Seven primary/government sources are recorded in `research/source-ledger.csv`, including GPS.gov, FAA, NIST and US Coast Guard Navigation Center. The script distinguishes GPS from map software, explains the four-measurement position/time solution, and avoids treating nominal constellation requirements as a live satellite count.

## Narration
- Required provider: Kokoro English pipeline.
- Required voice: `am_echo`.
- Synthesis status: not run.
- WAV / MP3 / SRT: not generated.
- No alternative TTS provider used.

## Footage and rights
- Ten topic-specific moving-footage beats with fallback searches are in `assets/broll-plan.json`.
- Downloads: 0.
- Verified clips: 0.
- Human-approved clips: 0.
- Rights manifest: empty template; no rights clearance is claimed.
- B-roll coverage: not measurable because no approved timeline exists.

## Render and QC
- Final MP4: not produced.
- Runtime, measured FPS, codec, resolution and file size: not applicable.
- ffprobe, full decode, audio verification, representative-frame review and frozen/repeated-shot checks: not run.
- Captions: not generated.
- Thumbnail: concept only.
- Shorts: not produced.

## Blockers
1. The repository's shared render workflow currently invokes each episode's `render_episode.py --cutaways-only` as though it were a Three.js renderer, then expects ten cutaway outputs. Existing episode render scripts are final assembly scripts; this interface mismatch must be corrected before an automatic render can pass.
2. Relevant footage must be acquired sequentially and its exact reuse terms recorded.
3. Human visual review and rights approval are required before any clip enters the timeline.
4. Kokoro `am_echo` must run successfully; otherwise narration approval stops with the exact provider error.
5. The approved timeline must meet the 70% moving-B-roll minimum before assembly.

## Next steps
Repair the shared workflow/renderer contract without weakening release gates; acquire a small number of high-value clips; generate Kokoro WAV/MP3; review captions and footage; assemble at 1280×720; run complete technical and visual QC. No YouTube publishing.
