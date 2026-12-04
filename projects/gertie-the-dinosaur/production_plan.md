# Gertie the Dinosaur — FrameForge V2

## Hard constraints
- Main programme: exactly 10:00, 1280×720, 24 fps.
- One and only one custom background: the supplied end-screen background from 10:00 to 10:20.
- Main programme picture: original 1914 Gertie film only. No extra b-roll, title cards, captions, subtitles, text overlays, logos, stills, or unrelated images.
- Source audio muted. Qwen3-TTS only, Ryan speaker, approved emotion markers only.
- Like/subscribe CTA placed at approximately 02:00 in the voice track, naturally framed as a joke.
- End screen: one static border background, mostly empty; narration directs viewers to the existing Felix the Cat video.
- Reuse any original source interval no more than twice. Prefer unique, non-overlapping intervals.
- Do not crop the archival image aggressively; preserve the original frame with side bars.

## Source variants located
1. Wikimedia Commons full master: 17:42, 720×480, VP8 WebM, 439.49 MB. Public Domain Mark on file page. Primary source candidate.
2. Wikimedia Commons alternate: 13:51, 640×480, Theora OGV, 203.73 MB. Also marked public domain, but its file page says it came from a YouTube version, so provenance and completeness are weaker. Inspect for comparison only; do not mix into the edit unless its image track is verified to be an acceptable copy and the rights reviewer approves it.
3. TECHNÈS catalogue excerpts: public-domain 10-second clip at source 07:13–07:23 and public-domain 15-second clip at 11:15–11:30. These are catalogue excerpts from the same film and are not separate background footage; use them as reference points, not as repeated copies.

## Required inspection
- Download the Commons full master from the file page.
- Verify exact bytes and listed SHA-1 where feasible.
- Full-decode the complete file with FFmpeg.
- Extract one frame every two seconds over the complete runtime, create labelled contact sheets and inspect every sheet.
- Identify motion/action clusters, the live-action interlude, transitions, repeated animation loops, blank leader, damage/flicker and unsuitable or unclear frames.
- Build a timecoded clip ledger with source in/out, narration beat and why the footage is relevant.
- Keep the original film image as the sole source in the main ten minutes.

## Narration and edit structure
- Main narration uses emotion markers; the CTA has been moved to approximately the two-minute position.
- Main voice and end-screen voice use Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice, preset Ryan.
- Permitted styles: curious, reflective, urgent and neutral. Never use cinematic_excited or an alternate TTS engine.

| Programme time | Editorial beat | Picture rule |
|---|---|---|
| 0:00–0:08 | Gertie cold open: action, reaction, bow/dance | Four distinct reviewed moments; no title or greeting |
| 0:08–2:00 | Character, vaudeville, McCay | Gertie film only |
| 2:00–2:18 | Joke like/subscribe CTA | Keep footage moving underneath |
| 2:18–4:00 | Six months, 10,000 drawings, animation craft | Gertie film only |
| 4:00–5:25 | Museum bet and reveal | Use the film's own live-action/animation if visible |
| 5:25–6:50 | Tricks and personality | Use distinct actions and reactions |
| 6:50–7:55 | Live-action/animation interaction | Use original film footage |
| 7:55–8:50 | Historical correction and significance | Gertie film only |
| 8:50–9:40 | Preservation and influence | Gertie film only |
| 9:40–10:00 | Closing thought | One appropriate Gertie shot |
| 10:00–10:20 | One end screen | Supplied border background only |

## Current state
Inspection must complete and be visually reviewed before source intervals are approved. Do not call the MP4 final until the clip ledger, coverage calculation, audio, full decode and normal-speed review pass.
