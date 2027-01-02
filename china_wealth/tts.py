"""Qwen3 narration. Usage: tts.py gen <shard> <nshards> | tts.py pick"""
import glob, hashlib, json, os, re, sys, pathlib
import numpy as np, soundfile as sf
SHA = "b146f0996364411090ca26daeed80211944243dc2311dedb74a04154542dd317"

def chunks(merge=True, path="script.txt"):
    out, cur, sec = [], [], None
    def flush():
        if cur: out.append({"sec": sec, "lines": [c[0] for c in cur], "text": " ".join(c[1] for c in cur)}); cur.clear()
    n = 0
    for raw in open(path, encoding="utf-8"):
        raw = raw.strip()
        if raw.startswith("## "): flush(); sec = raw[3:]; continue
        if not raw or raw.startswith("#"): continue
        t = raw.split("||")[0].strip()
        t = re.sub(r"\{[^|}]*\|([^}]*)\}", r"\1", t).replace("*", "")
        cur.append((n, t)); n += 1
        words = sum(len(c[1].split()) for c in cur)
        if words >= 38 and t[-1] in ".?!": flush()
        elif words >= 60: flush()
    flush()
    if merge:   # a very short passage on its own drifts in tone, so read it with its neighbour
        m = []
        for c in out:
            if m and m[-1]["sec"] == c["sec"] and len(c["text"].split()) < 12:
                m[-1] = {"sec": c["sec"], "lines": m[-1]["lines"] + c["lines"], "text": m[-1]["text"] + " " + c["text"]}
            else: m.append(c)
        return m
    return out

def gen(shard, n):
    import torch
    from qwen_tts import Qwen3TTSModel
    assert hashlib.sha256(open("voice.pt", "rb").read()).hexdigest() == SHA, "voice file changed"
    items = torch.load("voice.pt", map_location="cpu", weights_only=False)   # inspected: one tensor + one dataclass
    for it in items: it.ref_spk_embedding = it.ref_spk_embedding.float()
    target = items[0].ref_spk_embedding
    torch.set_num_threads(os.cpu_count())
    m = Qwen3TTSModel.from_pretrained("Qwen/Qwen3-TTS-12Hz-1.7B-Base", device_map="cpu", dtype=torch.float32)
    os.makedirs("takes", exist_ok=True)
    only = json.load(open("todo.json")) if os.path.exists("todo.json") else None
    for i, c in enumerate(chunks()):
        if i % n != shard or (only is not None and i not in only): continue
        for k, seed in enumerate((1234, 777, 4321)[: 3 if only is not None else 2]):
            torch.manual_seed(seed)
            w, sr = m.generate_voice_clone(text=c["text"], language="English", voice_clone_prompt=items,
                                           max_new_tokens=1200, temperature=0.7, subtalker_temperature=0.7)
            p = f"takes/{i:03d}_{k}.wav"; sf.write(p, w[0], sr)
            e = m.create_voice_clone_prompt(ref_audio=p, x_vector_only_mode=True)[0].ref_spk_embedding.float()
            sim = float(torch.nn.functional.cosine_similarity(e, target, dim=0))
            json.dump({"sim": sim, "dur": len(w[0]) / sr, "words": len(c["text"].split())}, open(p[:-4] + ".json", "w"))
            print(i, k, f"{len(w[0])/sr:.1f}s sim={sim:.3f}", flush=True)

def norm(s): return re.sub(r"[^a-z0-9 ]", "", s.lower().replace("-", " ")).split()

def pick():
    import difflib, librosa, pyloudnorm
    from faster_whisper import WhisperModel
    asr = WhisperModel("small.en", device="cpu", compute_type="int8")
    C = chunks(); info = []
    for i, c in enumerate(C):
        for p in sorted(glob.glob(f"takes/{i:03d}_*.wav")):
            k = int(p[-5]); d = json.load(open(p[:-4] + ".json"))
            y, sr = librosa.load(p, sr=16000)
            f0 = librosa.yin(y, fmin=60, fmax=350, sr=sr, frame_length=1024)
            rms = librosa.feature.rms(y=y, frame_length=1024, hop_length=256)[0]
            v = f0[:len(rms)][rms[:len(f0)] > rms.max() * 0.15]
            segs, _ = asr.transcribe(y, word_timestamps=True, language="en")
            words = [(w.word.strip(), w.start, w.end) for s in segs for w in s.words]
            acc = difflib.SequenceMatcher(None, norm(c["text"]), norm(" ".join(w[0] for w in words))).ratio()
            d.update(i=i, k=k, path=p, f0=float(np.median(v)), rate=d["words"] / d["dur"], acc=acc, asr=words)
            info.append(d)
    mf0 = np.median([d["f0"] for d in info]); mr = np.median([d["rate"] for d in info]); ms = np.median([d["sim"] for d in info])
    def score(d):   # higher = closer to the one target voice and closer to the script
        return d["acc"] * 3 - abs(d["f0"] - mf0) / mf0 * 2 - abs(d["rate"] - mr) / mr + (d["sim"] - ms) * 2
    meter = pyloudnorm.Meter(24000)
    full, t, marks, report = [], 0.0, [], []
    sr = 24000
    for i, c in enumerate(C):
        d = max((x for x in info if x["i"] == i), key=score)
        y, _ = librosa.load(d["path"], sr=sr)
        idx = librosa.effects.split(y, top_db=42)
        a, b = max(0, idx[0][0] - int(.05 * sr)), min(len(y), idx[-1][1] + int(.12 * sr))
        y = y[a:b]
        y = y * 10 ** ((-18 - meter.integrated_loudness(y)) / 20)      # every chunk at the same loudness
        fade = int(.012 * sr); y[:fade] *= np.linspace(0, 1, fade); y[-fade:] *= np.linspace(1, 0, fade)
        gap = 0.8 if i and C[i - 1]["sec"] != c["sec"] else 0.22
        full.append(np.zeros(int(gap * sr))); t += int(gap * sr) / sr
        marks.append({"i": i, "sec": c["sec"], "lines": c["lines"], "start": t, "end": t + len(y) / sr,
                      "words": [[w, s - a / sr + t, e - a / sr + t] for w, s, e in d["asr"]]})
        report.append({k: d[k] for k in ("i", "k", "acc", "sim", "f0", "rate")})
        full.append(y); t += len(y) / sr
    full.append(np.zeros(sr * 2))
    os.makedirs("out", exist_ok=True)
    y = np.concatenate(full); y = np.clip(y, -0.97, 0.97)
    sf.write("out/narration.wav", y, sr)
    json.dump(marks, open("out/marks.json", "w"))
    json.dump({"median_f0": float(mf0), "median_rate": float(mr), "duration": len(y) / sr, "chunks": report}, open("out/voice_report.json", "w"), indent=1)
    print("duration", len(y) / sr)


def remap(old_script):
    """Reuse saved takes whose text is unchanged; list the rest in todo.json."""
    import shutil
    old = {c["text"]: i for i, c in enumerate(chunks(False, old_script))}
    os.makedirs("takes", exist_ok=True); todo = []
    for i, c in enumerate(chunks()):
        j = old.get(c["text"])
        if j is None: todo.append(i); continue
        for f in glob.glob(f"old/{j:03d}_*"): shutil.copy(f, f"takes/{i:03d}_{f.rsplit('_', 1)[1]}")
    json.dump(todo, open("todo.json", "w")); print("regenerate", todo)

if __name__ == "__main__":
    if sys.argv[1] == "gen": gen(int(sys.argv[2]), int(sys.argv[3]))
    elif sys.argv[1] == "remap": remap(sys.argv[2])
    else: pick()
