#!/usr/bin/env python3
import os, json, subprocess
from pathlib import Path
import numpy as np
import soundfile as sf
import torch
from qwen_tts import Qwen3TTSModel
from generate_crimes_full_sarcastic_qwen3 import chunk_text, SOURCE
root=Path("audio_outputs/single-voice")
root.mkdir(parents=True,exist_ok=True)
ref=Path("reference/narration_full_sarcastic.mp3")
if not ref.exists():
    matches=list(Path("reference").rglob("narration_full_sarcastic.mp3"))
    if not matches: raise RuntimeError("Reference narration missing")
    ref=matches[0]
refwav=root/"reference.wav"
subprocess.run(["ffmpeg","-y","-i",str(ref),"-t","12","-ac","1","-ar","24000",str(refwav)],check=True)
torch.set_num_threads(4)
torch.manual_seed(42)
model=Qwen3TTSModel.from_pretrained("Qwen/Qwen3-TTS-12Hz-1.7B-Base",device_map="cpu",dtype=torch.float32)
# One fixed speaker embedding for every segment. X-vector mode needs no transcript.
prompt=model.create_voice_clone_prompt(ref_audio=str(refwav),x_vector_only_mode=True)
parts=chunk_text(SOURCE.read_text(encoding="utf-8"),440)
arrays=[]; sr0=None
for i,part in enumerate(parts,1):
    print(f"Chunk {i}/{len(parts)}",flush=True)
    wavs,sr=model.generate_voice_clone(text=part,language="English",voice_clone_prompt=prompt,do_sample=False,max_new_tokens=4096,non_streaming_mode=True)
    a=np.asarray(wavs[0],dtype=np.float32).reshape(-1)
    if not a.size or not np.isfinite(a).all(): raise RuntimeError("Invalid audio")
    if sr0 is None: sr0=sr
    if sr!=sr0: raise RuntimeError("Sample rate changed")
    arrays.append(a)
raw=root/"narration_single_voice.wav"
sf.write(raw,np.concatenate(arrays),sr0)
out=root/"narration_single_voice.mp3"
subprocess.run(["ffmpeg","-y","-i",str(raw),"-af","loudnorm=I=-16:TP=-1.5:LRA=11","-b:a","192k",str(out)],check=True)
subprocess.run(["ffmpeg","-y","-i",str(out),"-t","30","-c:a","libmp3lame","-b:a","192k",str(root/"preview_30s.mp3")],check=True)
