#!/usr/bin/env python3
"""Generate 5-minute Kokoro Echo narration for a FrameForge V2 comic documentary."""
from __future__ import annotations
import argparse, json, re, shutil, subprocess
from pathlib import Path
import numpy as np
import soundfile as sf
import torch
from kokoro import KPipeline

SAMPLE_RATE = 24000
TARGET_SECONDS = 300.0
VOICE = "am_echo"

def chapters(path: Path):
    raw = path.read_text(encoding="utf-8")
    chunks = re.split(r"(?m)^##\s+", raw)
    out = []
    for chunk in chunks[1:]:
        lines = chunk.strip().splitlines()
        if not lines:
            continue
        title = lines[0].strip()
        body = " ".join(x.strip() for x in lines[1:] if x.strip())
        body = re.sub(r"\s+", " ", body).strip()
        if body:
            out.append({"title": title, "text": body})
    if not out:
        body = re.sub(r"(?m)^#.*$", "", raw).strip()
        out = [{"title": path.stem, "text": re.sub(r"\s+", " ", body)}]
    return out

def synthesize(pipe, text):
    pieces = []
    for _g, _p, audio in pipe(text, voice=VOICE, speed=1.06, split_pattern=r"(?<=[.!?])\s+"):
        if audio is not None:
            if hasattr(audio, "detach"):
                audio = audio.detach().cpu().numpy()
            arr = np.asarray(audio, dtype=np.float32).reshape(-1)
            if arr.size and np.isfinite(arr).all():
                pieces.append(arr)
    if not pieces:
        raise RuntimeError("Kokoro returned no speech.")
    return np.concatenate(pieces)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    args = ap.parse_args()
    for exe in ("ffmpeg", "ffprobe"):
        if not shutil.which(exe):
            raise RuntimeError(f"{exe} is required")
    ch = chapters(args.input)
    torch.set_num_threads(max(1, min(4, torch.get_num_threads())))
    pipe = KPipeline(lang_code="a")
    arrays, timing, cursor = [], [], 0
    gap = int(0.48 * SAMPLE_RATE)
    for index, item in enumerate(ch, 1):
        print(f"[Echo {index}/{len(ch)}] {item['title']}", flush=True)
        audio = synthesize(pipe, item["text"])
        start = cursor / SAMPLE_RATE
        arrays.append(audio)
        cursor += len(audio)
        end = cursor / SAMPLE_RATE
        timing.append({
            "chapter": item["title"],
            "word_count": len(re.findall(r"\b[\w’'-]+\b", item["text"])),
            "source_start_seconds": round(start, 3),
            "source_end_seconds": round(end, 3)
        })
        arrays.append(np.zeros(gap, dtype=np.float32))
        cursor += gap
    source = np.concatenate(arrays)
    source_seconds = len(source) / SAMPLE_RATE
    atempo = source_seconds / TARGET_SECONDS
    if not 0.72 <= atempo <= 1.38:
        raise RuntimeError(f"Natural narration length {source_seconds:.1f}s requires unsupported tempo ratio {atempo:.3f}")
    args.out_dir.mkdir(parents=True, exist_ok=True)
    raw = args.out_dir / "narration-source-24k-mono.wav"
    sf.write(raw, source, SAMPLE_RATE, subtype="PCM_16")
    master = args.out_dir / "narration-master-48k-stereo.flac"
    mp3 = args.out_dir / "narration-preview-192k.mp3"
    filt = f"atempo={atempo:.7f},apad=whole_dur={TARGET_SECONDS:.3f},atrim=duration={TARGET_SECONDS:.3f},afade=t=in:d=0.08,afade=t=out:st=298.7:d=1.2"
    subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-y","-i",str(raw),"-af",filt,"-ar","48000","-ac","2","-c:a","flac",str(master)],check=True)
    subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-y","-i",str(master),"-c:a","libmp3lame","-b:a","192k",str(mp3)],check=True)
    raw.unlink(missing_ok=True)
    total_words = sum(x["word_count"] for x in timing)
    report = {
        "status":"PASS","voice_engine":"Kokoro 82M","voice":"Echo (am_echo)",
        "target_duration_seconds":TARGET_SECONDS,"source_duration_seconds":round(source_seconds,3),
        "atempo":round(atempo,6),"word_count":total_words,"chapter_count":len(timing),
        "sample_rate_hz":48000,"channels":2,"chapters":timing,
        "files":{"master":master.name,"preview":mp3.name}
    }
    (args.out_dir / "narration-timing.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    print(json.dumps({k:report[k] for k in ("status","target_duration_seconds","atempo","word_count","chapter_count")},indent=2),flush=True)

if __name__ == "__main__":
    main()
