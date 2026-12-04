#!/usr/bin/env python3
"""Generate five 20-second English male Qwen3-TTS VoiceDesign auditions."""
from __future__ import annotations
import json
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf
import torch
from qwen_tts import Qwen3TTSModel

MODEL_ID = "Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign"
TARGET_SECONDS = 20.0
TEXT = (
    "At first, nobody noticed the pattern. One strange discovery led to another, "
    "until the evidence pointed somewhere no one expected. And when the final "
    "piece finally fell into place, the entire story changed. What happened next "
    "would surprise everyone. But the truth was far more complicated than anyone "
    "could have imagined."
)

VOICES = [
    {
        "id": "01_cinematic_excited",
        "name": "Cinematic Baritone",
        "emotion": "Excited",
        "instruction": (
            "Create an original adult English-speaking male voice with a deep, "
            "warm cinematic baritone, natural chest resonance, subtle vocal texture "
            "and clear American pronunciation. Deliver this with genuine excitement "
            "and wonder, energetic pacing, expressive pitch movement and emphatic "
            "phrasing. Sound like an engaging documentary storyteller, not an announcer."
        ),
    },
    {
        "id": "02_curious_conversational",
        "name": "Curious Storyteller",
        "emotion": "Curious",
        "instruction": (
            "Create an original adult English-speaking male voice in a clear mid-range "
            "tenor, youthful but mature, warm and conversational, with natural American "
            "pronunciation. Sound genuinely curious and intrigued, using thoughtful "
            "pauses, rising intonation and a sense of discovery without overacting."
        ),
    },
    {
        "id": "03_reflective_somber",
        "name": "Reflective Low Baritone",
        "emotion": "Sad / Reflective",
        "instruction": (
            "Create an original adult English-speaking male voice with a mellow low "
            "baritone, gentle breathiness and a grounded, natural timbre. Deliver the "
            "words sadly and reflectively, with restrained emotion, slower pacing and "
            "soft emphasis. Keep it sincere rather than theatrical or melodramatic."
        ),
    },
    {
        "id": "04_urgent_intense",
        "name": "Urgent Raspy Midrange",
        "emotion": "Urgent / Intense",
        "instruction": (
            "Create an original adult English-speaking male voice with a firm mid-range "
            "baritone, a little natural rasp and crisp diction. Deliver this with urgency "
            "and mounting intensity, purposeful faster pacing and strong but controlled "
            "emphasis. Keep the voice intelligible and believable, never shouting."
        ),
    },
    {
        "id": "05_neutral_documentary",
        "name": "Calm Documentary Voice",
        "emotion": "Neutral / Monotone",
        "instruction": (
            "Create an original adult English-speaking male voice with a smooth, "
            "resonant mid-low baritone and precise neutral American pronunciation. "
            "Use a calm, measured, nearly monotone documentary delivery, steady rhythm, "
            "minimal pitch variation and restrained emphasis. Sound clear and credible."
        ),
    },
]


def run_ffmpeg(source: Path, destination: Path, duration: float, source_duration: float) -> None:
    # Slightly time-adjust only when needed, then pad/trim to exactly 20 seconds.
    atempo = source_duration / duration
    if not 0.75 <= atempo <= 1.35:
        raise RuntimeError(
            f"{source.name} generated {source_duration:.2f}s; outside safe "
            "time-adjustment range for a 20-second audition."
        )
    filt = (
        f"atempo={atempo:.6f},apad=pad_dur={duration:.3f},"
        f"atrim=duration={duration:.3f},"
        "loudnorm=I=-16:LRA=11:TP=-1.5"
    )
    subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(source),
         "-af", filt, "-ar", "24000", "-ac", "1", str(destination)],
        check=True,
    )


def main() -> None:
    out = Path("build/qwen3-voice-auditions")
    out.mkdir(parents=True, exist_ok=True)
    torch.set_num_threads(4)
    torch.set_grad_enabled(False)

    print(f"Loading {MODEL_ID} on CPU. This can take several minutes.", flush=True)
    model = Qwen3TTSModel.from_pretrained(
        MODEL_ID,
        device_map="cpu",
        dtype=torch.float32,
    )

    manifest = {
        "model": MODEL_ID,
        "language": "English",
        "target_duration_seconds": TARGET_SECONDS,
        "same_script_for_comparison": TEXT,
        "voices": [],
    }

    for index, voice in enumerate(VOICES, start=1):
        print(
            f"Generating {index}/{len(VOICES)}: {voice['name']} "
            f"({voice['emotion']})",
            flush=True,
        )
        wavs, sample_rate = model.generate_voice_design(
            text=TEXT,
            language="English",
            instruct=voice["instruction"],
        )
        if not wavs:
            raise RuntimeError(f"Qwen returned no audio for {voice['id']}")
        audio = np.asarray(wavs[0], dtype=np.float32).reshape(-1)
        if not audio.size or not np.isfinite(audio).all():
            raise RuntimeError(f"Invalid audio generated for {voice['id']}")

        raw = out / f"{voice['id']}-raw.wav"
        wav_path = out / f"{voice['id']}-20s.wav"
        mp3_path = out / f"{voice['id']}-20s.mp3"
        sf.write(raw, audio, int(sample_rate), subtype="PCM_16")
        source_duration = len(audio) / int(sample_rate)
        run_ffmpeg(raw, wav_path, TARGET_SECONDS, source_duration)
        run_ffmpeg(raw, mp3_path, TARGET_SECONDS, source_duration)
        raw.unlink(missing_ok=True)

        manifest["voices"].append({
            "id": voice["id"],
            "name": voice["name"],
            "emotion": voice["emotion"],
            "instruction": voice["instruction"],
            "source_duration_seconds": round(source_duration, 3),
            "delivered_duration_seconds": TARGET_SECONDS,
            "sample_rate_hz": 24000,
            "files": [wav_path.name, mp3_path.name],
        })
        print(f"Completed {voice['name']}: {mp3_path}", flush=True)

    (out / "voice-auditions.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )
    (out / "README.txt").write_text(
        "FRAMEFORGE V2 — QWEN3-TTS VOICE AUDITIONS\n\n"
        "Five original synthetic English male voice designs. Each clip uses the "
        "same script and is delivered as a 20-second MP3 and WAV for comparison.\n"
        "These are generated voice designs, not recordings of real people.\n\n"
        + "\n".join(
            f"{v['name']} — {v['emotion']} — {v['id']}-20s.mp3"
            for v in VOICES
        ) + "\n",
        encoding="utf-8",
    )
    print("All five Qwen3-TTS voice auditions completed.", flush=True)


if __name__ == "__main__":
    main()

# Workflow trigger revision: run the five-voice audition after workflow activation.
