#!/usr/bin/env python3
"""Create the full Felix documentary voiceover with Kokoro Echo.

Each chapter is synthesized as its own segment. The chapter boundary report is
retained for the FrameForge V2 edit. No substitute TTS service is used.
"""
from __future__ import annotations
import argparse, json, re, shutil, subprocess, tempfile
from pathlib import Path
import numpy as np
import soundfile as sf
import torch
from kokoro import KPipeline

VOICE = "am_echo"
LANG_CODE = "a"
SAMPLE_RATE = 24000
TARGET_SECONDS = 1200.0  # 20 minutes, within the requested 17–25 minute window.


def parse_chapters(path: Path):
    raw = path.read_text(encoding="utf-8")
    chunks = re.split(r"(?m)^##\s+", raw)
    chapters = []
    for chunk in chunks[1:]:
        lines = chunk.strip().splitlines()
        if not lines:
            continue
        title = lines[0].strip()
        body = " ".join(line.strip() for line in lines[1:] if line.strip())
        body = re.sub(r"\s+", " ", body).strip()
        if body:
            chapters.append({"title": title, "text": body})
    if len(chapters) < 8:
        raise RuntimeError(f"Expected at least 8 chapters, found {len(chapters)}")
    return chapters


def to_array(audio):
    if hasattr(audio, "detach"):
        audio = audio.detach().cpu().numpy()
    a = np.asarray(audio, dtype=np.float32).reshape(-1)
    if not a.size or not np.isfinite(a).all():
        raise RuntimeError("Kokoro returned empty or non-finite audio")
    return a


def synthesize(pipeline, text):
    parts = []
    for _graphemes, _phonemes, audio in pipeline(
        text, voice=VOICE, speed=1.0, split_pattern=r"(?<=[.!?])\s+"
    ):
        if audio is not None:
            parts.append(to_array(audio))
    if not parts:
        raise RuntimeError("Kokoro Echo returned no speech for a chapter")
    return np.concatenate(parts)


def run(args):
    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            raise RuntimeError(f"{tool} is required")
    torch.set_num_threads(max(1, min(4, torch.get_num_threads())))
    chapters = parse_chapters(args.input)
    pipeline = KPipeline(lang_code=LANG_CODE)
    rendered = []
    print(f"Generating {len(chapters)} chapters with Kokoro Echo ({VOICE})", flush=True)
    for i, chapter in enumerate(chapters, 1):
        print(f"[{i}/{len(chapters)}] {chapter['title']}", flush=True)
        rendered.append(synthesize(pipeline, chapter["text"]))

    gap = int(0.85 * SAMPLE_RATE)
    pieces = []
    cursor = 0
    report = []
    for chapter, audio in zip(chapters, rendered):
        start = cursor / SAMPLE_RATE
        pieces.append(audio)
        cursor += len(audio)
        spoken_end = cursor / SAMPLE_RATE
        report.append({
            "title": chapter["title"],
            "text": chapter["text"],
            "source_start_seconds": round(start, 3),
            "source_spoken_end_seconds": round(spoken_end, 3),
            "word_count": len(re.findall(r"\b[\w’'-]+\b", chapter["text"])),
        })
        pieces.append(np.zeros(gap, dtype=np.float32))
        cursor += gap
    source = np.concatenate(pieces)
    source_seconds = len(source) / SAMPLE_RATE
    atempo = source_seconds / TARGET_SECONDS
    if not 0.70 <= atempo <= 1.42:
        raise RuntimeError(
            f"Natural chapter synthesis is {source_seconds/60:.2f} min; refusing extreme tempo {atempo:.3f}"
        )
    out = args.out_dir
    out.mkdir(parents=True, exist_ok=True)
    raw_wav = out / "narration-source-24k-mono.wav"
    sf.write(raw_wav, source, SAMPLE_RATE, subtype="PCM_16")
    master = out / "narration-master-48k-stereo.flac"
    mp3 = out / "narration-preview-192k.mp3"
    filt = f"atempo={atempo:.8f},apad=whole_dur={TARGET_SECONDS:.4f},atrim=duration={TARGET_SECONDS:.4f},afade=t=in:d=0.08,afade=t=out:st={TARGET_SECONDS-1.3:.4f}:d=1.2"
    subprocess.run([
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(raw_wav),
        "-af", filt, "-ar", "48000", "-ac", "2", "-c:a", "flac", str(master)
    ], check=True)
    subprocess.run([
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(master),
        "-c:a", "libmp3lame", "-b:a", "192k", str(mp3)
    ], check=True)
    raw_wav.unlink(missing_ok=True)
    # Timing after the global tempo fit; these anchors drive chapter cards in the V2 timeline.
    for chapter in report:
        chapter["start_seconds"] = round(chapter["source_start_seconds"] / atempo, 3)
        chapter["spoken_end_seconds"] = round(chapter["source_spoken_end_seconds"] / atempo, 3)
    metadata = {
        "status": "PASS",
        "title": "Felix: The Cartoon Superstar Who Beat Mickey to the Screen — Then Vanished",
        "voice_engine": "Kokoro 82M",
        "voice": "Kokoro Echo (am_echo)",
        "language": "American English",
        "sample_rate_hz": 48000,
        "channels": 2,
        "target_duration_seconds": TARGET_SECONDS,
        "source_narration_seconds": round(source_seconds, 3),
        "global_atempo": round(atempo, 5),
        "chapter_count": len(report),
        "word_count": sum(x["word_count"] for x in report),
        "chapters": report,
        "files": {"flac": master.name, "mp3": mp3.name},
        "flac_size_bytes": master.stat().st_size,
        "mp3_size_bytes": mp3.stat().st_size,
    }
    (out / "narration-timing.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    print(json.dumps({k: metadata[k] for k in ("status", "target_duration_seconds", "global_atempo", "word_count", "chapter_count", "flac_size_bytes", "mp3_size_bytes")}, indent=2), flush=True)

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--input", type=Path, required=True)
    p.add_argument("--out-dir", type=Path, required=True)
    raise SystemExit(run(p.parse_args()) or 0)
