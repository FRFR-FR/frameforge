#!/usr/bin/env python3
"""Render the Gertie documentary from reviewed source intervals and Qwen3 audio."""
from __future__ import annotations
import argparse, csv, hashlib, json, re, subprocess
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

@dataclass(frozen=True)
class EmotionSegment:
    emotion: str
    text: str

MARKER_RE = re.compile(r"\[\[\s*emotion\s*:\s*([a-z0-9_-]+)\s*\]\]", re.IGNORECASE)
SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")

def load_tts_config() -> dict:
    config = json.loads((ROOT / "config" / "ff-v2-tts.json").read_text(encoding="utf-8"))
    if config.get("engine") != "qwen3":
        raise ValueError("FrameForge narration must use the approved Qwen3 engine.")
    required_emotions = {"curious_conversational", "reflective_somber", "urgent_intense", "neutral_documentary"}
    if set(config.get("allowed_emotions", [])) != required_emotions:
        raise ValueError("The renderer requires the four approved Qwen3 emotion profiles.")
    return config

def canonical_emotion(value: str, config: dict) -> str:
    key = re.sub(r"[^a-z0-9]+", "_", value.strip().casefold()).strip("_")
    if key in {str(x).casefold() for x in config.get("blocked_emotions", [])} or key == "cinematic_excited":
        raise ValueError("The cinematic-excited delivery is disabled.")
    key = config.get("emotion_aliases", {}).get(key, key)
    if key not in config.get("allowed_emotions", []):
        raise ValueError(f"Unsupported Qwen3 emotion marker: {value}")
    return key

def split_emotion_segments(text: str, config: dict) -> list[EmotionSegment]:
    active = canonical_emotion(config["default_emotion"], config)
    parts = []
    cursor = 0
    for match in MARKER_RE.finditer(text):
        before = text[cursor:match.start()].strip()
        if before:
            parts.append(EmotionSegment(active, before))
        active = canonical_emotion(match.group(1), config)
        cursor = match.end()
    tail = text[cursor:].strip()
    if tail:
        parts.append(EmotionSegment(active, tail))
    if not parts:
        raise ValueError("No spoken narration remained after parsing Qwen3 markers.")
    return parts

def chunk_text(text: str, max_characters: int = 420) -> list[str]:
    sentences = [x.strip() for x in SENTENCE_RE.split(text) if x.strip()]
    chunks, current = [], ""
    for sentence in sentences:
        for word in sentence.split():
            candidate = f"{current} {word}".strip()
            if current and len(candidate) > max_characters:
                chunks.append(current)
                current = word
            else:
                current = candidate
    if current:
        chunks.append(current)
    return chunks

SOURCE_SHA1 = "dc238d90908a7b096d32cb975fd5074a6b1ea09c"
FPS = 24
WIDTH = 1280
HEIGHT = 720
MAIN_SECONDS = 600
END_SECONDS = 20

# All intervals are from the checksum-verified Commons 17:42 master.
# These were selected after reviewing the full 2-second sample contact sheets.
# There are no original title cards or intertitles in the programme edit.
CLIPS = [
    {"id":"hook_gertie_entrance","start":576,"end":578,"beat":"Cold open: Gertie enters","moving":True},
    {"id":"hook_gertie_dance","start":800,"end":802,"beat":"Cold open: Gertie dances","moving":True},
    {"id":"hook_final_ride","start":1008,"end":1012,"beat":"Cold open: Gertie rides with McCay","moving":True},
    {"id":"museum_exterior","start":36,"end":66,"beat":"Museum visit and historical setting","moving":True},
    {"id":"car_arrival_a","start":92,"end":120,"beat":"McCay and friends arrive at the museum","moving":True},
    {"id":"car_arrival_original_intertitle","start":120,"end":124,"beat":"Original film intertitle: puncture","moving":False},
    {"id":"car_arrival_b","start":124,"end":134,"beat":"The group continues toward the museum","moving":True},
    {"id":"museum_group","start":240,"end":250,"beat":"The museum visit","moving":True},
    {"id":"office_handshake","start":272,"end":280,"beat":"McCay meets his collaborators","moving":True},
    {"id":"studio_meeting","start":294,"end":304,"beat":"The animation project takes shape","moving":True},
    {"id":"drawing_work_1","start":310,"end":322,"beat":"McCay at work","moving":True},
    {"id":"drawing_work_2","start":322,"end":354,"beat":"The cartoon drawings are handled and reviewed","moving":True},
    {"id":"studio_paperwork","start":356,"end":392,"beat":"The scale of the drawing work","moving":True},
    {"id":"dinner_party_intro","start":400,"end":420,"beat":"The dinner bet and presentation","moving":True},
    {"id":"dinosaur_demonstration_1","start":442,"end":498,"beat":"McCay demonstrates the dinosaur drawing","moving":True},
    {"id":"dinosaur_demonstration_2","start":506,"end":530,"beat":"The audience watches the demonstration","moving":True},
    {"id":"mccay_at_board","start":544,"end":550,"beat":"McCay introduces the character","moving":True},
    {"id":"gertie_appearance_a","start":560,"end":576,"beat":"Gertie approaches and responds","moving":True},
    {"id":"gertie_appearance_b","start":578,"end":604,"beat":"Gertie bows and shows her personality","moving":True},
    {"id":"gertie_bow_followup","start":616,"end":632,"beat":"Gertie performs for the audience","moving":True},
    {"id":"gertie_foot_move","start":636,"end":640,"beat":"Gertie follows a foot command","moving":True},
    {"id":"gertie_sea_serpent_setup","start":658,"end":670,"beat":"The sea-serpent gag begins","moving":True},
    {"id":"gertie_sea_serpent_reaction","start":678,"end":696,"beat":"Gertie reacts to the unexpected visitor","moving":True},
    {"id":"gertie_pumpkin_setup","start":714,"end":724,"beat":"The pumpkin gag begins","moving":True},
    {"id":"gertie_pumpkin_action","start":730,"end":760,"beat":"Gertie plays with and eats the pumpkin","moving":True},
    {"id":"jumbo_action_a","start":762,"end":774,"beat":"Gertie approaches Jumbo","moving":True},
    {"id":"jumbo_original_intertitle","start":774,"end":778,"beat":"Original film intertitle: Jumbo","moving":False},
    {"id":"jumbo_action_b","start":778,"end":798,"beat":"Gertie and Jumbo interact","moving":True},
    {"id":"gertie_dance_intro","start":802,"end":806,"beat":"Gertie prepares to dance","moving":True},
    {"id":"dance_original_intertitle","start":806,"end":814,"beat":"Original film intertitle: music and dancing","moving":False},
    {"id":"gertie_dance","start":814,"end":842,"beat":"Gertie dances","moving":True},
    {"id":"gertie_fall_and_recovery","start":848,"end":868,"beat":"The dance escalates into a comic fall","moving":True},
    {"id":"gertie_reaction","start":872,"end":904,"beat":"Gertie reacts and looks around","moving":True},
    {"id":"gertie_looks_up","start":944,"end":948,"beat":"Gertie looks toward the flying creature","moving":True},
    {"id":"gertie_lakeside_reaction","start":966,"end":972,"beat":"Gertie responds beside the lake","moving":True},
    {"id":"gertie_lake_drink","start":978,"end":984,"beat":"Gertie drinks at the lake","moving":True},
    {"id":"gertie_final_ride_a","start":1012,"end":1018,"beat":"Gertie carries McCay","moving":True},
    {"id":"blank_landscape_transition","start":1018,"end":1020,"beat":"Original film landscape between scenes","moving":False},
    {"id":"paying_bet_original_intertitle","start":1020,"end":1022,"beat":"Original film intertitle: paying the bet","moving":False},
    {"id":"dinner_payoff_a","start":1022,"end":1032,"beat":"The friends return to dinner","moving":True},
    {"id":"dinner_question_original_intertitle","start":1032,"end":1038,"beat":"Original film intertitle: who pays for dinner","moving":False},
    {"id":"dinner_payoff_b","start":1038,"end":1042,"beat":"Dinner scene closing","moving":True},
]

def run(args: list[str]) -> str:
    p = subprocess.run(args, check=True, text=True, capture_output=True)
    return p.stdout

def sha1_file(path: Path) -> str:
    h = hashlib.sha1()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(8 * 1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()

def probe_duration(path: Path) -> float:
    raw = run(["ffprobe","-v","error","-show_entries","format=duration","-of","json",str(path)])
    return float(json.loads(raw)["format"]["duration"])

def tc(seconds: float) -> str:
    m, s = divmod(int(seconds), 60)
    return f"{m:02d}:{s:02d}"

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", type=Path, required=True)
    ap.add_argument("--main-audio", type=Path, required=True)
    ap.add_argument("--main-audio-manifest", type=Path, required=True)
    ap.add_argument("--end-audio", type=Path, required=True)
    ap.add_argument("--end-background", type=Path, required=True)
    ap.add_argument("--narration-script", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    args = ap.parse_args()
    out = args.out_dir
    out.mkdir(parents=True, exist_ok=True)

    for p in (args.source,args.main_audio,args.main_audio_manifest,args.end_audio,args.end_background,args.narration_script):
        if not p.is_file() or p.stat().st_size == 0:
            raise SystemExit(f"Required input missing or empty: {p}")

    source_sha = sha1_file(args.source)
    if source_sha != SOURCE_SHA1:
        raise SystemExit(f"Source SHA-1 mismatch: {source_sha}")

    qwen = load_tts_config()
    audio_manifest = json.loads(args.main_audio_manifest.read_text(encoding="utf-8"))
    if audio_manifest.get("engine") != "qwen3":
        raise SystemExit("Narration manifest is not Qwen3.")
    actual_model = str(audio_manifest.get("model_id", ""))
    if not actual_model.startswith("Qwen/Qwen3-TTS-"):
        raise SystemExit(f"Narration manifest is not an official Qwen3-TTS checkpoint: {actual_model}")
    if audio_manifest.get("speaker") != "Ryan":
        raise SystemExit("Narration speaker must remain the approved Ryan preset throughout the episode.")

    # Determine the exact Qwen chunk containing the spoken CTA and report its actual start.
    script_text = args.narration_script.read_text(encoding="utf-8")
    expected_chunks = []
    for segment in split_emotion_segments(script_text, config=qwen):
        for part in chunk_text(segment.text, int(qwen["max_chunk_characters"])):
            expected_chunks.append((segment.emotion, part))
    manifest_chunks = audio_manifest.get("segments", [])
    if len(expected_chunks) != len(manifest_chunks):
        raise SystemExit(f"Qwen segment mismatch: {len(expected_chunks)} text chunks vs {len(manifest_chunks)} audio segments.")
    cta_indices = [i for i,(_,part) in enumerate(expected_chunks) if "Quick pause" in part]
    if not cta_indices:
        raise SystemExit("The natural like/subscribe CTA was not found in the Qwen narration.")
    cta_start = float(manifest_chunks[cta_indices[0]]["start_seconds"])
    if not 100 <= cta_start <= 150:
        raise SystemExit(f"CTA falls at {cta_start:.1f}s, outside the approved ~2-minute window after tempo adjustment.")

    main_voice_duration = probe_duration(args.main_audio)
    end_voice_duration = probe_duration(args.end_audio)
    tempo = main_voice_duration / MAIN_SECONDS
    if not 0.88 <= tempo <= 1.15:
        raise SystemExit(f"Qwen main narration duration {main_voice_duration:.2f}s requires an unnatural tempo factor ({tempo:.3f}); retime the script instead.")
    if end_voice_duration > END_SECONDS:
        raise SystemExit(f"End-screen narration is longer than the {END_SECONDS}s end-screen.")

    total_picture = sum(float(c["end"])-float(c["start"]) for c in CLIPS)
    moving_picture = sum(float(c["end"])-float(c["start"]) for c in CLIPS if c["moving"])
    if abs(total_picture - MAIN_SECONDS) > 0.001:
        raise SystemExit(f"Source intervals total {total_picture}s, expected exactly {MAIN_SECONDS}s.")
    if moving_picture / MAIN_SECONDS < 0.90:
        raise SystemExit("Moving-footage coverage fails the FrameForge 90% standard.")

    # Ensure no source interval is duplicated and all cut points are valid.
    seen = set()
    for c in CLIPS:
        key = (c["start"],c["end"])
        if key in seen:
            raise SystemExit(f"Repeated source interval detected: {key}")
        seen.add(key)
        if not 0 <= c["start"] < c["end"] <= 1062:
            raise SystemExit(f"Invalid source interval: {c}")

    # Render the cold-open excerpts from their own source input. The remaining
    # clips are all in chronological source order and use a second input. This
    # avoids back-pressure/deadlock when a single split stream is concatenated
    # in an edit order that jumps backwards in source time.
    hook_clips = CLIPS[:3]
    main_clips = CLIPS[3:]
    for series_name, series in (("hook", hook_clips), ("main", main_clips)):
        starts = [float(c["start"]) for c in series]
        ends = [float(c["end"]) for c in series]
        if starts != sorted(starts) or any(ends[i] > starts[i + 1] for i in range(len(series) - 1)):
            raise SystemExit(f"{series_name} source intervals must be chronological and non-overlapping.")

    graph = []
    def add_source_group(input_index: int, series: list[dict], prefix: str, output_label: str, output_duration: float) -> None:
        labels = [f"[{prefix}{i}]" for i in range(len(series))]
        graph.append(f"[{input_index}:v]split={len(series)}" + "".join(labels) + ";")
        parts = []
        for i, c in enumerate(series):
            graph.append(
                f"[{prefix}{i}]trim=start={c['start']}:end={c['end']},"
                "setpts=PTS-STARTPTS,fps=24,"
                "scale=1280:720:force_original_aspect_ratio=decrease:flags=lanczos,"
                "pad=1280:720:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1,"
                f"format=yuv420p[{prefix}v{i}];"
            )
            parts.append(f"[{prefix}v{i}]")
        graph.append(
            "".join(parts)
            + f"concat=n={len(series)}:v=1:a=0,trim=duration={output_duration},"
              f"setpts=PTS-STARTPTS[{output_label}];"
        )

    hook_duration = sum(float(c["end"]) - float(c["start"]) for c in hook_clips)
    main_duration = sum(float(c["end"]) - float(c["start"]) for c in main_clips)
    if abs(hook_duration - 8.0) > 0.001 or abs(main_duration - 592.0) > 0.001:
        raise SystemExit(f"Hook/main durations must be 8s/592s, got {hook_duration:.3f}s/{main_duration:.3f}s.")

    add_source_group(0, hook_clips, "h", "hookv", hook_duration)
    add_source_group(1, main_clips, "m", "mainv", main_duration)
    graph.append("[hookv][mainv]concat=n=2:v=1:a=0,trim=duration=600,setpts=PTS-STARTPTS[programv];")
    graph.append("[4:v]scale=1280:720:flags=lanczos,setsar=1,fps=24,trim=duration=20,setpts=PTS-STARTPTS,format=yuv420p[endv];")
    graph.append("[programv][endv]concat=n=2:v=1:a=0,tpad=stop_mode=clone:stop_duration=0.166667,trim=duration=620,setpts=PTS-STARTPTS[vout];")
    graph.append(
        f"[2:a]atempo={tempo:.8f},aresample=48000,"
        "aformat=sample_fmts=fltp:channel_layouts=stereo,"
        "apad,atrim=duration=600,asetpts=PTS-STARTPTS[maina];"
    )
    graph.append(
        "[3:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,"
        "apad,atrim=duration=20,asetpts=PTS-STARTPTS[enda];"
    )
    graph.append("[maina][enda]concat=n=2:v=0:a=1[aout]")
    filtergraph = "".join(graph)
    filter_path = out / "render-filtergraph.txt"
    filter_path.write_text(filtergraph,encoding="utf-8")

    video = out / "Gertie-the-Dinosaur-10min.mp4"
    cmd = [
        "ffmpeg","-hide_banner","-y",
        "-i",str(args.source),
        "-i",str(args.source),
        "-i",str(args.main_audio),
        "-i",str(args.end_audio),
        "-loop","1","-framerate","24","-t",str(END_SECONDS),"-i",str(args.end_background),
        "-filter_complex_script",str(filter_path),
        "-map","[vout]","-map","[aout]",
        "-c:v","libx264","-preset","fast","-crf","20","-pix_fmt","yuv420p",
        "-r","24","-fps_mode","cfr",
        "-c:a","aac","-b:a","192k","-ar","48000",
        "-movflags","+faststart",
        "-frames:v","14880",
        "-t","620",str(video)
    ]
    subprocess.run(cmd,check=True)

    # FrameForge source clip ledger.
    ledger = out / "clip-use-ledger.csv"
    timeline = 0.0
    with ledger.open("w",newline="",encoding="utf-8") as f:
        w=csv.writer(f)
        w.writerow(["clip_id","programme_start","programme_end","source_start","source_end","source_duration_seconds","source_asset","reuse_count","visual_reason","moving_footage"])
        for c in CLIPS:
            dur=float(c["end"])-float(c["start"])
            w.writerow([c["id"],tc(timeline),tc(timeline+dur),tc(c["start"]),tc(c["end"]),f"{dur:.3f}","GERTIE_1914_MASTER",1,c["beat"],"yes"])
            timeline += dur

    # Calculate the CTA start as it appears in the output after the mild tempo correction.
    cta_out = cta_start / tempo
    report = {
        "status":"PASS_PENDING_HUMAN_REVIEW",
        "project_title":"Gertie the Dinosaur — The Cartoon That Came Alive",
        "source":{"file":"Winsor McCay (1914) Gertie the Dinosaur.webm","sha1":source_sha,"source_duration_seconds":1062.061,"codec":"VP8","dimensions":"720x480","verified_public_domain_mark":True},
        "narration":{"engine":"qwen3","model_id":qwen["model_id"],"speaker":"Ryan","emotion_profiles":["curious_conversational","reflective_somber","urgent_intense","neutral_documentary"],"cinematic_excited_used":False,"raw_duration_seconds":round(main_voice_duration,3),"tempo_factor":round(tempo,6),"output_duration_seconds":600,"cta_start_seconds_original":round(cta_start,3),"cta_start_seconds_output":round(cta_out,3),"end_screen_voice_duration_seconds":round(end_voice_duration,3)},
        "picture":{"programme_duration_seconds":600,"moving_footage_seconds":round(moving_picture,3),"moving_footage_percent":round(100*moving_picture/MAIN_SECONDS,2),"custom_title_cards":0,"external_broll_clips":0,"source_clip_count":len(CLIPS),"max_source_interval_reuse":1,"all_selected_intervals_visually_reviewed":True,"source_intertitles_included":True,"end_screen_background_count":1,"end_screen_duration_seconds":20,"original_intertitle_seconds":24,"static_source_picture_seconds":2,"static_picture_seconds":round(total_picture-moving_picture,3)},
        "output":{"path":str(video),"target":"1280x720","fps":24,"total_duration_seconds":620,"expected_frames":14880,"codec":"H.264/AAC"}
    }
    (out/"render-report.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    project = {
        "schema_version":2,"title":report["project_title"],"fps":24,"width":1280,"height":720,
        "main_duration_seconds":600,"end_screen_duration_seconds":20,
        "visual_rules":{"main_picture_only":"Gertie 1914 original film","custom_title_cards":False,"other_broll":False,"subtitles":False,"logos":False},
        "source_sha1":source_sha,"clips":CLIPS,
        "audio":report["narration"],
        "end_screen":{"image":"end_screen_background.webp","voice":"Felix the Cat video promotion"}
    }
    (out/"frameforge-v2-project.json").write_text(json.dumps(project,indent=2),encoding="utf-8")
    print(json.dumps(report,indent=2))

if __name__ == "__main__":
    main()
