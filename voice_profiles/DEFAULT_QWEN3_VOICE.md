# Canonical Qwen3 narration voice

Use the **Blend ten, 005** voice as the only default speaker profile for Qwen3 narrations.

- Canonical Qwen3 speaker embedding: [blended_voice.pt](https://github.com/FRFR-FR/frameforge/releases/download/blend-samples-1/blended_voice.pt)
- Permanent release: [blend-samples-1](https://github.com/FRFR-FR/frameforge/releases/tag/blend-samples-1)
- Reference audio: workflow run [52745069524](https://github.com/FRFR-FR/frameforge/actions/runs/52745069524), artifact `blend-ten`, file `ten/005.wav`
- The same embedding was used for every section of that full blend narration.
- The selected blend was 0.5 (50% new recording, 50% previous speaker embedding).
- Profile SHA-256 (verified against the retrieved workflow artifact): `010be1f419c1abc049a861b3ef8bf38843c33c4918620ca5d01deb546a7874f3`

## Required generation behaviour

Load this exact `blended_voice.pt` file for every narration. Do not recompute, replace, remix, or substitute the embedding. Do not add emotional tags, style tags, or emotion-changing instructions. Keep the same Qwen3-TTS 1.7B Base voice reference throughout the narration.

This profile is a reusable speaker embedding (x-vector-only); the original recordings and transcript are not included in the profile.
