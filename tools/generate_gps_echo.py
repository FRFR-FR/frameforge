#!/usr/bin/env python3
"""Generate a full-length GPS narration with Kokoro's am_echo voice."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf
from kokoro import KPipeline

SAMPLE_RATE = 24_000
PAUSE_SECONDS = 0.16


def as_numpy(audio) -> np.ndarray:
    if hasattr(audio, "detach"):
        audio = audio.detach().cpu().numpy()
    result = np.asarray(audio, dtype=np.float32).reshape(-1)
    if result.size == 0:
        raise RuntimeError("Kokoro returned an empty audio chunk.")
    return result


def probe_duration(path: Path) -> float:
    result = subprocess.run(
        [
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(path),
        ],
        check=True, capture_output=True, text=True,
    )
    return float(result.stdout.strip())


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args()

    if not args.input.is_file():
        raise FileNotFoundError(args.input)
    text = args.input.read_text(encoding="utf-8").strip()
    if not text:
        raise ValueError("The narration file is empty.")

    # Keep the supplied wording intact while giving sentence boundaries
    # natural breathing room in the generated narration.
    sentences = [part.strip() for part in re.split(r"(?<=[.!?])\\s+", text) if part.strip()]
    if not sentences:
        raise ValueError("No speakable sentences were found.")

    args.out_dir.mkdir(parents=True, exist_ok=True)
    pipeline = KPipeline(lang_code="a")
    pieces: list[np.ndarray] = []
    pause = np.zeros(int(SAMPLE_RATE * PAUSE_SECONDS), dtype=np.float32)

    for index, sentence in enumerate(sentences):
        sentence_chunks: list[np.ndarray] = []
        for _graphemes, _phonemes, audio in pipeline(
            sentence, voice="am_echo", speed=1.0, split_pattern=r"\\n+"
        ):
            if audio is not None:
                sentence_chunks.append(as_numpy(audio))
        if not sentence_chunks:
            raise RuntimeError(f"Kokoro produced no speech for sentence {index + 1}.")
        pieces.append(np.concatenate(sentence_chunks))
        if index < len(sentences) - 1:
            pieces.append(pause)

    master = np.concatenate(pieces)
    peak = float(np.max(np.abs(master))) if master.size else 0.0
    if peak <= 0.0:
        raise RuntimeError("Generated narration is silent.")
    master *= min(1.0, 0.90 / peak)

    temp_wav = args.out_dir / "gps_narration_temp_24k_mono.wav"
    wav_path = args.out_dir / "Gps_Narration_Echo.wav"
    mp3_path = args.out_dir / "Gps_Narration_Echo.mp3"
    sf.write(temp_wav, master, SAMPLE_RATE, subtype="PCM_16")

    subprocess.run(
        [
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
            "-i", str(temp_wav), "-af", "aresample=48000",
            "-ac", "2", "-c:a", "pcm_s16le", str(wav_path),
        ],
        check=True,
    )
    subprocess.run(
        [
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
            "-i", str(wav_path), "-c:a", "libmp3lame", "-b:a", "192k",
            "-ar", "48000", "-ac", "2", str(mp3_path),
        ],
        check=True,
    )
    temp_wav.unlink(missing_ok=True)

    duration = probe_duration(wav_path)
    mp3_duration = probe_duration(mp3_path)
    if abs(duration - mp3_duration) > 0.15:
        raise RuntimeError(f"WAV/MP3 duration mismatch: {duration:.3f}s vs {mp3_duration:.3f}s")
    if wav_path.stat().st_size < 100_000 or mp3_path.stat().st_size < 20_000:
        raise RuntimeError("Generated audio file is unexpectedly small.")

    metadata = {
        "project": "FrameForge",
        "title": "GPS Narration",
        "voice_engine": "Kokoro",
        "voice_id": "am_echo",
        "voice_name": "Echo",
        "language": "American English",
        "source_file": args.input.name,
        "source_sha256": hashlib.sha256(args.input.read_bytes()).hexdigest(),
        "spoken_word_count": len(re.findall(r"\\b[\\w’'-]+\\b", text)),
        "sentence_count": len(sentences),
        "duration_seconds": round(duration, 3),
        "sample_rate_hz": 48_000,
        "channels": 2,
        "mp3_bitrate": "192 kbps",
        "narration_only": True,
        "audio_files": {
            "wav": wav_path.name,
            "mp3": mp3_path.name,
        },
    }
    (args.out_dir / "metadata.json").write_text(
        json.dumps(metadata, indent=2), encoding="utf-8"
    )
    print(json.dumps(metadata, indent=2))
    print(f"MP3 bytes: {mp3_path.stat().st_size}")
    print(f"WAV bytes: {wav_path.stat().st_size}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
