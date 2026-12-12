# EP002 production report — 12 December 2026

**Episode:** EP002 — The Machine That Prints the World's Most Advanced Chips  
**Canonical narration:** Existing ten-section `narration.md` retained; no competing script should be used.  
**Research package:** Updated to match the canonical narration and 2026 High-NA milestones.  
**Narration provider/voice:** Kokoro English / `am_echo` specified; not synthesized in this run.  
**WAV / MP3:** Not generated; file sizes unavailable.  
**Moving B-roll:** 0 newly acquired/approved in this run.  
**B-roll percentage / clip count:** Not measurable; no edit timeline.  
**Rights manifest:** CSV header exists; no assets cleared.  
**Render / QC:** Not run; no final MP4.  
**Runtime / FPS / codecs / resolution / file size:** Not available.  
**Thumbnail:** Concept only.  
**Captions:** Not generated; narration synthesis and timing review pending.  
**Shorts:** Not produced.  
**GitHub branch:** `youtube-docs/hidden-worlds-blueprint`.  
**Release status:** NOT APPROVED. No auto-publication.

## Thumbnail concept
Use a verified photo of the ASML High-NA EUV tool or official Intel Fab 25 machine footage, with a wafer foreground and restrained red/white/blue brand accents. Short title: “PRINTING THE FUTURE”. Do not fabricate an internal machine view.

## Blockers and next steps
1. The pre-existing narration source must remain canonical.
2. Acquire relevant moving footage sequentially and document page URL, creator, license, download date and use.
3. Verify and human-review every clip; create review contact sheets.
4. Synthesize the canonical narration with Kokoro English `am_echo`, then save WAV, MP3 and reviewed subtitles.
5. Build a timeline from approved clips only and measure actual durations; minimum 70% relevant moving B-roll.
6. Repair the workflow/assembler contract documented in issue 13 before attempting full assembly.
7. Render 1280×720 H.264/AAC and complete all QC before release consideration.

## Pipeline blocker observed
Run 48485479752 failed at the cutaway stage because the workflow calls the final FFmpeg assembler with `--cutaways-only`. The assembler immediately checks for `assets/timeline.json` and exits with code 2. The workflow never reached Kokoro or B-roll acquisition. See issue 13 for the verified command and required repair.
