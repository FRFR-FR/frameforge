# EP003 visual-review findings and corrective action

**Episode:** EP003 — The Data Centre That Never Sleeps  
**Inspection date:** 2026-12-02  
**Source run:** https://github.com/FRFR-FR/frameforge/actions/runs/46368422127

## Verified run facts

- Kokoro-82M English narration completed with voice ID `am_echo`.
- Ten 1280×720, 24 fps, 12-second Three.js cutaways passed technical checks.
- The acquisition job downloaded 53 candidate clips and generated ten per-section contact sheets.
- Final assembly did not run.
- The visual-review step failed because `assets/visual-review-decisions.json` was absent. This is the required human-approval lock and must not be bypassed.
- No final MP4 exists in the artifact.

## Contact-sheet audit

The contact sheets were inspected from the downloaded artifact. Several section groups contain obvious topic mismatches: section 04 includes chainsaw/woodcutting footage; section 05 includes wind-farm, ocean and landmark shots; section 06 includes drink glasses and library shelving; other groups include generic city, landscape or infrastructure footage that does not establish the narrated data-centre process.

**Approved footage: 0.** The 53 downloads remain candidates only. They must not be counted as usable B-roll or as evidence of a named data-centre site.

## Root cause

The shared relevance matcher calculated `min_context_matches` but the subject-specific branch only required one context-token match. EP003's plan also allowed a single strong token and context-only fallback. Broad metadata terms therefore admitted unrelated search results.

## Corrective changes

- Subject-specific candidates now must meet both configured strong-term and context-term thresholds.
- Per-section exclusion terms are checked before ranking.
- EP003's plan now requires at least two strong and two context matches and disables context-only candidates for this rebuild.
- Generic fallback footage remains disabled.
- Human visual, real-footage and rights approval remain mandatory.

## Next step

Rerun EP003's acquisition after selecting EP003 explicitly in the workflow. Review the new contact sheets and rights records manually. Do not create a final master until approved, relevant moving footage supports at least 70% of the measured timeline.
