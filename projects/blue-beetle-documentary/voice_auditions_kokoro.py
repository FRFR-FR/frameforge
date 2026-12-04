#!/usr/bin/env python3
from pathlib import Path
import subprocess
import numpy as np
import soundfile as sf
from kokoro import KPipeline

TEXT = "The Blue Beetle most people recognise is not the Blue Beetle who started it all. Before Jaime Reyes ever met the scarab, before Ted Kord turned invention into a superhero identity, there was another hero wearing that name. He was a masked police officer from the late nineteen-thirties. Three very different heroes. One name. And a first chapter that is still hiding in the story."
VOICES = ["am_echo", "am_fenrir", "af_heart"]

def main():
    out = Path("build/voice-auditions/kokoro")
    out.mkdir(parents=True, exist_ok=True)
    pipe = KPipeline(lang_code="a")
    for voice in VOICES:
        chunks = []
        for _g, _p, audio in pipe(TEXT, voice=voice, speed=1.0,
                                  split_pattern=r"(?<=[.!?])\\s+"):
            if audio is None:
                continue
            if hasattr(audio, "detach"):
                audio = audio.detach().cpu().numpy()
            arr = np.asarray(audio, dtype=np.float32).reshape(-1)
            if arr.size and np.isfinite(arr).all():
                chunks.append(arr)
        if not chunks:
            raise RuntimeError(f"No audio returned for {voice}")
        wav = out / f"kokoro-{voice}.wav"
        mp3 = out / f"kokoro-{voice}.mp3"
        sf.write(wav, np.concatenate(chunks), 24000, subtype="PCM_16")
        subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-y","-i",str(wav),
                        "-c:a","libmp3lame","-b:a","160k",str(mp3)], check=True)
        wav.unlink(missing_ok=True)
        print(f"Created {mp3}", flush=True)

if __name__ == "__main__":
    main()
