#!/usr/bin/env python3
"""Generate a Reddit-style storytime voiceover with Kokoro."""
from pathlib import Path
import json, subprocess
import numpy as np
import soundfile as sf
from kokoro import KPipeline

ROOT = Path("audio_requests")
OUT = Path("build/grandma-phone-narration")
OUT.mkdir(parents=True, exist_ok=True)
text = (ROOT / "grandma_phone_storytime.txt").read_text(encoding="utf-8").strip()
pipeline = KPipeline(lang_code="a")
parts = []
for _gs, _ps, audio in pipeline(text, voice="am_adam", speed=1.06, split_pattern=r"(?<=[.!?])\\s+"):
    if audio is not None:
        arr = np.asarray(audio, dtype=np.float32).reshape(-1)
        if arr.size:
            parts.append(arr)
if not parts:
    raise RuntimeError("Kokoro returned no narration audio.")
audio = np.concatenate(parts)
peak = float(np.max(np.abs(audio)))
if peak > 0:
    audio *= min(1.0, 0.92 / peak)
wav = OUT / "grandma_phone_narration_24k.wav"
mp3 = OUT / "grandma_phone_narration.mp3"
sf.write(wav, audio, 24000, subtype="PCM_16")
subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-y","-i",str(wav),"-af","aresample=48000","-ac","2","-c:a","libmp3lame","-b:a","192k",str(mp3)],check=True)
wav.unlink(missing_ok=True)
duration = len(audio) / 24000
report = {
  "project":"Grandma Phone Reddit Storytime",
  "voice_engine":"Kokoro",
  "voice_id":"am_adam",
  "voice_style":"American male Reddit storytime; conversational, brisk, lightly dramatic",
  "speed":1.06,
  "duration_seconds":round(duration,3),
  "sample_rate_hz":48000,
  "channels":2,
  "script_file":"audio_requests/grandma_phone_storytime.txt"
}
(OUT / "narration_metadata.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
print(json.dumps({"mp3":str(mp3),"duration_seconds":round(duration,3),"voice":"Kokoro am_adam"},indent=2))
