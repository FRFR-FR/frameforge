# EP007 production status — 16 December 2026

## Identity
- Episode: EP007 — The Grid's Giant Water Battery
- Topic: pumped-storage hydropower; distinct from the EP001 subsea-cable pilot.
- Branch: `youtube-docs/hidden-worlds-blueprint`
- Status: BLOCKED — pre-production package only; no release candidate.

## Latest Actions execution
- Workflow: Render documentary (720p B-roll + Kokoro Echo)
- Run: https://github.com/FRFR-FR/frameforge/actions/runs/49231577197
- Run attempt: 2
- Result: failure (completed 14 December 2026).
- The dependencies stage completed. The next step, Select episode folder, failed intentionally because the latest episode folder did not contain both required files:
  - `youtube-channel/episodes/EP007/render_episode.py`
  - `youtube-channel/episodes/EP007/narration.md`
- The workflow's guard refuses to silently render an older episode. Keep this guard.

## Interface audit
The active workflow invokes the episode-local renderer twice: first with `--cutaways-only`, then with no arguments for the footage-first master. It expects ten cutaway MP4s plus a contact sheet, render report and collision report. It also expects the shared Kokoro generator and B-roll acquisition/review tools to produce the exact paths listed in `.github/workflows/render-documentary-720p.yml`.

A repository-wide GitHub code search did not locate an existing `render_episode.py` implementation. The episode package contains a draft script, storyboard, research ledger, rights register and render config, but no episode renderer or narration.md. A renderer cannot responsibly be fabricated as a placeholder: it must implement both modes, the workflow's expected artifacts, the timeline/audio/caption inputs, and the 720p export/QC contract. No untested placeholder was committed.

## Production metrics
- Research package: present; script remains a draft and requires timing/fact-check lock.
- Kokoro provider/voice: specified as Kokoro English / `am_echo`; synthesis not run.
- Narration WAV: not generated; size N/A.
- Narration MP3: not generated; size N/A.
- Rights-cleared moving B-roll: 0 clips.
- Moving B-roll share: not measurable; no edit timeline exists.
- Rights records: header only; no approved media records.
- 3D cutaways: 0 rendered.
- Final MP4: not produced.
- Runtime, measured fps, codec, resolution, file size: N/A.
- ffprobe, full decode, audio checks, frame inspection and freeze/reuse checks: not run.
- Thumbnail, captions and Shorts: not rendered/approved.
- Human release approval: not granted; no auto-publishing.

## Exact blocker and required repair
The immediate blocker is missing episode-local renderer and narration input, not a missing package dependency or API credential. Before rerunning:
1. Convert and fact-check the script into a narration source file with explicit paragraph boundaries and pronunciation notes.
2. Implement and contract-test `render_episode.py` for both `--cutaways-only` and full assembly modes, matching the workflow's artifact paths and report schema.
3. Audit every called helper script and the B-roll review decision flow; do not make automated clip approval stand in for human visual review.
4. Verify Kokoro's English pipeline with voice `am_echo`, then save separate WAV and compressed MP3. If Kokoro fails, record its exact error and do not approve audio.
5. Acquire only relevant footage sequentially, recording source URL, creator, license/credit, access/download date and editorial use. No bulk scraping.
6. Assemble a real moving-footage-first timeline and calculate B-roll coverage from timeline durations; release minimum 70%, target 75–85%.
7. Render landscape at exactly 1280x720 H.264/AAC, measure actual runtime/fps, then run ffprobe, full decode, audio verification, representative-frame inspection and frozen/repeated-shot checks.

No MP4 or narration download exists for this run. Do not mark EP007 complete or begin EP008 until this package is repaired and its release gates pass. Human approval remains mandatory.
