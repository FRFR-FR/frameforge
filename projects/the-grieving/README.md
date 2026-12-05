# The Grieving — FrameForge V2 documentary

**Working title:** The Gumball Episode That Never Existed  
**Format:** 10:00 main programme + 0:20 end screen (10:20 total)  
**Export:** 1280×720, 24 fps, H.264 MP4  
**Narration:** Qwen3 only; one consistent male English voice identity from the repository's configured Qwen3 VoiceDesign profile; purposeful emotion markers  
**Status:** Project scaffold created; media review and clip selection are still required before a render can pass.

## Locked editorial rules

- No opening title card. Start immediately on approved moving footage and narration.
- No custom cards, chapter cards, captions, subtitles or title overlays during the 10:00 programme.
- Main visuals come from the permissioned fan-made video listed in `clip_manifest.json`.
- Official Gumball footage is limited to very short, directly relevant character/comparison excerpts. Each excerpt must have a genuine commentary purpose and its own rights review.
- Only manually reviewed, non-graphic, safe excerpts may enter the edit. The documentary covers the creepypasta's history, online spread, fan production and the official parody reference; it does not recreate or describe harmful scenes.
- Original source audio is muted. Narration and separately licensed sound design are mixed in.
- No source excerpt may be used more than twice.
- The main programme is exactly 10:00. A single, mostly blank custom end screen follows for 0:20.
- The end screen uses a blurred frame from an approved fan-video excerpt, leaves two clear areas for YouTube end-screen recommendations, and contains no extra title or promotional copy.

## Source video

The original upload is retained as a research reference only; it is not downloaded by the render workflow:

https://www.youtube.com/watch?v=N27qNyE42PU

The upload is titled **The Amazing World of Gumball The Grieving [LOST EPISODE]** by Super Mario Logan Archive. Its description identifies it as fan-made. The user reports having received permission from the uploader. Keep the permission message for the final publication records.

## Workflow

Open **Actions → FrameForge V2 — The Grieving Documentary → Run workflow**.

- `validate`: checks narration, project settings and clip manifest.
- `narration`: generates the main and end-screen voice tracks with the configured Qwen3 voice.
- `render`: downloads the specified fan-made source, verifies the manually approved clip manifest, assembles the 10:00 programme and the single 0:20 end screen, then runs technical QA.

The original upload is retained as a reference only. The render workflow requires a creator-provided safe-only cut URL; it will not download the uncut original. The initial clip manifest is intentionally empty. A render will stop until the safe-only cut has been reviewed and approved source time ranges have been added.

## Files

- `narration_qwen3.txt` — main narration with deliberate emotion markers.
- `end_screen_narration_qwen3.txt` — separate CTA narration after 10:00.
- `shotlist.json` — planned chapter timing and visual rules.
- `clip_manifest.json` — allowlist for manually reviewed footage.
- `PROJECT_BRIEF.md` — creative and technical brief.
- `SOURCES_AND_RIGHTS.md` — source facts and rights notes.
- `render_documentary.py` — footage-first assembler and pre-render gate.
