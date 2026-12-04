# FrameForge V2 — Qwen3-TTS production integration

The active Blue Beetle panel-only production now uses the shared Qwen3-only narration engine at tools/frameforge_qwen3_tts.py and config/ff-v2-tts.json. Kokoro is not installed or accepted as a fallback in this production workflow.

## Voice identity

- Default speaker: Ryan (Qwen3 CustomVoice, English male preset)
- Alternate speaker: Aiden (English male preset)
- Model: Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice
- Language: English
- Keep one selected speaker throughout the narration. Emotional delivery is changed with Qwen3 instructions rather than swapping voices.

## Approved delivery styles

The narration supports curious/conversational, reflective/somber, urgent/intense and neutral/documentary delivery. Cinematic excited is excluded.

Use inline markers in narration.txt:
- [[emotion:curious]]
- [[emotion:reflective]]
- [[emotion:urgent]]
- [[emotion:neutral]]

A marker applies to following narration until another marker appears. Unmarked narration defaults to neutral/documentary. The generator records model, speaker, used styles and segment timecodes in narration-timing.json.

## Generate

The panel-only workflow runs:

    python projects/blue-beetle-documentary/generate_panel_narration.py --input projects/blue-beetle-documentary/narration.txt --choice projects/blue-beetle-documentary/voice-choice.json --out-dir build/blue-beetle-panel

The workflow installs Qwen3-TTS on a CPU runner, validates the Qwen3-only policy, and uploads the generated narration master and preview with the production pack.

## Runtime and quality

CPU inference may take time, and GitHub runner memory/time limits still apply. If Qwen3 fails to load or synthesize, narration generation must fail; it must not silently switch to another TTS backend.

These are synthetic Qwen3 voices and are not intended to imitate a named person or real-person recording.
