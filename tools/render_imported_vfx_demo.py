#!/usr/bin/env python3
"""FrameForge VFX portrait test using an imported JangaFX OpenVDB fire render."""
from __future__ import annotations
import json, os, subprocess, urllib.request
from pathlib import Path
import numpy as np
from PIL import Image
from rembg import new_session, remove

OUT = Path(os.environ.get("OUTPUT_DIR", "artifacts/vfx-test")).resolve()
FIRE_FRAMES = Path(os.environ.get("FIRE_FRAMES_DIR", "artifacts/vfx-test/fire-frames")).resolve()
VFX_METADATA = Path(os.environ.get("VFX_METADATA", "artifacts/vfx-test/jangafx-small-campfire.json")).resolve()
PORTRAIT_URL = "https://upload.wikimedia.org/wikipedia/commons/a/a3/Vladimir_Putin_portrait_%282024-02-23%29.png"
JANGAFX_PAGE = "https://jangafx.com/software/embergen/download/free-vdb-animations"
JANGAFX_ARCHIVE_PAGE = "https://www.mediafire.com/file/9xx9icyomy2txv7/SmallCampfireVDB.zip/file"
DURATION, FPS, WIDTH, HEIGHT = 10, 24, 1280, 720

def run(args):
    return subprocess.run(args, check=True, text=True, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT).stdout

def download(url, destination):
    destination.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": "FrameForge-VFX-Import/1.0"})
    with urllib.request.urlopen(req, timeout=120) as response, destination.open("wb") as target:
        while True:
            block = response.read(1024 * 1024)
            if not block: break
            target.write(block)
    if not destination.exists() or destination.stat().st_size < 10000:
        raise RuntimeError("Downloaded source file is missing or unexpectedly small.")

def make_cutout(source, output):
    print("Running BiRefNet portrait background removal…", flush=True)
    session = new_session("birefnet-portrait")
    with Image.open(source) as image:
        result = remove(image.convert("RGB"), session=session).convert("RGBA")
    alpha = np.asarray(result.getchannel("A"), dtype=np.uint8)
    bbox = result.getchannel("A").getbbox()
    coverage = float(np.count_nonzero(alpha > 16)) / float(alpha.size)
    if bbox is None or not 0.08 <= coverage <= 0.98:
        raise RuntimeError("Background removal produced an implausible cut-out (coverage %.3f)." % coverage)
    result.save(output, optimize=True)
    return {
        "model": "BiRefNet portrait via rembg",
        "model_license": "MIT",
        "model_source": "https://github.com/ZhengPeng7/BiRefNet",
        "width": result.width, "height": result.height,
        "foreground_coverage": round(coverage, 4),
        "alpha_bounds": list(bbox),
        "transparent_background": True
    }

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

def checker_preview(cutout, output):
    with Image.open(cutout) as image:
        foreground = image.convert("RGBA")
    w, h = foreground.size
    yy, xx = np.indices((h, w))
    pattern = ((xx // 36 + yy // 36) % 2).astype(bool)
    a = np.empty((h, w, 3), dtype=np.uint8)
    a[pattern] = (168, 168, 168)
    a[~pattern] = (224, 224, 224)
    background = Image.fromarray(a, "RGB").convert("RGBA")
    background.alpha_composite(foreground)
    background.convert("RGB").save(output, quality=92)

def validate_fire_frames(folder):
    frames = sorted(folder.glob("fire_*.png"))
    if len(frames) != DURATION * FPS:
        raise RuntimeError(
            "Imported Blender render must contain exactly %d frames; found %d."
            % (DURATION * FPS, len(frames))
        )

    samples = [frames[0], frames[len(frames)//2], frames[-1]]
    arrays = []
    for sample in samples:
        with Image.open(sample) as frame:
            if frame.mode != "RGBA" or frame.size != (WIDTH, HEIGHT):
                raise RuntimeError("Imported fire PNG must be 1280x720 RGBA.")
            pixels = np.asarray(frame.convert("RGBA"), dtype=np.uint8)
        alpha = pixels[:, :, 3]
        brightness = pixels[:, :, :3].max(axis=2)
        visible = (alpha > 8) & (brightness > 24)
        visible_count = int(np.count_nonzero(visible))
        if visible_count < int(WIDTH * HEIGHT * 0.005):
            raise RuntimeError(
                "%s contains too little visible fire (%d bright pixels); "
                "this usually indicates an incorrect VDB grid/shader mapping."
                % (sample.name, visible_count)
            )
        ys, xs = np.where(visible)
        if int(ys.max() - ys.min() + 1) < int(HEIGHT * 0.05):
            raise RuntimeError(
                "%s fire bounds are implausibly thin (%d px high)."
                % (sample.name, int(ys.max() - ys.min() + 1))
            )
        arrays.append(pixels[:, :, :3].astype(np.int16))

    changed = np.max(np.abs(arrays[0] - arrays[1]), axis=2) > 4
    if int(np.count_nonzero(changed)) < int(WIDTH * HEIGHT * 0.001):
        raise RuntimeError(
            "The imported VDB render is not visibly animated between sampled frames."
        )
    return folder

def compose(portrait, red_cutout, fire_frames, output):
    regular = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    bold = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    graph = ";".join([
        "[0:v]scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,boxblur=28:12,eq=brightness=-0.25:saturation=0.78[bg]",
        "[0:v]scale=520:720:force_original_aspect_ratio=decrease,setsar=1,format=rgba[portrait]",
        "[bg][portrait]overlay=(W-w)/2:(H-h)/2:shortest=1[scene]",
        "[2:v]scale=1280:720,format=rgba[imported3dfire]",
        "[scene][imported3dfire]overlay=0:0:shortest=1:format=auto[scenevfx]",
        "[1:v]scale=520:720:force_original_aspect_ratio=decrease,setsar=1,format=rgba,fade=t=in:st=0.8:d=4.4:alpha=1[redsubject]",
        "[scenevfx][redsubject]overlay=(W-w)/2:(H-h)/2:shortest=1:format=auto,"
        f"drawtext=fontfile={bold}:text='FRAMEFORGE VFX TEST':fontcolor=white:fontsize=32:x=(w-text_w)/2:y=24:box=1:boxcolor=0x07111dcc:boxborderw=12,"
        f"drawtext=fontfile={regular}:text='SIMULATED 3D EFFECTS - NOT REAL FOOTAGE':fontcolor=white:fontsize=16:x=(w-text_w)/2:y=h-52:box=1:boxcolor=0x07111dcc:boxborderw=8,"
        f"drawtext=fontfile={regular}:text='Kremlin.ru portrait - CC BY 4.0':fontcolor=0xe6edf5:fontsize=12:x=20:y=h-18:box=1:boxcolor=0x07111dcc:boxborderw=5,"
        f"drawtext=fontfile={regular}:text='Simple Fire - JangaFX / CC0':fontcolor=0xe6edf5:fontsize=12:x=w-text_w-20:y=h-18:box=1:boxcolor=0x07111dcc:boxborderw=5[outv]"
    ])
    run([
        "ffmpeg", "-hide_banner", "-y",
        "-loop", "1", "-framerate", str(FPS), "-i", str(portrait),
        "-loop", "1", "-framerate", str(FPS), "-i", str(red_cutout),
        "-stream_loop", "-1", "-framerate", str(FPS), "-start_number", "1",
        "-i", str(fire_frames / "fire_%04d.png"),
        "-filter_complex", graph, "-map", "[outv]", "-t", str(DURATION),
        "-r", str(FPS), "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-an",
        "-metadata", "title=FrameForge imported JangaFX VDB fire portrait test", str(output)
    ])

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    portrait = OUT / "putin-original.png"
    cutout = OUT / "putin-cutout-transparent.png"
    red = OUT / "putin-red-tinted-transparent.png"
    video = OUT / "frameforge-vfx-russia-president-10s-jangafx-vdb.mp4"
    if not portrait.exists(): download(PORTRAIT_URL, portrait)
    cutout_info = make_cutout(portrait, cutout)
    make_red_cutout(cutout, red)
    checker_preview(cutout, OUT / "putin-cutout-checker-preview.jpg")
    fire_frames = validate_fire_frames(FIRE_FRAMES)
    if not VFX_METADATA.is_file():
        raise RuntimeError("JangaFX imported VFX metadata is missing.")
    vfx = json.loads(VFX_METADATA.read_text(encoding="utf-8"))
    if vfx.get("asset_id") != "jangafx:embergen-free-vdb:small-camp-fire":
        raise RuntimeError("The VFX source metadata does not identify the approved JangaFX Small Camp Fire asset.")
    compose(portrait, red, fire_frames, video)
    probe = json.loads(run([
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=codec_name,width,height,r_frame_rate,nb_frames",
        "-show_entries", "format=duration,size", "-of", "json", str(video)
    ]))
    stream = probe["streams"][0]
    duration, size = float(probe["format"]["duration"]), int(probe["format"]["size"])
    assert stream["codec_name"] == "h264" and stream["width"] == WIDTH and stream["height"] == HEIGHT
    assert stream["r_frame_rate"] == "24/1" and abs(duration - DURATION) < 0.05
    credits = (
        "FRAMEFORGE V2 - IMPORTED VFX PORTRAIT TEST\n\n"
        "SUBJECT PHOTO\nVladimir Putin portrait, 23 February 2024. Source: Kremlin.ru via Wikimedia Commons.\n"
        f"File: {PORTRAIT_URL}\nLicence: Creative Commons Attribution 4.0 International (CC BY 4.0).\n"
        "Attribution: Kremlin.ru. Changes: background removed to create a transparent subject cut-out; red colour "
        "grade applied only to the isolated subject. The original photo background is not red-tinted.\n"
        "Licence: https://creativecommons.org/licenses/by/4.0/\n\n"
        "IMPORTED 3D VFX\nTitle: Small Camp Fire\nCreator: JangaFX\n"
        f"Official source: {JANGAFX_PAGE}\nArchive page: {JANGAFX_ARCHIVE_PAGE}\n"
        "Licence: CC0 1.0 Universal (public domain dedication), as stated on the official JangaFX free VDB page.\n"
        "The original OpenVDB sequence was imported and rendered in Blender Cycles; no generated fire or particle substitute was used.\n\n"
        "CUT-OUT SOFTWARE\nrembg 2.0.88; BiRefNet portrait model, MIT licence.\n"
        "https://github.com/danielgatis/rembg\nhttps://github.com/ZhengPeng7/BiRefNet\n\n"
        "Clearly labelled simulated visual-effects demonstration; not documentary footage and not evidence of a real event.\n"
    )
    (OUT / "CREDITS.txt").write_text(credits, encoding="utf-8")
    report = {
        "render": {"file": video.name, "duration_seconds": duration, "width": stream["width"],
                   "height": stream["height"], "fps": stream["r_frame_rate"],
                   "frames": int(stream["nb_frames"]), "codec": stream["codec_name"],
                   "size_bytes": size, "size_mb": round(size / 1048576, 3), "audio": False},
        "subject_cutout": cutout_info,
        "imported_vfx": vfx,
        "processing": {"red_tint_target": "isolated transparent subject PNG only",
                       "original_photo_background_tinted": False,
                       "fire_vfx_source": "JangaFX Small Camp Fire OpenVDB, rendered as a 3D volume in Blender Cycles",
                       "repository_generated_fire_or_particles": False}
    }
    (OUT / "technical-report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("PASS: %.3fs, 1280x720, 24 FPS, H.264, %.2f MB" % (duration, size / 1048576), flush=True)
    print("Transparent portrait cut-out: %.2f MB" % (cutout.stat().st_size / 1048576), flush=True)
    print("Imported Blender VDB sequence: %d PNG frames" % len(fire_frames), flush=True)


if __name__ == "__main__":
    main()
