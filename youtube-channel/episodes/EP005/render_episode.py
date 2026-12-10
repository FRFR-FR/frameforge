#!/usr/bin/env python3
"""EP005 final assembler. Refuses to render until rights, visual approval and B-roll gates pass.

Inputs:
  assets/timeline.json: ordered list of already encoded <=720p scene clips.
  audio/narration.wav: approved Kokoro am_echo master.
  captions/captions.srt: reviewed captions.
All source media must be acquired and reviewed separately. This script never downloads footage.
"""
from __future__ import annotations
import json, shutil, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "assets"
TIMELINE = ASSETS / "timeline.json"
NARRATION = ROOT / "audio" / "narration.wav"
CAPTIONS = ROOT / "captions" / "captions.srt"
OUT = ROOT / "output" / "EP005_720p_master.mp4"
REPORT = ROOT / "output" / "assembly_qc.json"
MIN_BROLL = 70.0

def fail(msg):
    print("BLOCKED:", msg, file=sys.stderr)
    raise SystemExit(2)

def run(cmd, capture=False):
    return subprocess.run(cmd, check=True, text=True, capture_output=capture)

def probe(path):
    raw = run(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(path)], True).stdout
    return json.loads(raw)

def main():
    for tool in ("ffmpeg","ffprobe"):
        if not shutil.which(tool): fail(f"missing executable: {tool}")
    if not TIMELINE.is_file(): fail("missing assets/timeline.json; no approved edit timeline exists")
    if not NARRATION.is_file(): fail("missing audio/narration.wav; Kokoro am_echo master not generated")
    if not CAPTIONS.is_file(): fail("missing reviewed captions/captions.srt")
    data=json.loads(TIMELINE.read_text(encoding="utf-8"))
    clips=data.get("clips",[])
    if not clips: fail("timeline has zero clips")
    total=0.0; broll=0.0; paths=[]
    for i,c in enumerate(clips,1):
        p=(ROOT / c.get("file","")).resolve()
        if not p.is_file(): fail(f"clip {i} missing: {c.get('file')}")
        if ROOT.resolve() not in p.parents: fail(f"clip {i} path escapes episode folder")
        dur=float(c.get("duration_seconds",0))
        if dur<=0: fail(f"clip {i} has invalid duration")
        if not c.get("human_visual_approved",False): fail(f"clip {i} lacks human visual approval")
        if not c.get("rights_verified",False): fail(f"clip {i} lacks verified rights")
        for field in ("source_url","creator","license","download_date","intended_use"):
            if not c.get(field): fail(f"clip {i} missing rights field: {field}")
        meta=probe(p); v=next((s for s in meta.get("streams",[]) if s.get("codec_type")=="video"),None)
        if not v: fail(f"clip {i} has no video stream")
        if int(v.get("width",99999))>1280 or int(v.get("height",99999))>720:
            fail(f"clip {i} is encoded above 720p")
        total+=dur
        if c.get("kind")=="broll" and c.get("relevant_moving",False): broll+=dur
        paths.append(p)
    pct=100.0*broll/total
    if pct<MIN_BROLL: fail(f"relevant moving B-roll is {pct:.2f}% (hard minimum {MIN_BROLL:.0f}%)")
    if data.get("human_release_approval") is not True:
        fail("human release approval flag is not true; do not render a release master")
    OUT.parent.mkdir(parents=True,exist_ok=True)
    concat=OUT.parent/"concat.txt"
    concat.write_text("".join("file '"+str(p).replace("'","'\\''")+"'\n" for p in paths),encoding="utf-8")
    # Scene files must already share 1280x720, frame rate and codec parameters.
    run(["ffmpeg","-y","-f","concat","-safe","0","-i",str(concat),"-i",str(NARRATION),
         "-vf",f"subtitles={str(CAPTIONS).replace(':','\\:')}",
         "-map","0:v:0","-map","1:a:0","-c:v","libx264","-preset","medium","-crf","19",
         "-vf","scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2,setsar=1",
         "-c:a","aac","-b:a","192k","-ar","48000","-pix_fmt","yuv420p","-movflags","+faststart",str(OUT)])
    meta=probe(OUT)
    run(["ffmpeg","-v","error","-i",str(OUT),"-f","null","-"])
    vs=next(s for s in meta["streams"] if s["codec_type"]=="video")
    a=next((s for s in meta["streams"] if s["codec_type"]=="audio"),None)
    if not a: fail("final file has no audio stream")
    if (vs.get("width"),vs.get("height"))!=(1280,720): fail("final resolution is not 1280x720")
    report={"episode":"EP005","output":str(OUT.relative_to(ROOT)),"duration_seconds":meta["format"].get("duration"),
            "width":vs.get("width"),"height":vs.get("height"),"fps":vs.get("avg_frame_rate"),
            "video_codec":vs.get("codec_name"),"audio_codec":a.get("codec_name"),
            "file_size_bytes":meta["format"].get("size"),"clip_count":len(clips),
            "relevant_moving_broll_seconds":round(broll,3),"timeline_seconds":round(total,3),
            "relevant_moving_broll_percent":round(pct,2),"full_decode":"passed",
            "human_release_approval":True}
    REPORT.write_text(json.dumps(report,indent=2),encoding="utf-8")
    print(json.dumps(report,indent=2))

if __name__=="__main__": main()
