import os, subprocess
import numpy as np
import soundfile as sf
import torch
from qwen_tts import Qwen3TTSModel

SOURCE = "audio_outputs/crimes-full/narration.mp3"
OUT = "audio_outputs/crimes-three-voice-remake"
os.makedirs(OUT, exist_ok=True)

# The three references are sampled directly from the original narration:
# Voice A: 04:20–04:25, Voice B: 01:50–01:55, Voice C: 02:01–02:06.
refs = [
    ("voice_a_0420.wav", 260),
    ("voice_b_0150.wav", 110),
    ("voice_c_0201.wav", 121),
]
for name, start in refs:
    subprocess.run([
        "ffmpeg", "-y", "-ss", str(start), "-t", "5", "-i", SOURCE,
        "-vn", "-ac", "1", "-ar", "24000", "-c:a", "pcm_s16le",
        os.path.join(OUT, name)
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

# Emotion tags have deliberately been removed. Each block uses only its
# corresponding sampled voice reference, with no emotional/style instruction.
blocks = [
    (
        os.path.join(OUT, "voice_a_0420.wav"),
        "Poisoned rivers. Children eating radiation. A banana company with its own death squad problem. If you've ever thought a giant corporation might not have your best interests at heart, don't worry, because it's so much worse than that. "
        "These are companies whose products have been in your kitchen, your bathroom, your lungs and your pocket. And almost all of them are still doing great."
    ),
    (
        os.path.join(OUT, "voice_b_0150.wav"),
        "So to find out which one is the most evil company ever, we're going to have to open every file. Stick around, because the last one is probably in your hand right now. "
        "Let's start gently. With a nice healthy breakfast."
    ),
    (
        os.path.join(OUT, "voice_c_0201.wav"),
        "Quaker Oats. You know the guy. Big hat, rosy cheeks, the face of a man who has never done anything wrong. Fun fact, the company has no connection to the actual Quakers. They just thought it made them look honest. So we're off to a great start. "
        "In the nineteen forties, Quaker has a serious problem, which is Cream of Wheat. When your entire business is warm mush."
    ),
]

print("Loading Qwen3-TTS Base voice-clone model...", flush=True)
model = Qwen3TTSModel.from_pretrained(
    "Qwen/Qwen3-TTS-12Hz-1.7B-Base",
    device_map="cpu",
    dtype=torch.float32,
)

parts = []
for idx, (ref_path, text) in enumerate(blocks, 1):
    print(f"Generating voice block {idx}/3 from {os.path.basename(ref_path)}", flush=True)
    wavs, sr = model.generate_voice_clone(
        text=text,
        language="English",
        ref_audio=ref_path,
        x_vector_only_mode=True,
        do_sample=True,
        max_new_tokens=2048,
    )
    part_path = os.path.join(OUT, f"part_{idx}.wav")
    sf.write(part_path, wavs[0], sr)
    parts.append((wavs[0].astype(np.float32), sr))
    print(f"Block {idx}: {len(wavs[0])/sr:.2f}s", flush=True)

# Resample only if the model returns inconsistent sample rates.
target_sr = parts[0][1]
if any(sr != target_sr for _, sr in parts):
    import librosa
    parts = [(librosa.resample(w, orig_sr=sr, target_sr=target_sr), target_sr)
             for w, sr in parts]

joined = np.concatenate([w for w, _ in parts])
joined_path = os.path.join(OUT, "first_minute_raw.wav")
sf.write(joined_path, joined, target_sr)
duration = len(joined) / target_sr
print(f"Untrimmed duration: {duration:.2f}s", flush=True)

# Fit to exactly 60 seconds without changing pitch; pad if the generated
# speech happens to be shorter, then trim precisely at 60 seconds.
if duration > 60:
    speed = duration / 60.0
    subprocess.run([
        "ffmpeg", "-y", "-i", joined_path, "-af",
        f"atempo={speed:.8f},loudnorm=I=-14:TP=-1.5",
        "-t", "60", "-ar", str(target_sr), "-b:a", "192k",
        os.path.join(OUT, "first-minute-three-voices.mp3")
    ], check=True)
else:
    subprocess.run([
        "ffmpeg", "-y", "-i", joined_path, "-af",
        "apad,loudnorm=I=-14:TP=-1.5", "-t", "60",
        "-ar", str(target_sr), "-b:a", "192k",
        os.path.join(OUT, "first-minute-three-voices.mp3")
    ], check=True)

subprocess.run([
    "ffprobe", "-v", "error", "-show_entries", "format=duration,size",
    "-of", "default=noprint_wrappers=1",
    os.path.join(OUT, "first-minute-three-voices.mp3")
], check=True)
