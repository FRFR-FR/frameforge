# EP007 production status — 15 December 2026

**Status: BLOCKED — no release candidate produced.**

The GitHub Actions render attempt is [run 49231577197](https://github.com/FRFR-FR/frameforge/actions/runs/49231577197). Dependency installation completed successfully. The job then failed at **Select episode folder** (job ID 151474714872).

Exact runner error:
- `Latest episode is EP007 but its render package is incomplete. Refusing to silently render an older episode.`
- `Complete youtube-channel/episodes/EP007/render_episode.py and youtube-channel/episodes/EP007/narration.md, or explicitly dispatch an older episode directory.`

The repository currently has `script.md`, `storyboard.md`, `research_ledger.csv` and a pre-production report, but does not have the two files required by the workflow. The existing script is still marked as a draft and is not locked to the 8–12 minute target. It is not safe to manufacture a renderer wrapper or approve the draft for narration merely to bypass the guard.

## Verified production state
- Kokoro English / `am_echo`: configured in the package, but synthesis did not run.
- Narration WAV and MP3: not generated.
- B-roll: 0 acquired, 0 rights-cleared, 0 approved; timeline coverage not measurable.
- Visual review: no clips available; no approvals.
- Final 1280×720 H.264/AAC MP4: not rendered.
- ffprobe, full decode, audio checks, frame inspection and frozen/repeated-shot checks: not run.
- Thumbnail, captions and Shorts: not rendered/approved.
- Artifact upload: no files found; no artifact was produced.

## Required repair
1. Lock and time the original narration to 8–12 minutes; create the workflow's required narration input from the approved script.
2. Implement and contract-test the episode renderer against the workflow's actual cutaway and assembly interfaces, with explicit timeline, audio and caption paths.
3. Run Kokoro `am_echo` and verify the separate WAV and MP3 before audio approval.
4. Acquire and visually verify only relevant, rights-cleared moving footage, sequentially; record source, creator, license/credit, download date and use.
5. Obtain explicit human clip decisions; then assemble and calculate B-roll coverage from timeline durations (minimum 70%).
6. Render at exactly 1280×720 H.264/AAC and complete all QC gates before calling it a release candidate.

No older episode was substituted. No public release or completion is implied.
