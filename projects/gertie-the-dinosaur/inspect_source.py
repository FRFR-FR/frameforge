#!/usr/bin/env python3
"""Inspect the complete Gertie source and create labelled contact sheets."""
from __future__ import annotations
import argparse, hashlib, json, subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

def run(args: list[str]) -> str:
    p = subprocess.run(args, check=True, text=True, capture_output=True)
    return p.stdout

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--sample-seconds", type=float, default=2.0)
    args = ap.parse_args()
    source, out = args.source, args.out
    out.mkdir(parents=True, exist_ok=True)
    probe = json.loads(run(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(source)]))
    video = next(s for s in probe["streams"] if s.get("codec_type") == "video")
    duration = float(probe["format"]["duration"])
    size = source.stat().st_size
    sha1 = hashlib.sha1()
    with source.open("rb") as f:
        for block in iter(lambda: f.read(8*1024*1024), b""):
            sha1.update(block)
    decode = subprocess.run(["ffmpeg","-v","error","-i",str(source),"-map","0:v:0","-an","-f","null","-"],capture_output=True,text=True)
    (out / "full_decode.log").write_text(decode.stderr or "No FFmpeg decode errors reported.\n", encoding="utf-8")
    if decode.returncode:
        raise SystemExit(f"Full decode failed: {decode.returncode}")
    frames = out / "frames"
    frames.mkdir(exist_ok=True)
    subprocess.run([
      "ffmpeg","-y","-i",str(source),"-vf",
      f"fps=1/{args.sample_seconds},scale=320:-2:flags=lanczos",
      "-q:v","3",str(frames / "frame_%05d.jpg")
    ],check=True,capture_output=True)
    files = sorted(frames.glob("frame_*.jpg"))
    font = ImageFont.load_default()
    cols, rows, tw, th, label_h = 5, 4, 340, 244, 22
    per_sheet = cols*rows
    sheets = []
    for start in range(0,len(files),per_sheet):
        group = files[start:start+per_sheet]
        sheet = Image.new("RGB",(cols*tw,rows*(th+label_h)),(22,26,31))
        draw = ImageDraw.Draw(sheet)
        for j,p in enumerate(group):
            idx = start+j
            t = idx*args.sample_seconds
            im = Image.open(p).convert("RGB")
            im.thumbnail((tw-8,th-8))
            x = (j%cols)*tw + (tw-im.width)//2
            y = (j//cols)*(th+label_h) + (th-im.height)//2
            sheet.paste(im,(x,y))
            label = f"{int(t//60):02d}:{int(t%60):02d}  |  frame {idx+1:04d}"
            draw.text(((j%cols)*tw+8,(j//cols)*(th+label_h)+th+2),label,font=font,fill=(245,245,240))
        name = f"contact-sheet-{len(sheets)+1:02d}.jpg"
        sheet.save(out/name,quality=88,optimize=True)
        sheets.append(name)
    (out/"inspection.json").write_text(json.dumps({
      "source":str(source),"duration_seconds":duration,"file_size_bytes":size,
      "sha1":sha1.hexdigest(),"video_codec":video.get("codec_name"),
      "width":video.get("width"),"height":video.get("height"),
      "fps":video.get("r_frame_rate"),"pixel_format":video.get("pix_fmt"),
      "streams":[{"type":s.get("codec_type"),"codec":s.get("codec_name")} for s in probe["streams"]],
      "sample_interval_seconds":args.sample_seconds,"sampled_frame_count":len(files),
      "contact_sheets":sheets,"full_decode":"PASS"
    },indent=2),encoding="utf-8")
    (out/"sample_index.csv").write_text(
      "sample_index,time_seconds,timecode,frame_file\n"+"".join(
      f"{i},{i*args.sample_seconds:.3f},{int(i*args.sample_seconds//60):02d}:{int(i*args.sample_seconds%60):02d},{files[i].name}\n"
      for i in range(len(files))),encoding="utf-8")
    print(json.dumps({"duration":duration,"size_bytes":size,"sha1":sha1.hexdigest(),"sampled":len(files),"sheets":len(sheets),"decode":"PASS"},indent=2))
if __name__ == "__main__":
    main()
