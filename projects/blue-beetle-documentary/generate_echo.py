#!/usr/bin/env python3
"""Generate a target-duration Kokoro Echo narration master for Blue Beetle."""
from __future__ import annotations
import argparse, json, re, shutil, subprocess
from pathlib import Path
import numpy as np
import soundfile as sf
import torch
from kokoro import KPipeline

SAMPLE_RATE = 24000
VOICE = "am_echo"

def get_chapters(path: Path):
    raw = path.read_text(encoding="utf-8")
    chunks = re.split(r"(?m)^##\\s+", raw)
    rows = []
    for chunk in chunks[1:]:
        lines = chunk.strip().splitlines()
        if not lines:
            continue
        title = lines[0].strip()
        body = re.sub(r"\\s+", " ", " ".join(x.strip() for x in lines[1:] if x.strip())).strip()
        if body:
            rows.append({"title": title, "text": body})
    if not rows:
        raise RuntimeError("Narration must contain at least one ## chapter.")
    return rows

def synthesize(pipe, text):
    chunks = []
    for _graphemes, _phonemes, audio in pipe(text, voice=VOICE, speed=1.04, split_pattern=r"(?<=[.!?])\\s+"):
        if audio is not None:
            if hasattr(audio, "detach"):
                audio = audio.detach().cpu().numpy()
            arr = np.asarray(audio, dtype=np.float32).reshape(-1)
            if arr.size and np.isfinite(arr).all():
                chunks.append(arr)
    if not chunks:
        raise RuntimeError("Kokoro returned no speech.")
    return np.concatenate(chunks)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--target-seconds", type=float, default=720.0)
    args = ap.parse_args()
    if args.target_seconds < 600 or args.target_seconds > 900:
        raise RuntimeError("Blue Beetle target runtime must remain between 10 and 15 minutes.")
    for exe in ("ffmpeg", "ffprobe"):
        if not shutil.which(exe):
            raise RuntimeError(f"{exe} is required.")
    chapters = get_chapters(args.input)
    total_words = sum(len(re.findall(r"\\b[\\w’'-]+\\b", c["text"])) for c in chapters)
    if total_words < 1050:
        raise RuntimeError(f"Narration is too short for a 10–15 minute documentary ({total_words} words).")
    torch.set_num_threads(max(1, min(4, torch.get_num_threads())))
    pipe = KPipeline(lang_code="a")
    pieces, timing, cursor = [], [], 0
    gap = int(0.38 * SAMPLE_RATE)
    for index, item in enumerate(chapters, 1):
        print(f"[Echo {index}/{len(chapters)}] {item['title']}", flush=True)
        audio = synthesize(pipe, item["text"])
        start = cursor / SAMPLE_RATE
        pieces.append(audio)
        cursor += len(audio)
        end = cursor / SAMPLE_RATE
        timing.append({
            "chapter": item["title"],
            "word_count": len(re.findall(r"\\b[\\w’'-]+\\b", item["text"])),
            "source_start_seconds": round(start, 3),
            "source_end_seconds": round(end, 3)
        })
        pieces.append(np.zeros(gap, dtype=np.float32))
        cursor += gap
    source = np.concatenate(pieces)
    source_seconds = len(source) / SAMPLE_RATE
    tempo = source_seconds / args.target_seconds
    if not 0.72 <= tempo <= 1.38:
        raise RuntimeError(
            f"Natural narration is {source_seconds:.1f}s; fitting it to {args.target_seconds:.1f}s "
            f"would require an unsupported tempo ratio ({tempo:.3f}). Revise narration instead."
        )
    args.out_dir.mkdir(parents=True, exist_ok=True)
    raw = args.out_dir / "narration-source-24k-mono.wav"
    master = args.out_dir / "narration-master-48k-stereo.flac"
    preview = args.out_dir / "narration-preview-192k.mp3"
    sf.write(raw, source, SAMPLE_RATE, subtype="PCM_16")
    fade_start = max(0.0, args.target_seconds - 1.3)
    filt = (
        f"atempo={tempo:.7f},apad=whole_dur={args.target_seconds:.3f},"
        f"atrim=duration={args.target_seconds:.3f},"
        "afade=t=in:st=0:d=0.10,"
        f"afade=t=out:st={fade_start:.3f}:d=1.2"
    )
    subprocess.run([
        "ffmpeg","-hide_banner","-loglevel","error","-y","-i",str(raw),
        "-af",filt,"-ar","48000","-ac","2","-c:a","flac",str(master)
    ], check=True)
    subprocess.run([
        "ffmpeg","-hide_banner","-loglevel","error","-y","-i",str(master),
        "-c:a","libmp3lame","-b:a","192k",str(preview)
    ], check=True)
    raw.unlink(missing_ok=True)
    report = {
        "status":"PASS",
        "voice_engine":"Kokoro 82M",
        "voice":"Echo (am_echo)",
        "target_duration_seconds":args.target_seconds,
        "source_duration_seconds":round(source_seconds,3),
        "tempo_ratio":round(tempo,6),
        "word_count":total_words,
        "chapter_count":len(timing),
        "sample_rate_hz":48000,
        "channels":2,
        "chapters":timing,
        "files":{"master":master.name,"preview":preview.name}
    }
    (args.out_dir / "narration-timing.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    print(json.dumps({k:report[k] for k in ("status","target_duration_seconds","tempo_ratio","word_count","chapter_count")},indent=2),flush=True)

if __name__ == "__main__":
    main()
