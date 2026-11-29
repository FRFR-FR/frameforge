#!/usr/bin/env python3
"""FrameForge VFX portrait test using an imported JangaFX OpenVDB fire render."""
from __future__ import annotations
import json, os, subprocess, urllib.request, tempfile
from pathlib import Path
import numpy as np
from PIL import Image, ImageFilter
from rembg import new_session, remove

OUT = Path(os.environ.get("OUTPUT_DIR", "artifacts/vfx-test")).resolve()
FIRE_FRAMES = Path(os.environ.get("FIRE_FRAMES_DIR", "artifacts/vfx-test/fire-frames")).resolve()
VFX_METADATA = Path(os.environ.get("VFX_METADATA", "artifacts/vfx-test/jangafx-small-campfire.json")).resolve()
PORTRAIT_URL = "https://upload.wikimedia.org/wikipedia/commons/a/a3/Vladimir_Putin_portrait_%282024-02-23%29.png"
JANGAFX_PAGE = "https://jangafx.com/software/embergen/download/free-vdb-animations"
JANGAFX_ARCHIVE_PAGE = "https://www.mediafire.com/file/9xx9icyomy2txv7/SmallCampfireVDB.zip/file"
DURATION, FPS, WIDTH, HEIGHT = 10, 24, 1280, 720
RENDER_FPS, RENDER_FRAMES = 4, 40

def run(args):
    result = subprocess.run(args, check=False, text=True, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT)
    if result.returncode:
        print(result.stdout, flush=True)
        raise RuntimeError("Command failed with exit code %d: %s" % (result.returncode, args[0]))
    return result.stdout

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


def subject_canvas(source):
    """Scale the isolated portrait to a fixed 520x720 transparent canvas."""
    with Image.open(source) as image:
        image = image.convert("RGBA")
        image.thumbnail((520, 720), Image.Resampling.LANCZOS)
        canvas = Image.new("RGBA", (520, 720), (0, 0, 0, 0))
        canvas.alpha_composite(image, ((520 - image.width) // 2, (720 - image.height) // 2))
    return np.asarray(canvas, dtype=np.uint8)


def smoothstep(edge0, edge1, value):
    amount = np.clip((value - edge0) / max(edge1 - edge0, 1e-6), 0.0, 1.0)
    return amount * amount * (3.0 - 2.0 * amount)


def prepare_red_sweep(red_cutout, folder):
    """Write a 24fps red subject layer revealed progressively from bottom to top."""
    folder.mkdir(parents=True, exist_ok=True)
    rgba = subject_canvas(red_cutout).copy()
    base_alpha = rgba[:, :, 3].astype(np.float32)
    yy = np.arange(720, dtype=np.float32)[:, None]
    counts = []
    for frame_number in range(1, RENDER_FRAMES + 1):
        seconds = (frame_number - 1) / float(RENDER_FPS)
        progress = np.clip((seconds - 0.8) / 2.8, 0.0, 1.0)
        reveal_edge = 720.0 * (1.0 - progress)
        reveal = smoothstep(reveal_edge - 22.0, reveal_edge + 22.0, yy)
        frame = rgba.copy()
        frame[:, :, 3] = np.uint8(np.clip(base_alpha * reveal, 0, 255))
        Image.fromarray(frame, "RGBA").save(folder / ("red_%04d.png" % frame_number), optimize=True)
        if frame_number in (5, 12, 20, 40):
            counts.append(float(np.count_nonzero(frame[:, :, 3] > 16)) / (520.0 * 720.0))
    if not (counts[0] < counts[1] < counts[2] <= counts[3]):
        raise RuntimeError("The red subject sweep did not reveal progressively from bottom to top.")
    return counts


def prepare_fire_breakout(fire_frames, folder, preview_path):
    """Key the black volume-render background, warm-grade the VDB flames and reveal them upward."""
    folder.mkdir(parents=True, exist_ok=True)
    source_frames = sorted(fire_frames.glob("fire_*.png"))
    if len(source_frames) != RENDER_FRAMES:
        raise RuntimeError("Fire breakout requires all %d imported VDB keyframes." % RENDER_FRAMES)
    yy = np.arange(720, dtype=np.float32)[:, None]
    sample_alpha = None
    sample_count = 0
    for frame_number, path in enumerate(source_frames, 1):
        with Image.open(path) as image:
            rgba = np.asarray(image.convert("RGBA"), dtype=np.uint8)
        rgb = rgba[:, :, :3]
        intensity = np.max(rgb, axis=2).astype(np.uint8)
        # The volume renderer's transparent-film pass left black pixels opaque.
        # Rebuild alpha from the rendered flame radiance so the VDB bounding box cannot cover the portrait.
        red_dominance = np.clip(rgb[:, :, 0].astype(np.float32) - rgb[:, :, 1].astype(np.float32), 0, 255)
        blurred = np.asarray(
            Image.fromarray(np.uint8(red_dominance), "L").filter(ImageFilter.GaussianBlur(radius=2.5)),
            dtype=np.float32
        )
        brightness = rgb.max(axis=2).astype(np.float32)
        alpha = (smoothstep(5.0, 42.0, blurred) ** 0.82) * smoothstep(14.0, 65.0, brightness)
        alpha[:360, :] = 0.0  # discard the isolated upper volume-grid artefact
        seconds = (frame_number - 1) / float(RENDER_FPS)
        progress = np.clip((seconds - 2.0) / 2.1, 0.0, 1.0)
        reveal_edge = 720.0 * (1.0 - progress)
        rising_mask = smoothstep(reveal_edge - 30.0, reveal_edge + 30.0, yy)
        alpha *= rising_mask
        alpha *= 0.98

        heat = np.clip((brightness - 8.0) / 180.0, 0.0, 1.0)
        red = 92.0 + 163.0 * heat
        green = 8.0 + 208.0 * np.power(heat, 1.18)
        blue = 1.0 + 150.0 * np.power(heat, 3.2)
        graded = np.stack((red, green, blue, alpha * 255.0), axis=2)
        output = np.uint8(np.clip(graded, 0, 255))
        Image.fromarray(output, "RGBA").save(folder / ("fire_%04d.png" % frame_number), optimize=True)

        if frame_number == 24:
            sample_alpha = output[:, :, 3]
            preview = Image.fromarray(output, "RGBA")
            preview.save(preview_path, optimize=True)
            sample_count = int(np.count_nonzero(sample_alpha > 32))
    if sample_count < int(1280 * 720 * 0.015):
        raise RuntimeError(
            "Imported VDB fire breakout is too faint after alpha extraction (%d visible pixels)." % sample_count
        )
    if sample_alpha is not None:
        ys = np.where(sample_alpha > 32)[0]
        if ys.size == 0 or int(ys.max() - ys.min() + 1) < 180:
            raise RuntimeError("Imported VDB fire breakout is not tall enough to read as rising flames.")
    return {"preview_frame": 24, "visible_pixels_at_6s": sample_count,
            "alpha_key": "black volume background removed using VDB flame radiance",
            "reveal": "bottom-to-top", "start_seconds": 2.0, "rise_seconds": 2.1,
            "source_keyframes": RENDER_FRAMES, "source_fps": RENDER_FPS}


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
    if len(frames) != RENDER_FRAMES:
        raise RuntimeError(
            "Imported Blender render must contain exactly %d keyframes; found %d."
            % (RENDER_FRAMES, len(frames))
        )

    samples = [frames[0], frames[len(frames)//2], frames[-1]]
    arrays = []
    for sample in samples:
        with Image.open(sample) as frame:
            if frame.mode != "RGBA" or frame.size != (WIDTH, HEIGHT):
                raise RuntimeError("Imported fire PNG must be 1280x720 RGBA.")
            pixels = np.asarray(frame.convert("RGBA"), dtype=np.uint8)
        alpha = pixels[:, :, 3]
        rgb = pixels[:, :, :3].astype(np.int16)
        brightness = rgb.max(axis=2)
        visible = (alpha > 8) & (brightness > 24) & ((rgb[:, :, 0] - rgb[:, :, 1]) > 8)
        visible_count = int(np.count_nonzero(visible))
        if visible_count < int(WIDTH * HEIGHT * 0.005):
            raise RuntimeError(
                "%s contains too little visible fire (%d bright pixels); "
                "this usually indicates an incorrect VDB grid/shader mapping."
                % (sample.name, visible_count)
            )
        ys, xs = np.where(visible)
        if int(ys.max() - ys.min() + 1) < int(HEIGHT * 0.20):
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

def compose(portrait, cutout_canvas, red_sequence, fire_sequence, output):
    regular = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    bold = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    text_chain = (
        f"drawtext=fontfile={bold}:text='FRAMEFORGE VFX TEST':fontcolor=white:fontsize=32:x=(w-text_w)/2:y=24:box=1:boxcolor=0x07111dcc:boxborderw=12,"
        f"drawtext=fontfile={regular}:text='SIMULATED 3D EFFECTS - NOT REAL FOOTAGE':fontcolor=white:fontsize=16:x=(w-text_w)/2:y=h-52:box=1:boxcolor=0x07111dcc:boxborderw=8,"
        f"drawtext=fontfile={regular}:text='Kremlin.ru portrait - CC BY 4.0':fontcolor=0xe6edf5:fontsize=12:x=20:y=h-18:box=1:boxcolor=0x07111dcc:boxborderw=5,"
        f"drawtext=fontfile={regular}:text='JangaFX Small Camp Fire VDB / CC0':fontcolor=0xe6edf5:fontsize=12:x=w-text_w-20:y=h-18:box=1:boxcolor=0x07111dcc:boxborderw=5"
    )
    graph = ";".join([
        "[0:v]scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,boxblur=28:12,eq=brightness=-0.25:saturation=0.78[bg]",
        "[3:v]split=2[firea][fireb]",
        "[firea]crop=680:360:300:360,scale=1100:580,format=rgba[fireleft]",
        "[fireb]crop=680:360:300:360,scale=1100:580,hflip,format=rgba,colorchannelmixer=aa=0.78[fireright]",
        "[bg][fireleft]overlay=-230:280:shortest=1:format=auto[bgfireleft]",
        "[bgfireleft][fireright]overlay=410:280:shortest=1:format=auto[bgfire]",
        "[1:v]scale=520:720,format=rgba[subject]",
        "[bgfire][subject]overlay=(W-w)/2:(H-h)/2:shortest=1:format=auto[person]",
        "[2:v]format=rgba[redsubject]",
        "[person][redsubject]overlay=(W-w)/2:(H-h)/2:shortest=1:format=auto[redperson]",
        "[redperson]" + text_chain + "[outv]"
    ])
    low_fps = output.with_name(output.stem + "-lowfps.mp4")
    run([
        "ffmpeg", "-hide_banner", "-y",
        "-loop", "1", "-framerate", str(RENDER_FPS), "-i", str(portrait),
        "-loop", "1", "-framerate", str(RENDER_FPS), "-i", str(cutout_canvas),
        "-framerate", str(RENDER_FPS), "-start_number", "1", "-i", str(red_sequence / "red_%04d.png"),
        "-framerate", str(RENDER_FPS), "-start_number", "1", "-i", str(fire_sequence / "fire_%04d.png"),
        "-filter_complex", graph, "-map", "[outv]", "-t", str(DURATION),
        "-r", str(RENDER_FPS), "-c:v", "libx264", "-preset", "medium", "-crf", "16",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-an", str(low_fps)
    ])
    run([
        "ffmpeg", "-hide_banner", "-y", "-i", str(low_fps),
        "-vf", "minterpolate=fps=24:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1",
        "-t", str(DURATION), "-r", str(FPS), "-fps_mode", "cfr",
        "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-an", str(output)
    ])
    low_fps.unlink(missing_ok=True)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    portrait = OUT / "putin-original.png"
    cutout = OUT / "putin-cutout-transparent.png"
    red = OUT / "putin-red-tinted-transparent.png"
    cutout_canvas_path = OUT / "putin-cutout-composite.png"
    video = OUT / "frameforge-vfx-russia-president-10s-jangafx-vdb.mp4"
    if not portrait.exists():
        download(PORTRAIT_URL, portrait)
    cutout_info = make_cutout(portrait, cutout)
    make_red_cutout(cutout, red)
    checker_preview(cutout, OUT / "putin-cutout-checker-preview.jpg")
    canvas = Image.fromarray(subject_canvas(cutout), "RGBA")
    canvas.save(cutout_canvas_path, optimize=True)

    fire_frames = validate_fire_frames(FIRE_FRAMES)
    if not VFX_METADATA.is_file():
        raise RuntimeError("JangaFX imported VFX metadata is missing.")
    vfx = json.loads(VFX_METADATA.read_text(encoding="utf-8"))
    if vfx.get("asset_id") != "jangafx:embergen-free-vdb:small-camp-fire":
        raise RuntimeError("The VFX source metadata does not identify the approved JangaFX Small Camp Fire asset.")

    with tempfile.TemporaryDirectory(prefix="frameforge-vfx-layers-") as temp_root:
        temp = Path(temp_root)
        red_sequence = temp / "red-sweep"
        fire_sequence = temp / "fire-breakout"
        red_coverage = prepare_red_sweep(red, red_sequence)
        fire_report = prepare_fire_breakout(
            fire_frames, fire_sequence, OUT / "fire-breakout-alpha-preview.png"
        )
        compose(portrait, cutout_canvas_path, red_sequence, fire_sequence, video)

    probe = json.loads(run([
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=codec_name,width,height,r_frame_rate,nb_frames",
        "-show_entries", "format=duration,size", "-of", "json", str(video)
    ]))
    stream = probe["streams"][0]
    duration, size = float(probe["format"]["duration"]), int(probe["format"]["size"])
    assert stream["codec_name"] == "h264" and stream["width"] == WIDTH and stream["height"] == HEIGHT
    assert stream["r_frame_rate"] == "24/1" and abs(duration - DURATION) < 0.05
    assert int(stream["nb_frames"]) == DURATION * FPS
    credits = (
        "FRAMEFORGE V2 - IMPORTED VFX PORTRAIT TEST\n\n"
        "SUBJECT PHOTO\nVladimir Putin portrait, 23 February 2024. Source: Kremlin.ru via Wikimedia Commons.\n"
        f"File: {PORTRAIT_URL}\nLicence: Creative Commons Attribution 4.0 International (CC BY 4.0).\n"
        "Attribution: Kremlin.ru. Changes: background removed to create a transparent subject cut-out; red colour "
        "grade swept from the bottom of the isolated subject to the top. The original photo background is not red-tinted.\n"
        "Licence: https://creativecommons.org/licenses/by/4.0/\n\n"
        "IMPORTED 3D VFX\nTitle: Small Camp Fire\nCreator: JangaFX\n"
        f"Official source: {JANGAFX_PAGE}\nArchive page: {JANGAFX_ARCHIVE_PAGE}\n"
        "Licence: CC0 1.0 Universal (public domain dedication), as stated on the official JangaFX free VDB page.\n"
        "The original OpenVDB sequence was imported and rendered in Blender Cycles. The black volume-render matte "
        "was removed using the rendered fire radiance; the flames are not a generated particle or image substitute.\n\n"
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
        "processing": {
            "red_tint_target": "isolated transparent subject PNG only",
            "red_tint_reveal": "bottom-to-top",
            "red_tint_reveal_start_seconds": 0.8,
            "red_tint_reveal_duration_seconds": 2.8,
            "red_reveal_coverage_samples": red_coverage,
            "source_render_keyframes": RENDER_FRAMES,
            "source_render_fps": RENDER_FPS,
            "interpolated_output_frames": DURATION * FPS,
            "original_photo_background_tinted": False,
            "fire_vfx_source": "JangaFX Small Camp Fire OpenVDB, rendered as a 3D volume in Blender Cycles",
            "fire_breakout": fire_report,
            "fire_matte": "black pixels removed using radiance-derived alpha before compositing",
            "repository_generated_fire_or_particles": False
        }
    }
    (OUT / "technical-report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("PASS: %.3fs, 1280x720, 24 FPS, H.264, %.2f MB" % (duration, size / 1048576), flush=True)
    print("Transparent portrait cut-out: %.2f MB" % (cutout.stat().st_size / 1048576), flush=True)
    print("Imported Blender VDB sequence: %d keyframes, interpolated to %d output frames" % (len(list(fire_frames.glob("fire_*.png"))), DURATION * FPS), flush=True)
    print("PASS: progressive red reveal and keyed imported VDB fire breakout.", flush=True)


if __name__ == "__main__":
    main()
