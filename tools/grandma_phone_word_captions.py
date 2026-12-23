#!/usr/bin/env python3
"""Word-align the Grandma Phone narration and export Reddit-storytime captions."""
import json, re, subprocess
from pathlib import Path
import whisperx

ROOT = Path("work")
AUDIO = ROOT / "grandma_phone_narration.mp3"
OUT = Path("artifacts/grandma-phone-captions")
OUT.mkdir(parents=True, exist_ok=True)

device = "cpu"
audio = whisperx.load_audio(str(AUDIO))
model = whisperx.load_model("small", device, compute_type="int8")
transcript = model.transcribe(audio, batch_size=4)
align_model, metadata = whisperx.load_align_model(language_code="en", device=device)
aligned = whisperx.align(transcript["segments"], align_model, metadata, audio, device,
                         return_char_alignments=False)

words = []
for seg in aligned["segments"]:
    for w in seg.get("words", []):
        word = (w.get("word") or "").strip()
        if word and w.get("start") is not None and w.get("end") is not None:
            words.append({"word": word, "start": float(w["start"]), "end": float(w["end"])})
if not words:
    raise RuntimeError("No aligned word timestamps returned.")

def stamp(t):
    cs = max(0, round(t * 100))
    h, rem = divmod(cs, 360000); m, rem = divmod(rem, 6000); s, c = divmod(rem, 100)
    return f"{h}:{m:02d}:{s:02d}.{c:02d}"

def ass_time(t):
    cs = max(0, round(t * 100))
    h, rem = divmod(cs, 360000); m, rem = divmod(rem, 6000); s, c = divmod(rem, 100)
    return f"{h}:{m:02d}:{s:02d}.{c:02d}"

def clean(s):
    return re.sub(r"([{}])", r"\\\1", s)

# Four-word caption beats; each beat retains the previous beat as a smaller
# upper line, while karaoke highlighting advances word-by-word on the new line.
chunks = [words[i:i+4] for i in range(0, len(words), 4)]
srt = []
for i, chunk in enumerate(chunks):
    start = chunk[0]["start"]
    end = chunks[i+1][0]["start"] if i+1 < len(chunks) else chunk[-1]["end"] + 0.25
    previous = " ".join(x["word"] for x in chunks[i-1]) if i else ""
    current = " ".join(x["word"] for x in chunk)
    body = (previous + "\n" if previous else "") + current
    srt.append(f"{i+1}\n{stamp(start)} --> {stamp(max(start+0.12,end))}\n{body}\n")
(OUT / "Grandmas_Phone_Reddit_Storytime_Progressive.srt").write_text("\n".join(srt), encoding="utf-8")

header = """[Script Info]
Title: Grandma's Phone - Reddit Storytime Word Karaoke
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: Main,Arial,92,&H00FFFFFF,&H0000D7FF,&H00111111,&H99000000,-1,0,0,0,100,100,1,0,1,7,2,2,70,70,420,1
Style: Previous,Arial,60,&H00E6E6E6,&H00E6E6E6,&H00111111,&H99000000,-1,0,0,0,100,100,1,0,1,5,1,8,70,70,535,1

[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text
"""
events = []
for i, chunk in enumerate(chunks):
    start = chunk[0]["start"]
    end = chunks[i+1][0]["start"] if i+1 < len(chunks) else chunk[-1]["end"] + 0.35
    if end <= start: end = start + 0.2
    prev = ""
    if i:
        prev = r"{\an8}" + clean(" ".join(x["word"] for x in chunks[i-1]))
    karaoke = []
    for w in chunk:
        dur = max(1, round((w["end"] - w["start"]) * 100))
        karaoke.append(r"{\k" + str(dur) + "}" + clean(w["word"]))
    line = " ".join(karaoke)
    if prev:
        line = r"{\an8\fs60\c&H00E6E6&}" + prev + r"\N{\an2\fs92\c&H00FFFFFF&}" + line
    else:
        line = r"{\an2}" + line
    events.append(f"Dialogue: 0,{ass_time(start)},{ass_time(end)},Main,,0,0,0,,{line}")
(OUT / "Grandmas_Phone_Reddit_Storytime_Karaoke.ass").write_text(header + "\n".join(events) + "\n", encoding="utf-8")
(OUT / "word_timing.json").write_text(json.dumps(words, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
report = {"audio_duration_seconds": round(len(audio)/16000, 3), "aligned_words": len(words),
          "caption_beats": len(chunks), "alignment_model": "WhisperX small + English forced alignment",
          "files": ["Grandmas_Phone_Reddit_Storytime_Progressive.srt",
                    "Grandmas_Phone_Reddit_Storytime_Karaoke.ass", "word_timing.json"]}
(OUT / "caption_verification.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
print(json.dumps(report, indent=2))
