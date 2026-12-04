# FrameForge repository instructions

For all FrameForge V2 video/documentary work, read and obey [the footage-first editing rules](docs/FF_V2_FOOTAGE_FIRST_EDITING_RULES.md) before changing a project or starting a render.

Minimum mandatory gates:
- At least 90% of final runtime is relevant moving footage/full-motion scene work.
- Static cards, title slides, transition slides and frozen still layouts combined may not exceed 10% of runtime.
- The same source clip may appear no more than twice across the complete video.
- The first 8 seconds must be a high-energy, accurate cold open; no slow logo, generic greeting, monotone exposition or static opener.
- Rights/provenance review must pass for every external asset. Substantial copyrighted episode footage requires either documented permission/licensing or a documented, project-specific legal review confirming an applicable statutory exception for the actual edit and relevant jurisdictions. Never assume credit, ownership of a copy, criticism wording, or a target footage percentage grants blanket permission.
- If rights or footage coverage is insufficient, stop and mark the render BLOCKED. Do not quietly substitute static cards, generic filler, AI imagery or lookalike character art.
- Verify ratios from final timeline durations and audit source reuse, rather than estimating from shot counts.
- Do not call a render final until footage coverage, rights, hook and technical QA gates all pass.

Do not weaken these rules for convenience or to make an automated render pass. A technically successful export can still be editorially rejected.


## FrameForge V2 narration and TTS policy

- All new FrameForge V2 narration must use the shared Qwen3-only engine in config/ff-v2-tts.json and tools/frameforge_qwen3_tts.py.
- The production checkpoint is Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice. The default English narrator is the Qwen3 preset speaker Ryan; Aiden is the configured alternative.
- Never use Kokoro, eSpeak, F5-TTS, Orpheus or another speech backend for a new V2 production, and never silently fall back if Qwen3 is unavailable. Mark the narration step BLOCKED and report the dependency/runtime issue instead.
- Keep one selected preset speaker for the entire narration. Use inline markers such as [[emotion:curious]], [[emotion:reflective]], [[emotion:urgent]] and [[emotion:neutral]] to alter delivery without swapping narrator identity.
- The only enabled delivery profiles are curious/conversational, reflective/somber, urgent/intense and neutral/documentary. Cinematic excited is explicitly disabled; attempts to request it must fail validation.
- Unmarked narration defaults to neutral/documentary. Record the selected model, speaker and emotion timing in the narration manifest.
- Existing completed audio and archived project-specific legacy scripts are historical assets; do not regenerate them automatically. They are not valid TTS choices for new FrameForge V2 work.
