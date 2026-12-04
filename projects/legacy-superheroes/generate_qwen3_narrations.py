#!/usr/bin/env python3
"""Generate both five-minute comic-documentary narrations with approved Qwen3 voice Ryan."""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.frameforge_qwen3_tts import Qwen3Narrator

RATE = 24_000
TARGET_SECONDS = 300.0
PROJECTS = {
    "the-clock": ROOT / "projects" / "the-clock-documentary" / "narration.txt",
    "amazing-man": ROOT / "projects" / "amazing-man-documentary" / "narration.txt",
}


def spoken_text(path: Path) -> str:
    """Drop Markdown headings while preserving narration and Qwen3 emotion markers."""
    lines: list[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            continue
        lines.append(stripped)
    result = "\n".join(lines).strip()
    if not result:
        raise RuntimeError(f"No narration remained after removing headings: {path}")
    return result


def count_words(text: str) -> int:
    clean = re.sub(r"\[\[\s*emotion\s*:\s*[a-z0-9_-]+\s*\]\]", " ", text, flags=re.IGNORECASE)
    return len(re.findall(r"\b[\w’'-]+\b", clean))


def run_checked(command: list[str]) -> None:
    subprocess.run(command, check=True)


def make_narration(narrator: Qwen3Narrator, slug: str, source: Path, out_root: Path) -> dict[str, Any]:
    out = out_root / slug
    out.mkdir(parents=True, exist_ok=True)
    text = spoken_text(source)
    words = count_words(text)
    if words < 700:
        raise RuntimeError(f"{slug}: narration is too short for the requested five-minute documentary ({words} words).")

    print(f"[Qwen3 Ryan] Generating {slug}: {words} words", flush=True)
    audio, sample_rate, parts = narrator.synthesize_markup(text)
    if sample_rate != RATE:
        raise RuntimeError(f"{slug}: Qwen3 returned {sample_rate}Hz; expected {RATE}Hz.")
    samples = np.asarray(audio, dtype=np.float32).reshape(-1)
    if not samples.size or not np.isfinite(samples).all():
        raise RuntimeError(f"{slug}: Qwen3 returned empty or invalid audio.")

    source_seconds = len(samples) / RATE
    tempo = source_seconds / TARGET_SECONDS
    if not 0.75 <= tempo <= 1.35:
        raise RuntimeError(
            f"{slug}: generated voice duration {source_seconds:.1f}s needs an unsafe "
            f"time adjustment (ratio {tempo:.3f}); revise narration pacing instead."
        )

    temp_wav = out / "narration-source-24k-mono.wav"
    master = out / "narration-master-48k-stereo.flac"
    preview = out / "narration-preview-192k.mp3"
    sf.write(temp_wav, samples, RATE, subtype="PCM_16")
    audio_filter = (
        f"atempo={tempo:.7f},apad=whole_dur={TARGET_SECONDS:.3f},"
        f"atrim=duration={TARGET_SECONDS:.3f}"
    )
    run_checked([
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
        "-i", str(temp_wav), "-af", audio_filter,
        "-ar", "48000", "-ac", "2", "-c:a", "flac", str(master),
    ])
    run_checked([
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
        "-i", str(master), "-c:a", "libmp3lame", "-b:a", "192k", str(preview),
    ])
    temp_wav.unlink(missing_ok=True)

    probe = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "json", str(master),
    ], text=True))
    final_seconds = float(probe["format"]["duration"])
    if abs(final_seconds - TARGET_SECONDS) > 0.25:
        raise RuntimeError(f"{slug}: final narration duration is {final_seconds:.3f}s, not five minutes.")

    used = sorted({str(item["emotion"]) for item in parts})
    required = set(narrator.config["allowed_emotions"])
    if not required.issubset(set(used)):
        raise RuntimeError(f"{slug}: not all approved delivery styles were used. Found {used}")

    report = {
        "status": "PASS",
        "engine": "qwen3",
        "model_id": narrator.config["model_id"],
        "speaker": narrator.speaker,
        "language": narrator.config["language"],
        "emotions_used": used,
        "blocked_emotions": narrator.config["blocked_emotions"],
        "target_duration_seconds": TARGET_SECONDS,
        "source_duration_seconds": round(source_seconds, 3),
        "tempo_ratio": round(tempo, 6),
        "word_count": words,
        "sample_rate_hz": 48000,
        "channels": 2,
        "emotion_timing": [
            {
                "emotion": item["emotion"],
                "start_seconds": round(float(item["start_seconds"]) / tempo, 3),
                "end_seconds": round(float(item["end_seconds"]) / tempo, 3),
                "characters": int(item["characters"]),
            }
            for item in parts
        ],
        "files": {
            "master": master.name,
            "preview": preview.name,
        },
    }
    (out / "narration-timing.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({"project": slug, **report}, indent=2), flush=True)
    return report


def main() -> int:
    out_root = Path("build")
    narrator = Qwen3Narrator(speaker="Ryan")
    results = {}
    for slug, source in PROJECTS.items():
        results[slug] = make_narration(narrator, slug, source, out_root)

    for slug, report in results.items():
        if report["engine"] != "qwen3" or report["speaker"] != "Ryan":
            raise RuntimeError(f"{slug}: Qwen3 voice identity validation failed.")
        if "cinematic_excited" in report["emotions_used"]:
            raise RuntimeError(f"{slug}: cinematic-excited is prohibited.")
    print("PASS: both five-minute narrations use Qwen3-TTS Ryan and all four approved emotion styles.", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
