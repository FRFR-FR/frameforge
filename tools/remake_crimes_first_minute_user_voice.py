import os
import subprocess
import numpy as np
import soundfile as sf
import torch
from qwen_tts import Qwen3TTSModel

OUT = "audio_outputs/crimes-user-voice-remake"
os.makedirs(OUT, exist_ok=True)

# Rebuilt from the user's supplied recording and their direct correction.
# One fixed, emotionally neutral delivery is used for every chunk.
VOICE_DESCRIPTION = """Use a lighter, more natural version of the speaker in the supplied reference recording. The voice should sound like an adult masculine English-speaking person speaking naturally in a quiet room, not like a deep narrator, trailer voice, radio host, audiobook performer, or synthetic announcer.

Keep the vocal weight light-to-medium: noticeably less chest-heavy and less bass-dense than the previous generated take. Reduce the thick, dark lower-mid emphasis. Use a more open, forward, clear resonance with gentle upper-mid presence, while keeping the voice comfortably masculine and grounded. Do not make it high-pitched, thin, nasal, breathy, whispery, or artificially bright. The reference voice has a naturally low-to-mid speaking register; preserve its identity and natural pitch movement rather than forcing a higher pitch. The important change is lighter vocal weight and a more open, human timbre, not a dramatic pitch shift.

Sound genuinely human and conversational. Preserve subtle natural irregularities in timing, connected speech, breath placement, consonant release, vowel transitions, and phrase rhythm. Avoid perfectly even syllable timing, over-clean articulation, robotic smoothness, clipped word boundaries, exaggerated enunciation, or a polished voice-over sheen. Let phrases flow as ordinary spontaneous speech while remaining clearly intelligible. Use a moderate, steady documentary pace with small natural pauses where the sentence requires them.

DELIVERY MUST REMAIN ONE CONSISTENT NEUTRAL MODE FROM THE FIRST WORD TO THE LAST. No emotional tags, no emotional acting, no changes in mood, no excitement, anger, sarcasm, suspense, sadness, enthusiasm, dramatic emphasis, or character performance. Do not infer emotion from the wording. Read every sentence in the same calm, plain, matter-of-fact neutral manner. Keep the same vocal identity, light vocal weight, resonance, speaking distance, pace, and neutral delivery across all generated chunks.

Do not impose a regional accent that is not clearly present in the reference. Do not add music, sound effects, reverb, echo, chorus, telephone filtering, radio processing, artificial rasp, vocal fry, or synthetic gloss. Prioritize a believable human conversational voice over a polished or theatrical narration sound."""

# Opening narration text. No emotion labels or performance tags are passed to TTS.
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
    print(f"Generating neutral voice block {i}/{len(TEXT_BLOCKS)}...", flush=True)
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

# Preserve natural pacing; apply only a modest tempo correction when necessary.
if duration > 60:
    tempo = duration / 60.0
    if tempo > 1.12:
        raise RuntimeError(
            f"Generated narration is {duration:.1f}s; refusing a large speed-up "
            f"({tempo:.2f}x), which would damage natural delivery."
        )
    audio_filter = f"atempo={tempo:.6f},loudnorm=I=-16:TP=-1.5"
else:
    audio_filter = "apad,loudnorm=I=-16:TP=-1.5"

final_path = os.path.join(OUT, "first-minute-user-voice-neutral.mp3")
run([
    "ffmpeg", "-y", "-i", raw_path,
    "-af", audio_filter, "-t", "60",
    "-ar", str(sample_rate), "-b:a", "192k", final_path
])
run([
    "ffprobe", "-v", "error", "-show_entries", "format=duration,size",
    "-of", "default=noprint_wrappers=1", final_path
])
with open(os.path.join(OUT, "voice-description-neutral.txt"), "w", encoding="utf-8") as f:
    f.write(VOICE_DESCRIPTION + "\n")
print("Finished: " + final_path, flush=True)
