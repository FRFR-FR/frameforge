# EP007 production report — 14 December 2026

## Identity
- Episode: EP007
- Title: The Grid's Giant Water Battery
- Topic: pumped-storage hydropower and grid-scale energy shifting
- Branch: `youtube-docs/hidden-worlds-blueprint`
- Package status: research and pre-production only

## Research
Seven claim records are in `research_ledger.csv`. Primary sources include U.S. DOE, EIA and FERC; the global 2025 capacity statistic is attributed to the International Hydropower Association. The ledger records publisher, URL, publication/update date, access date, claim and caveat.

## Narration
- Provider: Kokoro English pipeline
- Voice ID: `am_echo`
- Synthesis: not run
- WAV: not generated; size N/A
- MP3: not generated; size N/A
- Audio approval: blocked until Kokoro actually runs successfully.

## Visuals and rights
- B-roll clips downloaded: 0
- Rights-cleared clips approved: 0
- Moving B-roll percentage: not measurable; no edit timeline exists.
- Target: 75–85%; release minimum: 70%.
- Rights manifest created but no asset is cleared.
- Motion graphics, captions and thumbnail: planning only.

## Render and QC
- Final MP4: not produced.
- Runtime: not measurable.
- FPS: not measurable.
- Codec/resolution/file size: not applicable.
- ffprobe/full decode/audio verification/frame inspection/frozen-shot checks: not run.
- Shorts: concepts not rendered.
- YouTube publishing: disabled; human approval required.

## Pipeline blocker
The previous production notes identify a workflow/assembler interface mismatch involving a cutaway-only invocation of the final assembly script and inconsistent timeline/audio/caption input paths. This run did not modify the shared renderer or claim that the mismatch is fixed. Before rendering, inspect the current workflow and runner implementation on this branch, align the stage interfaces, and run a minimal contract test without weakening the release gates.

## Next steps
1. Inspect the active Actions workflow and current renderer implementation; reproduce and capture the exact present-day failure.
2. Repair the workflow contract in a separate reviewed change.
3. Validate Kokoro English synthesis using `am_echo`; retain separate WAV and compressed MP3.
4. Acquire only the minimum relevant footage, sequentially, with per-clip license verification and manifest records.
5. Obtain human approval of every clip before assembly.
6. Build a real timeline, calculate moving-B-roll share by summed timeline durations, and require at least 70%.
7. Render at exactly 1280×720 H.264/AAC; measure actual runtime and fps.
8. Complete ffprobe, full decode, audio verification, representative-frame review, frozen/repeated-shot checks and human release approval.

No final deliverable is being represented as complete.


## Actions execution observed on 2026-12-14
- Documentary render workflow run: [49231577197](https://github.com/FRFR-FR/frameforge/actions/runs/49231577197).
- Package validator run: [49231577224](https://github.com/FRFR-FR/frameforge/actions/runs/49231577224).
- At the time of this report, the render job had checked out the branch and was still installing dependencies. Episode selection and all production stages were still pending.
- The active workflow requires each selected episode to contain both `render_episode.py` and `narration.md`; EP007 currently has neither because this is deliberately a pre-production package. It also invokes the episode-local script with `--cutaways-only`, while the shared assembly tool is a different script. Do not infer that this workflow has produced narration, footage or a video.
- The workflow's subsequent acquisition stage is not authorized by this package alone: no footage is approved, and clip acquisition must remain sequential and rights-verified. Keep the release gates intact.
