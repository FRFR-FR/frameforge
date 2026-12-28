import os
import subprocess
import numpy as np
import soundfile as sf
import torch
from qwen_tts import Qwen3TTSModel

OUT = "audio_outputs/crimes-user-voice-remake"
os.makedirs(OUT, exist_ok=True)

VOICE_DESCRIPTION = "Voice profile derived from the supplied recording: an adult masculine-sounding English-speaking voice with a naturally low-to-mid speaking register. Acoustic sampling across several portions of the recording places the central speaking pitch around roughly 100–120 Hz, with natural phrase-level movement into higher notes and occasional lower voiced notes; do not flatten this into a monotone or exaggerate it into a bass announcer. The vocal identity should feel grounded, mature, close-miked, and human, with a compact, centered resonance and a warm lower-mid body. Keep the upper-mid presence clear enough for consonants and word endings to remain intelligible, without a sharp, piercing, nasal, metallic, or overly bright edge. Preserve a natural amount of vocal grain and breath texture; do not add artificial rasp, vocal fry, breathiness, whispering, hoarseness, or theatrical gravel.\n\nUse an ordinary conversational speaking volume and a steady, controlled projection, as if the speaker is addressing one listener at close range. Articulation should be precise but not over-enunciated: consonants are clean, vowels remain connected and natural, and word boundaries should sound fluent rather than clipped. Use relaxed connected speech, subtle natural pauses at clause boundaries, and a moderate-to-brisk documentary narration pace that remains easy to follow. The rhythm should feel spontaneous and spoken, not metronomic, sing-song, announcer-like, or audiobook-grandiose. Keep pitch movement restrained and believable, with small rises and falls that follow sentence syntax rather than emotional performance.\n\nDo not impose a specific American, British, or other regional accent. Retain a natural, internally consistent English accent rather than forcing a prestige accent or exaggerating regional markers. Maintain the same perceived speaker identity, vocal weight, resonance, articulation, pacing, and recording distance throughout every generated segment. The overall result should sound like one real adult speaker recorded cleanly in a quiet room: present, intelligible, grounded, conversational, and consistent. No music, sound effects, reverb, echo, chorus, telephone filtering, studio-radio processing, or synthetic sheen. No emotional tags or emotional acting; read the supplied narration plainly and naturally, with consistent delivery throughout."

# Exact opening narration supplied by the user. Emotion tags are intentionally omitted.
TEXT_BLOCKS = [
    "Poisoned rivers. Children eating radiation. A banana company with its own death squad problem. If you've ever thought a giant corporation might not have your best interests at heart, don't worry, because it's so much worse than that.",
    "These are companies whose products have been in your kitchen, your bathroom, your lungs and your pocket. And almost all of them are still doing great. So to find out which one is the most evil company ever, we're going to have to open every file. Stick around, because the last one is probably in your hand right now.",
    "Let's start gently. With a nice healthy breakfast. Quaker Oats. You know the guy. Big hat, rosy cheeks, the face of a man who has never done anything wrong. Fun fact, the company has no connection to the actual Quakers. They just thought it made them look honest. So we're off to a great start."
]

def run(cmd):
    subprocess.run(cmd, check=True)

print("Loading Qwen3-TTS VoiceDesign model on CPU...", flush=True)
model = Qwen3TTSModel.from_pretrained(
    "Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign",
    device_map="cpu",
    dtype=torch.float32,
)

parts = []
sample_rate = None
for i, text in enumerate(TEXT_BLOCKS, 1):
    print(f"Generating block {i}/{len(TEXT_BLOCKS)} with the user's voice profile...", flush=True)
    wavs, sr = model.generate_voice_design(
        text=text,
        instruct=VOICE_DESCRIPTION,
        language="English",
        do_sample=True,
        max_new_tokens=2048,
    )
    audio = np.asarray(wavs[0], dtype=np.float32)
    if sample_rate is None:
        sample_rate = sr
    elif sr != sample_rate:
        raise RuntimeError(f"Inconsistent sample rates: {sample_rate} and {sr}")
    path = os.path.join(OUT, f"block_{i}.wav")
    sf.write(path, audio, sr)
    parts.append(audio)
    print(f"Block {i}: {len(audio)/sr:.2f}s", flush=True)

joined = np.concatenate(parts)
raw_path = os.path.join(OUT, "first_minute_raw.wav")
sf.write(raw_path, joined, sample_rate)
duration = len(joined) / sample_rate
print(f"Generated speech duration: {duration:.2f}s", flush=True)

# Keep natural pacing; only apply a small tempo adjustment if the speech exceeds 60s.
if duration > 60:
    tempo = duration / 60.0
    if tempo > 1.18:
        raise RuntimeError(
            f"Generated narration is {duration:.1f}s; refusing to speed it up by {tempo:.2f}x. "
            "Shorten/rechunk the script instead."
        )
    audio_filter = f"atempo={tempo:.6f},loudnorm=I=-16:TP=-1.5"
else:
    audio_filter = "apad,loudnorm=I=-16:TP=-1.5"

final_path = os.path.join(OUT, "first-minute-user-voice.mp3")
run([
    "ffmpeg", "-y", "-i", raw_path,
    "-af", audio_filter, "-t", "60",
    "-ar", str(sample_rate), "-b:a", "192k", final_path
])
run([
    "ffprobe", "-v", "error", "-show_entries", "format=duration,size",
    "-of", "default=noprint_wrappers=1", final_path
])
with open(os.path.join(OUT, "voice-description.txt"), "w", encoding="utf-8") as f:
    f.write(VOICE_DESCRIPTION + "\n")
print("Finished: " + final_path, flush=True)
