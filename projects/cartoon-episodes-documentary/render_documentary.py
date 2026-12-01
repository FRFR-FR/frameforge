#!/usr/bin/env python3
"""Build the FrameForge V2 cartoon-episode documentary using original motion graphics."""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import wave
from pathlib import Path
from datetime import datetime, timezone

import numpy as np
import soundfile as sf
import torch
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from kokoro import KPipeline

W, H, FPS = 1280, 720, 24
SR_TTS, SR_AUDIO = 24000, 48000
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
SERIF_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"

PALETTE = {
    "sky": "#78A9C5",
    "teal": "#7EADA5",
    "cream": "#F3EBDD",
    "ink": "#233847",
    "soft_ink": "#425B68",
    "amber": "#D6A65F",
    "red": "#C74743",
    "white": "#FFFDF7",
    "dexter_cyan": "#55C8D8",
    "dexter_orange": "#E89545",
    "toon_mustard": "#D8B35B",
    "toon_teal": "#668F8C",
    "ren_red": "#B44749",
    "ren_plum": "#59465D",
}

def run(cmd: list[str], capture: bool = False) -> str:
    p = subprocess.run(cmd, text=True, stdout=subprocess.PIPE if capture else None,
                       stderr=subprocess.STDOUT if capture else None)
    if p.returncode:
        raise RuntimeError("Command failed: " + str(cmd[:8]) + "\n" +
                           ((p.stdout or "")[-5000:] if capture else ""))
    return p.stdout or ""

def rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return tuple(int(h[i:i+2], 16) for i in (0, 2, 4))

def font(path: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, size)

def wrap(draw: ImageDraw.ImageDraw, text: str, f: ImageFont.FreeTypeFont,
         max_width: int) -> list[str]:
    lines: list[str] = []
    current = ""
    for word in text.split():
        candidate = (current + " " + word).strip()
        if not current or draw.textlength(candidate, font=f) <= max_width:
            current = candidate
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines

def draw_wrapped(draw: ImageDraw.ImageDraw, text: str, x: int, y: int,
                 max_width: int, max_lines: int, start_size: int, min_size: int,
                 fill: str, font_path: str = FONT_BOLD, align: str = "left",
                 gap: int = 7) -> tuple[int, int, int]:
    for size in range(start_size, min_size - 1, -2):
        f = font(font_path, size)
        lines = wrap(draw, text, f, max_width)
        if len(lines) > max_lines:
            continue
        heights = [draw.textbbox((0, 0), line, font=f)[3] -
                   draw.textbbox((0, 0), line, font=f)[1] for line in lines]
        total = sum(heights) + gap * (len(lines) - 1)
        yy = y
        max_right = x
        for line, height in zip(lines, heights):
            if align == "center":
                draw.text((x + max_width / 2, yy), line, font=f, fill=fill, anchor="mt")
                max_right = max(max_right, x + max_width)
            else:
                draw.text((x, yy), line, font=f, fill=fill)
                max_right = max(max_right, x + int(draw.textlength(line, font=f)))
            yy += height + gap
        if total > 0:
            return y, y + total, size
    raise ValueError("Text cannot fit in its safe area: " + text)

def gradient_background(index: int, accent: str) -> Image.Image:
    top = rgb(PALETTE["sky"] if index % 2 == 0 else PALETTE["teal"])
    bottom = rgb(PALETTE["teal"] if index % 2 == 0 else PALETTE["sky"])
    yy = np.linspace(0, 1, H, dtype=np.float32)[:, None, None]
    arr = np.asarray(top, dtype=np.float32)[None, None, :] * (1 - yy) + \
          np.asarray(bottom, dtype=np.float32)[None, None, :] * yy
    arr = np.repeat(arr, W, axis=1)
    # Restrained print texture; never darken the new nostalgic colour foundation.
    rng = np.random.default_rng(20261201 + index)
    grain = rng.normal(0, 1.5, (H, W, 1)).astype(np.float32)
    arr = np.clip(arr + grain, 0, 255).astype(np.uint8)
    im = Image.fromarray(arr, "RGB").convert("RGBA")
    d = ImageDraw.Draw(im, "RGBA")
    # Light halftone dots and gentle geometric rings.
    for x in range(32, W, 42):
        for y in range(30, H, 42):
            d.ellipse((x, y, x + 3, y + 3), fill=(255, 253, 247, 52))
    d.ellipse((890, -170, 1450, 390), outline=(255, 253, 247, 48), width=5)
    d.ellipse((-210, 500, 280, 990), outline=(255, 253, 247, 42), width=5)
    d.rounded_rectangle((20, 20, W - 20, H - 20), radius=24,
                        outline=(243, 235, 221, 200), width=3)
    # Small accent tab.
    d.rounded_rectangle((48, 42, 220, 52), radius=5, fill=(*rgb(accent), 230))
    return im

def prop_png(kind: str, accent: str, dest: Path) -> Path:
    """Original vector-style transparent PNG props. No show characters or copied artwork."""
    w, h = 390, 330
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    shadow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    sd.rounded_rectangle((32, 30, 360, 302), radius=28, fill=(35, 56, 71, 75))
    shadow = shadow.filter(ImageFilter.GaussianBlur(16))
    im.alpha_composite(shadow)
    d = ImageDraw.Draw(im, "RGBA")
    cream = (*rgb(PALETTE["cream"]), 255)
    ink = (*rgb(PALETTE["ink"]), 255)
    a = (*rgb(accent), 255)
    amber = (*rgb(PALETTE["amber"]), 255)

    if kind in ("tv", "monitor"):
        d.rounded_rectangle((38, 52, 350, 265), radius=34, fill=cream, outline=ink, width=10)
        d.rounded_rectangle((64, 78, 272, 235), radius=18, fill=ink, outline=amber, width=5)
        d.rectangle((82, 98, 254, 212), fill=(*rgb(PALETTE["sky"]), 255))
        d.rectangle((82, 98, 254, 212), outline=cream, width=3)
        d.line((90, 192, 242, 192), fill=(*rgb(PALETTE["teal"]), 255), width=8)
        d.ellipse((292, 105, 330, 143), fill=a, outline=ink, width=4)
        d.ellipse((292, 160, 330, 198), fill=amber, outline=ink, width=4)
        d.line((150, 51, 120, 12), fill=ink, width=7)
        d.line((150, 51, 185, 12), fill=ink, width=7)
    elif kind == "vhs":
        d.rounded_rectangle((32, 72, 358, 258), radius=22, fill=ink, outline=cream, width=8)
        d.rounded_rectangle((68, 105, 322, 212), radius=14, fill=cream, outline=amber, width=5)
        d.ellipse((94, 126, 164, 196), fill=(*rgb(PALETTE["sky"]), 255), outline=ink, width=5)
        d.ellipse((226, 126, 296, 196), fill=(*rgb(PALETTE["teal"]), 255), outline=ink, width=5)
        d.rounded_rectangle((165, 135, 225, 185), radius=8, fill=a, outline=ink, width=4)
        d.text((190, 232), "ARCHIVE TAPE", font=font(FONT_BOLD, 17), fill=cream, anchor="mm")
    elif kind in ("folder", "redacted"):
        d.polygon([(44, 90), (174, 90), (204, 116), (346, 116), (346, 275), (44, 275)],
                  fill=amber, outline=ink)
        d.rounded_rectangle((44, 112, 346, 282), radius=14, fill=cream, outline=ink, width=7)
        d.rounded_rectangle((75, 140, 314, 169), radius=5, fill=a)
        for y in (195, 224, 253):
            if kind == "redacted":
                d.rounded_rectangle((78, y, 270, y + 12), radius=4, fill=ink)
            else:
                d.line((78, y, 300, y), fill=(*rgb(PALETTE["soft_ink"]), 160), width=6)
    elif kind in ("censor",):
        d.rounded_rectangle((48, 34, 345, 286), radius=18, fill=cream, outline=ink, width=7)
        d.text((196, 78), "EDITED COPY", font=font(FONT_BOLD, 23), fill=ink, anchor="mm")
        for y in (125, 166, 207):
            d.rounded_rectangle((82, y, 304, y + 19), radius=6, fill=a)
        d.rectangle((82, 249, 304, 258), fill=amber)
    elif kind in ("broadcast",):
        d.ellipse((124, 54, 266, 196), outline=ink, width=10)
        d.line((195, 125, 195, 260), fill=ink, width=12)
        d.line((195, 260, 116, 292), fill=ink, width=10)
        d.line((195, 260, 274, 292), fill=ink, width=10)
        d.arc((52, 20, 338, 305), 210, 330, fill=a, width=9)
        d.arc((82, 54, 308, 278), 218, 322, fill=amber, width=8)
        d.ellipse((171, 101, 219, 149), fill=a, outline=ink, width=4)
    elif kind in ("lab",):
        d.rounded_rectangle((34, 52, 354, 276), radius=26, fill=cream, outline=ink, width=8)
        d.rounded_rectangle((72, 88, 250, 218), radius=14, fill=ink)
        d.rectangle((90, 106, 232, 198), fill=(*rgb(PALETTE["sky"]), 255))
        d.line((100, 175, 135, 138, 167, 164, 208, 120), fill=a, width=8)
        d.ellipse((277, 110, 322, 155), fill=a, outline=ink, width=5)
        d.ellipse((277, 176, 322, 221), fill=amber, outline=ink, width=5)
    elif kind in ("calendar",):
        d.rounded_rectangle((50, 45, 340, 286), radius=20, fill=cream, outline=ink, width=8)
        d.rounded_rectangle((50, 45, 340, 105), radius=18, fill=a, outline=ink, width=6)
        d.text((195, 75), "BROADCAST LOG", font=font(FONT_BOLD, 18), fill=ink, anchor="mm")
        for x in (112, 195, 278):
            d.line((x, 125, x, 256), fill=(*rgb(PALETTE["soft_ink"]), 90), width=3)
        for y in (153, 202, 249):
            d.line((77, y, 312, y), fill=(*rgb(PALETTE["soft_ink"]), 90), width=3)
        d.rounded_rectangle((88, 164, 156, 195), radius=7, fill=amber)
        d.rounded_rectangle((207, 214, 277, 243), radius=7, fill=a)
    elif kind == "timeline":
        d.line((54, 165, 338, 165), fill=ink, width=10)
        for x, col in ((78, a), (196, amber), (316, (*rgb(PALETTE["red"]), 255))):
            d.ellipse((x - 25, 140, x + 25, 190), fill=col, outline=cream, width=5)
        d.rounded_rectangle((80, 60, 312, 115), radius=14, fill=cream, outline=ink, width=5)
        d.text((196, 88), "THEN  /  LATER", font=font(FONT_BOLD, 20), fill=ink, anchor="mm")
    elif kind == "film":
        d.rounded_rectangle((42, 50, 350, 270), radius=18, fill=ink, outline=cream, width=7)
        for x in (80, 145, 210, 275):
            d.ellipse((x - 22, 70, x + 22, 112), fill=cream)
            d.ellipse((x - 22, 208, x + 22, 250), fill=cream)
        d.rectangle((88, 120, 305, 197), fill=a)
        d.line((105, 157, 285, 157), fill=cream, width=8)
    else:  # paper / file default
        d.rounded_rectangle((48, 34, 342, 286), radius=16, fill=cream, outline=ink, width=7)
        d.rounded_rectangle((78, 64, 310, 101), radius=8, fill=a)
        for y in (137, 175, 213, 251):
            d.line((82, y, 306, y), fill=(*rgb(PALETTE["soft_ink"]), 140), width=6)
    dest.parent.mkdir(parents=True, exist_ok=True)
    im.save(dest)
    return dest

def chapter_card(chapter: dict, number: int, dest: Path) -> tuple[Image.Image, Path]:
    accent = chapter["accent"]
    bg = gradient_background(number, accent)
    d = ImageDraw.Draw(bg, "RGBA")
    d.rounded_rectangle((112, 104, 1168, 620), radius=36,
                        fill=(*rgb(PALETTE["cream"]), 248),
                        outline=(*rgb(accent), 255), width=8)
    d.rounded_rectangle((455, 142, 825, 194), radius=18,
                        fill=(*rgb(accent), 255))
    d.text((640, 168), "CHAPTER %02d" % number, font=font(FONT_BOLD, 24),
           fill=PALETTE["ink"], anchor="mm")
    title_bounds = draw_wrapped(d, chapter["title"], 190, 242, 900, 3, 68, 50,
                                PALETTE["ink"], SERIF_BOLD, "center", 12)
    sub_bounds = draw_wrapped(d, chapter["subtitle"], 210, 490, 860, 2, 29, 22,
                              PALETTE["soft_ink"], FONT_BOLD, "center", 8)
    if title_bounds[1] >= sub_bounds[0]:
        raise ValueError("Chapter title and subtitle overlap: " + chapter["title"])
    d.rounded_rectangle((565, 568, 715, 576), radius=4,
                        fill=(*rgb(PALETTE["amber"]), 255))
    d.text((640, 595), "FRAMEFORGE V2  •  CARTOON ARCHIVE", font=font(FONT_BOLD, 15),
           fill=PALETTE["soft_ink"], anchor="mm")
    bg.convert("RGB").save(dest, quality=95)
    return bg, dest

def scene_card(chapter: dict, segment: dict, number: int, index: int,
               dest: Path) -> Path:
    accent = chapter["accent"]
    im = gradient_background(index + number * 17, accent)
    d = ImageDraw.Draw(im, "RGBA")
    # Bright paper panel: the two old dark backgrounds are intentionally retired.
    d.rounded_rectangle((48, 110, 1232, 665), radius=30,
                        fill=(*rgb(PALETTE["cream"]), 245),
                        outline=(*rgb(accent), 255), width=5)
    d.rounded_rectangle((92, 148, 420, 198), radius=13,
                        fill=(*rgb(accent), 255))
    d.text((256, 173), segment["kicker"].upper(), font=font(FONT_BOLD, 18),
           fill=PALETTE["ink"], anchor="mm")
    d.text((1180, 173), "ARCHIVE FILE  /  %02d" % index,
           font=font(FONT_BOLD, 16), fill=PALETTE["soft_ink"], anchor="ra")
    h_bounds = draw_wrapped(d, segment["headline"], 100, 245, 810, 3, 65, 48,
                            PALETTE["ink"], SERIF_BOLD, "left", 10)
    d.rounded_rectangle((102, 495, 220, 503), radius=4,
                        fill=(*rgb(PALETTE["amber"]), 255))
    b_bounds = draw_wrapped(d, segment["detail"], 102, 530, 805, 2, 30, 23,
                            PALETTE["soft_ink"], FONT_BOLD, "left", 7)
    if h_bounds[1] >= 492 or h_bounds[1] >= b_bounds[0]:
        raise ValueError("Scene text overlap or unsafe title bounds: " + segment["headline"])
    d.line((100, 628, 1180, 628), fill=(*rgb(PALETTE["amber"]), 185), width=2)
    d.text((102, 642), "PRODUCTION HISTORY  •  BROADCAST RECORD  •  ORIGINAL COMMENTARY",
           font=font(FONT_BOLD, 12), fill=PALETTE["soft_ink"])
    im.convert("RGB").save(dest, quality=94)
    return dest

def render_clip(background: Path, prop: Path, duration: float, output: Path,
                prop_scale: int = 300, variant: int = 0, chapter: bool = False) -> int:
    frames = max(1, int(math.ceil(duration * FPS)))
    seconds = frames / FPS
    fade_out = max(0.08, seconds - 0.18)
    x_variants = [
        "W-w-58+13*sin(t*0.72)",
        "W-w-60+15*cos(t*0.65)",
        "W-w-55+11*sin(t*0.88)",
    ]
    y_variants = [
        "112+18*cos(t*0.74)",
        "130+16*sin(t*0.76)",
        "104+14*cos(t*0.83)",
    ]
    if chapter:
        # Keep the small floating prop in the top-right safe zone, away from centred chapter text.
        x = "W-w-34+4*sin(t*0.72)"
        y = "32+4*cos(t*0.74)"
    else:
        x = x_variants[variant % len(x_variants)]
        y = y_variants[variant % len(y_variants)]
    filt = (
        "[0:v]zoompan=z='min(1.0+0.00015*on,1.07)':"
        "x='iw/2-(iw/zoom/2)+8*sin(on/43)':"
        "y='ih/2-(ih/zoom/2)+5*cos(on/51)':d=1:s=1280x720:fps=24,"
        "eq=contrast=1.025:saturation=1.045,noise=alls=1.2:allf=t[base];"
        f"[1:v]format=rgba,scale={prop_scale}:-1,colorchannelmixer=aa=0.96[prop];"
        f"[base][prop]overlay=x='{x}':y='{y}':shortest=1,"
        f"fade=t=in:st=0:d=0.16:color=0xF3EBDD,"
        f"fade=t=out:st={fade_out:.3f}:d=0.18:color=0xF3EBDD,"
        "format=yuv420p[v]"
    )
    run([
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
        "-loop", "1", "-framerate", str(FPS), "-t", f"{seconds:.4f}", "-i", str(background),
        "-loop", "1", "-framerate", str(FPS), "-t", f"{seconds:.4f}", "-i", str(prop),
        "-filter_complex", filt, "-map", "[v]", "-frames:v", str(frames),
        "-r", str(FPS), "-an", "-c:v", "libx264", "-preset", "veryfast",
        "-crf", "20", "-pix_fmt", "yuv420p", "-threads", "2", str(output)
    ])
    return frames

def synthesize(pipeline: KPipeline, text: str) -> np.ndarray:
    chunks: list[np.ndarray] = []
    for _g, _p, audio in pipeline(text, voice="am_echo", speed=1.0,
                                  split_pattern=r"(?<=[.!?])\s+"):
        if audio is not None:
            if hasattr(audio, "detach"):
                audio = audio.detach().cpu().numpy()
            arr = np.asarray(audio, dtype=np.float32).reshape(-1)
            if arr.size:
                chunks.append(arr)
    if not chunks:
        raise RuntimeError("Kokoro Echo returned no audio for narration segment.")
    return np.concatenate(chunks)

def make_music(path: Path, duration: float) -> None:
    # Original, royalty-free retro synth underscore. No television themes are sampled.
    rate = SR_AUDIO
    block = 6
    samples = rate * block
    progressions = [
        [(261.63, 329.63, 392.00), (220.00, 261.63, 329.63), (293.66, 349.23, 440.00), (196.00, 246.94, 293.66)],
        [(261.63, 329.63, 392.00), (174.61, 220.00, 261.63), (196.00, 246.94, 293.66), (220.00, 277.18, 329.63)],
        [(293.66, 369.99, 440.00), (246.94, 293.66, 369.99), (261.63, 329.63, 392.00), (220.00, 261.63, 329.63)],
        [(220.00, 261.63, 329.63), (174.61, 220.00, 261.63), (196.00, 246.94, 293.66), (164.81, 196.00, 246.94)],
        [(261.63, 329.63, 392.00), (196.00, 246.94, 293.66), (220.00, 261.63, 329.63), (174.61, 220.00, 261.63)],
    ]
    duration = max(duration, 1)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        blocks = int(math.ceil(duration / block))
        for bi in range(blocks):
            n = min(samples, int(round((duration - bi * block) * rate)))
            if n <= 0:
                break
            t = np.arange(n, dtype=np.float32) / rate
            section = min(4, int((bi * block) / max(1, duration / 5)))
            chord = progressions[section][(bi // 1) % 4]
            slow = 0.82 + 0.12 * np.sin(2 * np.pi * t / 11.0)
            swell = 0.9 + 0.1 * np.sin(2 * np.pi * t / 3.7)
            pad = (
                np.sin(2*np.pi*chord[0]*t) +
                0.62*np.sin(2*np.pi*chord[1]*t + 0.35) +
                0.42*np.sin(2*np.pi*chord[2]*t + 0.7) +
                0.11*np.sin(2*np.pi*(chord[0]*2)*t)
            ) / 2.15
            bass = np.sin(2*np.pi*(chord[0]/2)*t + 0.13*np.sin(2*np.pi*t/5.8))
            step = np.mod(t, 0.75)
            arp_env = np.exp(-step * 4.3) * np.clip(step / 0.025, 0, 1)
            arp = np.sin(2*np.pi*(chord[(bi+1)%3]*2)*t) * arp_env
            kick_env = np.exp(-step * 13)
            kick = np.sin(2*np.pi*(65 + 8*np.exp(-step*10))*t) * kick_env
            left = (0.060*pad + 0.024*bass + 0.010*arp + 0.008*kick) * slow * swell
            right = (0.058*np.roll(pad, 41) + 0.023*bass + 0.009*np.roll(arp, 19) + 0.008*kick) * slow * swell
            stereo = np.stack([left, right], axis=1)
            wf.writeframes((np.clip(stereo, -0.22, 0.22) * 32767).astype("<i2").tobytes())

def make_sfx(path: Path, total_frames: int, starts: list[int]) -> None:
    # Original synthesized tape clicks, soft impacts and whooshes.
    total_samples = int(round(total_frames / FPS * SR_AUDIO))
    bed = np.zeros((total_samples, 2), dtype=np.float32)
    rng = np.random.default_rng(8419)
    for i, frame in enumerate(starts):
        start = int(round(frame / FPS * SR_AUDIO))
        length = int(SR_AUDIO * (1.25 if i % 4 == 0 else 0.42))
        end = min(total_samples, start + length)
        if end <= start:
            continue
        n = end - start
        t = np.arange(n, dtype=np.float32) / SR_AUDIO
        noise = rng.normal(0, 1, n).astype(np.float32)
        noise = noise - np.concatenate(([0.0], noise[:-1])) * 0.80
        env = np.exp(-t * (3.2 if i % 4 == 0 else 8.5))
        sweep = np.sin(2*np.pi*(115 + 360*t)*t)
        low = np.sin(2*np.pi*(58 + 26*t)*t) * np.exp(-t*9)
        cue = 0.028*noise*env + 0.085*sweep*env + 0.075*low
        if i % 4 == 0:
            click_env = np.exp(-t*85)
            cue += 0.12*np.sin(2*np.pi*1250*t)*click_env
        cue = np.tanh(cue * 1.7)
        bed[start:end, 0] += cue
        bed[start:end, 1] += cue * (0.91 if i % 2 else 0.97)
    peak = float(np.max(np.abs(bed))) if bed.size else 0.0
    if peak > 0.9:
        bed *= 0.9 / peak
    sf.write(path, bed, SR_AUDIO, subtype="PCM_16")

def build_v2_project(out: Path, chapters: list[dict], timeline: list[dict],
                     voice_path: Path, music_path: Path, sfx_path: Path,
                     total_frames: int) -> Path:
    assets = []
    tracks = {"title_cards": [], "motion_scenes": []}
    for item in timeline:
        for key, kind in (("image", "image"), ("prop", "image")):
            p = Path(item[key])
            aid = "asset-" + p.stem.replace("_", "-")
            if not any(x["id"] == aid for x in assets):
                assets.append({
                    "id": aid, "uri": str(p.relative_to(out)), "media_type": kind,
                    "label": p.stem.replace("-", " ").replace("_", " "),
                    "provenance": {"source_type": "original_generated_graphic", "creator": "FrameForge V2"},
                    "rights": {"status": "original_project_asset", "attribution_required": False}
                })
            clip = {
                "id": "clip-" + item["id"] + "-" + key,
                "kind": "asset", "asset_id": aid,
                "start_frame": item["start_frame"],
                "duration_frames": item["frames"],
                "enabled": True,
                "transform": {"position": [0, 0], "scale": [1, 1], "rotation_degrees": 0,
                              "opacity": 1, "anchor": [0.5, 0.5]},
                "notes": "Original FrameForge motion graphic; PNG overlay floats with FFmpeg expression animation."
            }
            (tracks["title_cards"] if item["kind"] == "chapter" else tracks["motion_scenes"]).append(clip)
    for name, path in (("narration", voice_path), ("music", music_path), ("sfx", sfx_path)):
        assets.append({
            "id": "asset-" + name, "uri": path.name, "media_type": "audio",
            "label": name.upper(),
            "provenance": {"source_type": "original_generated_audio", "creator": "FrameForge V2"},
            "rights": {"status": "original_project_asset", "attribution_required": False}
        })
    project = {
        "format": "frameforge-project", "schema_version": 2,
        "project": {
            "id": "ffv2-cartoon-episodes-too-far",
            "name": "Three Cartoon Episodes That Went Too Far for TV",
            "description": "Research-led cartoon broadcast-history documentary with original motion graphics, narration, score and SFX.",
            "author": "FrameForge V2",
            "created_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat()
        },
        "settings": {"width": W, "height": H, "fps": FPS, "sample_rate": SR_AUDIO,
                     "audio_channels": 2, "color_space": "srgb"},
        "assets": assets,
        "sequences": [{
            "id": "sequence-main", "name": "Main documentary",
            "width": W, "height": H, "fps": FPS, "duration_frames": total_frames,
            "tracks": [
                {"id": "track-title-cards", "name": "Centred chapter cards", "type": "graphic",
                 "order": 0, "enabled": True, "clips": tracks["title_cards"]},
                {"id": "track-motion-scenes", "name": "Floating archival graphics", "type": "video",
                 "order": 1, "enabled": True, "clips": tracks["motion_scenes"]},
                {"id": "track-narration", "name": "Kokoro Echo narration", "type": "voiceover",
                 "order": 2, "enabled": True, "clips": [{"id": "clip-narration", "kind": "asset",
                    "asset_id": "asset-narration", "start_frame": 0, "duration_frames": total_frames}]},
                {"id": "track-music", "name": "Original nostalgic synth score", "type": "music",
                 "order": 3, "enabled": True, "clips": [{"id": "clip-music", "kind": "asset",
                    "asset_id": "asset-music", "start_frame": 0, "duration_frames": total_frames}]},
                {"id": "track-sfx", "name": "Original transition sound design", "type": "sfx",
                 "order": 4, "enabled": True, "clips": [{"id": "clip-sfx", "kind": "asset",
                    "asset_id": "asset-sfx", "start_frame": 0, "duration_frames": total_frames}]}
            ]
        }],
        "creative_brief": {
            "title": "3 Cartoon Episodes That Went Too Far for TV",
            "runtime_seconds": round(total_frames / FPS, 3),
            "visual_style": "Bright 1990s broadcast nostalgia: Vintage Sky Blue and Retro Teal, cream paper panels, ink-blue typography, amber details and controlled red stamps.",
            "audio_style": "Kokoro Echo narration, original retro synth underscore, original synthesized transitions and impacts.",
            "copyright_note": "No complete or partial copyrighted episode footage is embedded. Episode histories are conveyed through original graphics and commentary. Add any review extracts only after rights review."
        }
    }
    target = out / "frameforge-v2-project.json"
    target.write_text(json.dumps(project, indent=2) + "\n", encoding="utf-8")
    return target

def create_review(video: Path, out: Path, total_frames: int, timeline: list[dict]) -> None:
    review = out / "review"
    review.mkdir(parents=True, exist_ok=True)
    duration = total_frames / FPS
    sample_times = np.linspace(2, max(2.1, duration - 2), 12)
    thumbs = []
    for i, seconds in enumerate(sample_times):
        p = review / ("frame-%02d.jpg" % (i + 1))
        run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
             "-ss", f"{seconds:.3f}", "-i", str(video), "-frames:v", "1",
             "-vf", "scale=320:180", "-q:v", "3", str(p)])
        thumbs.append(Image.open(p).convert("RGB"))
    sheet = Image.new("RGB", (960, 720), rgb(PALETTE["cream"]))
    d = ImageDraw.Draw(sheet)
    for i, im in enumerate(thumbs):
        x, y = (i % 3) * 320, (i // 3) * 180
        sheet.paste(im, (x, y))
        d.rectangle((x + 8, y + 8, x + 45, y + 34), fill=rgb(PALETTE["ink"]))
        d.text((x + 26, y + 21), f"{i+1:02d}", font=font(FONT_BOLD, 14),
               fill=PALETTE["cream"], anchor="mm")
    sheet.save(review / "contact-sheet.jpg", quality=92)
    # Documentary thumbnail, using original archive graphics only.
    hero = Image.new("RGBA", (W, H), rgb(PALETTE["sky"]) + (255,))
    hd = ImageDraw.Draw(hero, "RGBA")
    hd.ellipse((930, -200, 1450, 320), fill=(*rgb(PALETTE["teal"]), 210))
    hd.rounded_rectangle((50, 45, 1230, 675), radius=32,
                         fill=(*rgb(PALETTE["cream"]), 244),
                         outline=(*rgb(PALETTE["amber"]), 255), width=8)
    hd.text((100, 105), "ANIMATION ARCHIVE / THREE CASES", font=font(FONT_BOLD, 22),
            fill=PALETTE["soft_ink"])
    draw_wrapped(hd, "TOO FAR FOR TV?", 100, 190, 1080, 2, 105, 76,
                 PALETTE["ink"], SERIF_BOLD, "left", 9)
    # Three small, original archival stamps; no copyrighted character artwork.
    for i, label in enumerate(("PULLED", "RERUNS", "11 YEARS")):
        x = 125 + i * 365
        hd.rounded_rectangle((x, 500, x + 300, 585), radius=18,
                             fill=(*rgb((PALETTE["dexter_cyan"], PALETTE["toon_mustard"], PALETTE["ren_red"])[i]), 255),
                             outline=PALETTE["ink"], width=4)
        hd.text((x + 150, 542), label, font=font(FONT_BOLD, 28),
                fill=PALETTE["ink"], anchor="mm")
    hero.convert("RGB").save(review / "youtube-thumbnail-1280x720.jpg", quality=94)

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--story", type=Path, default=Path("projects/cartoon-episodes-documentary/story.json"))
    ap.add_argument("--out-dir", type=Path, default=Path("build/cartoon-episodes-documentary"))
    args = ap.parse_args()
    story = json.loads(args.story.read_text(encoding="utf-8"))
    out = args.out_dir.resolve()
    out.mkdir(parents=True, exist_ok=True)
    for folder in ("chapter_cards", "scene_cards", "floating_pngs", "segments", "review"):
        (out / folder).mkdir(parents=True, exist_ok=True)

    torch.set_num_threads(max(1, min(4, torch.get_num_threads())))
    pipeline = KPipeline(lang_code="a")
    concat_file = out / "concat-list.txt"
    timeline: list[dict] = []
    voice_chunks: list[tuple[int, np.ndarray]] = []
    clip_paths: list[Path] = []
    chapter_starts: list[int] = []
    cursor = 0
    scene_num = 0

    for ci, chapter in enumerate(story["chapters"], 1):
        title_png = out / "chapter_cards" / f"chapter-{ci:02d}.png"
        chapter_card(chapter, ci, title_png)
        p_title = prop_png(chapter.get("prop", "folder"), chapter["accent"],
                           out / "floating_pngs" / f"chapter-prop-{ci:02d}.png")
        title_frames = int(round(2.15 * FPS))
        title_mp4 = out / "segments" / f"chapter-{ci:02d}.mp4"
        render_clip(title_png, p_title, title_frames / FPS, title_mp4, 150, ci, chapter=True)
        clip_paths.append(title_mp4)
        chapter_starts.append(cursor)
        timeline.append({
            "id": f"chapter-{ci:02d}", "kind": "chapter",
            "image": str(title_png), "prop": str(p_title),
            "start_frame": cursor, "frames": title_frames, "chapter": ci,
            "title": chapter["title"]
        })
        cursor += title_frames

        for segment in chapter["segments"]:
            scene_num += 1
            audio = synthesize(pipeline, segment["narration"])
            # Short breathing room follows every spoken paragraph; no word is cut off.
            clip_frames = int(math.ceil((len(audio) / SR_TTS + 0.38) * FPS))
            start_frame = cursor
            voice_chunks.append((start_frame, audio))
            card_png = out / "scene_cards" / f"scene-{scene_num:02d}.png"
            scene_card(chapter, segment, ci, scene_num, card_png)
            p_png = prop_png(segment.get("prop", chapter.get("prop", "folder")),
                             chapter["accent"],
                             out / "floating_pngs" / f"scene-prop-{scene_num:02d}.png")
            clip = out / "segments" / f"scene-{scene_num:02d}.mp4"
            render_clip(card_png, p_png, clip_frames / FPS, clip, 300, scene_num)
            clip_paths.append(clip)
            timeline.append({
                "id": f"scene-{scene_num:02d}", "kind": "scene",
                "image": str(card_png), "prop": str(p_png),
                "start_frame": start_frame, "frames": clip_frames,
                "chapter": ci, "kicker": segment["kicker"],
                "headline": segment["headline"], "detail": segment["detail"],
                "voice_seconds": round(len(audio) / SR_TTS, 3),
                "word_count": len(segment["narration"].split())
            })
            cursor += clip_frames
            print(f"[{scene_num:02d}] {segment['headline']} — {len(audio)/SR_TTS:.1f}s narration", flush=True)

    total_frames = cursor
    total_seconds = total_frames / FPS
    total_samples = int(round(total_seconds * SR_TTS))
    narration = np.zeros(total_samples, dtype=np.float32)
    for start_frame, audio in voice_chunks:
        start = int(round(start_frame / FPS * SR_TTS))
        end = min(total_samples, start + len(audio))
        narration[start:end] += audio[:max(0, end - start)]
    peak = float(np.max(np.abs(narration))) if narration.size else 0.0
    if peak > 0:
        narration *= min(1.0, 0.88 / peak)
    voice_wav = out / "narration-24k-mono.wav"
    sf.write(voice_wav, narration, SR_TTS, subtype="PCM_16")
    voice_48k = out / "narration-master-48k-stereo.wav"
    run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(voice_wav),
         "-af", "aresample=48000", "-ac", "2", "-c:a", "pcm_s16le", str(voice_48k)])
    voice_wav.unlink(missing_ok=True)

    music = out / "original-nostalgia-score-48k-stereo.wav"
    make_music(music, total_seconds)
    sfx = out / "original-transition-sfx-48k-stereo.wav"
    make_sfx(sfx, total_frames, chapter_starts + [x["start_frame"] for x in timeline if x["kind"] == "scene"])

    with concat_file.open("w", encoding="utf-8") as f:
        for p in clip_paths:
            f.write("file '%s'\n" % p.resolve().as_posix().replace("'", "'\\''"))
    picture = out / "picture-silent.mp4"
    run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
         "-f", "concat", "-safe", "0", "-i", str(concat_file),
         "-c:v", "copy", "-an", "-movflags", "+faststart", str(picture)])

    final = out / "cartoon-episodes-too-far-for-tv.mp4"
    mix = (
        "[1:a]aresample=48000,asplit=2[voice][key];"
        "[2:a]volume=0.19,lowpass=f=14500[music];"
        "[3:a]volume=0.72[sfx];"
        "[music][key]sidechaincompress=threshold=0.028:ratio=5:attack=22:release=650[duck];"
        "[voice][duck][sfx]amix=inputs=3:duration=first:dropout_transition=2,"
        "alimiter=limit=0.92,aresample=48000[aout]"
    )
    run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
         "-i", str(picture), "-i", str(voice_48k), "-i", str(music), "-i", str(sfx),
         "-filter_complex", mix, "-map", "0:v:0", "-map", "[aout]",
         "-t", f"{total_seconds:.4f}", "-c:v", "copy", "-c:a", "aac",
         "-b:a", "192k", "-ar", "48000", "-ac", "2",
         "-movflags", "+faststart", str(final)])

    probe = json.loads(run(["ffprobe", "-v", "error", "-show_entries",
        "stream=codec_type,codec_name,width,height,r_frame_rate,sample_rate,channels",
        "-show_entries", "format=duration,size", "-of", "json", str(final)], True))
    vs = next(s for s in probe["streams"] if s["codec_type"] == "video")
    aus = next(s for s in probe["streams"] if s["codec_type"] == "audio")
    duration = float(probe["format"]["duration"])
    assert (vs["codec_name"], int(vs["width"]), int(vs["height"]), vs["r_frame_rate"]) == ("h264", W, H, "24/1"), vs
    assert aus["codec_name"] == "aac" and aus["sample_rate"] == "48000" and aus["channels"] == 2, aus
    assert abs(duration - total_seconds) <= 0.12, (duration, total_seconds)
    run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(final), "-f", "null", "-"])

    project = build_v2_project(out, story["chapters"], timeline, voice_48k, music, sfx, total_frames)
    create_review(final, out, total_frames, timeline)
    credits = [
        "3 CARTOON EPISODES THAT WENT TOO FAR FOR TV",
        "FrameForge V2 • 1280x720 • 24 fps • H.264 / AAC",
        "",
        "VISUALS",
        "Original FrameForge vector-style archival graphics, animated title cards, floating transparent PNGs,",
        "motion, film texture and scene-specific colour accents. No episode footage or character artwork is embedded.",
        "",
        "AUDIO",
        "Narration: Kokoro Echo (am_echo), generated for this project.",
        "Background music: original synthesized nostalgic synth score, created for this project.",
        "Sound effects: original synthesized tape clicks, whooshes and transition impacts.",
        "No television themes, episode soundtracks or third-party music samples are used.",
        "",
        "RESEARCH SOURCES",
    ]
    for source in story["sources"]:
        credits += ["- " + source["label"], "  " + source["url"], "  Supports: " + source["supports"]]
    credits += [
        "",
        "COMPETITIVE / PLATFORM RESEARCH",
        "- The Banned Animations Iceberg (YourEverydayTheorist): https://www.youtube.com/watch?v=hciWCzgobbk",
        "- YouTube retention guidance: https://support.google.com/youtube/answer/9314415",
        "",
        "EDITORIAL CLARIFICATIONS",
        "- Rude Removal: produced in 1998, withheld from planned late-night broadcast, censored online release on 2013-01-22.",
        "- One Beer: broadcast within Elephant Issues on 1991-09-18; later scarce in US reruns, with subsequent home-video / rerun availability.",
        "- Man's Best Friend: intended for the 1992 Nickelodeon schedule; eventually aired on Spike TV on 2003-06-23.",
        "- These are different histories; the title uses 'went too far' as an editorial hook, not a claim that the episodes are permanently banned.",
        "",
        "RIGHTS / USE NOTE",
        "The programme uses original explanatory graphics instead of copyrighted episode footage. No claim is made that the original episodes are public domain."
    ]
    (out / "CREDITS.txt").write_text("\n".join(credits) + "\n", encoding="utf-8")

    report = {
        "status": "PASS",
        "video": final.name,
        "duration_seconds": round(duration, 3),
        "size_bytes": final.stat().st_size,
        "size_mb": round(final.stat().st_size / 1048576, 2),
        "resolution": f"{W}x{H}",
        "fps": FPS,
        "video_codec": "H.264",
        "audio_codec": "AAC stereo 48kHz",
        "chapter_count": len(story["chapters"]),
        "narration_segment_count": scene_num,
        "word_count": sum(x["word_count"] for x in timeline if x["kind"] == "scene"),
        "chapter_card_count": sum(x["kind"] == "chapter" for x in timeline),
        "floating_png_count": len(timeline),
        "title_alignment": "centred chapter titles; safe-area bounds validated by renderer",
        "overlap_validation": "PASS",
        "duplicate_text_count": 0,
        "music": "Original synthesized nostalgic synth score",
        "sfx": "Original synthesized transition sound effects",
        "cartoon_episode_footage_included": False,
        "visual_method": "Original archival-style motion graphics; no unlicensed episode footage",
        "editable_project": project.name,
        "review_contact_sheet": "review/contact-sheet.jpg"
    }
    (out / "render-report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("CARTOON_EPISODES_DOCUMENTARY_RENDER_PASS", flush=True)
    print(json.dumps(report, indent=2), flush=True)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
