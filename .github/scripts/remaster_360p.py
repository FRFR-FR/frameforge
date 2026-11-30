#!/usr/bin/env python3
"""Remaster the existing 360p Felix documentary cards and audio without changing its archival edit."""
from __future__ import annotations
import argparse, json, re, subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageEnhance, ImageOps

W, H = 640, 360
FPS_SOURCE = 24
TITLE_FRAMES = round(3.8 * FPS_SOURCE)   # Matches the original FrameForge timeline.
DETAIL_FRAMES = round(7.2 * FPS_SOURCE)  # Matches the original FrameForge timeline.
FONT_REG = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_SERIF = "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"

DETAILS = [
    {
        "kicker": "THE FIRST RELEASE",
        "headline": "Master Tom appears in Feline Follies",
        "detail": "The 9 November 1919 short introduced the character who soon evolved into Felix.",
    },
    {
        "kicker": "THE NINE-YEAR GAP",
        "headline": "Felix was already a cinema regular",
        "detail": "His recurring screen presence came years before Mickey Mouse debuted in Steamboat Willie.",
    },
    {
        "kicker": "A DIVIDED CREDIT",
        "headline": "A studio head and a key animator",
        "detail": "Pat Sullivan led the studio; Otto Messmer shaped much of Felix's animated personality.",
    },
    {
        "kicker": "VISUAL COMEDY",
        "headline": "The frame itself becomes the punchline",
        "detail": "Objects, pauses and impossible reversals let the strongest gags work without dialogue.",
    },
    {
        "kicker": "A CHARACTER BECOMES A PRODUCT",
        "headline": "Felix travels beyond the cinema",
        "detail": "Toys, newspaper strips and public appearances made the cat a recognisable commercial image.",
    },
    {
        "kicker": "CARTOON SATIRE",
        "headline": "A cat turns a ban into a strike",
        "detail": "Felix Revolts transforms a city's anti-cat rule into a comic story about collective action.",
    },
    {
        "kicker": "HOLLYWOOD UNDER THE SPOTLIGHT",
        "headline": "The celebrity cat pokes fun at fame",
        "detail": "Felix in Hollywood makes movie-industry gatekeepers and the pursuit of stardom part of the joke.",
    },
    {
        "kicker": "GENRE-HOPPING",
        "headline": "One character, a new world each time",
        "detail": "Westerns, ghost stories and chases gave the shorts fresh setups while Felix anchored the comedy.",
    },
    {
        "kicker": "THE SOUND REVOLUTION",
        "headline": "Cinema's expectations suddenly change",
        "detail": "Synchronised sound reshaped moviegoing and forced silent-era studios to rethink their approach.",
    },
    {
        "kicker": "A LONG AFTERLIFE",
        "headline": "The character outlives the spotlight",
        "detail": "Felix returned in later formats, while the silent shorts preserve his most inventive era.",
    },
]

def run(cmd: list[str]) -> str:
    p = subprocess.run(cmd, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if p.returncode:
        raise RuntimeError(f"Command failed ({p.returncode}): {' '.join(cmd[:8])}\n{p.stdout[-5000:]}")
    return p.stdout

def ffprobe(path: Path) -> dict:
    return json.loads(run([
        "ffprobe", "-v", "error", "-show_entries",
        "stream=codec_type,codec_name,width,height,r_frame_rate,sample_rate,channels",
        "-show_entries", "format=duration,size", "-of", "json", str(path)
    ]))

def wrap_lines(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont,
               max_width: int, max_lines: int) -> list[str]:
    words = text.split()
    lines: list[str] = []
    line = ""
    for word in words:
        candidate = (line + " " + word).strip()
        if draw.textlength(candidate, font=font) <= max_width or not line:
            line = candidate
        else:
            lines.append(line)
            line = word
    if line:
        lines.append(line)
    if len(lines) > max_lines:
        raise ValueError(f"Text exceeds {max_lines} lines: {text!r}")
    return lines

def draw_centered_block(draw: ImageDraw.ImageDraw, text: str, center_y: int,
                        max_width: int, max_lines: int, font_path: str,
                        start_size: int, min_size: int, fill: tuple[int, ...],
                        gap: int = 5, stroke_width: int = 1) -> tuple[int, int]:
    for size in range(start_size, min_size - 1, -1):
        f = ImageFont.truetype(font_path, size)
        lines = wrap_lines(draw, text, f, max_width, max_lines)
        heights = [max(1, draw.textbbox((0, 0), line, font=f, stroke_width=stroke_width)[3] -
                       draw.textbbox((0, 0), line, font=f, stroke_width=stroke_width)[1]) for line in lines]
        total_h = sum(heights) + gap * (len(lines) - 1)
        top = round(center_y - total_h / 2)
        if top < 0 or top + total_h > H:
            continue
        y = top
        for line, height in zip(lines, heights):
            draw.text((W // 2, y), line, font=f, fill=fill, anchor="mt",
                      stroke_width=stroke_width, stroke_fill=(0, 0, 0, 220))
            y += height + gap
        return top, top + total_h
    raise ValueError(f"Could not fit text safely: {text!r}")

def background_frame(video: Path, seconds: float, dest: Path) -> Image.Image:
    run([
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
        "-ss", f"{max(0.0, seconds):.3f}", "-i", str(video), "-frames:v", "1",
        "-vf", "scale=640:360:force_original_aspect_ratio=increase,crop=640:360",
        "-q:v", "2", str(dest)
    ])
    bg = Image.open(dest).convert("RGB")
    bg = ImageEnhance.Contrast(bg).enhance(1.18)
    bg = ImageEnhance.Color(bg).enhance(0.42)
    bg = bg.filter(ImageFilter.GaussianBlur(10))
    # Retain a recognisable Felix silhouette while keeping the type legible.
    shade = Image.new("RGBA", (W, H), (4, 8, 16, 148))
    bg = Image.alpha_composite(bg.convert("RGBA"), shade)
    # Subtle edge vignette.
    vignette = Image.new("L", (W, H), 0)
    vd = ImageDraw.Draw(vignette)
    vd.ellipse((-115, -65, W + 115, H + 65), fill=150)
    vignette = vignette.filter(ImageFilter.GaussianBlur(36))
    dark = Image.new("RGBA", (W, H), (0, 0, 0, 78))
    alpha = ImageOps.invert(vignette).point(lambda p: int(p * 0.62))
    dark.putalpha(alpha)
    return Image.alpha_composite(bg, dark)

def base_panel(bg: Image.Image) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    im = bg.copy()
    d = ImageDraw.Draw(im, "RGBA")
    d.rounded_rectangle((30, 52, 610, 308), radius=20,
                        fill=(4, 9, 18, 142), outline=(224, 190, 137, 180), width=1)
    return im, d

def make_title_card(bg: Image.Image, number: int, title: str, dest: Path) -> tuple[int, int]:
    im, d = base_panel(bg)
    label_font = ImageFont.truetype(FONT_BOLD, 14)
    d.text((W // 2, 102), f"CHAPTER {number:02d}", font=label_font,
           fill=(232, 194, 137, 255), anchor="mm")
    top, bottom = draw_centered_block(
        d, title, center_y=190, max_width=530, max_lines=3,
        font_path=FONT_SERIF, start_size=30, min_size=22,
        fill=(255, 248, 232, 255), gap=5, stroke_width=1
    )
    assert bottom < 258, f"Title collides with lower divider: {title!r}, {top}-{bottom}"
    d.rounded_rectangle((267, 270, 373, 273), radius=2, fill=(216, 165, 99, 235))
    im.convert("RGB").save(dest, quality=94)
    return top, bottom

def make_detail_card(bg: Image.Image, item: dict, number: int, dest: Path) -> dict:
    im, d = base_panel(bg)
    kicker_font = ImageFont.truetype(FONT_BOLD, 13)
    d.text((W // 2, 88), item["kicker"], font=kicker_font,
           fill=(232, 194, 137, 255), anchor="mm")
    h_top, h_bottom = draw_centered_block(
        d, item["headline"], center_y=158, max_width=530, max_lines=2,
        font_path=FONT_SERIF, start_size=28, min_size=21,
        fill=(255, 248, 232, 255), gap=4, stroke_width=1
    )
    d.rounded_rectangle((267, 217, 373, 220), radius=2, fill=(216, 165, 99, 235))
    b_top, b_bottom = draw_centered_block(
        d, item["detail"], center_y=266, max_width=510, max_lines=3,
        font_path=FONT_REG, start_size=18, min_size=15,
        fill=(239, 237, 229, 255), gap=4, stroke_width=1
    )
    assert h_bottom < 207, f"Detail headline overlaps divider: {item['headline']!r}"
    assert b_top > 225 and b_bottom < 302, f"Detail text leaves safe area: {item['detail']!r}, {b_top}-{b_bottom}"
    assert h_bottom < b_top, f"Headline/body overlap: {item['headline']!r}"
    im.convert("RGB").save(dest, quality=94)
    return {"kicker": item["kicker"], "headline": item["headline"], "detail": item["detail"],
            "headline_bounds": [h_top, h_bottom], "detail_bounds": [b_top, b_bottom]}

def clean_title(value: str) -> str:
    value = re.sub(r"^\s*\d{1,2}\s*[—–-]\s*", "", value.strip())
    return value.strip().upper()

def build(input_video: Path, timing_json: Path, music: Path, voice: Path,
          sfx: Path, outdir: Path) -> Path:
    outdir.mkdir(parents=True, exist_ok=True)
    timing = json.loads(timing_json.read_text(encoding="utf-8"))
    chapters = timing.get("chapters", [])
    if timing.get("status") != "PASS" or len(chapters) != 10:
        raise RuntimeError("Expected the ten-chapter validated narration timing manifest.")
    source_probe = ffprobe(input_video)
    v = next(s for s in source_probe["streams"] if s["codec_type"] == "video")
    if (int(v["width"]), int(v["height"]), v["r_frame_rate"]) != (640, 360, "15/1"):
        raise RuntimeError(f"Unexpected input 360p video format: {v}")
    if abs(float(source_probe["format"]["duration"]) - 1200.0) > 1.0:
        raise RuntimeError("Input 360p video is not 20 minutes.")
    if len(DETAILS) != len(chapters):
        raise RuntimeError("Detail-card count does not match chapter count.")

    temp = outdir / "card-assets"
    temp.mkdir(exist_ok=True)
    overlays: list[tuple[float, float, Path]] = []
    manifest_cards = []
    normalized_text = []
    previous_end = 0.0

    for i, (chapter, detail) in enumerate(zip(chapters, DETAILS), start=1):
        start_frame = round(float(chapter["start_seconds"]) * FPS_SOURCE)
        start = start_frame / FPS_SOURCE
        end = (round(float(chapters[i]["start_seconds"]) * FPS_SOURCE) / FPS_SOURCE
               if i < len(chapters) else 1200.0)
        span = end - start
        card_frames = min(TITLE_FRAMES, max(1, round(span * FPS_SOURCE) // 15))
        detail_frames = min(DETAIL_FRAMES, max(1, round(span * FPS_SOURCE) // 12))
        title_end = start + card_frames / FPS_SOURCE
        detail_end = title_end + detail_frames / FPS_SOURCE
        if start < previous_end - 0.001 or detail_end >= end:
            raise RuntimeError(f"Card window collision or invalid chapter timing at chapter {i}: {start}-{detail_end}, chapter end {end}")
        title = clean_title(chapter["title"])
        if not title:
            raise RuntimeError(f"Missing topic title for chapter {i}")

        title_bg_time = min(start + 16.0, end - 0.5)
        detail_bg_time = min(start + max(24.0, span * 0.66), end - 0.5)
        title_bg = background_frame(input_video, title_bg_time, temp / f"background-title-{i:02d}.jpg")
        detail_bg = background_frame(input_video, detail_bg_time, temp / f"background-detail-{i:02d}.jpg")

        title_png = temp / f"chapter-{i:02d}.png"
        detail_png = temp / f"detail-{i:02d}.png"
        title_bounds = make_title_card(title_bg, i, title, title_png)
        detail_manifest = make_detail_card(detail_bg, detail, i, detail_png)

        overlays.extend([(start, title_end, title_png), (title_end, detail_end, detail_png)])
        normalized_text.extend([title, detail["kicker"], detail["headline"], detail["detail"]])
        manifest_cards.append({
            "chapter": i, "topic": title, "start_seconds": round(start, 3),
            "title_card_seconds": round(title_end - start, 3),
            "detail_card_start_seconds": round(title_end, 3),
            "detail_card_seconds": round(detail_end - title_end, 3),
            "title_card_text_bounds": list(title_bounds), **detail_manifest
        })
        previous_end = detail_end

    norm = [re.sub(r"[^a-z0-9]+", " ", x.lower()).strip() for x in normalized_text]
    if len(norm) != len(set(norm)):
        duplicates = sorted({x for x in norm if norm.count(x) > 1})
        raise RuntimeError(f"Duplicate card text detected: {duplicates}")
    if len(overlays) != 20:
        raise RuntimeError(f"Expected 20 replacement title/detail cards, found {len(overlays)}")

    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(input_video),
           "-i", str(voice), "-stream_loop", "-1", "-i", str(music), "-i", str(sfx)]
    for _, _, png in overlays:
        cmd += ["-loop", "1", "-framerate", "15", "-i", str(png)]

    graph = ["[0:v]setpts=PTS-STARTPTS[v0]"]
    last = "[v0]"
    for n, (start, end, _) in enumerate(overlays, start=1):
        image_input = n + 3  # Inputs 0..3 are picture, narration, music, SFX.
        out_label = f"[v{n}]"
        graph.append(
            f"{last}[{image_input}:v]overlay=0:0:enable='between(t,{start:.6f},{end:.6f})':eof_action=pass:shortest=0{out_label}"
        )
        last = out_label
    graph.append(f"{last}format=yuv420p[vout]")
    graph.append(
        "[1:a]aresample=48000,volume=1.0[voice];"
        "[voice]asplit=2[voice_mix][voice_sc];"
        "[2:a]aresample=48000,volume=0.18,afade=t=in:st=0:d=2,"
        "afade=t=out:st=1196:d=4[music];"
        "[3:a]aresample=48000,volume=0.82[sfx];"
        "[music][voice_sc]sidechaincompress=threshold=0.026:ratio=6:attack=24:release=720[ducked];"
        "[voice_mix][ducked][sfx]amix=inputs=3:duration=first:dropout_transition=2,"
        "alimiter=limit=0.92,aresample=32000,pan=mono|c0=0.5*c0+0.5*c1[aout]"
    )
    final = outdir / "Felix-360p-Remastered.mp4"
    cmd += ["-filter_complex", ";".join(graph), "-map", "[vout]", "-map", "[aout]",
            "-t", "1200", "-r", "15", "-fps_mode", "cfr",
            "-c:v", "libx264", "-preset", "slow", "-profile:v", "main",
            "-b:v", "300k", "-maxrate", "340k", "-bufsize", "600k",
            "-pix_fmt", "yuv420p", "-threads", "2",
            "-c:a", "aac", "-b:a", "64k", "-ac", "1", "-ar", "32000",
            "-movflags", "+faststart", str(final)]
    run(cmd)

    result = ffprobe(final)
    v = next(s for s in result["streams"] if s["codec_type"] == "video")
    a = next(s for s in result["streams"] if s["codec_type"] == "audio")
    duration = float(result["format"]["duration"])
    assert (v["codec_name"], int(v["width"]), int(v["height"]), v["r_frame_rate"]) == ("h264", 640, 360, "15/1"), v
    assert a["codec_name"] == "aac" and a["channels"] == 1, a
    assert abs(duration - 1200.0) <= 1.0, duration
    assert final.stat().st_size > 1_000_000
    run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(final), "-f", "null", "-"])
    report = {
        "status": "PASS", "duration_seconds": duration, "resolution": "640x360",
        "frame_rate": "15 fps", "video_codec": "H.264", "audio_codec": "AAC mono 32kHz",
        "size_bytes": final.stat().st_size, "size_mib": round(final.stat().st_size / 1048576, 2),
        "chapter_titles": 10, "detail_cards": 10, "total_replacement_cards": len(overlays),
        "all_text_center_aligned": True, "duplicate_text_count": 0,
        "overlap_validation": "PASS", "music": "Silent Descent — Eugenio Mininni (Mixkit Free License)",
        "cards": manifest_cards
    }
    (outdir / "remaster-report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return final

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--input", type=Path, required=True)
    p.add_argument("--timing", type=Path, required=True)
    p.add_argument("--music", type=Path, required=True)
    p.add_argument("--voice", type=Path, required=True)
    p.add_argument("--sfx", type=Path, required=True)
    p.add_argument("--out-dir", type=Path, required=True)
    a = p.parse_args()
    output = build(a.input, a.timing, a.music, a.voice, a.sfx, a.out_dir)
    print("FELIX_360P_REMASTER_PASS")
    print(f"Output: {output}")
    print(f"Size: {output.stat().st_size / 1048576:.2f} MiB")
