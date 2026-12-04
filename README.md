## Imported VFX-first workflow

Production VFX now prioritises externally authored assets with a verified free-use licence. The workflow imports the source footage at render time, records the creator and licence, and keeps the downloaded media outside the Git repository. It does not replace a requested professional VFX element with a hand-drawn Canvas imitation.

See [the imported VFX-first policy](docs/FF_V2_IMPORTED_VFX_POLICY.md), [the external VFX source manifest](assets/external-vfx-manifest.json), and the [FrameForge V2 Imported VFX Portrait Test workflow](.github/workflows/ff-v2-vfx-demo.yml).

For portrait effects, the production pipeline creates a genuine transparent subject cut-out first. Subject-only colour grading is applied to that alpha layer, while the original photograph remains a separate, ungraded background layer. The delivery artifact includes the transparent cut-out and credits/licence information.


## Footage-first V2 production standard

All V2 documentaries and video essays must follow the [FrameForge V2 Footage-First Editing Rules](docs/FF_V2_FOOTAGE_FIRST_EDITING_RULES.md) and repository [AGENTS.md](AGENTS.md). The standard requires at least 90% relevant moving footage, no more than 10% static cards/slides, a high-impact first-eight-second hook, no more than two uses of any source clip, and a completed rights/provenance review before a final render.


## Qwen3-only narration

All new FrameForge V2 narration uses the shared Qwen3-TTS engine, the approved emotion profiles, and a single consistent narrator identity. See [the Qwen3-only narration standard](docs/FF_V2_QWEN3_TTS.md).
