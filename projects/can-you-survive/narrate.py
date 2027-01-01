#!/usr/bin/env python3
"""One fixed Qwen3 speaker embedding for every line. `narrate.py gen SHARD N` or `narrate.py join`."""
import glob, hashlib, json, pathlib, subprocess, sys
import numpy as np, soundfile as sf

HERE = pathlib.Path(__file__).parent
VOICE_SHA = "b146f0996364411090ca26daeed80211944243dc2311dedb74a04154542dd317"
MODEL = "Qwen/Qwen3-TTS-12Hz-1.7B-Base"

def script():
    rows, chap = [], None
    for s in (HERE / "narration.txt").read_text(encoding="utf-8").splitlines():
        if s.startswith("# "): chap = s[2:].strip()
        elif s.strip(): rows.append((chap, s.strip()))
    return rows

def gen(shard, n):
    import torch
    from qwen_tts import Qwen3TTSModel
    voice = pathlib.Path("Mein_qwen3_voice_profile.pt")
    assert hashlib.sha256(voice.read_bytes()).hexdigest() == VOICE_SHA, "voice profile is not the inspected file"
    prompt = torch.load(voice, map_location="cpu", weights_only=False)
    ref = prompt[0].ref_spk_embedding.float(); prompt[0].ref_spk_embedding = ref
    model = Qwen3TTSModel.from_pretrained(MODEL, device_map="cpu", dtype=torch.float32)
    out = pathlib.Path("audio"); out.mkdir(exist_ok=True)
    for i, (_, line) in enumerate(script()):
        if i % n != shard: continue
        words, best = len(line.split()), None
        for attempt in range(5):
            torch.manual_seed(1234 + attempt)
            wavs, sr = model.generate_voice_clone(text=line, language="English", voice_clone_prompt=prompt,
                max_new_tokens=600, temperature=0.65, subtalker_temperature=0.65)
            w = np.asarray(wavs[0], np.float32).reshape(-1)
            loud = np.flatnonzero(np.abs(w) > 0.01)
            if loud.size: w = w[max(0, loud[0] - int(.04 * sr)): loud[-1] + int(.12 * sr)]
            e = model.create_voice_clone_prompt(ref_audio=(w, sr), x_vector_only_mode=True)[0].ref_spk_embedding.float().cpu()
            sim = float(torch.nn.functional.cosine_similarity(e, ref, dim=0))
            wps = words / (len(w) / sr)
            ok_pace = 1.7 <= wps <= 3.9
            score = sim - (0 if ok_pace else 1)
            if best is None or score > best[0]: best = (score, w, sr, sim, wps, attempt)
            print(i, attempt, f"sim={sim:.3f} wps={wps:.2f}", flush=True)
            if ok_pace and sim >= 0.90: break
        _, w, sr, sim, wps, attempt = best
        sf.write(out / f"{i:03d}.wav", w, sr)
        (out / f"{i:03d}.json").write_text(json.dumps({"i": i, "sim": round(sim, 4), "wps": round(wps, 2), "attempt": attempt}))

def join():
    rows = script()
    parts, timing, t, sr = [], [], 0.0, None
    for i, (chap, line) in enumerate(rows):
        w, r = sf.read(f"parts/{i:03d}.wav", dtype="float32"); sr = sr or r; assert r == sr
        meta = json.load(open(f"parts/{i:03d}.json"))
        gap = 1.6 if i + 1 < len(rows) and rows[i + 1][0] != chap else 0.38
        dur = len(w) / sr + gap
        timing.append({**meta, "chapter": chap, "text": line, "start": round(t, 3), "speech": round(len(w) / sr, 3), "dur": round(dur, 3)})
        parts += [w, np.zeros(int(round(gap * sr)), np.float32)]; t += dur
    sf.write("narration.wav", np.concatenate(parts), sr, subtype="PCM_16")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", "narration.wav", "-af", "highpass=f=70,loudnorm=I=-16:TP=-1.5",
                    "-ar", "48000", "-b:a", "192k", "Can_You_Survive_narration.mp3"], check=True)
    json.dump(timing, open("timings.json", "w"), indent=1)
    sims = [x["sim"] for x in timing]
    print(f"{len(timing)} lines, {t/60:.2f} min, voice similarity min {min(sims):.3f} median {np.median(sims):.3f}")

if __name__ == "__main__":
    gen(int(sys.argv[2]), int(sys.argv[3])) if sys.argv[1] == "gen" else join()
