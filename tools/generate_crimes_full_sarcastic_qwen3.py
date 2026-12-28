#!/usr/bin/env python3
"""Generate the complete crimes documentary narration with one Qwen3 sarcastic voice."""
from __future__ import annotations
import json, re, subprocess
from pathlib import Path
import numpy as np
import soundfile as sf
import torch
from qwen_tts import Qwen3TTSModel

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "audio_requests" / "crimes_full_narration_tag_free.txt"
OUT = ROOT / "audio_outputs" / "crimes-full-sarcastic-qwen3"
OUT.mkdir(parents=True, exist_ok=True)
MODEL_ID = "Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign"
VOICE_DESCRIPTION = """A 25-year-old American male voice, performed by a seasoned professional narrator and experienced voice actor. Use a clear, natural General American accent with authentic American pronunciation. The voice should sound like an average man in his mid-twenties: balanced mid-range pitch, natural vocal weight, clear resonance, and smooth, human articulation.

Deliver this as polished professional documentary voiceover, not casual conversation. Use a consistently dry, sarcastic, wryly amused tone throughout the entire narration. The sarcasm should be controlled and intelligent, like an experienced documentary narrator making pointed observations with understated irony. Keep the delivery confident, articulate, and naturally expressive, with measured pacing, precise pronunciation, and subtle emphasis on ironic punchlines.

Maintain the same sarcastic performance style from beginning to end. Do not switch into hype, excitement, anger, sadness, suspense, grimness, deadpan neutrality, or other emotional modes. Do not follow or infer any original narration tags; all tags have been removed. Avoid exaggerated comedy, cartoonish mockery, theatrical acting, overdone emphasis, robotic cadence, synthetic smoothness, or an artificially deep voice. The result should sound like a real 25-year-old American professional voice actor recording a high-quality sarcastic documentary narration in a studio."""

def chunk_text(text: str, limit: int = 440) -> list[str]:
    sentences = re.split(r"(?<=[.!?])\s+", text.strip())
    chunks, current = [], ""
    for sentence in sentences:
        words = sentence.split()
        for word in words:
            candidate = (current + " " + word).strip()
            if current and len(candidate) > limit:
                chunks.append(current)
                current = word
            else:
                current = candidate
    if current:
        chunks.append(current)
    return chunks

def main() -> None:
    text = SOURCE.read_text(encoding="utf-8").strip()
    if not text:
        raise RuntimeError("The tag-free narration source is empty.")
    if re.search(r"\[[^\]]+\]", text):
        raise RuntimeError("Narration tags remain in the source; refusing to generate.")
    pieces = chunk_text(text)
    print(f"Source characters: {len(text)} | chunks: {len(pieces)}", flush=True)
    torch.set_num_threads(max(1, min(4, torch.get_num_threads())))
    torch.set_grad_enabled(False)
    print(f"Loading {MODEL_ID} on CPU...", flush=True)
    model = Qwen3TTSModel.from_pretrained(
        MODEL_ID, device_map="cpu", dtype=torch.float32
    )
    if getattr(getattr(model, "model", None), "tts_model_type", "voice_design") != "voice_design":
        raise RuntimeError("Loaded model is not the Qwen3 VoiceDesign checkpoint.")
    arrays, sample_rate = [], None
    report = []
    for index, part in enumerate(pieces, 1):
        print(f"Generating chunk {index}/{len(pieces)} ({len(part)} chars)...", flush=True)
        wavs, sr = model.generate_voice_design(
            text=part,
            instruct=VOICE_DESCRIPTION,
            language="English",
            do_sample=True,
            max_new_tokens=4096,
            non_streaming_mode=True,
        )
        if not wavs:
            raise RuntimeError(f"Qwen3 returned no audio for chunk {index}.")
        audio = wavs[0]
        if hasattr(audio, "detach"):
            audio = audio.detach().cpu().numpy()
        audio = np.asarray(audio, dtype=np.float32).reshape(-1)
        if not audio.size or not np.isfinite(audio).all():
            raise RuntimeError(f"Invalid audio in chunk {index}.")
        if sample_rate is None:
            sample_rate = int(sr)
        elif sample_rate != int(sr):
            raise RuntimeError("Sample rate changed between generated chunks.")
        chunk_path = OUT / f"chunk_{index:03d}.wav"
        sf.write(chunk_path, audio, sample_rate, subtype="PCM_16")
        arrays.append(audio)
        report.append({"chunk": index, "characters": len(part), "seconds": round(len(audio)/sample_rate, 3)})
        print(f"Chunk {index}: {len(audio)/sample_rate:.1f}s", flush=True)
    joined = np.concatenate(arrays)
    raw = OUT / "narration_full_raw.wav"
    sf.write(raw, joined, sample_rate, subtype="PCM_16")
    final = OUT / "narration_full_sarcastic.mp3"
    subprocess.run([
        "ffmpeg", "-y", "-i", str(raw), "-af", "loudnorm=I=-16:TP=-1.5:LRA=11",
        "-ar", str(sample_rate), "-b:a", "192k", str(final)
    ], check=True)
    probe = subprocess.run([
        "ffprobe", "-v", "error", "-show_entries", "format=duration,size",
        "-of", "json", str(final)
    ], check=True, capture_output=True, text=True)
    media = json.loads(probe.stdout)["format"]
    manifest = {
        "engine": "Qwen3-TTS VoiceDesign",
        "model_id": MODEL_ID,
        "voice_description": VOICE_DESCRIPTION,
        "delivery": "one consistent sarcastic documentary voiceover",
        "narration_tags_removed": True,
        "source_characters": len(text),
        "chunk_count": len(pieces),
        "sample_rate_hz": sample_rate,
        "duration_seconds": float(media["duration"]),
        "size_bytes": int(media["size"]),
        "chunks": report,
        "output": final.name,
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    (OUT / "voice-description.txt").write_text(VOICE_DESCRIPTION + "\n", encoding="utf-8")
    print(json.dumps(manifest, indent=2), flush=True)

if __name__ == "__main__":
    main()
