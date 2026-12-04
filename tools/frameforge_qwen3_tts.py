#!/usr/bin/env python3
"""Qwen3-only narration engine for FrameForge V2.

Use inline markers such as [[emotion:curious]] to change delivery while keeping
one selected CustomVoice speaker throughout the narration.
"""
from __future__ import annotations

import argparse
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = ROOT / "config" / "ff-v2-tts.json"
MARKER_RE = re.compile(r"\[\[\s*emotion\s*:\s*([a-z0-9_-]+)\s*\]\]", re.IGNORECASE)
SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")


@dataclass(frozen=True)
class EmotionSegment:
    emotion: str
    text: str


def load_tts_config(path: Path = DEFAULT_CONFIG) -> dict[str, Any]:
    config = json.loads(path.read_text(encoding="utf-8"))
    if config.get("engine") != "qwen3":
        raise ValueError("FrameForge V2 narration is Qwen3-only; no alternate TTS engine is permitted.")
    allowed = config.get("allowed_emotions", [])
    instructions = config.get("emotion_instructions", {})
    blocked = {str(x).casefold() for x in config.get("blocked_emotions", [])}
    if not allowed or set(allowed) != set(instructions):
        raise ValueError("The allowed emotion list must match the configured emotion instructions.")
    if any(str(x).casefold() in blocked for x in allowed):
        raise ValueError("A blocked emotion cannot be included in the allowed emotion list.")
    if config.get("default_emotion") not in allowed:
        raise ValueError("The default emotion must be one of the allowed emotions.")
    if not config.get("model_id", "").startswith("Qwen/Qwen3-TTS-"):
        raise ValueError("The configured TTS model must be an official Qwen3-TTS checkpoint.")
    return config


def canonical_emotion(value: str, config: dict[str, Any] | None = None) -> str:
    config = config or load_tts_config()
    key = re.sub(r"[^a-z0-9]+", "_", value.strip().casefold()).strip("_")
    blocked = {str(x).casefold() for x in config.get("blocked_emotions", [])}
    if key in blocked or key == "cinematic_excited":
        raise ValueError("The cinematic-excited delivery is disabled for FrameForge V2.")
    key = config.get("emotion_aliases", {}).get(key, key)
    if key not in config["allowed_emotions"]:
        choices = ", ".join(config["allowed_emotions"])
        raise ValueError(f"Unsupported emotion '{value}'. Allowed styles: {choices}.")
    return key


def split_emotion_segments(
    text: str,
    default_emotion: str | None = None,
    config: dict[str, Any] | None = None,
) -> list[EmotionSegment]:
    """Split at [[emotion:name]] markers; each marker applies until the next."""
    config = config or load_tts_config()
    active = canonical_emotion(default_emotion or config["default_emotion"], config)
    segments: list[EmotionSegment] = []
    cursor = 0
    for match in MARKER_RE.finditer(text):
        before = text[cursor:match.start()].strip()
        if before:
            segments.append(EmotionSegment(active, before))
        active = canonical_emotion(match.group(1), config)
        cursor = match.end()
    tail = text[cursor:].strip()
    if tail:
        segments.append(EmotionSegment(active, tail))
    if not segments:
        raise ValueError("No spoken narration text remained after processing emotion markers.")
    return segments


def chunk_text(text: str, max_characters: int = 420) -> list[str]:
    """Split on sentence and word boundaries without dropping text."""
    sentences = [x.strip() for x in SENTENCE_RE.split(text) if x.strip()]
    chunks: list[str] = []
    current = ""
    for sentence in sentences:
        piece = ""
        for word in sentence.split():
            candidate = f"{piece} {word}".strip()
            if piece and len(candidate) > max_characters:
                chunks.append(current) if current else None
                current = ""
                candidate = word
            piece = candidate
        if piece:
            candidate = f"{current} {piece}".strip()
            if current and len(candidate) > max_characters:
                chunks.append(current)
                current = piece
            else:
                current = candidate
    if current:
        chunks.append(current)
    return chunks


class Qwen3Narrator:
    """One preset Qwen3 voice with instruction-controlled emotional delivery."""

    def __init__(self, speaker: str | None = None, config_path: Path = DEFAULT_CONFIG, model: Any | None = None) -> None:
        self.config = load_tts_config(config_path)
        self.speaker = speaker or self.config["default_speaker"]
        allowed = {x.casefold() for x in self.config["allowed_speakers"]}
        if self.speaker.casefold() not in allowed:
            raise ValueError(f"Unsupported FrameForge speaker '{self.speaker}'. Allowed English speakers: {', '.join(self.config['allowed_speakers'])}.")
        if model is None:
            import torch
            from qwen_tts import Qwen3TTSModel
            torch.set_num_threads(max(1, min(4, torch.get_num_threads())))
            torch.set_grad_enabled(False)
            device = "cuda:0" if torch.cuda.is_available() else "cpu"
            dtype = torch.bfloat16 if device.startswith("cuda") else torch.float32
            print(f"Loading {self.config['model_id']} on {device}", flush=True)
            model = Qwen3TTSModel.from_pretrained(self.config["model_id"], device_map=device, dtype=dtype)
        self.model = model
        supported = self.model.get_supported_speakers()
        if supported is not None and self.speaker.casefold() not in {str(x).casefold() for x in supported}:
            raise RuntimeError(f"Qwen3 model does not list '{self.speaker}' as a supported speaker: {supported}")

    def _generate_one(self, text: str, emotion: str) -> tuple[np.ndarray, int]:
        instruction = self.config["voice_identity_instruction"] + " " + self.config["emotion_instructions"][emotion]
        wavs, sample_rate = self.model.generate_custom_voice(
            text=text, language=self.config["language"], speaker=self.speaker, instruct=instruction
        )
        if not wavs:
            raise RuntimeError(f"Qwen3 returned no speech for emotion '{emotion}'.")
        audio = wavs[0]
        if hasattr(audio, "detach"):
            audio = audio.detach().cpu().numpy()
        array = np.asarray(audio, dtype=np.float32).reshape(-1)
        if not array.size or not np.isfinite(array).all():
            raise RuntimeError(f"Qwen3 returned invalid audio for emotion '{emotion}'.")
        expected, actual = int(self.config["sample_rate_hz"]), int(sample_rate)
        if actual != expected:
            raise RuntimeError(f"Qwen3 returned {actual} Hz audio; FrameForge V2 expected {expected} Hz.")
        return array, actual

    def synthesize_markup(self, text: str, default_emotion: str | None = None) -> tuple[np.ndarray, int, list[dict[str, Any]]]:
        segments = split_emotion_segments(text, default_emotion, self.config)
        rate = int(self.config["sample_rate_hz"])
        silence = np.zeros(int(round(rate * float(self.config["inter_segment_silence_seconds"]))), dtype=np.float32)
        output: list[np.ndarray] = []
        report: list[dict[str, Any]] = []
        elapsed = 0
        for segment in segments:
            for part in chunk_text(segment.text, int(self.config["max_chunk_characters"])):
                audio, sample_rate = self._generate_one(part, segment.emotion)
                if sample_rate != rate:
                    raise RuntimeError("Qwen3 changed sample rate within one narration job.")
                if output:
                    output.append(silence)
                    elapsed += len(silence)
                start = elapsed / rate
                output.append(audio)
                elapsed += len(audio)
                report.append({"emotion": segment.emotion, "characters": len(part), "start_seconds": round(start, 3), "end_seconds": round(elapsed / rate, 3)})
        if not output:
            raise RuntimeError("Qwen3 generated no narration audio.")
        return np.concatenate(output), rate, report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="UTF-8 narration; add [[emotion:name]] markers where needed.")
    parser.add_argument("--output", type=Path, required=True, help="Output WAV path.")
    parser.add_argument("--speaker", default=None, help="Ryan (default) or Aiden.")
    parser.add_argument("--default-emotion", default=None, help="Default delivery style for unmarked text.")
    args = parser.parse_args()
    narrator = Qwen3Narrator(speaker=args.speaker)
    audio, rate, report = narrator.synthesize_markup(args.input.read_text(encoding="utf-8"), args.default_emotion)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    import soundfile as sf
    sf.write(args.output, audio, rate, subtype="PCM_16")
    manifest = {"engine": "qwen3", "model_id": narrator.config["model_id"], "speaker": narrator.speaker,
                "language": narrator.config["language"], "emotions_used": sorted({x["emotion"] for x in report}),
                "segments": report, "output": str(args.output), "sample_rate_hz": rate}
    args.output.with_suffix(".json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps(manifest, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
