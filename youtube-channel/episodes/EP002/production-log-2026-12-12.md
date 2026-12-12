# Underneath Everything — daily production log — 12 December 2026

## EP002 — The Machine That Prints the World's Most Advanced Chips

The user-defined sequence says EP001 is the pilot and this run creates EP002. The existing EP002 `narration.md` was found and preserved as the canonical script; a competing draft was explicitly superseded. No topic was duplicated and no previous episode folder was overwritten.

### Package work committed
- `script.md`: points to the existing canonical ten-section narration.
- `storyboard.md`: ten narration-aligned beats with specific moving-footage searches and attribution caveats.
- `research_ledger.md`: primary/vendor sources and claim caveats.
- `rights_manifest.csv`: manifest schema, currently no cleared assets.
- `render_config.json`: strict 720p landscape / 720x1280 optional vertical, Kokoro am_echo, caption and QC gates.
- `production_report.md`: actual status and blockers.
- `narration.md`: clarified Kokoro English / am_echo and required reviewed captions.

Latest commit: c91c05b92c4e13127c89e9a8cc80150832ad9542

### Research sources
- ASML lithography principles: https://www.asml.com/en/technology/lithography-principles
- ASML EUV systems: https://www.asml.com/en/products/euv-lithography-systems
- ZEISS EUV mirror technology: https://www.zeiss.com/semiconductor-manufacturing-technology/inspiring-technology/euv-lithography.html
- ASML High-NA product milestone, 15 July 2026: https://www.investor.asml.com/news-releases/news-release-details/high-na-euv-reaches-new-readiness-milestone
- ASML/Intel High-NA update, 8 September 2026: https://investor.asml.com/news-releases/news-release-details/intel-foundry-and-asml-collaborate-accelerate-industry-readiness-high-na-euv
- Intel Foundry statement, 7 September 2026: https://www.intel.com/content/www/us/en/newsroom/news/intel-foundry/intel-foundry-asml-accelerate-industry-readiness-for-high-na-euv.html
- ASML EXE:5200B product specifications: https://www.asml.com/en/products/euv-lithography-systems/twinscan-exe-5200b
- Semiconductor Industry Association process overview: https://www.semiconductors.org/semiconductors-101/how-are-semiconductors-made/

Claims about High-NA are scoped carefully: Intel/ASML describe use on selected Intel 18A layers for a subset of Core Ultra Series 3 products. The September “more than one million wafers” number includes certification/testing, R&D and production activity; it is not one million finished chips. Product specifications and mirror reflectivity are attributed to ASML/ZEISS.

### Production status
- Kokoro English / am_echo configured, not synthesized.
- WAV and MP3 not generated; sizes unavailable.
- Captions not generated or reviewed.
- 0 B-roll clips acquired/approved in this run.
- B-roll percentage not measurable; no edit timeline.
- Rights manifest contains no cleared assets.
- No render, no QC, no MP4 artifact.
- Runtime, FPS, codecs, resolution and file size unavailable.
- Thumbnail concept only; no Shorts.
- No YouTube publishing.

### Shared pipeline blocker verified
Workflow run 48485479752 failed at “Render and validate the ten Three.js engineering cutaways”. The workflow command is `python "$EPISODE_DIR/render_episode.py" --cutaways-only`, but the committed EP005 `render_episode.py` is the final FFmpeg assembler, not a cutaway renderer. It checks for `assets/timeline.json` and exits with code 2:
`BLOCKED: missing assets/timeline.json; no approved edit timeline exists`

The run log confirms Kokoro, B-roll acquisition, human review, assembly and final QC were skipped. This is a workflow/renderer contract defect, not evidence that FFmpeg or Kokoro is unavailable. The exact findings and repair requirements were added to issue 13:
https://github.com/FRFR-FR/frameforge/issues/13

### Next steps
1. Locate and verify the actual dedicated Three.js cutaway entry point; stop calling the final assembler with `--cutaways-only`.
2. Repair the workflow-to-assembler adapter for the actual Kokoro WAV/SRT and human-reviewed clip manifest.
3. Acquire only the minimum relevant footage, sequentially, with source-page URL, creator, license, download date and intended use.
4. Generate review sheets and require explicit human visual approval.
5. Measure timeline durations and reach at least 70% moving relevant B-roll before assembly.
6. Generate and review Kokoro narration, captions, and WAV/MP3.
7. Render 1280x720 H.264/AAC and run full QC before any release decision.

No release master is approved. Human approval remains mandatory.
