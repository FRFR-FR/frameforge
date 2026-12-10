#!/usr/bin/env python3
"""Generate the Theranos documentary narration with one Qwen3 VoiceDesign voice."""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path
from typing import Any

import numpy as np
import soundfile as sf
import torch
from qwen_tts import Qwen3TTSModel

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "projects/theranos-documentary/narration.txt"
CONFIG_PATH = ROOT / "projects/theranos-documentary/voice-design.json"
BUILD = ROOT / "build/theranos-documentary"
MODEL_ID = "Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign"
MARKER_RE = re.compile(r"\[\[\s*emotion\s*:", re.I)
SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")


def load_config() -> dict[str, Any]:
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    if config.get("engine") != "qwen3" or config.get("model_id") != MODEL_ID:
        raise RuntimeError("Only Qwen3-TTS 1.7B VoiceDesign is allowed for this job.")
    if config.get("delivery") != "neutral_documentary_only":
        raise RuntimeError("This project must use neutral documentary delivery only.")
    if config.get("emotion_markers") != "ignored_and_not_permitted":
        raise RuntimeError("Emotion markers must not alter this narration.")
    if not config.get("voice_design_instruction"):
        raise RuntimeError("Missing fixed VoiceDesign instruction.")
    return config


def extract_text() -> str:
    if not SOURCE.is_file():
        raise FileNotFoundError(f"Narration file missing: {SOURCE}")
    text = re.sub(r"\s+", " ", SOURCE.read_text(encoding="utf-8")).strip()
    if len(text) < 3000:
        raise RuntimeError(f"Narration unexpectedly short: {len(text)} characters.")
    if MARKER_RE.search(text):
        raise RuntimeError("Emotion markers are not allowed in the neutral-only narration.")
    return text


def chunk_text(text: str, max_chars: int) -> list[str]:
    chunks: list[str] = []
    current = ""
    for sentence in (part.strip() for part in SENTENCE_RE.split(text) if part.strip()):
        for word in sentence.split():
            candidate = f"{current} {word}".strip()
            if current and len(candidate) > max_chars:
                chunks.append(current)
                current = word
            else:
                current = candidate
    if current:
        chunks.append(current)
    if " ".join(chunks) != text:
        raise RuntimeError("Chunking altered or dropped narration text.")
    return chunks


def probe(path: Path) -> dict[str, Any]:
    raw = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries",
        "format=duration,size,bit_rate,format_name:stream=codec_name,sample_rate,channels,bit_rate",
        "-of", "json", str(path)
    ], text=True)
    data = json.loads(raw)
    fmt = data["format"]
    stream = data["streams"][0]
    return {
        "duration_seconds": round(float(fmt["duration"]), 3),
        "size_bytes": int(fmt.get("size", 0)),
        "container": fmt.get("format_name"),
        "codec": stream.get("codec_name"),
        "sample_rate_hz": int(stream.get("sample_rate", 0)),
        "channels": int(stream.get("channels", 0)),
        "stream_bitrate_bps": int(stream.get("bit_rate", fmt.get("bit_rate", 0))),
        "container_bitrate_bps": int(fmt.get("bit_rate", 0)),
    }


def main() -> int:
    config = load_config()
    spoken = extract_text()
    chunks = chunk_text(spoken, int(config["chunk_characters"]))
    BUILD.mkdir(parents=True, exist_ok=True)
    torch.set_num_threads(4)
    torch.set_grad_enabled(False)

    print(f"Loading {MODEL_ID} on CPU.", flush=True)
    model = Qwen3TTSModel.from_pretrained(
        MODEL_ID, device_map="cpu", dtype=torch.float32
    )

    parts: list[np.ndarray] = []
    chunk_report: list[dict[str, Any]] = []
    sample_rate: int | None = None
    silence_seconds = float(config["inter_chunk_silence_seconds"])

    for index, chunk in enumerate(chunks, start=1):
        print(f"Neutral narration chunk {index}/{len(chunks)}: {len(chunk)} characters.", flush=True)
        wavs, returned_rate = model.generate_voice_design(
            text=chunk,
            language=config["language"],
            instruct=config["voice_design_instruction"],
        )
        if not wavs:
            raise RuntimeError(f"Qwen3 generated no audio for chunk {index}.")
        audio = wavs[0]
        if hasattr(audio, "detach"):
            audio = audio.detach().cpu().numpy()
        audio = np.asarray(audio, dtype=np.float32).reshape(-1)
        if audio.size == 0 or not np.isfinite(audio).all():
            raise RuntimeError(f"Qwen3 audio is invalid in chunk {index}.")
        if sample_rate is None:
            sample_rate = int(returned_rate)
        elif sample_rate != int(returned_rate):
            raise RuntimeError("Qwen3 sample rate changed during narration.")
        if parts:
            parts.append(np.zeros(round(sample_rate * silence_seconds), dtype=np.float32))
        start = sum(len(part) for part in parts) / sample_rate
        parts.append(audio)
        chunk_report.append({
            "chunk": index,
            "characters": len(chunk),
            "start_seconds": round(start, 3),
            "duration_seconds": round(len(audio) / sample_rate, 3),
        })

    if sample_rate is None or not parts:
        raise RuntimeError("No narration audio was generated.")
    audio = np.concatenate(parts)
    peak = float(np.max(np.abs(audio)))
    if peak <= 1e-5:
        raise RuntimeError("Generated narration is silent.")

    raw_wav = BUILD / "theranos-narration-qwen3-raw-24k.wav"
    mp3 = BUILD / "theranos-narration-neutral-documentary-320k.mp3"
    sf.write(raw_wav, audio, sample_rate, subtype="PCM_16")

    subprocess.run([
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
        "-i", str(raw_wav),
        "-af", "loudnorm=I=-16:TP=-1.5:LRA=11",
        "-ar", str(config["output"]["sample_rate_hz"]),
        "-ac", "1",
        "-c:a", "libmp3lame",
        "-b:a", f'{int(config["output"]["bitrate_kbps"])}k',
        "-write_xing", "1",
        str(mp3),
    ], check=True)

    meta = probe(mp3)
    if meta["codec"] != "mp3" or meta["size_bytes"] < 100000:
        raise RuntimeError(f"MP3 output failed basic validation: {meta}")
    if meta["stream_bitrate_bps"] < 300000:
        raise RuntimeError(f"MP3 bitrate is below the requested ~300 kbps: {meta}")
    if meta["sample_rate_hz"] != config["output"]["sample_rate_hz"]:
        raise RuntimeError(f"Unexpected MP3 sample rate: {meta}")

    report = {
        "status": "verified",
        "project": "The Rise and Fall of Theranos",
        "source_script": str(SOURCE.relative_to(ROOT)),
        "spoken_words": len(spoken.split()),
        "spoken_characters": len(spoken),
        "chunks": len(chunks),
        "model_generated_duration_seconds": round(len(audio) / sample_rate, 3),
        "model_id": MODEL_ID,
        "model_mode": "VoiceDesign",
        "voice_profile": config["voice_profile"],
        "voice_design_instruction": config["voice_design_instruction"],
        "delivery": "neutral documentary only; all scene-level voice/emotion instructions ignored",
        "normalization": config["normalization"],
        "requested_output": config["output"],
        "output": {"file": mp3.name, **meta},
        "raw_wav": {"file": raw_wav.name, "sample_rate_hz": sample_rate},
        "chunk_report": chunk_report,
    }
    report_path = BUILD / "delivery-report.json"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
