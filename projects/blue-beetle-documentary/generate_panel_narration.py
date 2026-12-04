#!/usr/bin/env python3
"""Build the selected Qwen3 VoiceDesign narration master for the panel-only documentary."""
from __future__ import annotations
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT=Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0,str(ROOT))
from tools.frameforge_qwen3_tts import Qwen3Narrator

RATE=24000
TARGET=720.0

def chapters(path: Path) -> list[dict[str,str]]:
    raw=path.read_text(encoding="utf-8")
    parts=re.split(r"(?m)^##\s+",raw)
    result=[]
    for part in parts[1:]:
        lines=part.strip().splitlines()
        if len(lines)<2:
            continue
        title=lines[0].strip()
        body=re.sub(r"\s+"," "," ".join(x.strip() for x in lines[1:] if x.strip())).strip()
        if body:
            result.append({"title":title,"text":body})
    if not result:
        raise RuntimeError("No narration chapters found")
    return result

def main() -> None:
    ap=argparse.ArgumentParser()
    ap.add_argument("--input",type=Path,required=True)
    ap.add_argument("--choice",type=Path,required=True)
    ap.add_argument("--out-dir",type=Path,required=True)
    args=ap.parse_args()

    choice=json.loads(args.choice.read_text(encoding="utf-8"))
    if choice.get("engine") != "qwen3":
        raise RuntimeError("FrameForge V2 is Qwen3-only. Other TTS backends are disabled.")
    voice_profile=choice.get("voice_profile","urgent_raspy_midrange")
    default_emotion=choice.get("default_emotion","neutral_documentary")
    narrator=Qwen3Narrator(voice_profile=voice_profile)
    if choice.get("model_id") and choice["model_id"] != narrator.config["model_id"]:
        raise RuntimeError("voice-choice.json model_id does not match the active FF V2 Qwen3 model.")

    args.out_dir.mkdir(parents=True,exist_ok=True)
    rows=chapters(args.input)
    chunks=[]
    timing=[]
    cursor=0
    emotions_used=set()
    gap=int(round(float(narrator.config["inter_segment_silence_seconds"])*RATE))

    for idx,row in enumerate(rows,1):
        print(f"[Qwen3 VoiceDesign {idx}/{len(rows)}] {row['title']}",flush=True)
        audio,sr,emotion_report=narrator.synthesize_markup(
            row["text"],default_emotion=default_emotion
        )
        if int(sr)!=RATE:
            raise RuntimeError(f"Expected {RATE}Hz Qwen3 audio, received {sr}Hz")
        arr=np.asarray(audio,dtype=np.float32).reshape(-1)
        if not arr.size or not np.isfinite(arr).all():
            raise RuntimeError(f"Invalid Qwen3 audio in chapter: {row['title']}")
        start=cursor/RATE
        chunks.append(arr)
        cursor+=len(arr)
        for item in emotion_report:
            emotion=str(item["emotion"])
            emotions_used.add(emotion)
            timing.append({
                "chapter":row["title"],
                "emotion":emotion,
                "start_seconds":round(start+float(item["start_seconds"]),3),
                "end_seconds":round(start+float(item["end_seconds"]),3),
                "characters":int(item["characters"])
            })
        chunks.append(np.zeros(gap,dtype=np.float32))
        cursor+=gap
        used=sorted({x["emotion"] for x in emotion_report})
        print(f"Created chapter {idx}/{len(rows)} with {', '.join(used)}",flush=True)

    raw=args.out_dir/"narration-source-24k-mono.wav"
    sf.write(raw,np.concatenate(chunks),RATE,subtype="PCM_16")
    source_seconds=cursor/RATE
    tempo=source_seconds/TARGET
    if not .78<=tempo<=1.26:
        raise RuntimeError(
            f"Narration timing needs revision: source={source_seconds:.1f}s, ratio={tempo:.3f}"
        )

    master=args.out_dir/"narration-master-48k-stereo.flac"
    preview=args.out_dir/"narration-preview-192k.mp3"
    fade=TARGET-1.3
    target_lufs=float(narrator.config.get("normalization_target_lufs",-14.5))
    filt=(
        f"atempo={tempo:.7f},"
        f"apad=whole_dur={TARGET:.3f},atrim=duration={TARGET:.3f},"
        "afade=t=in:st=0:d=0.10,"
        f"afade=t=out:st={fade:.3f}:d=1.2,"
        f"loudnorm=I={target_lufs:.1f}:LRA=8:TP=-1.5"
    )
    subprocess.run([
        "ffmpeg","-hide_banner","-loglevel","error","-y","-i",str(raw),
        "-af",filt,"-ar","48000","-ac","2","-c:a","flac",str(master)
    ],check=True)
    subprocess.run([
        "ffmpeg","-hide_banner","-loglevel","error","-y","-i",str(master),
        "-c:a","libmp3lame","-b:a","192k",str(preview)
    ],check=True)
    raw.unlink(missing_ok=True)

    word_count=sum(len(re.findall(r"\b[\w’'-]+\b",x["text"])) for x in rows)
    if word_count<1450:
        raise RuntimeError(f"Narration too short: {word_count} words")
    report={
        "status":"PASS",
        "engine":"qwen3",
        "model_id":narrator.config["model_id"],
        "voice_profile":narrator.voice_profile,
        "language":narrator.config["language"],
        "emotions_used":sorted(emotions_used),
        "target_lufs":target_lufs,
        "target_duration_seconds":TARGET,
        "source_duration_seconds":round(source_seconds,2),
        "tempo_ratio":round(tempo,5),
        "word_count":word_count,
        "chapter_count":len(rows),
        "sample_rate_hz":48000,
        "channels":2,
        "emotion_timing":timing,
        "files":{"master":master.name,"preview":preview.name}
    }
    (args.out_dir/"narration-timing.json").write_text(
        json.dumps(report,indent=2),encoding="utf-8"
    )
    print(json.dumps(report,indent=2),flush=True)

if __name__=="__main__":
    main()
