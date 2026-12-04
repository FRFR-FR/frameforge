#!/usr/bin/env python3
"""FrameForge V2 motion-graphic documentary renderer: Blue Beetle — Before the Scarab."""
from __future__ import annotations
import argparse, hashlib, json, math, shutil, subprocess, time, urllib.request, wave
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageFilter

W, H, FPS = 1280, 720, 24
TARGET_SECONDS = 720.0
SCENE_SECONDS = 30.5
TRANSITION_SECONDS = 0.5
TOTAL_SCENES = 24
FRAMES_PER_SCENE = round(SCENE_SECONDS * FPS)
FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_REG = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

SCENES = [
    ("THE HERO BEHIND THE NAME", "THREE HEROES • ONE LEGACY", "OPENING", "dc_dan_garret_intro"),
    ("MYSTERY MEN COMICS #1", "AUGUST 1939 • FOX FEATURES SYNDICATE", "THE BEGINNING", None),
    ("DAN GARRET", "THE FIRST BLUE BEETLE", "THE ORIGINAL", "dc_dan_garret_intro"),
    ("ONE LETTER, A DIFFERENT ERA", "GARRET → GARRETT", "A REINVENTION", "dc_dan_garrett_rework"),
    ("BEFORE THE SCARAB", "VITAMIN 2X • THE EARLY ORIGIN", "THE FIRST VERSION", None),
    ("A CITY OF MYSTERIES", "IDENTITY • RESPONSIBILITY • COMMUNITY", "THE DETECTIVE IDEA", "dc_blue_beetle_14_cover"),
    ("A NAME IN TRANSITION", "FOX → HOLYOKE → CHARLTON", "PUBLISHING HISTORY", None),
    ("THE SCARAB REWRITE", "MID-1960s • A NEW ORIGIN", "THE REINVENTION", "dc_dan_garrett_rework"),
    ("THE ARCHAEOLOGIST", "DAN GARRETT • A DIFFERENT MYTHOLOGY", "THE SILVER AGE", None),
    ("ENTER TED KORD", "1966 • THE INVENTOR TAKES THE NAME", "THE SECOND BEETLE", "dc_ted_kord_bug"),
    ("A DIFFERENT KIND OF HERO", "INTELLIGENCE • INGENUITY • HUMOUR", "TED KORD", None),
    ("THE LEGACY CONTINUES", "THE NAME BECOMES A CHOICE", "THE HANDOFF", "dc_ted_kord_bug"),
    ("JAIME REYES", "EL PASO, TEXAS • 2006", "THE THIRD BEETLE", "dc_jaime_reyes"),
    ("INFINITE CRISIS", "INTRODUCED IN #3 • BLUE BEETLE IN #5", "THE NEW GENERATION", None),
    ("THE SCARAB, REIMAGINED", "FROM MYSTERY TO ALIEN TECHNOLOGY", "JAIME'S ORIGIN", "dc_blue_beetle_relaunch_cover"),
    ("THREE DISTINCT VOICES", "DAN • TED • JAIME", "THE FAMILY TREE", None),
    ("WHAT EACH VERSION BRINGS", "DETECTIVE • INVENTOR • NEW GENERATION", "A LEGACY OF CHANGE", "dc_blue_beetle_14_cover"),
    ("THE FIRST BEETLE'S ADVANTAGE", "A GROUNDED MYSTERY HERO", "THE MISSED OPPORTUNITY", None),
    ("A MODERN STORY POSSIBILITY", "PERIOD DETAIL • LOCAL MYSTERIES", "THE EDITORIAL QUESTION", "dc_blue_beetle_relaunch_cover"),
    ("BUILDING A DISTINCT IDENTITY", "NOT A COPY OF TED OR JAIME", "THE REBOOT IDEA", None),
    ("A LEGACY THAT KEEPS CHANGING", "REINVENTION IS THE THROUGH-LINE", "THE BIG PICTURE", "dc_jaime_reyes"),
    ("BEFORE THE SCARAB", "THE STORY STARTS WITH DAN GARRET", "THE ORIGINAL", None),
    ("THE ORIGINAL STILL MATTERS", "A HERO WITH HIS OWN STORY TO TELL", "THE CONCLUSION", "dc_dan_garret_intro"),
    ("THREE BEETLES, ONE LEGACY", "1939 → 1966 → 2006", "BLUE BEETLE", None),
]

PALETTE = [
    ((7, 31, 65), (18, 91, 156), (233, 183, 103)),
    ((9, 40, 77), (24, 117, 171), (241, 209, 151)),
    ((12, 46, 78), (23, 91, 143), (246, 195, 112)),
    ((10, 35, 65), (34, 119, 173), (237, 201, 133)),
]

def run(cmd, capture=False):
    p = subprocess.run(cmd, text=True, stdout=subprocess.PIPE if capture else None,
                       stderr=subprocess.STDOUT if capture else None)
    if p.returncode:
        detail = (p.stdout or "")[-6000:] if capture else ""
        raise RuntimeError(f"Command failed ({p.returncode}): {cmd[0]}\n{detail}")
    return p.stdout if capture else ""

def get_font(size, bold=True):
    path = FONT_BOLD if bold else FONT_REG
    return ImageFont.truetype(path, size) if Path(path).is_file() else ImageFont.load_default()

def wrap_text(draw, text, font, max_width):
    words, lines, current = text.split(), [], ""
    for word in words:
        candidate = (current + " " + word).strip()
        if draw.textbbox((0, 0), candidate, font=font)[2] <= max_width:
            current = candidate
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines

def draw_scarab_motif(draw, cx, cy, scale, color, width=5):
    # Original geometric insect/legacy motif, not a reproduction of a DC logo.
    draw.ellipse((cx-42*scale, cy-65*scale, cx+42*scale, cy+65*scale),
                 outline=color, width=max(2, int(width*scale)))
    draw.ellipse((cx-25*scale, cy-82*scale, cx+25*scale, cy-35*scale),
                 outline=color, width=max(2, int(width*scale)))
    draw.arc((cx-120*scale, cy-70*scale, cx+5*scale, cy+80*scale), 190, 330,
             fill=color, width=max(2, int(width*scale)))
    draw.arc((cx-5*scale, cy-70*scale, cx+120*scale, cy+80*scale), 210, 350,
             fill=color, width=max(2, int(width*scale)))
    draw.line((cx-18*scale, cy-80*scale, cx-55*scale, cy-115*scale), fill=color, width=max(2, int(width*scale)))
    draw.line((cx+18*scale, cy-80*scale, cx+55*scale, cy-115*scale), fill=color, width=max(2, int(width*scale)))
    for dy in (-30, 0, 30):
        draw.line((cx-42*scale, cy+dy*scale, cx-75*scale, cy+(dy+18)*scale), fill=color, width=max(2, int(width*scale)))
        draw.line((cx+42*scale, cy+dy*scale, cx+75*scale, cy+(dy+18)*scale), fill=color, width=max(2, int(width*scale)))

def make_plate(path: Path, index: int, title: str, strap: str, kicker: str, has_art: bool):
    c1, c2, accent = PALETTE[index % len(PALETTE)]
    y = np.linspace(0, 1, H, dtype=np.float32)[:, None, None]
    top = np.asarray(c1, dtype=np.float32)[None, None, :]
    bottom = np.asarray(c2, dtype=np.float32)[None, None, :]
    grad = (top * (1-y) + bottom * y).repeat(W, axis=1)
    img = Image.fromarray(np.uint8(np.clip(grad, 0, 255)), "RGB").convert("RGBA")
    draw = ImageDraw.Draw(img, "RGBA")

    # Subtle print texture and moving-camera-friendly graphic geometry.
    for x in range(18 + (index % 5)*6, W, 38):
        for yy in range(18, H, 38):
            draw.ellipse((x, yy, x+2, yy+2), fill=(221, 238, 250, 34))
    draw.polygon([(0,0),(W*0.46,0),(W*0.22,H),(0,H)], fill=(4,18,40,45))
    draw.arc((W-390, -180, W+130, 340), 10, 290, fill=(*accent,95), width=3)
    draw.arc((W-330, -120, W+70, 390), 10, 290, fill=(255,255,255,50), width=2)
    draw_scarab_motif(draw, 1090, 530, 1.2, (*accent,75), 4)

    small = get_font(22, True)
    title_font = get_font(58 if len(title) < 24 else 50, True)
    strap_font = get_font(24, False)
    draw.rounded_rectangle((78, 68, 380, 112), radius=18, fill=(*accent, 235))
    draw.text((98, 77), kicker.upper(), font=small, fill=(7, 27, 49, 255))

    text_width = 590 if has_art else 1000
    x0 = 84 if has_art else 110
    y0 = 225 if len(title) < 24 else 190
    lines = wrap_text(draw, title, title_font, text_width)
    for line in lines:
        draw.text((x0, y0), line, font=title_font, fill=(250, 248, 239, 255),
                  stroke_width=1, stroke_fill=(4, 20, 42, 120))
        y0 += 74
    draw.rounded_rectangle((x0, y0+22, x0+min(text_width, 480), y0+27), radius=2, fill=(*accent, 235))
    y0 += 58
    for line in wrap_text(draw, strap, strap_font, text_width):
        draw.text((x0, y0), line, font=strap_font, fill=(230, 239, 246, 255))
        y0 += 38

    # Original chapter-specific visual cues.
    if index in (1, 2, 3, 4, 6, 7, 8, 12, 13, 15, 17, 21, 23):
        year_map = {1:"1939",2:"DAN GARRET",3:"GARRET / GARRETT",4:"BEFORE THE SCARAB",6:"FOX  •  HOLYOKE  •  CHARLTON",7:"1960s",8:"ARCHAEOLOGIST",12:"2006",13:"INFINITE CRISIS",15:"THREE GENERATIONS",17:"MYSTERY",21:"1939",23:"1939  /  1966  /  2006"}
        year = year_map.get(index, "")
        yf = get_font(30, True)
        draw.text((x0, 590), year, font=yf, fill=(*accent, 245))
    else:
        # Timeline spine, orbit lines and milestone nodes.
        line_y = 575
        draw.line((120, line_y, 1160, line_y), fill=(255,255,255,125), width=4)
        for j, lab in enumerate(("1939","1966","2006")):
            xx = 180 + j*455
            draw.ellipse((xx-11,line_y-11,xx+11,line_y+11), fill=(*accent,255))
            draw.text((xx-40,line_y+23), lab, font=get_font(19,True), fill=(246,247,247,220))

    # Small production signature only; not a subtitle.
    draw.text((84, 674), "A BLUE BEETLE LEGACY DOCUMENTARY", font=get_font(15,True), fill=(230,239,246,145))
    img.convert("RGB").save(path, quality=95)

def make_art_panel(source: Path, target: Path):
    src = Image.open(source).convert("RGB")
    panel = Image.new("RGBA", (490, 550), (0,0,0,0))
    shadow = Image.new("RGBA", (490,550), (0,0,0,0))
    sd = ImageDraw.Draw(shadow)
    sd.rounded_rectangle((7,7,483,543), radius=12, fill=(0,0,0,125))
    shadow = shadow.filter(ImageFilter.GaussianBlur(10))
    panel.alpha_composite(shadow)
    d = ImageDraw.Draw(panel)
    d.rounded_rectangle((5,5,475,535), radius=10, fill=(243,235,216,255), outline=(255,255,255,255), width=4)
    view = ImageOps.contain(src, (438, 492), method=Image.Resampling.LANCZOS)
    x = (480-view.width)//2 + 2
    y = (530-view.height)//2 + 2
    panel.paste(view, (x,y), None)
    panel.save(target)

def download_sources(project_dir: Path, out: Path):
    sources = json.loads((project_dir/"sources.json").read_text(encoding="utf-8"))
    assets_dir = out/"sources"
    assets_dir.mkdir(parents=True, exist_ok=True)
    records = []
    for item in sources["artwork"]:
        dest = assets_dir/(item["id"]+".img")
        req = urllib.request.Request(item["url"], headers={
            "User-Agent":"Mozilla/5.0 (compatible; FrameForgeV2/BlueBeetleDocumentary)",
            "Referer":item["page"],
            "Accept":"image/jpeg,image/png,image/webp,image/*;q=0.8"
        })
        last_error = None
        for attempt in range(3):
            try:
                with urllib.request.urlopen(req, timeout=60) as response:
                    raw = response.read(20_000_001)
                    content_type = response.headers.get("Content-Type","").split(";",1)[0].lower()
                if len(raw) < 12000 or len(raw) > 20_000_000:
                    raise RuntimeError(f"Image byte size outside validation limits: {len(raw)}")
                dest.write_bytes(raw)
                with Image.open(dest) as image:
                    image.load()
                    width, height = image.size
                    fmt = image.format
                if width < 500 or height < 500 or fmt not in ("JPEG","PNG","WEBP"):
                    raise RuntimeError(f"Image format or dimensions failed validation: {fmt} {width}x{height}")
                digest = hashlib.sha256(raw).hexdigest()
                rec = {
                    "id":item["id"],"path":str(dest),"source_url":item["url"],
                    "page":item["page"],"context":item["context"],
                    "bytes":len(raw),"width":width,"height":height,"format":fmt,
                    "http_content_type":content_type,"sha256":digest,
                    "max_uses":item["max_uses"],
                    "display_seconds_per_use":item["display_seconds_per_use"],
                    "rights_note":item["rights"]
                }
                records.append(rec)
                print(f"Verified editorial asset {item['id']}: {width}x{height} {fmt}, {len(raw)} bytes, SHA256 {digest[:12]}",flush=True)
                break
            except Exception as exc:
                last_error = exc
                dest.unlink(missing_ok=True)
                if attempt == 2:
                    raise RuntimeError(f"Source download/validation failed for {item['id']}: {last_error}") from exc
                time.sleep(2*(attempt+1))
    (out/"source-download-report.json").write_text(json.dumps(records,indent=2),encoding="utf-8")
    return {r["id"]:Path(r["path"]) for r in records}, records, sources

def make_music(path: Path, seconds: float):
    rate = 48000
    block = rate*4
    progressions = [
        (146.83,174.61,220.00),(130.81,164.81,196.00),
        (110.00,138.59,164.81),(123.47,155.56,185.00),
        (164.81,196.00,246.94),(146.83,185.00,220.00)
    ]
    with wave.open(str(path),"wb") as wf:
        wf.setnchannels(2); wf.setsampwidth(2); wf.setframerate(rate)
        total = int(seconds*rate)
        for start in range(0,total,block):
            n = min(block,total-start)
            t = (np.arange(n,dtype=np.float32)+start)/rate
            bars = (t//12).astype(np.int32)%len(progressions)
            f1 = np.take(np.array([p[0] for p in progressions]),bars)
            f2 = np.take(np.array([p[1] for p in progressions]),bars)
            f3 = np.take(np.array([p[2] for p in progressions]),bars)
            pad = (np.sin(2*np.pi*f1*t)+.62*np.sin(2*np.pi*f2*t+.3)+.42*np.sin(2*np.pi*f3*t+.7))/2.05
            bass = np.sin(2*np.pi*(f1/2)*t + .16*np.sin(2*np.pi*t/7.4))
            pulse_phase = np.mod(t, .82)
            pulse_env = np.exp(-pulse_phase*7.0)*np.clip(pulse_phase/.02,0,1)
            pulse = np.sin(2*np.pi*(f1*2)*t)*pulse_env
            shimmer = np.sin(2*np.pi*(f3*2)*t+.4*np.sin(2*np.pi*t/3.4))*np.maximum(0,np.sin(2*np.pi*t/5.2))**5
            left = .046*pad + .018*bass + .009*pulse + .006*shimmer
            right = .044*np.roll(pad,29) + .017*bass + .009*pulse + .006*np.roll(shimmer,17)
            stereo = np.stack((left,right),axis=1).clip(-.20,.20)
            wf.writeframes((stereo*32767).astype("<i2").tobytes())

def make_sfx(path: Path, seconds: float, starts):
    rate = 48000
    total = int(seconds*rate)
    mix = np.zeros((total,2),dtype=np.float32)
    for index,sec in enumerate(starts):
        start = int(sec*rate)
        length = int(.62*rate)
        if start+length > total:
            continue
        x = np.arange(length,dtype=np.float32)/rate
        rng = np.random.default_rng(4109+index*61)
        noise = rng.normal(0,1,length).astype(np.float32)
        env = np.sin(np.pi*np.clip(x/.62,0,1))**1.7
        sweep = np.sin(2*np.pi*(220+320*x)*x)
        low = np.sin(2*np.pi*(65+15*x)*x)*np.exp(-x*5.5)
        cue = np.tanh((.025*noise+.025*sweep+.045*low)*1.7)*env
        mix[start:start+length,0] += cue
        mix[start:start+length,1] += cue*.93
    np.clip(mix,-.8,.8,out=mix)
    with wave.open(str(path),"wb") as wf:
        wf.setnchannels(2); wf.setsampwidth(2); wf.setframerate(rate)
        wf.writeframes((mix*32767).astype("<i2").tobytes())

def render_scene(index: int, scene, plate: Path, art_panel: Path|None, dest: Path):
    title, strap, kicker, _asset = scene
    if art_panel:
        vf = (
            "[0:v]scale=1280:720:flags=lanczos,"
            "zoompan=z='min(zoom+0.00010,1.035)':d=1:s=1280x720:fps=24,"
            "setsar=1,format=yuv420p[bg];"
            "[1:v]scale=490:550,zoompan=z='min(zoom+0.00055,1.06)':d=1:s=490x550:fps=24,"
            "format=rgba,fade=t=in:st=0.6:d=0.45:alpha=1,"
            "fade=t=out:st=10.8:d=1.0:alpha=1[art];"
            "[bg][art]overlay=x=720:y=85:enable='between(t,0.6,12)'[outv]"
        )
        cmd = [
            "ffmpeg","-hide_banner","-loglevel","error","-y",
            "-loop","1","-framerate",str(FPS),"-t",str(SCENE_SECONDS),"-i",str(plate),
            "-loop","1","-framerate",str(FPS),"-t","12","-i",str(art_panel),
            "-filter_complex",vf,"-map","[outv]","-frames:v",str(FRAMES_PER_SCENE),
            "-r",str(FPS),"-an","-c:v","libx264","-preset","veryfast","-crf","19",
            "-pix_fmt","yuv420p","-movflags","+faststart",str(dest)
        ]
    else:
        vf = (
            "scale=1280:720:flags=lanczos,"
            "zoompan=z='min(zoom+0.00010,1.035)':d=1:s=1280x720:fps=24,"
            "setsar=1,format=yuv420p"
        )
        cmd = [
            "ffmpeg","-hide_banner","-loglevel","error","-y",
            "-loop","1","-framerate",str(FPS),"-t",str(SCENE_SECONDS),"-i",str(plate),
            "-vf",vf,"-frames:v",str(FRAMES_PER_SCENE),"-r",str(FPS),
            "-an","-c:v","libx264","-preset","veryfast","-crf","19",
            "-pix_fmt","yuv420p","-movflags","+faststart",str(dest)
        ]
    run(cmd)

def make_video(scenes_dir: Path, output: Path):
    inputs = []
    for i in range(TOTAL_SCENES):
        inputs += ["-i",str(scenes_dir/f"scene-{i:02d}.mp4")]
    filters = []
    for i in range(TOTAL_SCENES):
        filters.append(f"[{i}:v]settb=AVTB,setpts=PTS-STARTPTS,format=yuv420p[v{i}]")
    previous = "v0"
    for i in range(1,TOTAL_SCENES):
        name = f"x{i}"
        offset = i*(SCENE_SECONDS-TRANSITION_SECONDS)
        filters.append(
            f"[{previous}][v{i}]xfade=transition=fade:duration={TRANSITION_SECONDS}:"
            f"offset={offset:.3f}[{name}]"
        )
        previous = name
    cmd = ["ffmpeg","-hide_banner","-loglevel","error","-y","-filter_complex_threads","4",*inputs,
           "-filter_complex",";".join(filters),"-map",f"[{previous}]",
           "-an","-t",str(TARGET_SECONDS),"-r",str(FPS),"-c:v","libx264",
           "-preset","veryfast","-crf","18","-pix_fmt","yuv420p","-movflags","+faststart",str(output)]
    run(cmd)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input-dir",type=Path,required=True)
    ap.add_argument("--out-dir",type=Path,required=True)
    args = ap.parse_args()
    for exe in ("ffmpeg","ffprobe"):
        if not shutil.which(exe):
            raise RuntimeError(f"{exe} is required.")
    args.out_dir.mkdir(parents=True,exist_ok=True)
    source_paths, source_records, source_index = download_sources(args.input_dir,args.out_dir)

    # Build twenty-four distinct, moving graphic scenes; six official source assets appear at most twice.
    scenes_dir = args.out_dir/"scenes"
    panels_dir = args.out_dir/"art-panels"
    scenes_dir.mkdir(exist_ok=True); panels_dir.mkdir(exist_ok=True)
    panel_paths = {}
    for asset_id,path in source_paths.items():
        panel = panels_dir/(asset_id+".png")
        make_art_panel(path,panel)
        panel_paths[asset_id] = panel

    use_counts = Counter()
    timeline = []
    for i,scene in enumerate(SCENES):
        title,strap,kicker,asset_id = scene
        plate = scenes_dir/f"plate-{i:02d}.png"
        make_plate(plate,i,title,strap,kicker,asset_id is not None)
        art_panel = None
        if asset_id:
            use_counts[asset_id] += 1
            if use_counts[asset_id] > 2:
                raise RuntimeError(f"Source artwork reused more than twice: {asset_id}")
            art_panel = panel_paths[asset_id]
        clip = scenes_dir/f"scene-{i:02d}.mp4"
        render_scene(i,scene,plate,art_panel,clip)
        timeline.append({
            "scene":i+1,"title":title,"strap":strap,"kicker":kicker,
            "source_asset":asset_id,"source_display_seconds":12 if asset_id else 0,
            "scene_seconds":SCENE_SECONDS,"transition_seconds":TRANSITION_SECONDS,
            "visual_type":"editorial-art-insert" if asset_id else "original-motion-graphic"
        })
        print(f"Rendered scene {i+1}/{TOTAL_SCENES}: {title}",flush=True)

    if max(use_counts.values(),default=0) > 2:
        raise RuntimeError(f"Artwork source use limit failed: {dict(use_counts)}")
    voice = args.out_dir/"narration-master-48k-stereo.flac"
    if not voice.is_file():
        raise RuntimeError("Echo narration master is missing. Refusing to render without narration.")
    music = args.out_dir/"original-music-bed.wav"
    sfx = args.out_dir/"original-transition-sfx.wav"
    make_music(music,TARGET_SECONDS)
    make_sfx(sfx,TARGET_SECONDS,[i*(SCENE_SECONDS-TRANSITION_SECONDS) for i in range(1,TOTAL_SCENES)])
    silent = args.out_dir/"picture-master-silent.mp4"
    make_video(scenes_dir,silent)

    final = args.out_dir/"blue-beetle-before-the-scarab-12min-720p.mp4"
    run([
        "ffmpeg","-hide_banner","-loglevel","error","-y",
        "-i",str(silent),"-i",str(voice),"-i",str(music),"-i",str(sfx),
        "-filter_complex",
        "[1:a]volume=1.0[n];[2:a]volume=0.19[m];[3:a]volume=0.18[s];"
        "[n][m][s]amix=inputs=3:duration=first:dropout_transition=0,"
        "alimiter=limit=0.96,afade=t=in:st=0:d=0.08,afade=t=out:st=718.8:d=1.1[a]",
        "-map","0:v","-map","[a]","-c:v","copy","-c:a","aac","-b:a","192k",
        "-ar","48000","-ac","2","-t",str(TARGET_SECONDS),"-movflags","+faststart",str(final)
    ])

    probe = json.loads(run([
        "ffprobe","-v","error","-count_frames","-show_streams","-show_format","-of","json",str(final)
    ],True))
    video = next((s for s in probe["streams"] if s["codec_type"]=="video"),None)
    audio = next((s for s in probe["streams"] if s["codec_type"]=="audio"),None)
    if video is None or audio is None:
        raise RuntimeError("Final MP4 must contain both video and narration audio.")
    duration = float(probe["format"]["duration"])
    frames = int(video.get("nb_read_frames") or 0)
    if (video.get("codec_name"),video.get("width"),video.get("height"),video.get("r_frame_rate")) != ("h264",1280,720,"24/1"):
        raise RuntimeError(f"Video stream failed QA: {video}")
    if frames != int(TARGET_SECONDS*FPS):
        raise RuntimeError(f"Frame count mismatch: {frames} != {int(TARGET_SECONDS*FPS)}")
    if audio.get("codec_name") != "aac" or audio.get("sample_rate") != "48000" or int(audio.get("channels",0)) != 2:
        raise RuntimeError(f"Audio stream failed QA: {audio}")
    if abs(duration-TARGET_SECONDS) > .75:
        raise RuntimeError(f"Duration mismatch: {duration:.3f}s")
    subtitle_streams = [s for s in probe["streams"] if s["codec_type"]=="subtitle"]
    if subtitle_streams:
        raise RuntimeError("Unexpected subtitle stream detected; this project must contain no captions.")
    run(["ffmpeg","-hide_banner","-loglevel","error","-i",str(final),"-f","null","-"])

    timing = json.loads((args.out_dir/"narration-timing.json").read_text(encoding="utf-8"))
    if timing.get("status") != "PASS" or timing.get("word_count",0) < 1050:
        raise RuntimeError(f"Narration quality gate failed: {timing}")
    rights_by_id = {a["id"]:a for a in source_records}
    for asset_id,count in use_counts.items():
        if count > rights_by_id[asset_id]["max_uses"]:
            raise RuntimeError(f"Source use ledger exceeds source policy: {asset_id} {count}")

    credits = (
        "BLUE BEETLE: BEFORE THE SCARAB\n"
        "Historical information: DC.com official Blue Beetle character page; DC.com, 'Meet the Beetles!' (2023); "
        "CGC, 'Mystery Men Comics #1' (2023).\n"
        "Selected editorial artwork: DC.com official retrospective image assets, © DC / respective rights holders. "
        "Used as brief contextual references for historical criticism. No ownership or endorsement implied.\n"
        "Rights status: provenance verified; reuse licence not supplied. Review/fair-dealing assessment is context-specific "
        "and is not a guarantee of clearance. Obtain permission or legal review before monetized publication.\n"
    )
    (args.out_dir/"CREDITS.txt").write_text(credits,encoding="utf-8")
    (args.out_dir/"timeline.json").write_text(json.dumps({
        "title":"Blue Beetle: Before the Scarab — The Forgotten Original",
        "duration_seconds":TARGET_SECONDS,"resolution":"1280x720","fps":FPS,
        "voice":"Kokoro Echo (am_echo)","captions":False,
        "scenes":timeline,"source_use_counts":dict(use_counts)
    },indent=2),encoding="utf-8")
    report = {
        "status":"PASS","title":"Blue Beetle: Before the Scarab — The Forgotten Original",
        "duration_seconds":round(duration,3),"resolution":"1280x720","fps":FPS,
        "frames":frames,"video_codec":"h264","audio_codec":"aac",
        "audio_sample_rate":48000,"audio_channels":2,"captions":False,
        "scene_count":TOTAL_SCENES,"art_insert_count":sum(use_counts.values()),
        "unique_art_sources":len(source_records),"max_uses_per_art_source":max(use_counts.values(),default=0),
        "source_use_counts":dict(use_counts),"narration_words":timing["word_count"],
        "video_size_bytes":final.stat().st_size,"full_decode":"PASS",
        "source_provenance":"source-download-report.json","rights_note":"technical verification is not copyright clearance"
    }
    (args.out_dir/"render-report.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    project = {
        "schema_version":"frameforge-v2",
        "project_id":"blue-beetle-before-the-scarab",
        "title":report["title"],"description":"A critical history of Dan Garret, Dan Garrett, Ted Kord and Jaime Reyes.",
        "sequence":{"width":W,"height":H,"fps":FPS,"duration_frames":frames,"duration_seconds":duration},
        "audio":{"narration":"narration-master-48k-stereo.flac","voice":"am_echo",
                 "music":"original-music-bed.wav","sfx":"original-transition-sfx.wav"},
        "timeline":timeline,"source_manifest":"source-download-report.json",
        "rights_and_attribution":"CREDITS.txt"
    }
    (args.out_dir/"frameforge-v2-project.json").write_text(json.dumps(project,indent=2),encoding="utf-8")
    (args.out_dir/"README.md").write_text(
        "Final FrameForge V2 export. See render-report.json for QA and CREDITS.txt / research-rights.md for source limitations.\\n",
        encoding="utf-8"
    )
    print(json.dumps(report,indent=2),flush=True)

if __name__ == "__main__":
    main()
