#!/usr/bin/env python3
"""Build the selected narration voice master for the panel-only documentary."""
from __future__ import annotations
import argparse,json,re,subprocess
from pathlib import Path
import numpy as np
import soundfile as sf

RATE=24000
TARGET=720.0

def chapters(path):
    raw=path.read_text(encoding="utf-8")
    parts=re.split(r"(?m)^##\\s+",raw)
    result=[]
    for part in parts[1:]:
        lines=part.strip().splitlines()
        if len(lines)<2: continue
        title=lines[0].strip()
        body=re.sub(r"\\s+"," "," ".join(x.strip() for x in lines[1:] if x.strip())).strip()
        if body: result.append({"title":title,"text":body})
    if not result: raise RuntimeError("No narration chapters found")
    return result

def sentences(text,limit=420):
    bits=re.split(r"(?<=[.!?])\\s+",text)
    out=[]; buf=""
    for bit in bits:
        if not bit: continue
        if buf and len(buf)+len(bit)+1>limit:
            out.append(buf);buf=bit
        else: buf=(buf+" "+bit).strip()
    if buf:out.append(buf)
    return out

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--input",type=Path,required=True)
    ap.add_argument("--choice",type=Path,required=True)
    ap.add_argument("--out-dir",type=Path,required=True)
    args=ap.parse_args()
    choice=json.loads(args.choice.read_text(encoding="utf-8"))
    engine=choice.get("engine");speaker=choice.get("speaker")
    if engine not in {"kokoro","qwen3"} or not speaker:
        raise RuntimeError("voice-choice.json must select engine and speaker")
    args.out_dir.mkdir(parents=True,exist_ok=True)
    rows=chapters(args.input); chunks=[]; timing=[]; cursor=0
    if engine=="kokoro":
        from kokoro import KPipeline
        pipe=KPipeline(lang_code="a")
    else:
        import torch
        from qwen_tts import Qwen3TTSModel
        torch.set_num_threads(4)
        model_id="Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice"
        device="cuda:0" if torch.cuda.is_available() else "cpu"
        dtype=torch.bfloat16 if device.startswith("cuda") else torch.float32
        model=Qwen3TTSModel.from_pretrained(model_id,device_map=device,dtype=dtype)
    gap=int(.42*RATE)
    for idx,row in enumerate(rows,1):
        speech=[]
        for part in sentences(row["text"]):
            if engine=="kokoro":
                for _g,_p,audio in pipe(part,voice=speaker,speed=1.0,
                                        split_pattern=r"(?<=[.!?])\\s+"):
                    if audio is not None:
                        if hasattr(audio,"detach"):audio=audio.detach().cpu().numpy()
                        arr=np.asarray(audio,dtype=np.float32).reshape(-1)
                        if arr.size and np.isfinite(arr).all():speech.append(arr)
            else:
                audio_list,sr=model.generate_custom_voice(
                    text=part,language="English",speaker=speaker,
                    instruct=choice["instruction"])
                if not audio_list:raise RuntimeError(f"Qwen returned no audio in {row['title']}")
                arr=np.asarray(audio_list[0],dtype=np.float32).reshape(-1)
                if int(sr)!=RATE:
                    raise RuntimeError(f"Expected {RATE}Hz Qwen audio, received {sr}; add resampling before mixing")
                if arr.size and np.isfinite(arr).all():speech.append(arr)
        if not speech:raise RuntimeError(f"No speech generated for {row['title']}")
        audio=np.concatenate(speech)
        start=cursor/RATE;chunks.append(audio);cursor+=len(audio)
        end=cursor/RATE
        timing.append({"chapter":row["title"],"word_count":len(re.findall(r"\\b[\\w’'-]+\\b",row["text"])),
                       "source_start_seconds":round(start,3),"source_end_seconds":round(end,3)})
        chunks.append(np.zeros(gap,dtype=np.float32));cursor+=gap
        print(f"Created narration chapter {idx}/{len(rows)}: {row['title']}",flush=True)
    raw=args.out_dir/"narration-source-24k-mono.wav"
    sf.write(raw,np.concatenate(chunks),RATE,subtype="PCM_16")
    source_seconds=cursor/RATE
    tempo=source_seconds/TARGET
    if not .78<=tempo<=1.26:
        raise RuntimeError(f"Narration timing needs revision: source={source_seconds:.1f}s, ratio={tempo:.3f}")
    master=args.out_dir/"narration-master-48k-stereo.flac"
    preview=args.out_dir/"narration-preview-192k.mp3"
    fade=TARGET-1.3
    filt=f"atempo={tempo:.7f},apad=whole_dur={TARGET:.3f},atrim=duration={TARGET:.3f},afade=t=in:st=0:d=.10,afade=t=out:st={fade:.3f}:d=1.2"
    subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-y","-i",str(raw),"-af",filt,
                    "-ar","48000","-ac","2","-c:a","flac",str(master)],check=True)
    subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-y","-i",str(master),
                    "-c:a","libmp3lame","-b:a","192k",str(preview)],check=True)
    raw.unlink(missing_ok=True)
    word_count=sum(x["word_count"] for x in timing)
    report={"status":"PASS","engine":engine,"speaker":speaker,"voice":f"{engine}:{speaker}",
            "target_duration_seconds":TARGET,"source_duration_seconds":round(source_seconds,2),
            "tempo_ratio":round(tempo,5),"word_count":word_count,"chapter_count":len(timing),
            "sample_rate_hz":48000,"channels":2,"chapters":timing,
            "files":{"master":master.name,"preview":preview.name}}
    if word_count<1450:raise RuntimeError(f"Narration too short: {word_count} words")
    (args.out_dir/"narration-timing.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    print(json.dumps(report,indent=2),flush=True)

if __name__=="__main__":main()
