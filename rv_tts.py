"""One voice only: Qwen3-TTS CustomVoice 'Ryan', same sarcastic direction on every line."""
import sys, torch, soundfile as sf
from qwen_tts import Qwen3TTSModel
from common import ROOT, load

VOICE = "Ryan"
STYLE = ("Speak as a dry, sarcastic, witty comedy narrator. Energetic, clear, quick paced, "
         "with a smug little pause before each punchline.")

sec = next(s for s in load() if s["id"] == sys.argv[1])
out = ROOT / "audio" / sec["id"]
out.mkdir(parents=True, exist_ok=True)
model = Qwen3TTSModel.from_pretrained("Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice", device_map="cpu", dtype=torch.float32)
for i, line in enumerate(sec["lines"]):
    torch.manual_seed(1234)
    wavs, sr = model.generate_custom_voice(text=line, language="English", speaker=VOICE,
                                           instruct=STYLE, max_new_tokens=1024)
    sf.write(out / f"{i:03d}.wav", wavs[0], sr)
    print(sec["id"], i + 1, "/", len(sec["lines"]), f"{len(wavs[0]) / sr:.1f}s", flush=True)
