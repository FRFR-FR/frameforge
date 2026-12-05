#!/usr/bin/env python3
"""Project-pinned Qwen3 CustomVoice narrator for the approved Ryan speaker."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = Path(__file__).with_name("qwen3-ryan-customvoice.json")
MARKER_RE = re.compile(r"\[\[\s*emotion\s*:\s*([a-z0-9_-]+)\s*\]\]", re.IGNORECASE)
SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")


@dataclass(frozen=True)
class EmotionSegment:
    emotion: str
    text: str


def load_config() -> dict[str, Any]:
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    if config.get("engine") != "qwen3" or config.get("model_id") != "Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice":
        raise ValueError("The comic documentaries are pinned to Qwen3 1.7B CustomVoice.")
    if config.get("default_speaker") != "Ryan" or config.get("allowed_speakers") != ["Ryan"]:
        raise ValueError("The comic documentaries must use the approved Qwen3 Ryan voice.")
    allowed = set(config.get("allowed_emotions", []))
    if allowed != set(config.get("emotion_instructions", {})):
        raise ValueError("Allowed Qwen3 emotions and instructions do not match.")
    blocked = {str(item).casefold() for item in config.get("blocked_emotions", [])}
    if "cinematic_excited" in allowed or "excited" in allowed:
        raise ValueError("A prohibited excited delivery cannot be enabled.")
    if "cinematic_excited" not in blocked:
        raise ValueError("Cinematic-excited delivery must remain explicitly blocked.")
    return config


def split_emotion_segments(text: str, config: dict[str, Any]) -> list[EmotionSegment]:
    active = config["default_emotion"]
    segments: list[EmotionSegment] = []
    cursor = 0
    for match in MARKER_RE.finditer(text):
        before = text[cursor:match.start()].strip()
        if before:
            segments.append(EmotionSegment(active, before))
        raw = match.group(1).strip().casefold()
        key = re.sub(r"[^a-z0-9]+", "_", raw).strip("_")
        if key in {x.casefold() for x in config.get("blocked_emotions", [])} or key == "cinematic_excited":
            raise ValueError("The cinematic-excited delivery is disabled.")
        active = config.get("emotion_aliases", {}).get(key, key)
        if active not in config["allowed_emotions"]:
            raise ValueError(f"Unsupported emotion marker: {raw}")
        cursor = match.end()
    tail = text[cursor:].strip()
    if tail:
        segments.append(EmotionSegment(active, tail))
    if not segments:
        raise ValueError("No narration text remained after emotion-marker parsing.")
    return segments


def chunk_text(text: str, max_characters: int) -> list[str]:
    sentences = [item.strip() for item in SENTENCE_RE.split(text) if item.strip()]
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
    return chunks


class Qwen3RyanNarrator:
    def __init__(self) -> None:
        self.config = load_config()
        import torch
        from qwen_tts import Qwen3TTSModel

        torch.set_num_threads(max(1, min(4, torch.get_num_threads())))
        torch.set_grad_enabled(False)
        device = "cuda:0" if torch.cuda.is_available() else "cpu"
        dtype = torch.bfloat16 if device.startswith("cuda") else torch.float32
        print(f"[Qwen3 Ryan] Loading {self.config['model_id']} on {device}", flush=True)
        self.model = Qwen3TTSModel.from_pretrained(self.config["model_id"], device_map=device, dtype=dtype)
        supported = self.model.get_supported_speakers()
        if supported is not None and "ryan" not in {str(item).casefold() for item in supported}:
            raise RuntimeError(f"Qwen3 checkpoint does not expose Ryan. Speakers: {supported}")

    def synthesize_markup(self, text: str) -> tuple[np.ndarray, int, list[dict[str, Any]]]:
        segments = split_emotion_segments(text, self.config)
        work = [
            (segment.emotion, part)
            for segment in segments
            for part in chunk_text(segment.text, int(self.config["max_chunk_characters"]))
        ]
        rate = int(self.config["sample_rate_hz"])
        silence = np.zeros(int(round(rate * float(self.config["inter_segment_silence_seconds"]))), dtype=np.float32)
        output: list[np.ndarray] = []
        report: list[dict[str, Any]] = []
        elapsed = 0
        for index, (emotion, part) in enumerate(work, 1):
            print(f"[Qwen3 Ryan] Chunk {index}/{len(work)} — {emotion}, {len(part)} characters", flush=True)
            instruction = self.config["voice_identity_instruction"] + " " + self.config["emotion_instructions"][emotion]
            wavs, sample_rate = self.model.generate_custom_voice(
                text=part,
                language=self.config["language"],
                speaker="Ryan",
                instruct=instruction,
            )
            if not wavs:
                raise RuntimeError(f"Qwen3 returned no audio for chunk {index}.")
            audio = wavs[0]
            if hasattr(audio, "detach"):
                audio = audio.detach().cpu().numpy()
            samples = np.asarray(audio, dtype=np.float32).reshape(-1)
            if not samples.size or not np.isfinite(samples).all():
                raise RuntimeError(f"Qwen3 returned invalid audio for chunk {index}.")
            if int(sample_rate) != rate:
                raise RuntimeError(f"Qwen3 returned {sample_rate} Hz; expected {rate} Hz.")
            if output:
                output.append(silence)
                elapsed += len(silence)
            start = elapsed / rate
            output.append(samples)
            elapsed += len(samples)
            report.append({
                "emotion": emotion,
                "characters": len(part),
                "start_seconds": round(start, 3),
                "end_seconds": round(elapsed / rate, 3),
            })
            print(f"[Qwen3 Ryan] Chunk {index}/{len(work)} complete — {len(samples)/rate:.1f}s audio", flush=True)
        return np.concatenate(output), rate, report
