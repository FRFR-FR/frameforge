#!/usr/bin/env python3
"""Create Mein from FrameForge's archived 005.wav sample and narrate the full v5 script."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import soundfile as sf
import torch
from qwen_tts import Qwen3TTSModel

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "narration" / "not_born_a_villain_v5.txt"
OUT = ROOT / "mein-output"
REFERENCE_CANDIDATES = list((ROOT / "reference").rglob("005.wav"))
MODEL_NAME = "Qwen/Qwen3-TTS-12Hz-1.7B-Base"


def run(command: list[str]) -> None:
    subprocess.run(command, check=True)


def chunks_from_script(text: str, max_chars: int = 1050) -> list[str]:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    result: list[str] = []
    current = ""
    for line in lines:
        words = line.split()
        parts: list[str] = []
        part = ""
        for word in words:
            candidate = f"{part} {word}".strip()
            if len(candidate) > max_chars and part:
                parts.append(part)
                part = word
            else:
                part = candidate
        if part:
            parts.append(part)

        for piece in parts:
            candidate = f"{current} {piece}".strip()
            if current and len(candidate) > max_chars:
                result.append(current)
                current = piece
            else:
                current = candidate

    if current:
        result.append(current)
    return result


def main() -> None:
    if not REFERENCE_CANDIDATES:
        raise FileNotFoundError("Could not find the exact 005.wav file in the downloaded FrameForge workflow artifact.")
    if not SCRIPT.is_file():
        raise FileNotFoundError(f"Missing narration script: {SCRIPT}")

    reference = REFERENCE_CANDIDATES[0]
    OUT.mkdir(parents=True, exist_ok=True)
    reference_copy = OUT / "005.wav"
    reference_copy.write_bytes(reference.read_bytes())

    script_text = SCRIPT.read_text(encoding="utf-8").strip()
    word_count = len(script_text.split())
    if word_count < 1000:
        raise RuntimeError(f"Script appears incomplete: only {word_count} words.")
    chunks = chunks_from_script(script_text)
    print(
        f"Reference: {reference}; bytes={reference.stat().st_size}; "
        f"script={word_count} words; chunks={len(chunks)}",
        flush=True,
    )

    print("Loading Qwen3-TTS 1.7B Base on CPU.", flush=True)
    model = Qwen3TTSModel.from_pretrained(
        MODEL_NAME,
        device_map="cpu",
        dtype=torch.float32,
    )

    print("Building permanent Mein speaker embedding from 005.wav.", flush=True)
    voice_prompt = model.create_voice_clone_prompt(
        ref_audio=str(reference_copy),
        x_vector_only_mode=True,
    )
    if not voice_prompt:
        raise RuntimeError("Qwen3 did not return a speaker embedding.")
    profile_path = OUT / "Mein_qwen3_voice_profile.pt"
    torch.save(voice_prompt, profile_path)

    reference_hash = hashlib.sha256(reference_copy.read_bytes()).hexdigest()
    metadata = {
        "profile_name": "Mein",
        "engine": "Qwen3-TTS",
        "model": MODEL_NAME,
        "profile_file": "Mein_qwen3_voice_profile.pt",
        "reference_audio": "005.wav",
        "reference_audio_sha256": reference_hash,
        "reference_duration_seconds": round(sf.info(reference_copy).duration, 3),
        "reference_sample_rate_hz": sf.info(reference_copy).samplerate,
        "cloning_mode": "x_vector_only",
        "language": "English",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "reuse": "Load Mein_qwen3_voice_profile.pt with torch.load(..., map_location='cpu', weights_only=False), then pass the resulting voice_clone_prompt to Qwen3TTSModel.generate_voice_clone.",
        "source_workflow_run": 52745069524,
        "source_artifact": "blend-ten",
        "source_artifact_member": "ten/005.wav",
        "source_script": "narration/not_born_a_villain_v5.txt",
    }
    (OUT / "Mein_profile.json").write_text(
        json.dumps(metadata, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    (OUT / "README_Mein.txt").write_text(
        """MEIN — PERMANENT QWEN3-TTS VOICE PROFILE

Reference: 005.wav
Origin: FrameForge Actions artifact blend-ten, workflow run 52745069524, member ten/005.wav.
Model: Qwen/Qwen3-TTS-12Hz-1.7B-Base
Mode: x_vector_only reference-audio voice cloning
Language: English

Mein_qwen3_voice_profile.pt contains the reusable Qwen3 speaker embedding.
To reuse it:
  import torch
  from qwen_tts import Qwen3TTSModel
  prompt = torch.load("Mein_qwen3_voice_profile.pt", map_location="cpu", weights_only=False)
  model = Qwen3TTSModel.from_pretrained("Qwen/Qwen3-TTS-12Hz-1.7B-Base", device_map="cpu", dtype=torch.float32)
  wavs, sr = model.generate_voice_clone(text="Your narration", language="English", voice_clone_prompt=prompt)

The full v5 narration is generated below using this same fixed embedding for every chunk.
No emotion tags, speaker changes, music, or sound effects are applied.
""",
        encoding="utf-8",
    )

    audio_parts: list[np.ndarray] = []
    sample_rate: int | None = None
    silence: np.ndarray | None = None
    for index, chunk in enumerate(chunks, start=1):
        print(f"Generating Mein narration chunk {index}/{len(chunks)} ({len(chunk)} characters).", flush=True)
        torch.manual_seed(1234)
        wavs, sr = model.generate_voice_clone(
            text=chunk,
            language="English",
            voice_clone_prompt=voice_prompt,
            max_new_tokens=4096,
        )
        if not wavs:
            raise RuntimeError(f"Qwen3 returned no audio for chunk {index}.")
        audio = np.asarray(wavs[0], dtype=np.float32).reshape(-1)
        if audio.size < int(sr * 1.0) or not np.isfinite(audio).all():
            raise RuntimeError(f"Invalid or empty audio in chunk {index}.")
        if sample_rate is None:
            sample_rate = int(sr)
            silence = np.zeros(int(sample_rate * 0.16), dtype=np.float32)
        elif int(sr) != sample_rate:
            raise RuntimeError(f"Sample rate changed from {sample_rate} to {sr}.")
        audio_parts.append(audio)
        if index < len(chunks):
            audio_parts.append(silence)
        chunk_path = OUT / f"chunk_{index:02d}.wav"
        sf.write(chunk_path, audio, int(sr), subtype="PCM_16")

    assert sample_rate is not None
    complete = np.concatenate(audio_parts)
    duration = len(complete) / sample_rate
    if duration < 240:
        raise RuntimeError(f"Generated audio is unexpectedly short: {duration / 60:.2f} minutes.")

    wav_path = OUT / "Not_Born_A_Villain_v5_Mein.wav"
    mp3_path = OUT / "Not_Born_A_Villain_v5_Mein.mp3"
    sf.write(wav_path, complete, sample_rate, subtype="PCM_16")
    run([
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
        "-i", str(wav_path),
        "-af", "highpass=f=70,loudnorm=I=-16:TP=-1.5",
        "-ar", "48000", "-b:a", "192k", str(mp3_path),
    ])

    report = {
        **metadata,
        "narration": {
            "script_words": word_count,
            "chunks": len(chunks),
            "duration_seconds": round(duration, 3),
            "wav": wav_path.name,
            "wav_bytes": wav_path.stat().st_size,
            "mp3": mp3_path.name,
            "mp3_bytes": mp3_path.stat().st_size,
        },
    }
    (OUT / "Mein_profile.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(
        f"SUCCESS: Mein profile and complete v5 narration generated. "
        f"Duration {duration / 60:.2f} min; MP3 {mp3_path.stat().st_size} bytes.",
        flush=True,
    )


if __name__ == "__main__":
    main()
