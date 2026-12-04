#!/usr/bin/env python3
"""FrameForge V2: Blue Beetle documentary with selected comic-panel excerpts."""
from __future__ import annotations
import argparse
import hashlib
import json
import shutil
import subprocess
import urllib.request
import wave
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageOps

W, H, FPS = 1280, 720, 24
TARGET_SECONDS = 720.0
SCENE_SECONDS = 30.5
TRANSITION_SECONDS = 0.5
TOTAL_SCENES = 24
FRAMES_PER_SCENE = round(SCENE_SECONDS * FPS)
FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_REG = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

# Each source is deliberately used no more than twice.
SCENES = [
    ("THE HERO BEHIND THE NAME", "THREE HEROES • ONE LEGACY", "OPENING", None),
    ("A FAMILY BEFORE THE MASK", "A QUIETER MOMENT FROM 1939", "DAN GARRET", "dan_1939_family"),
    ("DAN GARRET", "THE FIRST BLUE BEETLE", "THE ORIGINAL", "dan_1939_family"),
    ("ONE LETTER, A DIFFERENT ERA", "GARRET → GARRETT", "A REINVENTION", None),
    ("BEFORE THE SCARAB", "VITAMIN 2X • THE EARLY ORIGIN", "THE FIRST VERSION", None),
    ("A CITY OF MYSTERIES", "IDENTITY • RESPONSIBILITY • COMMUNITY", "THE DETECTIVE IDEA", None),
    ("A NAME IN TRANSITION", "FOX → HOLYOKE → CHARLTON", "PUBLISHING HISTORY", None),
    ("THE SCARAB REWRITE", "MID-1960s • A NEW ORIGIN", "THE REINVENTION", None),
    ("THE ARCHAEOLOGIST", "DAN GARRETT • A DIFFERENT MYTHOLOGY", "THE SILVER AGE", None),
    ("ENTER TED KORD", "1966 • THE INVENTOR TAKES THE NAME", "THE SECOND BEETLE", "ted_jaime_meeting"),
    ("KORD INDUSTRIES", "THE INVENTOR • THE COMPANY • THE BUG", "TED KORD", "kord_industries"),
    ("A DIFFERENT KIND OF HERO", "INTELLIGENCE • INGENUITY • HUMOUR", "TED KORD", "ted_jaime_meeting"),
    ("JAIME REYES", "EL PASO, TEXAS • 2006", "THE THIRD BEETLE", "jaime_family"),
    ("THE SCARAB, REIMAGINED", "A NEW HERO • A NEW BOND", "JAIME'S ORIGIN", "jaime_scarab_discovery"),
    ("A NEW KIND OF LEGACY", "FAMILY • COMMUNITY • IDENTITY", "THE NEW GENERATION", "jaime_scarab_discovery"),
    ("THE KORD CONNECTION", "TED AND JAIME • TWO DIFFERENT APPROACHES", "THE HANDOFF", "kord_industries"),
    ("THREE DISTINCT VOICES", "DAN • TED • JAIME", "THE FAMILY TREE", None),
    ("WHAT EACH VERSION BRINGS", "DETECTIVE • INVENTOR • NEW GENERATION", "A LEGACY OF CHANGE", None),
    ("THE FIRST BEETLE'S ADVANTAGE", "A GROUNDED MYSTERY HERO", "THE MISSED OPPORTUNITY", None),
    ("A HERO WITH A HOME", "THE REYES FAMILY AND EL PASO", "JAIME REYES", "jaime_family"),
    ("LEARNING THE SCARAB", "POWER • RESPONSIBILITY • TRUST", "JAIME REYES", "jaime_reflection"),
    ("BUILDING A DISTINCT IDENTITY", "NOT A COPY OF TED OR JAIME", "THE REBOOT IDEA", None),
    ("A LEGACY THAT KEEPS CHANGING", "REINVENTION IS THE THROUGH-LINE", "THE BIG PICTURE", "jaime_reflection"),
    ("THREE BEETLES, ONE LEGACY", "1939 → 1966 → 2006", "BLUE BEETLE", None),
]

PALETTE = [
    ((7, 31, 65), (18, 91, 156), (238, 74, 61)),
    ((9, 40, 77), (24, 117, 171), (247, 196, 100)),
    ((12, 46, 78), (23, 91, 143), (242, 242, 238)),
    ((10, 35, 65), (34, 119, 173), (239, 85, 73)),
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

def download_artwork(project_dir: Path, out_dir: Path):
    manifest = json.loads((project_dir / "sources.json").read_text(encoding="utf-8"))
    artwork = manifest.get("artwork", [])
    if len(artwork) < 4:
        raise RuntimeError("At least four comic-art sources are required.")
    asset_dir = out_dir / "art-assets"
    asset_dir.mkdir(parents=True, exist_ok=True)
    downloaded = {}
    inventory = []
    for item in artwork:
        asset_id = item["id"]
        destination = asset_dir / item["filename"]
        try:
            request = urllib.request.Request(
                item["url"],
                headers={
                    "User-Agent": "Mozilla/5.0 (compatible; FrameForgeV2/1.0; editorial-documentary)",
                    "Referer": item.get("referer", item["source_url"]),
                },
            )
            with urllib.request.urlopen(request, timeout=60) as response:
                data = response.read()
            if len(data) < 5000:
                raise RuntimeError(f"Downloaded file is unexpectedly small ({len(data)} bytes).")
            destination.write_bytes(data)
            with Image.open(destination) as image:
                image.verify()
            with Image.open(destination) as image:
                width, height, fmt = image.width, image.height, image.format
            if width < 300 or height < 200:
                raise RuntimeError(f"Source resolution too small: {width}x{height}.")
            digest = hashlib.sha256(destination.read_bytes()).hexdigest()
            downloaded[asset_id] = destination
            inventory.append({
                "id": asset_id, "file": destination.name, "width": width,
                "height": height, "format": fmt, "bytes": destination.stat().st_size,
                "sha256": digest, "source_url": item["source_url"], "credit": item["credit"]
            })
            print(f"IMPORTED COMIC ART: {asset_id} ({width}x{height}, {destination.stat().st_size} bytes)", flush=True)
        except Exception as exc:
            destination.unlink(missing_ok=True)
            print(f"ART SOURCE SKIPPED: {asset_id}: {exc}", flush=True)
    if len(downloaded) < 4:
        raise RuntimeError(
            f"Only {len(downloaded)} usable comic-art sources imported; at least four are required."
        )
    (out_dir / "asset-inventory.json").write_text(json.dumps(inventory, indent=2), encoding="utf-8")
    return manifest, downloaded, {item["id"]: item for item in artwork}

def make_plate(path: Path, index: int, title: str, strap: str, kicker: str):
    c1, c2, accent = PALETTE[index % len(PALETTE)]
    y = np.linspace(0, 1, H, dtype=np.float32)[:, None, None]
    top = np.asarray(c1, dtype=np.float32)[None, None, :]
    bottom = np.asarray(c2, dtype=np.float32)[None, None, :]
    grad = (top * (1-y) + bottom * y).repeat(W, axis=1)
    img = Image.fromarray(np.uint8(np.clip(grad, 0, 255)), "RGB").convert("RGBA")
    draw = ImageDraw.Draw(img, "RGBA")
    for x in range(18 + (index % 5)*6, W, 38):
        for yy in range(18, H, 38):
            draw.ellipse((x, yy, x+2, yy+2), fill=(221, 238, 250, 34))
    draw.polygon([(0,0),(W*0.46,0),(W*0.22,H),(0,H)], fill=(4,18,40,45))
    draw.arc((W-390, -180, W+130, 340), 10, 290, fill=(*accent,130), width=4)
    draw.arc((W-330, -120, W+70, 390), 10, 290, fill=(255,255,255,55), width=2)
    # Original geometric scarab motif; not a reproduction of a DC logo.
    cx, cy = 1060, 500
    draw.ellipse((cx-44, cy-68, cx+44, cy+68), outline=(*accent,105), width=5)
    draw.ellipse((cx-24, cy-91, cx+24, cy-42), outline=(*accent,105), width=5)
    draw.arc((cx-125, cy-80, cx+5, cy+80), 190, 330, fill=(*accent,90), width=4)
    draw.arc((cx-5, cy-80, cx+125, cy+80), 210, 350, fill=(*accent,90), width=4)
    for dy in (-30, 0, 30):
        draw.line((cx-42, cy+dy, cx-80, cy+dy+18), fill=(*accent,100), width=4)
        draw.line((cx+42, cy+dy, cx+80, cy+dy+18), fill=(*accent,100), width=4)

    draw.rounded_rectangle((78, 68, 380, 112), radius=18, fill=(*accent, 235))
    draw.text((98, 77), kicker.upper(), font=get_font(22, True), fill=(7, 27, 49, 255))
    title_font = get_font(58 if len(title) < 24 else 50, True)
    strap_font = get_font(24, False)
    y0 = 225 if len(title) < 24 else 190
    for line in wrap_text(draw, title, title_font, 920):
        draw.text((88, y0), line, font=title_font, fill=(250, 248, 239, 255),
                  stroke_width=1, stroke_fill=(4, 20, 42, 140))
        y0 += 74
    draw.rounded_rectangle((88, y0+18, 550, y0+24), radius=2, fill=(*accent, 245))
    y0 += 52
    for line in wrap_text(draw, strap, strap_font, 900):
        draw.text((88, y0), line, font=strap_font, fill=(230,239,246,255))
        y0 += 38
    draw.text((84, 674), "A BLUE BEETLE LEGACY DOCUMENTARY", font=get_font(15, True),
              fill=(230,239,246,165))
    img.convert("RGB").save(path, quality=94)

def make_comic_canvas(source_path: Path, target: Path, credit: str, index: int):
    source = Image.open(source_path).convert("RGB")
    background = ImageOps.fit(source, (W, H), method=Image.Resampling.LANCZOS)
    background = background.filter(ImageFilter.GaussianBlur(26))
    background = Image.blend(background, Image.new("RGB", (W,H), (5, 19, 42)), 0.62)
    canvas = background.convert("RGBA")

    page = ImageOps.contain(source, (1160, 632), method=Image.Resampling.LANCZOS)
    frame = Image.new("RGBA", (page.width+18, page.height+18), (249, 244, 232, 255))
    frame.alpha_composite(page.convert("RGBA"), (9,9))
    shadow = Image.new("RGBA", (W,H), (0,0,0,0))
    sx, sy = (W-frame.width)//2, (H-frame.height)//2 - 12
    sd = ImageDraw.Draw(shadow)
    sd.rounded_rectangle((sx+3, sy+3, sx+frame.width-3, sy+frame.height-3),
                         radius=8, fill=(0,0,0,170))
    shadow = shadow.filter(ImageFilter.GaussianBlur(18))
    canvas.alpha_composite(shadow)
    canvas.alpha_composite(frame, (sx,sy))

    # Source credit is a small editorial attribution, not a subtitle or caption track.
    draw = ImageDraw.Draw(canvas, "RGBA")
    draw.rounded_rectangle((28, 673, W-28, 705), radius=8, fill=(3, 16, 34, 208))
    text = credit[:150]
    draw.text((44, 680), text, font=get_font(14, False), fill=(245,247,250,235))
    canvas.convert("RGB").save(target, quality=95)

def render_clip(index: int, still: Path, dest: Path, is_comic: bool):
    zoom = "1.105" if is_comic else "1.045"
    inc = "0.00014" if is_comic else "0.00006"
    vf = (
        f"scale={W}:{H}:flags=lanczos,"
        f"zoompan=z='min(zoom+{inc},{zoom})':d=1:s={W}x{H}:fps={FPS},"
        "setsar=1,format=yuv420p"
    )
    run([
        "ffmpeg","-hide_banner","-loglevel","error","-y",
        "-loop","1","-framerate",str(FPS),"-t",str(SCENE_SECONDS),"-i",str(still),
        "-vf",vf,"-frames:v",str(FRAMES_PER_SCENE),"-r",str(FPS),
        "-an","-c:v","libx264","-preset","veryfast","-crf","19",
        "-pix_fmt","yuv420p","-movflags","+faststart",str(dest)
    ])

def make_video(scenes_dir: Path, output: Path):
    inputs = []
    for i in range(TOTAL_SCENES):
        inputs += ["-i", str(scenes_dir/f"scene-{i:02d}.mp4")]
    filters = []
    for i in range(TOTAL_SCENES):
        filters.append(f"[{i}:v]settb=AVTB,setpts=PTS-STARTPTS,format=yuv420p[v{i}]")
    previous = "v0"
    for i in range(1, TOTAL_SCENES):
        name = f"x{i}"
        offset = i*(SCENE_SECONDS-TRANSITION_SECONDS)
        filters.append(
            f"[{previous}][v{i}]xfade=transition=fade:duration={TRANSITION_SECONDS}:"
            f"offset={offset:.3f}[{name}]"
        )
        previous = name
    run([
        "ffmpeg","-hide_banner","-loglevel","error","-y","-filter_complex_threads","4",
        *inputs,"-filter_complex",";".join(filters),"-map",f"[{previous}]",
        "-an","-t",str(TARGET_SECONDS),"-r",str(FPS),"-c:v","libx264",
        "-preset","veryfast","-crf","18","-pix_fmt","yuv420p","-movflags","+faststart",str(output)
    ])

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
            phase = np.mod(t,.82)
            env = np.exp(-phase*7.0)*np.clip(phase/.02,0,1)
            pulse = np.sin(2*np.pi*(f1*2)*t)*env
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

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input-dir", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    args = ap.parse_args()
    for exe in ("ffmpeg","ffprobe"):
        if not shutil.which(exe):
            raise RuntimeError(f"{exe} is required.")
    args.out_dir.mkdir(parents=True, exist_ok=True)
    manifest, assets, asset_rows = download_artwork(args.input_dir, args.out_dir)
    use_counts = Counter(scene[3] for scene in SCENES if scene[3] and scene[3] in assets)
    if len(use_counts) < 4 or max(use_counts.values(), default=0) > 2:
        raise RuntimeError(f"Comic source reuse gate failed: {dict(use_counts)}")

    scenes_dir = args.out_dir / "scenes"
    scenes_dir.mkdir(exist_ok=True)
    timeline = []
    for i, scene in enumerate(SCENES):
        title, strap, kicker, asset_id = scene
        clip = scenes_dir/f"scene-{i:02d}.mp4"
        if asset_id and asset_id in assets:
            still = scenes_dir/f"comic-canvas-{i:02d}.jpg"
            credit = asset_rows[asset_id]["credit"]
            make_comic_canvas(assets[asset_id], still, credit, i)
            render_clip(i, still, clip, True)
            visual_type = "real-comic-panel-excerpt"
            source_used = asset_id
        else:
            still = scenes_dir/f"plate-{i:02d}.png"
            make_plate(still, i, title, strap, kicker)
            render_clip(i, still, clip, False)
            visual_type = "original-motion-graphic"
            source_used = None
        timeline.append({
            "scene":i+1, "title":title, "strap":strap, "kicker":kicker,
            "source_asset":source_used, "scene_seconds":SCENE_SECONDS,
            "transition_seconds":TRANSITION_SECONDS, "visual_type":visual_type
        })
        print(f"Rendered scene {i+1}/{TOTAL_SCENES}: {title} [{visual_type}]", flush=True)

    art_insert_count = sum(1 for row in timeline if row["source_asset"])
    if art_insert_count < 8:
        raise RuntimeError(f"Insufficient comic-panel inserts: {art_insert_count}")

    voice = args.out_dir/"narration-master-48k-stereo.flac"
    if not voice.is_file():
        raise RuntimeError("Echo narration master is missing. Refusing to render without narration.")
    music = args.out_dir/"original-music-bed.wav"
    sfx = args.out_dir/"original-transition-sfx.wav"
    make_music(music, TARGET_SECONDS)
    make_sfx(sfx, TARGET_SECONDS, [i*(SCENE_SECONDS-TRANSITION_SECONDS) for i in range(1,TOTAL_SCENES)])
    silent = args.out_dir/"picture-master-silent.mp4"
    make_video(scenes_dir, silent)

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
    ], True))
    video = next((s for s in probe["streams"] if s["codec_type"]=="video"), None)
    audio = next((s for s in probe["streams"] if s["codec_type"]=="audio"), None)
    if video is None or audio is None:
        raise RuntimeError("Final MP4 must contain both video and narration audio.")
    duration = float(probe["format"]["duration"])
    frames = int(video.get("nb_read_frames") or 0)
    if (video.get("codec_name"),video.get("width"),video.get("height"),video.get("r_frame_rate")) != ("h264",W,H,"24/1"):
        raise RuntimeError(f"Video stream failed QA: {video}")
    if frames != int(TARGET_SECONDS*FPS):
        raise RuntimeError(f"Frame count mismatch: {frames}")
    if audio.get("codec_name") != "aac" or audio.get("sample_rate") != "48000" or int(audio.get("channels",0)) != 2:
        raise RuntimeError(f"Audio stream failed QA: {audio}")
    if abs(duration-TARGET_SECONDS) > .75:
        raise RuntimeError(f"Duration mismatch: {duration:.3f}s")
    if any(s["codec_type"]=="subtitle" for s in probe["streams"]):
        raise RuntimeError("Unexpected subtitle stream; this project must contain no captions.")
    run(["ffmpeg","-hide_banner","-loglevel","error","-i",str(final),"-f","null","-"])

    timing = json.loads((args.out_dir/"narration-timing.json").read_text(encoding="utf-8"))
    if timing.get("status") != "PASS" or timing.get("word_count",0) < 1050:
        raise RuntimeError(f"Narration quality gate failed: {timing}")

    credits = [
        "BLUE BEETLE: BEFORE THE SCARAB",
        "A FrameForge V2 historical documentary with selected comic-art excerpts and original motion graphics.",
        "",
        "COMIC ART EXCERPTS — SOURCES AND CREDITS",
    ]
    used = sorted(use_counts)
    for asset_id in used:
        row = asset_rows[asset_id]
        credits.append(f"- {row['credit']}")
        credits.append(f"  Source: {row['source_url']}")
    credits += [
        "",
        "Selected excerpts are included for criticism, review and historical commentary. Source and creator credits are provided where identified.",
        "Copyright in the Blue Beetle characters, comic artwork and trademarks remains with the respective rights holders.",
        "No affiliation with or endorsement by DC or Warner Bros. is implied.",
        "The documentary also uses original FrameForge motion graphics, original music and transition sound effects.",
    ]
    (args.out_dir/"CREDITS.txt").write_text("\n".join(credits)+"\n", encoding="utf-8")

    (args.out_dir/"timeline.json").write_text(json.dumps({
        "title":"Blue Beetle: Before the Scarab — The Forgotten Original",
        "duration_seconds":TARGET_SECONDS,"resolution":"1280x720","fps":FPS,
        "voice":"Kokoro Echo (am_echo)","captions":False,
        "scenes":timeline,"source_use_counts":dict(use_counts)
    }, indent=2), encoding="utf-8")

    report = {
        "status":"PASS","title":"Blue Beetle: Before the Scarab — The Forgotten Original",
        "duration_seconds":round(duration,3),"resolution":"1280x720","fps":FPS,
        "frames":frames,"video_codec":"h264","audio_codec":"aac",
        "audio_sample_rate":48000,"audio_channels":2,"captions":False,
        "scene_count":TOTAL_SCENES,"art_insert_count":art_insert_count,
        "unique_art_sources":len(use_counts),"max_uses_per_art_source":max(use_counts.values()),
        "source_use_counts":dict(use_counts),"narration_words":timing["word_count"],
        "video_size_bytes":final.stat().st_size,"full_decode":"PASS",
        "visual_method":"selected real comic-panel excerpts with cinematic pan/zoom, plus original motion graphics",
        "rights_note":"limited excerpts used for commentary/review with source credits; fair-dealing assessment is fact-specific"
    }
    (args.out_dir/"render-report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    project = {
        "schema_version":"frameforge-v2","project_id":"blue-beetle-before-the-scarab",
        "title":report["title"],"description":"A critical history of Dan Garret, Dan Garrett, Ted Kord and Jaime Reyes.",
        "sequence":{"width":W,"height":H,"fps":FPS,"duration_frames":frames,"duration_seconds":duration},
        "audio":{"narration":"narration-master-48k-stereo.flac","voice":"am_echo",
                 "music":"original-music-bed.wav","sfx":"original-transition-sfx.wav"},
        "timeline":timeline,"source_manifest":"sources.json","rights_and_attribution":"CREDITS.txt"
    }
    (args.out_dir/"frameforge-v2-project.json").write_text(json.dumps(project, indent=2), encoding="utf-8")
    (args.out_dir/"README.md").write_text(
        "Final FrameForge V2 export using selected real comic-panel excerpts, cinematic camera movement, "
        "original motion graphics, Kokoro Echo narration, original music and transition SFX. "
        "See CREDITS.txt, sources.json and research-rights.md for source and rights notes.\n",
        encoding="utf-8"
    )
    print(json.dumps(report, indent=2), flush=True)

if __name__ == "__main__":
    main()
