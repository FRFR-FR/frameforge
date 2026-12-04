# FrameForge V2 — Qwen3-only narration

## Production rule

FrameForge V2 uses Qwen3-TTS as its only narration synthesis backend. The default production checkpoint is Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice. There is no Kokoro/eSpeak/F5-TTS/Orpheus fallback: when Qwen3 cannot load or synthesize, stop the narration job and report it as blocked.

The default English narrator is Ryan. Aiden is the configured alternate English preset. Keep the same selected speaker across every segment of a narration; change emotion through Qwen3 instruction control rather than changing the speaker.

## Enabled delivery profiles

The four approved profiles correspond to the non-excluded voice auditions:

| Marker | Delivery | Direction |
|---|---|---|
| [[emotion:curious]] | Curious / conversational | Interested, inquisitive, thoughtful pauses and rising intonation at discoveries |
| [[emotion:reflective]] | Reflective / somber | Measured, restrained, emotionally sincere |
| [[emotion:urgent]] | Urgent / intense | Brisk, focused, controlled intensity; never shout |
| [[emotion:neutral]] | Neutral / documentary | Calm, clear, steady and credible |

The marker stays active until another emotion marker appears. Unmarked narration uses neutral_documentary. Long segments are split at sentence/word boundaries and synthesized as separate pieces with the same preset speaker. The cinematic-excited profile is deliberately excluded and rejected by validation.

## Usage

Install qwen-tts, soundfile and numpy, then run:

    python tools/frameforge_qwen3_tts.py --input projects/example/narration.txt --output build/example/narration-24k.wav

Optional arguments are --speaker Ryan or Aiden and --default-emotion neutral_documentary, curious_conversational, reflective_somber or urgent_intense.

Inside a narration file:

    The opening establishes the facts in a steady voice.
    [[emotion:curious]]
    But one detail raises a much bigger question.
    [[emotion:urgent]]
    Then the evidence changes everything.
    [[emotion:reflective]]
    And the consequences lasted long after the event.

The generator writes a WAV file and a JSON sidecar containing the model, speaker, emotion selections and segment timings. Project-specific renderers may mux or resample the WAV afterward.

## Model voice availability

The official Qwen3-TTS CustomVoice release documents nine preset speakers. Ryan and Aiden are its two native English male presets; the other presets are associated with Chinese, Japanese and Korean native-language timbres. The same model supports natural-language style instructions. Its separate VoiceDesign checkpoint can design new timbres from written descriptions, while the Base checkpoint supports voice cloning. See the official Qwen3-TTS model README: https://github.com/QwenLM/Qwen3-TTS#readme

## Runtime notes

Qwen3-TTS is open-source model software, not a guarantee of instant or zero-cost inference. The current standard GitHub Actions workflow uses CPU inference; model download, memory and runner limits can affect duration or success. Do not describe a narration as completed until the output file and sidecar have been checked.
