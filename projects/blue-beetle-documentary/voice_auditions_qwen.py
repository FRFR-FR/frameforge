#!/usr/bin/env python3
from pathlib import Path
import subprocess
import numpy as np
import soundfile as sf
import torch
from qwen_tts import Qwen3TTSModel

TEXT = "The Blue Beetle most people recognise is not the Blue Beetle who started it all. Before Jaime Reyes ever met the scarab, before Ted Kord turned invention into a superhero identity, there was another hero wearing that name. He was a masked police officer from the late nineteen-thirties. Three very different heroes. One name. And a first chapter that is still hiding in the story."
MODEL_ID = "Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice"

def main():
    out = Path("build/voice-auditions/qwen3")
    out.mkdir(parents=True, exist_ok=True)
    torch.set_num_threads(4)
    device = "cuda:0" if torch.cuda.is_available() else "cpu"
    dtype = torch.bfloat16 if device.startswith("cuda") else torch.float32
    print(f"Loading {MODEL_ID} on {device}", flush=True)
    model = Qwen3TTSModel.from_pretrained(MODEL_ID, device_map=device, dtype=dtype)
    auditions = [
        ("Ryan", "Speak like a cinematic documentary storyteller. Build suspense immediately, then deliver the key phrases with energetic emphasis and a strong rhythmic drive. Use expressive pitch changes, crisp diction and natural pauses. Sound curious and engaged with restrained emphasis and natural variation; do not use an excited or theatrical delivery."),
        ("Aiden", "Use a natural, confident, conversational documentary style. Sound curious and engaged, with warm emphasis on the surprising reveal. Vary pitch and pacing naturally, keep the delivery clear and human, and avoid a flat announcer voice.")
    ]
    for speaker, instruct in auditions:
        audio_list, sample_rate = model.generate_custom_voice(
            text=TEXT, language="English", speaker=speaker, instruct=instruct
        )
        if not audio_list:
            raise RuntimeError(f"No Qwen audio returned for {speaker}")
        audio = np.asarray(audio_list[0], dtype=np.float32).reshape(-1)
        if not audio.size or not np.isfinite(audio).all():
            raise RuntimeError(f"Invalid Qwen audio for {speaker}")
        wav = out / f"qwen3-{speaker.lower()}.wav"
        mp3 = out / f"qwen3-{speaker.lower()}.mp3"
        sf.write(wav, audio, int(sample_rate), subtype="PCM_16")
        subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-y","-i",str(wav),
                        "-c:a","libmp3lame","-b:a","160k",str(mp3)], check=True)
        wav.unlink(missing_ok=True)
        print(f"Created {mp3}", flush=True)

if __name__ == "__main__":
    main()
