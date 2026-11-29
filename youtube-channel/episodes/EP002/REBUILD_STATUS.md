# EP002 rebuild status — 29 November 2026

**Blocked; not a public-release master.**

- Latest run 46135578667 failed during B-roll acquisition after finding only 2 of 9 required candidates for section_06.
- Both candidates are visually mismatched (LED lighting and motherboard macro); zero clips are human-approved.
- Kokoro-82M Echo (`am_echo`) narration is complete: 699.25 s; WAV 33.56 MB; MP3 16.78 MB; timed SRT generated.
- Ten Three.js cutaways passed technical checks at 1280×720, 24 fps, 12 s each. They remain conceptual explanatory graphics and have not received visual approval.
- No assembled MP4 exists. B-roll percentage cannot be measured without an approved timeline.
- The acquisition pipeline now uses stricter semantic matching, 12-second shots, a five-clip-per-section target and continues through all sections before reporting gaps.
- The human-review gate remains intentionally active. No footage is approved automatically.
- Export lock: 1280×720 H.264/AAC only; no auto-publishing.

Latest run: https://github.com/FRFR-FR/frameforge/actions/runs/46135578667
