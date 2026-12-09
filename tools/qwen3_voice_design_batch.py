#!/usr/bin/env python3
"""Render FrameForge documentary narration with Qwen3 VoiceDesign, Calm Documentary."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

import numpy as np
import soundfile as sf
import torch
from qwen_tts import Qwen3TTSModel

ROOT = Path(__file__).resolve().parents[1]
MODEL_ID = "Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign"
VOICE_INSTRUCTION = (
    "Create an original adult English-speaking male voice with a smooth, "
    "resonant mid-low baritone and precise neutral American pronunciation. "
    "Use a calm, measured, nearly monotone documentary delivery, steady "
    "rhythm, minimal pitch variation and restrained emphasis. Sound clear "
    "and credible."
)
MARKER_RE = re.compile(r"\[\[\s*emotion\s*:\s*[a-z0-9_-]+\s*\]\]", re.IGNORECASE)
HEADING_RE = re.compile(r"^\s*#{1,6}\s+")
SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")

SOURCES = {
    "the-clock": ROOT / "projects/the-clock-documentary/narration.txt",
    "amazing-man": ROOT / "projects/amazing-man-documentary/narration.txt",
}


def extract_spoken_text(path: Path) -> str:
    """Remove only markdown headings and editorial emotion tags; retain narration wording."""
    if not path.is_file():
        raise FileNotFoundError(f"Required narration script not found: {path}")
    lines: list[str] = []
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = MARKER_RE.sub("", raw_line).strip()
        if not line or HEADING_RE.match(line):
            continue
        lines.append(line)
    spoken = " ".join(lines)
    spoken = re.sub(r"\s+", " ", spoken).strip()
    if len(spoken) < 1000:
        raise RuntimeError(f"Extracted narration is unexpectedly short ({len(spoken)} chars): {path}")
    return spoken


def chunk_text(text: str, max_characters: int = 380) -> list[str]:
    """Split at sentence and word boundaries without dropping any words."""
    sentences = [part.strip() for part in SENTENCE_RE.split(text) if part.strip()]
    chunks: list[str] = []
    current = ""
    for sentence in sentences:
        for word in sentence.split():
            candidate = f"{current} {word}".strip()
            if current and len(candidate) > max_characters:
                chunks.append(current)
                current = word
            else:
                current = candidate
    if current:
        chunks.append(current)
    if " ".join(chunks) != text:
        raise RuntimeError("Chunking validation failed: narration text was changed or dropped.")
    return chunks


def probe(path: Path) -> dict[str, Any]:
    raw = subprocess.check_output(
        [
            "ffprobe", "-v", "error", "-show_entries", "format=duration,size",
            "-of", "json", str(path),
        ],
        text=True,
    )
    data = json.loads(raw)["format"]
    return {
        "duration_seconds": round(float(data["duration"]), 3),
        "size_bytes": int(data.get("size", 0)),
    }


def render_one(model: Any, key: str, source: Path, build_dir: Path, public_dir: Path) -> dict[str, Any]:
    text = extract_spoken_text(source)
    chunks = chunk_text(text)
    print(f"{key}: {len(text)} spoken characters across {len(chunks)} chunks.", flush=True)

    parts: list[np.ndarray] = []
    sample_rate: int | None = None
    chunk_report: list[dict[str, Any]] = []
    for index, chunk in enumerate(chunks, start=1):
        print(f"{key}: generating chunk {index}/{len(chunks)} ({len(chunk)} chars).", flush=True)
        wavs, returned_rate = model.generate_voice_design(
            text=chunk,
            language="English",
            instruct=VOICE_INSTRUCTION,
        )
        if not wavs:
            raise RuntimeError(f"Qwen3 returned no audio for {key}, chunk {index}.")
        audio = wavs[0]
        if hasattr(audio, "detach"):
            audio = audio.detach().cpu().numpy()
        audio = np.asarray(audio, dtype=np.float32).reshape(-1)
        if not audio.size or not np.isfinite(audio).all():
            raise RuntimeError(f"Qwen3 returned invalid audio for {key}, chunk {index}.")
        if sample_rate is None:
            sample_rate = int(returned_rate)
        elif sample_rate != int(returned_rate):
            raise RuntimeError("Qwen3 changed sample rate between chunks.")
        if parts:
            parts.append(np.zeros(int(sample_rate * 0.12), dtype=np.float32))
        start = sum(len(part) for part in parts) / sample_rate
        parts.append(audio)
        chunk_report.append({
            "chunk": index,
            "characters": len(chunk),
            "duration_seconds": round(len(audio) / sample_rate, 3),
            "start_seconds": round(start, 3),
        })

    if not parts or sample_rate is None:
        raise RuntimeError(f"No audio was generated for {key}.")
    combined = np.concatenate(parts)
    if combined.size < sample_rate * 20:
        raise RuntimeError(f"Generated audio is implausibly short for {key}.")
    peak = float(np.max(np.abs(combined)))
    if peak <= 1e-5:
        raise RuntimeError(f"Generated audio is silent for {key}.")

    raw_wav = build_dir / f"{key}-raw.wav"
    final_wav = build_dir / f"{key}-qwen3-neutral-documentary.wav"
    final_mp3 = build_dir / f"{key}-qwen3-neutral-documentary.mp3"
    sf.write(raw_wav, combined, sample_rate, subtype="PCM_16")

    common = [
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
        "-i", str(raw_wav),
        "-af", "loudnorm=I=-16:TP=-1.5:LRA=11",
        "-ar", "24000", "-ac", "1",
    ]
    subprocess.run(common + ["-c:a", "pcm_s16le", str(final_wav)], check=True)
    subprocess.run(common + ["-c:a", "libmp3lame", "-b:a", "192k", str(final_mp3)], check=True)

    wav_meta = probe(final_wav)
    mp3_meta = probe(final_mp3)
    for label, meta, path in (("WAV", wav_meta, final_wav), ("MP3", mp3_meta, final_mp3)):
        if not path.is_file() or meta["size_bytes"] < 10000 or meta["duration_seconds"] < 20:
            raise RuntimeError(f"{key} {label} verification failed: {meta}")

    public_mp3 = public_dir / final_mp3.name
    shutil.copy2(final_mp3, public_mp3)
    return {
        "status": "verified",
        "source_script": str(source.relative_to(ROOT)),
        "spoken_characters": len(text),
        "chunks": len(chunks),
        "model_generated_duration_seconds": round(len(combined) / sample_rate, 3),
        "sample_rate_hz": int(sample_rate),
        "channels": 1,
        "voice_design_instruction": VOICE_INSTRUCTION,
        "outputs": {
            "wav": {"file": final_wav.name, **wav_meta},
            "mp3": {"file": final_mp3.name, **mp3_meta},
            "public_mp3_path": str(public_mp3.relative_to(ROOT)),
        },
        "chunk_report": chunk_report,
    }


def main() -> int:
    build_dir = ROOT / "build/clock-amazing-man-qwen3-neutral-documentary"
    public_dir = ROOT / "audio_outputs/clock-amazing-man-qwen3-neutral-documentary"
    build_dir.mkdir(parents=True, exist_ok=True)
    public_dir.mkdir(parents=True, exist_ok=True)

    torch.set_num_threads(4)
    torch.set_grad_enabled(False)
    print(f"Loading {MODEL_ID} on CPU.", flush=True)
    model = Qwen3TTSModel.from_pretrained(
        MODEL_ID,
        device_map="cpu",
        dtype=torch.float32,
    )

    report: dict[str, Any] = {
        "status": "verified",
        "model_id": MODEL_ID,
        "model_mode": "VoiceDesign",
        "voice_profile": "Calm Documentary — Neutral American Male Baritone",
        "language": "English",
        "normalization": "EBU R128 loudnorm, -16 LUFS target, -1.5 dBTP",
        "mp3_bitrate": "192 kbps",
        "narrations": {},
    }
    for key, source in SOURCES.items():
        report["narrations"][key] = render_one(model, key, source, build_dir, public_dir)

    report_path = build_dir / "delivery-report.json"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    shutil.copy2(report_path, public_dir / "delivery-report.json")
    print(json.dumps(report, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
