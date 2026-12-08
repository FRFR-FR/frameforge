# Daily production audit — 8 December 2026

## Repository state verified
- Repository: FRFR-FR/frameforge
- Branch: youtube-docs/hidden-worlds-blueprint
- Branch head before today's fix: 06e1e79d22a8b2da87e0e03964b06e2a6bbbcd36
- Latest episode directory: EP005 — The Ocean's Hidden Water Factory: How Desalination Works
- EP005 contains its brief, script, storyboard, source ledger, B-roll plan, rights-manifest template, thumbnail concept, production report and 720p render config.
- EP005 does not contain render_episode.py or narration.md. Therefore it is not runnable by the current documentary workflow.

## Critical workflow finding
The push run associated with EP005's 7 December commit did not render EP005. GitHub Actions run 47765684599 selected youtube-channel/episodes/EP004 because the workflow searched for the newest folder containing render_episode.py and silently fell back to the older episode.

The run completed:
- Ten Three.js cutaways: step passed.
- Kokoro English pipeline, provider Kokoro-82M, voice am_echo: passed.
- Narration duration: 601.92 seconds.
- WAV: 28.89 MB decimal.
- MP3: 14.45 MB decimal.
- Timed SRT: generated.
- B-roll acquisition: failed; one unique clip accepted in section 06, zero in the other nine sections.
- Pexels and DVIDS API credentials were absent in that runner; Pixabay and Coverr were configured.
- Contact sheet: one clip reviewed mechanically; no human approval.
- Final assembly and QC: skipped.
- No final MP4, timeline B-roll percentage, final runtime/FPS/codec/resolution/file size, thumbnail or Shorts export was produced.

Exact acquisition blocker from the log: “B-roll acquisition remains blocked; no filler substituted.” The accepted clip was Pixabay section_06_01_pixabay_6c1578c5da69.mp4. Section counts: section_06 1/4; sections 01–05 and 07–10 0.

Artifact:
https://github.com/FRFR-FR/frameforge/actions/runs/47765684599/artifacts/16037461323

## Corrective action committed
Updated .github/workflows/render-documentary-720p.yml so automatic selection examines the highest-numbered EP### directory first and fails closed if that newest episode lacks render_episode.py or narration.md. It no longer silently selects an older episode. An explicitly dispatched older episode remains possible.

Corrective commit: c1f44e6abb997268394976e93a7f31868359d9c2

## Current release decision
- EP001 submarine-cable pilot remains a rough procedural proof only; not a release master.
- EP004 remains blocked by insufficient relevant rights-cleared B-roll.
- EP005 is a ready-to-develop research package, not a renderable episode yet.
- Do not create EP006 until EP005 has a runnable script/render entrypoint and production package.
- No public release or YouTube publication is approved.

## Next steps
1. Add and test EP005 narration.md and render_episode.py, or provide an explicit, reviewed runner implementation for this package.
2. Run Kokoro am_echo synthesis only for EP005 once the entrypoint is ready; preserve WAV, MP3 and timed SRT.
3. Acquire a small sequential set of relevant desalination clips; distinguish desalination from wastewater treatment and generic water-treatment context.
4. Generate contact sheets and retain human visual/rights approval as a separate gate.
5. Assemble only after at least 70% measured timeline duration is relevant moving B-roll; target 75–85%.
6. Complete 720p ffprobe, full decode, audio, frame-contact-sheet, freeze/repetition and captions QC.
