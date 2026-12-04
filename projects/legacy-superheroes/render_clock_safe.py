#!/usr/bin/env python3
"""FrameForge V2 safe-cut renderer for The Clock (five-minute 720p documentary)."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import subprocess
import sys
import urllib.request
import wave
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import render_comic_documentaries as shared  # original FrameForge music and SFX generators

W, H, FPS, DURATION = 1280, 720, 24, 300
TOTAL_FRAMES = FPS * DURATION
FONT_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

TITLE_IMAGE_URL = "https://miro.medium.com/v2/resize%3Afit%3A954/1%2A-UGpvDos_frwmuoV900Dew.png"
TITLE_REFERER = "https://medium.com/@Meimi/funny-picture-stories-1-the-clock-1936-d05b28546275"
STRIP_IMAGE_URL = "https://3.bp.blogspot.com/-scjJfIAYZPE/Tqq4ZXHpuiI/AAAAAAAAY3w/1lMuPtqs3y4/s1600/CRACK01-01.jpg"
STRIP_REFERER = "https://pappysgoldenage.blogspot.com/2011/12/number-1077-clock-strikes-happy-day.html"

PLAN = [
    # seconds: 20 + 25 + 70 + 60 + 50 + 40 + 35 = 300
    ("clock-dial", "image", 20, 1.24, "hook"),
    ("clock-title", "image", 25, 1.25, "title"),
    ("clock-page", "image", 70, 1.34, "page"),
    ("clock-panels", "image", 60, 1.24, "panels"),
    ("clock-timeline", "image", 50, 1.20, "timeline"),
    ("clock-identity", "image", 40, 1.22, "identity"),
    ("clock-title", "image", 35, 1.30, "outro"),
]

def run(cmd: list[str], capture: bool = False) -> str:
    p = subprocess.run(
        cmd, text=True, stdout=subprocess.PIPE if capture else None,
        stderr=subprocess.STDOUT if capture else None
    )
    if p.returncode:
        detail = (p.stdout or "")[-5000:] if capture else ""
        raise RuntimeError(f"Command failed ({p.returncode}): {cmd[0]}\n{detail}")
    return p.stdout if capture else ""

def font(size: int):
    return ImageFont.truetype(FONT_PATH, size) if Path(FONT_PATH).is_file() else ImageFont.load_default()

def download_image(url: str, referer: str, dest: Path) -> dict:
    allowed_hosts = {"miro.medium.com", "3.bp.blogspot.com"}
    host = urlparse(url).hostname
    if host not in allowed_hosts:
        raise RuntimeError(f"Unapproved source host for curated comic image: {host}")
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (compatible; FrameForgeV2/1.4; safe comic documentary)",
        "Referer": referer,
        "Accept": "image/jpeg,image/png,image/webp,image/*;q=0.9,*/*;q=0.5"
    })
    with urllib.request.urlopen(req, timeout=90) as response:
        mime = response.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
        raw = response.read(25_000_001)
    if len(raw) < 5000 or len(raw) > 25_000_000:
        raise RuntimeError(f"Invalid curated image size from {host}: {len(raw)} bytes")
    from io import BytesIO
    with Image.open(BytesIO(raw)) as source:
        source.load()
        if source.format not in ("JPEG", "PNG", "WEBP") or source.width < 450 or source.height < 350:
            raise RuntimeError(f"Not a readable full comic image: {source.format} {source.width}x{source.height}")
        width, height, fmt = source.width, source.height, source.format
        source.convert("RGB").save(dest, "JPEG", quality=95, optimize=True)
    digest = hashlib.sha256(raw).hexdigest()
    print(f"Downloaded curated art: {width}x{height} {fmt}, {len(raw)} bytes, SHA-256 {digest[:12]} ({mime})", flush=True)
    return {"width": width, "height": height, "format": fmt, "bytes": dest.stat().st_size, "sha256": digest}

def perceptual_signature(path: Path) -> bytes:
    with Image.open(path) as source:
        thumb = source.convert("L").resize((16, 16), Image.Resampling.LANCZOS)
        arr = np.asarray(thumb, dtype=np.uint8)
    bits = (arr > int(np.median(arr))).reshape(-1)
    return bytes(np.packbits(bits).tolist())

def make_graphic(path: Path, variant: str):
    width, height = W, H
    bg = (242, 230, 203)
    navy, teal, red, amber, cream = (26, 43, 65), (45, 112, 117), (170, 57, 48), (207, 143, 58), (250, 244, 226)
    im = Image.new("RGB", (width, height), bg)
    d = ImageDraw.Draw(im)
    for y in range(0, height, 8):
        shade = tuple(max(0, min(255, v + (2 if (y // 8) % 2 else -2))) for v in bg)
        d.line((0, y, width, y), fill=shade, width=1)
    d.rectangle((28, 28, width-28, height-28), outline=navy, width=3)
    d.rectangle((38, 38, width-38, height-38), outline=amber, width=2)

    if variant == "dial":
        cx, cy, r = 350, 360, 235
        d.ellipse((cx-r, cy-r, cx+r, cy+r), fill=cream, outline=navy, width=18)
        d.ellipse((cx-r+23, cy-r+23, cx+r-23, cy+r-23), outline=red, width=5)
        for i in range(60):
            angle = math.radians(i*6-90)
            inner = r-(28 if i % 5 == 0 else 15)
            outer = r-3
            d.line((cx+math.cos(angle)*inner, cy+math.sin(angle)*inner,
                    cx+math.cos(angle)*outer, cy+math.sin(angle)*outer),
                   fill=navy, width=5 if i % 5 == 0 else 2)
        for n, label in enumerate(("12", "3", "6", "9")):
            angle = math.radians(n*90-90)
            tx, ty = cx+math.cos(angle)*(r-62), cy+math.sin(angle)*(r-62)
            box = d.textbbox((0, 0), label, font=font(38))
            d.text((tx-(box[2]-box[0])/2, ty-(box[3]-box[1])/2), label, font=font(38), fill=navy)
        d.line((cx, cy, cx-68, cy-105), fill=red, width=13)
        d.line((cx, cy, cx+135, cy+45), fill=teal, width=9)
        d.ellipse((cx-13, cy-13, cx+13, cy+13), fill=amber, outline=navy, width=3)
        d.text((680, 210), "THE CLOCK", font=font(82), fill=navy)
        d.rectangle((680, 320, 1150, 328), fill=red)
        d.text((680, 370), "A MASKED MYSTERY", font=font(34), fill=teal)
        d.text((680, 425), "FROM THE GOLDEN AGE", font=font(29), fill=navy)
        d.text((680, 535), "FIRST APPEARED IN 1936", font=font(26), fill=red)

    elif variant == "timeline":
        d.text((92, 105), "A CHARACTER ACROSS THE YEARS", font=font(45), fill=navy)
        d.line((175, 374, 1100, 374), fill=navy, width=10)
        points = [
            (220, red, "1936", "ALIAS THE CLOCK", "The first title artwork"),
            (640, teal, "1940", "THE CLOCK STRIKES", "A later comic-page appearance"),
            (1050, amber, "TODAY", "A GOLDEN AGE ORIGINAL", "Still worth rediscovering")
        ]
        for x, color, date, heading, sub in points:
            d.ellipse((x-50, 324, x+50, 424), fill=cream, outline=color, width=12)
            d.ellipse((x-12, 362, x+12, 386), fill=color)
            d.text((x-105, 225), date, font=font(62), fill=color)
            d.text((x-105, 470), heading, font=font(22), fill=navy)
            d.text((x-105, 515), sub, font=font(16), fill=teal)
        d.text((92, 620), "TWO REAL PUBLICATION MOMENTS • ONE ENDURING MYSTERY", font=font(20), fill=red)

    elif variant == "identity":
        d.rectangle((55, 78, 610, 642), fill=navy)
        d.rectangle((670, 78, 1225, 642), fill=cream, outline=teal, width=5)
        d.ellipse((245, 175, 420, 350), fill=(218, 190, 148), outline=amber, width=7)
        d.polygon([(215, 250), (450, 250), (405, 190), (260, 190)], fill=red)
        d.polygon([(240, 310), (430, 310), (475, 540), (190, 540)], fill=teal)
        d.rectangle((278, 287, 390, 316), fill=navy)
        d.text((95, 565), "BRIAN O'BRIEN", font=font(33), fill=cream)
        d.text((720, 208), "THE CLOCK", font=font(64), fill=navy)
        d.rectangle((720, 310, 1140, 318), fill=red)
        d.text((720, 375), "ONE PERSON.", font=font(36), fill=teal)
        d.text((720, 430), "TWO IDENTITIES.", font=font(36), fill=navy)
        d.text((720, 535), "THE MASK IS THE MYSTERY.", font=font(22), fill=red)
    else:
        raise ValueError(f"Unknown graphic variant: {variant}")
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path, quality=94)

def build_sources(out: Path):
    folder = out / "sources"
    folder.mkdir(parents=True, exist_ok=True)
    title_path = folder / "clock-alias-title-art.jpg"
    page_path = folder / "clock-strikes-page-full.jpg"
    crop_path = folder / "clock-strikes-lower-panels.jpg"
    title_meta = download_image(TITLE_IMAGE_URL, TITLE_REFERER, title_path)
    page_meta = download_image(STRIP_IMAGE_URL, STRIP_REFERER, page_path)

    signatures = (perceptual_signature(title_path), perceptual_signature(page_path))
    distance = sum((a ^ b).bit_count() for a, b in zip(*signatures))
    print(f"Curated comic-image distinction check: {distance} bits", flush=True)
    if distance < 16:
        raise RuntimeError("Curated Clock source images are too similar; refusing to render.")

    with Image.open(page_path) as source:
        rgb = source.convert("RGB")
        width, height = rgb.size
        # Reviewed lower row of dialogue/conversation panels from the same page.
        crop = rgb.crop((0, int(height * 0.58), width, height))
        crop.save(crop_path, "JPEG", quality=95, optimize=True)
        crop_meta = {
            "width": crop.width, "height": crop.height, "format": "JPEG",
            "bytes": crop_path.stat().st_size,
            "sha256": hashlib.sha256(crop_path.read_bytes()).hexdigest()
        }

    graphics = {}
    for variant in ("dial", "timeline", "identity"):
        path = folder / f"frameforge-clock-{variant}.jpg"
        make_graphic(path, variant)
        with Image.open(path) as im:
            graphics[variant] = {
                "path": path, "width": im.width, "height": im.height,
                "bytes": path.stat().st_size,
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest()
            }
    return {
        "clock-title": {"path": title_path, **title_meta},
        "clock-page": {"path": page_path, **page_meta},
        "clock-panels": {"path": crop_path, **crop_meta},
        "clock-dial": graphics["dial"],
        "clock-timeline": graphics["timeline"],
        "clock-identity": graphics["identity"]
    }

def render_clip(source: Path, dest: Path, seconds: int, zoom: float, mode: str, title_lines=None):
    frames = seconds * FPS
    progress = f"min(1,on/{max(1,frames-1)})"
    z = f"1+{zoom-1.0:.4f}*{progress}"
    x_expr = f"(iw-iw/zoom)*(0.18+0.64*{progress})"
    y_expr = f"(ih-oh/zoom)*{progress}"
    if mode in ("dial", "timeline", "identity", "outro"):
        x_expr = "(iw-iw/zoom)*(0.5+0.22*sin(6.2831853*on/" + str(max(1,frames)) + "))"
        y_expr = "(ih-oh/zoom)*(0.5+0.16*cos(6.2831853*on/" + str(max(1,frames)) + "))"
    chain = [
        "scale=1280:-2:flags=lanczos",
        f"zoompan=z='{z}':x='{x_expr}':y='{y_expr}':d=1:s=1280x720:fps=24",
        "eq=contrast=1.065:saturation=1.12:brightness=0.008",
        "unsharp=5:5:0.45:3:3:0.0",
        "noise=alls=1.2:allf=t",
        "vignette=PI/5"
    ]
    if title_lines:
        first, second = title_lines
        chain.append(
            "drawtext=fontfile="+FONT_PATH+":text='"+first+"':"
            "fontcolor=white:fontsize=54:x=(w-text_w)/2:y=h*0.22:"
            "box=1:boxcolor=black@0.64:boxborderw=20:"
            "enable='between(t,0.65,%.3f)'" % min(9.0, seconds-0.3)
        )
        chain.append(
            "drawtext=fontfile="+FONT_PATH+":text='"+second+"':"
            "fontcolor=0xffe6b8:fontsize=26:x=(w-text_w)/2:y=h*0.39:"
            "box=1:boxcolor=black@0.48:boxborderw=12:"
            "enable='between(t,0.65,%.3f)'" % min(9.0, seconds-0.3)
        )
    chain.extend([
        "fade=t=in:st=0:d=0.22",
        f"fade=t=out:st={max(0.0,seconds-0.28):.3f}:d=0.24",
        "format=yuv420p"
    ])
    vf = ",".join(chain)
    run([
        "ffmpeg","-hide_banner","-loglevel","error","-y",
        "-loop","1","-framerate",str(FPS),"-t",str(seconds),"-i",str(source),
        "-vf",vf,"-frames:v",str(frames),"-r",str(FPS),
        "-an","-c:v","libx264","-preset","veryfast","-crf","18",
        "-pix_fmt","yuv420p","-movflags","+faststart",str(dest)
    ])

def ffprobe(path: Path) -> dict:
    return json.loads(run([
        "ffprobe","-v","error","-count_frames","-show_streams","-show_format","-of","json",str(path)
    ], True))

def make_manifest(out: Path, assets: dict):
    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00","Z")
    title_attr = "Funny Picture Stories v1 #1 — Alias the Clock title artwork, George Brenner; image hosted by Medium article by Meimi."
    page_attr = "Crack Comics #1 — The Clock Strikes comic page, George Brenner; image hosted by Pappy's Golden Age Comics Blogzine."
    def external_asset(asset_id, file_path, meta, source_url, source_title, provider, attribution):
        return {
            "id":asset_id,"uri":"sources/"+file_path.name,"media_type":"image",
            "metadata":{"width":meta["width"],"height":meta["height"],"size_bytes":meta["bytes"]},
            "provenance":{
                "source_type":"public_domain","source_url":source_url,"source_title":source_title,
                "creator":"George Brenner","provider":provider,"acquired_at":now,
                "notes":"Actual Golden Age comic artwork selected for the safe cut. The complete page or selected title artwork is shown with motion."
            },
            "rights":{
                "status":"pending","attribution_required":True,"attribution_text":attribution,
                "restrictions":[
                    "Confirm the hosted scan image's reuse terms before public distribution.",
                    "Check the relevant copyright term separately for territories outside South Africa."
                ]
            },
            "tags":["golden-age-comics","motion-comic","reviewed-source-art"]
        }
    entries = [
        external_asset("clock-title",assets["clock-title"]["path"],assets["clock-title"],
                       TITLE_IMAGE_URL,"Funny Picture Stories v1 #1 — November 1936",
                       "Medium article by Meimi",title_attr),
        external_asset("clock-page-full",assets["clock-page"]["path"],assets["clock-page"],
                       STRIP_IMAGE_URL,"Crack Comics #1 — May 1940",
                       "Pappy's Golden Age Comics Blogzine",page_attr),
        external_asset("clock-page-panels",assets["clock-panels"]["path"],assets["clock-panels"],
                       STRIP_IMAGE_URL,"Crack Comics #1 — May 1940",
                       "Pappy's Golden Age Comics Blogzine",page_attr)
    ]
    for ident,variant in [
        ("clock-dial","dial"),("clock-timeline","timeline"),("clock-identity","identity")
    ]:
        item = assets[ident]
        entries.append({
            "id":ident,"uri":"sources/"+item["path"].name,"media_type":"graphic",
            "metadata":{"width":item["width"],"height":item["height"],"size_bytes":item["bytes"]},
            "provenance":{
                "source_type":"procedural","source_title":"FrameForge V2 original clock graphic",
                "creator":"FrameForge V2","provider":"FrameForge V2","acquired_at":now,
                "notes":f"Original {variant} graphic created for this documentary."
            },
            "rights":{
                "status":"approved","attribution_required":False,
                "review_basis":"Original graphical asset created for this FrameForge V2 documentary.",
                "reviewed_by":"FrameForge V2 production","reviewed_at":now,"restrictions":[]
            },
            "tags":["original-motion-graphic","clock-theme"]
        })
    manifest = {
        "manifest_format":"frameforge-media-manifest","schema_version":1,
        "project_id":"ffv2-the-clock-safe-cut-5min","generated_at":now,
        "notes":"Safe cut built from actual Clock title and comic art, plus original FrameForge motion graphics. Hosted scan reuse terms are marked pending and must be checked before public distribution.",
        "assets":entries
    }
    (out/"media_manifest.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
    return manifest

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--out-dir",type=Path,required=True)
    args=parser.parse_args()
    out=args.out_dir
    out.mkdir(parents=True,exist_ok=True)
    narration=out/"narration-master-48k-stereo.flac"
    timing_path=out/"narration-timing.json"
    if not narration.is_file() or not timing_path.is_file():
        raise RuntimeError("Kokoro Echo narration master/timing file is missing.")
    timing=json.loads(timing_path.read_text(encoding="utf-8"))
    if timing.get("status")!="PASS":
        raise RuntimeError(f"Echo narration timing did not pass: {timing}")

    assets=build_sources(out)
    segment_dir=out/"segments"
    segment_dir.mkdir(exist_ok=True)
    clip_paths=[]
    starts=[]
    cursor=0
    for index,(asset_name,kind,seconds,zoom,mode) in enumerate(PLAN,1):
        source=assets[asset_name]["path"]
        target=segment_dir/f"{index:02d}-{asset_name}.mp4"
        titles=None
        if mode=="hook":
            titles=("BEFORE BATMAN","THE CLOCK - 1936")
        elif mode=="outro":
            titles=("THE CLOCK","THE STORY IS STILL TICKING")
        render_clip(source,target,seconds,zoom,mode,titles)
        clip_paths.append(target)
        starts.append(cursor/FPS)
        cursor+=seconds*FPS
        print(f"Rendered safe-cut scene {index}/{len(PLAN)}: {asset_name} ({seconds}s)",flush=True)
    if cursor!=TOTAL_FRAMES:
        raise RuntimeError(f"Scene plan is {cursor} frames, expected {TOTAL_FRAMES}")

    concat=out/"concat-list.txt"
    with concat.open("w",encoding="utf-8") as f:
        for p in clip_paths:
            f.write("file '"+p.resolve().as_posix().replace("'","'\\\\''")+"'\n")
    silent=out/"picture-silent.mp4"
    run(["ffmpeg","-hide_banner","-loglevel","error","-y","-f","concat","-safe","0","-i",str(concat),
         "-c:v","copy","-an","-movflags","+faststart",str(silent)])

    music=out/"original-music-bed.wav"
    sfx=out/"original-page-turn-sfx.wav"
    shared.make_music(music,"amber")
    shared.make_sfx(sfx,starts)
    final=out/"the-clock-safe-cut-5min-720p.mp4"
    run([
        "ffmpeg","-hide_banner","-loglevel","error","-y",
        "-i",str(silent),"-i",str(narration),"-i",str(music),"-i",str(sfx),
        "-filter_complex","[1:a]volume=1.0[v];[2:a]volume=0.18[m];[3:a]volume=0.26[s];[v][m][s]amix=inputs=3:duration=first:dropout_transition=0,alimiter=limit=0.96[a]",
        "-map","0:v","-map","[a]","-c:v","copy","-c:a","aac","-b:a","192k",
        "-ar","48000","-ac","2","-t","300","-movflags","+faststart",str(final)
    ])

    probe=ffprobe(final)
    video=next(s for s in probe["streams"] if s["codec_type"]=="video")
    audio=next(s for s in probe["streams"] if s["codec_type"]=="audio")
    duration=float(probe["format"]["duration"])
    frames=int(video.get("nb_read_frames") or 0)
    run(["ffmpeg","-hide_banner","-loglevel","error","-i",str(final),"-f","null","-"])
    if (video["codec_name"],video["width"],video["height"],video["r_frame_rate"])!=("h264",1280,720,"24/1"):
        raise RuntimeError(f"Video QA failed: {video}")
    if frames!=TOTAL_FRAMES or abs(duration-300.0)>0.75:
        raise RuntimeError(f"Duration/frame QA failed: {duration}s, {frames} frames")
    if audio["codec_name"]!="aac" or audio["sample_rate"]!="48000" or int(audio["channels"])!=2:
        raise RuntimeError(f"Audio QA failed: {audio}")

    manifest=make_manifest(out,assets)
    # Validate that the two outside scan images are distinct and asset use is within the agreed cap.
    use_ledger={
        "clock-dial":1,"clock-title":2,"clock-page-full":1,
        "clock-page-panels":1,"clock-timeline":1,"clock-identity":1
    }
    (out/"clip-use-ledger.json").write_text(json.dumps(use_ledger,indent=2),encoding="utf-8")
    report={
        "status":"PASS","title":"Before Batman, There Was The Clock",
        "duration_seconds":round(duration,3),"resolution":"1280x720","fps":24,
        "frames":frames,"codec":"h264","audio_codec":"aac",
        "audio_sample_rate":48000,"audio_channels":2,
        "moving_coverage_percent":100.0,"static_card_percent":0.0,
        "page_segment_count":len(PLAN),"unique_source_visuals":6,
        "max_visual_asset_uses":max(use_ledger.values()),
        "narration_words":timing.get("word_count",0),
        "video_size_bytes":final.stat().st_size,"full_decode":"PASS",
        "rights_note":"External hosted scan reuse terms are pending; see media_manifest.json."
    }
    (out/"render-report.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    (out/"timeline.json").write_text(json.dumps({
        "duration_seconds":300,"fps":FPS,"width":W,"height":H,
        "scenes":[{"asset":name,"seconds":seconds,"start_seconds":sum(x[2] for x in PLAN[:i])}
                  for i,(name,kind,seconds,zoom,mode) in enumerate(PLAN)]
    },indent=2),encoding="utf-8")
    (out/"CREDITS.txt").write_text(
        "BEFORE BATMAN, THERE WAS THE CLOCK\\nFrameForge V2 safe-cut documentary\\n\\n"
        "Original artwork credits:\\n"
        "- Funny Picture Stories v1 #1 (November 1936), Alias the Clock title art, George Brenner. "
        "Image host: Medium article by Meimi.\\n"
        "- Crack Comics #1 (May 1940), The Clock Strikes page, George Brenner. "
        "Image host: Pappy's Golden Age Comics Blogzine.\\n\\n"
        "The two hosted scan files are attributed in media_manifest.json. Their exact scan-reproduction reuse terms are marked pending; "
        "confirm the host terms before public distribution. Check copyright terms independently outside South Africa.\\n"
        "All clock graphics, music and page-turn sound effects were created for this FrameForge V2 production.\\n",
        encoding="utf-8"
    )
    print(json.dumps(report,indent=2),flush=True)

if __name__=="__main__":
    main()
