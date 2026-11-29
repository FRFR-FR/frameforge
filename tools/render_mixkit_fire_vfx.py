#!/usr/bin/env python3
"""Lightweight FrameForge VFX test: isolate Putin and composite a pre-rendered Mixkit flame overlay."""
from __future__ import annotations
import json, os, subprocess, urllib.request
from pathlib import Path
import numpy as np
from PIL import Image
from rembg import new_session, remove

OUT = Path(os.environ.get("OUTPUT_DIR", "artifacts/vfx-test")).resolve()
PORTRAIT_URL = "https://upload.wikimedia.org/wikipedia/commons/a/a3/Vladimir_Putin_portrait_%282024-02-23%29.png"
FIRE_PAGE = "https://mixkit.co/free-stock-video/fire-on-black-background-3754/"
FIRE_URLS = [
    "https://assets.mixkit.co/videos/preview/mixkit-fire-on-black-background-3754-large.mp4",
    "https://assets.mixkit.co/videos/preview/mixkit-fire-on-black-background-3754-hd-ready.mp4",
    "https://assets.mixkit.co/videos/preview/mixkit-fire-on-black-background-3754-full-hd.mp4",
]
WIDTH, HEIGHT, FPS, DURATION = 1280, 720, 24, 10
FRAME_COUNT = FPS * DURATION

def run(args):
    p = subprocess.run(args, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if p.returncode:
        print(p.stdout, flush=True)
        raise RuntimeError("Command failed (%d): %s" % (p.returncode, args[0]))
    return p.stdout

def download(url, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (compatible; FrameForgeVFX/1.0)",
        "Referer": "https://mixkit.co/"
    })
    with urllib.request.urlopen(req, timeout=120) as response, path.open("wb") as out:
        while True:
            block = response.read(1024 * 1024)
            if not block:
                break
            out.write(block)
    if not path.exists() or path.stat().st_size < 100_000:
        raise RuntimeError("Downloaded media is missing or unexpectedly small: " + url)

def download_fire(path):
    errors = []
    for url in FIRE_URLS:
        try:
            print("Downloading pre-rendered Mixkit fire overlay: " + url, flush=True)
            download(url, path)
            probe = json.loads(run([
                "ffprobe", "-v", "error", "-select_streams", "v:0",
                "-show_entries", "stream=width,height,r_frame_rate,codec_name",
                "-show_entries", "format=duration,size", "-of", "json", str(path)
            ]))
            stream = probe["streams"][0]
            duration = float(probe["format"]["duration"])
            if duration < 8.0 or duration > 12.0:
                raise RuntimeError("Source fire clip duration is outside the expected range: %.3f" % duration)
            if stream["codec_name"] not in ("h264", "hevc", "vp9", "mpeg4"):
                raise RuntimeError("Unsupported pre-rendered fire video codec: " + stream["codec_name"])
            return {
                "url": url, "duration_seconds": duration,
                "width": stream["width"], "height": stream["height"],
                "fps": stream["r_frame_rate"], "codec": stream["codec_name"],
                "size_bytes": int(probe["format"]["size"])
            }
        except Exception as exc:
            errors.append("%s: %s" % (url, exc))
            path.unlink(missing_ok=True)
    raise RuntimeError("Could not retrieve the licensed Mixkit flame clip. " + " | ".join(errors))

def make_cutout(source, output):
    print("Creating the same BiRefNet portrait cut-out used in the approved red reveal…", flush=True)
    session = new_session("birefnet-portrait")
    with Image.open(source) as image:
        result = remove(image.convert("RGB"), session=session).convert("RGBA")
    alpha = np.asarray(result.getchannel("A"), dtype=np.uint8)
    bbox = result.getchannel("A").getbbox()
    coverage = float(np.count_nonzero(alpha > 16)) / float(alpha.size)
    if bbox is None or not 0.08 <= coverage <= 0.98:
        raise RuntimeError("Portrait cut-out coverage is implausible: %.3f" % coverage)
    result.save(output, optimize=True)
    return {
        "model": "BiRefNet portrait via rembg",
        "model_license": "MIT",
        "model_source": "https://github.com/ZhengPeng7/BiRefNet",
        "width": result.width, "height": result.height,
        "foreground_coverage": round(coverage, 4),
        "alpha_bounds": list(bbox), "transparent_background": True
    }

def subject_canvas(source):
    with Image.open(source) as image:
        image = image.convert("RGBA")
        image.thumbnail((520, 720), Image.Resampling.LANCZOS)
        canvas = Image.new("RGBA", (520, 720), (0, 0, 0, 0))
        canvas.alpha_composite(image, ((520 - image.width) // 2, (720 - image.height) // 2))
    return np.asarray(canvas, dtype=np.uint8)

def smoothstep(edge0, edge1, value):
    amount = np.clip((value - edge0) / max(edge1 - edge0, 1e-6), 0.0, 1.0)
    return amount * amount * (3.0 - 2.0 * amount)

def make_red_cutout(source, output):
    with Image.open(source) as image:
        rgba = np.asarray(image.convert("RGBA"), dtype=np.float32)
    rgb = rgba[:, :, :3] / 255.0
    luma = 0.2126 * rgb[:, :, 0] + 0.7152 * rgb[:, :, 1] + 0.0722 * rgb[:, :, 2]
    red = np.clip(0.35 + 0.65 * luma, 0, 1)
    green = np.clip(0.02 + 0.18 * luma, 0, 1)
    blue = np.clip(0.015 + 0.14 * luma, 0, 1)
    graded = np.dstack((red, green, blue, rgba[:, :, 3] / 255.0))
    Image.fromarray(np.uint8(np.clip(graded * 255, 0, 255)), "RGBA").save(output, optimize=True)

def prepare_red_sweep(red_cutout, folder):
    """Keep the approved red grade and exact reveal timing; only increase temporal sampling to 24 fps."""
    folder.mkdir(parents=True, exist_ok=True)
    rgba = subject_canvas(red_cutout).copy()
    base_alpha = rgba[:, :, 3].astype(np.float32)
    yy = np.arange(720, dtype=np.float32)[:, None]
    coverage = []
    sample_frames = {24, 48, 72, 96, 120}
    for frame_number in range(FRAME_COUNT):
        seconds = frame_number / float(FPS)
        progress = np.clip((seconds - 0.8) / 2.8, 0.0, 1.0)
        reveal_edge = 720.0 * (1.0 - progress)
        reveal = smoothstep(reveal_edge - 22.0, reveal_edge + 22.0, yy)
        frame = rgba.copy()
        frame[:, :, 3] = np.uint8(np.clip(base_alpha * reveal, 0, 255))
        Image.fromarray(frame, "RGBA").save(folder / ("red_%04d.png" % frame_number), optimize=True)
        if frame_number in sample_frames:
            coverage.append(float(np.count_nonzero(frame[:, :, 3] > 16)) / float(520 * 720))
    if not all(a < b for a, b in zip(coverage, coverage[1:])):
        raise RuntimeError("The red reveal did not progress bottom-to-top.")
    return coverage

def compose(portrait, cutout_canvas, red_sequence, fire_video, output):
    bold = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    regular = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    labels = (
        f"drawtext=fontfile={bold}:text='FRAMEFORGE VFX TEST':fontcolor=white:fontsize=32:x=(w-text_w)/2:y=24:box=1:boxcolor=0x07111dcc:boxborderw=12,"
        f"drawtext=fontfile={regular}:text='PRE-RENDERED FIRE OVERLAY':fontcolor=white:fontsize=16:x=(w-text_w)/2:y=h-52:box=1:boxcolor=0x07111dcc:boxborderw=8,"
        f"drawtext=fontfile={regular}:text='Kremlin.ru portrait - CC BY 4.0':fontcolor=0xe6edf5:fontsize=12:x=20:y=h-18:box=1:boxcolor=0x07111dcc:boxborderw=5,"
        f"drawtext=fontfile={regular}:text='Mixkit fire overlay':fontcolor=0xe6edf5:fontsize=12:x=w-text_w-20:y=h-18:box=1:boxcolor=0x07111dcc:boxborderw=5"
    )
    graph = ";".join([
        "[0:v]scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,boxblur=28:12,eq=brightness=-0.25:saturation=0.78[bg]",
        "[3:v]fps=24,scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih):color=black,format=rgba,colorkey=0x000000:0.16:0.12,colorchannelmixer=aa=0.92[fire]",
        "[bg][fire]overlay=0:0:shortest=1:format=auto[bgfire]",
        "[1:v]scale=520:720,format=rgba[subject]",
        "[bgfire][subject]overlay=(W-w)/2:(H-h)/2:shortest=1:format=auto[person]",
        "[2:v]format=rgba[redsubject]",
        "[person][redsubject]overlay=(W-w)/2:(H-h)/2:shortest=1:format=auto[redperson]",
        "[redperson]" + labels + "[outv]"
    ])
    run([
        "ffmpeg", "-hide_banner", "-y",
        "-loop", "1", "-framerate", str(FPS), "-i", str(portrait),
        "-loop", "1", "-framerate", str(FPS), "-i", str(cutout_canvas),
        "-framerate", str(FPS), "-start_number", "0", "-i", str(red_sequence / "red_%04d.png"),
        "-stream_loop", "-1", "-i", str(fire_video),
        "-filter_complex", graph, "-map", "[outv]", "-t", str(DURATION), "-frames:v", str(FRAME_COUNT),
        "-r", str(FPS), "-fps_mode", "cfr", "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-an", str(output)
    ])

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    portrait = OUT / "putin-original.png"
    cutout = OUT / "putin-cutout-transparent.png"
    red = OUT / "putin-red-tinted-transparent.png"
    canvas_path = OUT / "putin-cutout-composite.png"
    fire = OUT / "mixkit-fire-overlay.mp4"
    video = OUT / "frameforge-vfx-russia-president-10s-mixkit-fire.mp4"
    if not portrait.exists():
        download(PORTRAIT_URL, portrait)
    fire_info = download_fire(fire)
    cutout_info = make_cutout(portrait, cutout)
    make_red_cutout(cutout, red)
    Image.fromarray(subject_canvas(cutout), "RGBA").save(canvas_path, optimize=True)
    with __import__("tempfile").TemporaryDirectory(prefix="frameforge-red-sweep-") as tmp:
        red_sequence = Path(tmp) / "red-sweep"
        red_coverage = prepare_red_sweep(red, red_sequence)
        compose(portrait, canvas_path, red_sequence, fire, video)

    probe = json.loads(run([
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=codec_name,width,height,r_frame_rate,nb_frames",
        "-show_entries", "format=duration,size", "-of", "json", str(video)
    ]))
    stream = probe["streams"][0]
    duration, size = float(probe["format"]["duration"]), int(probe["format"]["size"])
    assert stream["codec_name"] == "h264" and stream["width"] == WIDTH and stream["height"] == HEIGHT
    assert stream["r_frame_rate"] == "24/1" and abs(duration - DURATION) < 0.03
    assert int(stream["nb_frames"]) == FRAME_COUNT

    for second in (1, 3, 6, 9):
        run(["ffmpeg", "-hide_banner", "-y", "-ss", str(second), "-i", str(video),
             "-frames:v", "1", "-q:v", "2", str(OUT / ("preview-%02ds.jpg" % second))])

    credits = (
        "FRAMEFORGE V2 - PRE-RENDERED FIRE OVERLAY PORTRAIT TEST\n\n"
        "SUBJECT PHOTO\nVladimir Putin portrait, 23 February 2024. Source: Kremlin.ru via Wikimedia Commons.\n"
        f"File: {PORTRAIT_URL}\nLicence: Creative Commons Attribution 4.0 International (CC BY 4.0).\n"
        "Changes: background removed; red grade is revealed from the bottom of the isolated subject to the top.\n\n"
        "FIRE OVERLAY\nTitle: Fire on black background (10 seconds, 24 fps).\n"
        f"Source: {FIRE_PAGE}\nLicence: Mixkit Stock Video Free License (commercial and personal use, as stated on the asset page).\n"
        "The original pre-rendered stock clip is used as a 2D overlay; its black background is removed for compositing. "
        "No volume simulation, Blender render, generated particles or synthetic fire frames are used.\n\n"
        "CUT-OUT SOFTWARE\nrembg / BiRefNet portrait model; MIT licence.\n"
        "https://github.com/danielgatis/rembg\nhttps://github.com/ZhengPeng7/BiRefNet\n"
    )
    (OUT / "CREDITS.txt").write_text(credits, encoding="utf-8")
    report = {
        "render": {"file": video.name, "duration_seconds": duration, "width": WIDTH,
                   "height": HEIGHT, "fps": stream["r_frame_rate"], "frames": int(stream["nb_frames"]),
                   "codec": stream["codec_name"], "size_bytes": size,
                   "size_mb": round(size / 1048576, 3), "audio": False},
        "subject_cutout": cutout_info,
        "fire_overlay": fire_info,
        "processing": {
            "red_tint_target": "isolated transparent subject PNG only",
            "red_tint_reveal": "bottom-to-top",
            "red_tint_reveal_start_seconds": 0.8,
            "red_tint_reveal_duration_seconds": 2.8,
            "red_reveal_coverage_samples": red_coverage,
            "fire_layer": "single pre-rendered Mixkit clip; black background keyed to alpha",
            "fire_layer_position": "behind isolated portrait, full-width rising from bottom",
            "heavy_3d_rendering": False, "audio": False
        }
    }
    (OUT / "technical-report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("PASS: %.3fs, 1280x720, 24 FPS, 240 frames, H.264, %.2f MB" % (duration, size / 1048576), flush=True)
    print("PASS: red portrait sweep retained with the same grade and timing.", flush=True)
    print("PASS: single pre-rendered Mixkit flame layer; no Blender/VDB rendering.", flush=True)

if __name__ == "__main__":
    main()
