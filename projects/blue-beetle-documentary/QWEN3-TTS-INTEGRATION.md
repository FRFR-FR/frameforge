# FrameForge V2 — Qwen3-TTS Voice Auditions

This audition workflow uses the official Qwen3-TTS 1.7B VoiceDesign checkpoint to create five original synthetic English male voice profiles with distinct delivery styles.

## Auditions
1. Cinematic Baritone — excited
2. Curious Storyteller — curious
3. Reflective Low Baritone — sad / reflective
4. Urgent Raspy Midrange — urgent / intense
5. Calm Documentary Voice — neutral / nearly monotone

Each uses the same script and is normalized to a 20-second clip. The workflow uploads both WAV and MP3 files as a GitHub Actions artifact.

## Run
Use the GitHub Actions workflow named **FrameForge V2 — Qwen3-TTS Male Voice Auditions**. It can run automatically when this workflow or its generator changes, or manually with workflow_dispatch.

## Compute note
The job runs on a standard CPU-only GitHub-hosted runner. The 1.7B VoiceDesign model may take a long time to download and synthesize, and the run can fail if memory or execution-time limits are reached. The workflow does not require a paid TTS API or GPU service.

## Voice ethics
These are original generated voice designs, not imitations of named people or real-person recordings.
