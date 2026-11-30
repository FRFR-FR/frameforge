#!/usr/bin/env python3
"""Kokoro Echo narration renderer for the 20-minute Felix documentary."""
from __future__ import annotations
import argparse, json, re, shutil, subprocess
from pathlib import Path
import numpy as np
import soundfile as sf
import torch
from kokoro import KPipeline

VOICE = "am_echo"
RATE = 24000
TARGET = 1200.0

def chapters(path):
    raw = path.read_text(encoding="utf-8")
    chunks = re.split(r"(?m)^##\s+", raw)
    result = []
    for chunk in chunks[1:]:
        lines = chunk.strip().splitlines()
        if not lines:
            continue
        title = lines[0].strip()
        body = " ".join(x.strip() for x in lines[1:] if x.strip())
        body = re.sub(r"\s+", " ", body).strip()
        if body:
            result.append({"title": title, "text": body})
    if len(result) != 10:
        raise RuntimeError("Expected ten numbered chapters; found %d" % len(result))
    return result

def audio_array(value):
    if hasattr(value, "detach"):
        value = value.detach().cpu().numpy()
    arr = np.asarray(value, dtype=np.float32).reshape(-1)
    if not arr.size or not np.isfinite(arr).all():
        raise RuntimeError("Kokoro returned invalid audio")
    return arr

def synthesize(pipe, text):
    parts = []
    for _g, _p, audio in pipe(text, voice=VOICE, speed=1.0, split_pattern=r"(?<=[.!?])\s+"):
        if audio is not None:
            parts.append(audio_array(audio))
    if not parts:
        raise RuntimeError("Kokoro Echo returned no speech")
    return np.concatenate(parts)

def run(args):
    for executable in ("ffmpeg", "ffprobe"):
        if not shutil.which(executable):
            raise RuntimeError(executable + " is required")
    torch.set_num_threads(max(1, min(4, torch.get_num_threads())))
    items = chapters(args.input)
    pipe = KPipeline(lang_code="a")
    pieces, report = [], []
    cursor = 0
    gap = int(0.8 * RATE)
    for index, item in enumerate(items, 1):
        print("[%d/10] Synthesizing %s" % (index, item["title"]), flush=True)
        part = synthesize(pipe, item["text"])
        start = cursor / RATE
        pieces.append(part)
        cursor += len(part)
        end = cursor / RATE
        report.append({
            "title": item["title"], "text": item["text"],
            "source_start_seconds": round(start, 3),
            "source_spoken_end_seconds": round(end, 3),
            "word_count": len(re.findall(r"\b[\w’'-]+\b", item["text"]))
        })
        pieces.append(np.zeros(gap, dtype=np.float32))
        cursor += gap
    mixed = np.concatenate(pieces)
    source_duration = len(mixed) / RATE
    tempo = source_duration / TARGET
    if not 0.70 <= tempo <= 1.42:
        raise RuntimeError("Narration duration %.2f min needs unsafe tempo %.3f" % (source_duration / 60, tempo))
    out = args.out_dir
    out.mkdir(parents=True, exist_ok=True)
    raw = out / "narration-source-24k-mono.wav"
    master = out / "narration-master-48k-stereo.flac"
    mp3 = out / "narration-preview-192k.mp3"
    sf.write(raw, mixed, RATE, subtype="PCM_16")
    filt = "atempo=%.8f,apad=whole_dur=%.4f,atrim=duration=%.4f,afade=t=in:d=0.08,afade=t=out:st=1198.8:d=1.1" % (tempo, TARGET, TARGET)
    subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-y","-i",str(raw),"-af",filt,
                    "-ar","48000","-ac","2","-c:a","flac",str(master)],check=True)
    subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-y","-i",str(master),
                    "-c:a","libmp3lame","-b:a","192k",str(mp3)],check=True)
    raw.unlink(missing_ok=True)
    for item in report:
        item["start_seconds"] = round(item["source_start_seconds"] / tempo, 3)
        item["spoken_end_seconds"] = round(item["source_spoken_end_seconds"] / tempo, 3)
    meta = {
        "status":"PASS","title":"Felix the Cat: The Cartoon Superstar the Internet Almost Forgot",
        "voice_engine":"Kokoro 82M","voice":"Kokoro Echo (am_echo)",
        "language":"American English","sample_rate_hz":48000,"channels":2,
        "target_duration_seconds":TARGET,"source_narration_seconds":round(source_duration,3),
        "global_atempo":round(tempo,5),"chapter_count":len(report),
        "word_count":sum(x["word_count"] for x in report),"chapters":report,
        "files":{"flac":master.name,"mp3":mp3.name},
        "flac_size_bytes":master.stat().st_size,"mp3_size_bytes":mp3.stat().st_size
    }
    (out/"narration-timing.json").write_text(json.dumps(meta,indent=2)+"\n",encoding="utf-8")
    print("NARRATION_PASS %d words %.3f tempo" % (meta["word_count"],tempo),flush=True)

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--input",type=Path,required=True)
    p.add_argument("--out-dir",type=Path,required=True)
    run(p.parse_args())
