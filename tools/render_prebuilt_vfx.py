#!/usr/bin/env python3
"""Composite a licensed, pre-rendered Pixabay fire overlay; no Blender or VDB render."""
from __future__ import annotations
import hashlib
import json
import os
import subprocess
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image
from rembg import new_session, remove

OUT = Path(os.environ.get("OUTPUT_DIR", "artifacts/vfx-test")).resolve()
CACHE = Path(os.environ.get("PIXABAY_CACHE_DIR", ".cache/pixabay-vfx")).resolve()
PORTRAIT_URL = "https://upload.wikimedia.org/wikipedia/commons/a/a3/Vladimir_Putin_portrait_%282024-02-23%29.png"
API_URL = "https://pixabay.com/api/videos/"
LICENSE_URL = "https://pixabay.com/service/license-summary/"
SEARCH_QUERY = "fire overlay black background"
W, H, FPS, DURATION = 1280, 720, 24, 10
FRAME_COUNT = FPS * DURATION
CACHE_TTL = 24 * 60 * 60


def run(args):
    proc = subprocess.run(args, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if proc.returncode:
        print(proc.stdout, flush=True)
        raise RuntimeError("Command failed (%d): %s" % (proc.returncode, args[0]))
    return proc.stdout


def fetch(url, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={
        "User-Agent": "FrameForge/2.0",
        "Accept": "video/mp4,application/octet-stream,*/*"
    })
    with urllib.request.urlopen(req, timeout=180) as response, path.open("wb") as target:
        while True:
            block = response.read(1024 * 1024)
            if not block:
                break
            target.write(block)
    if not path.is_file() or path.stat().st_size < 100_000:
        raise RuntimeError("Downloaded pre-rendered VFX clip is missing or unexpectedly small.")


def search_pixabay(api_key):
    CACHE.mkdir(parents=True, exist_ok=True)
    cache_file = CACHE / "fire-overlay-search.json"
    if cache_file.exists():
        try:
            cached = json.loads(cache_file.read_text(encoding="utf-8"))
            age = time.time() - float(cached["queried_at_epoch"])
            if 0 <= age < CACHE_TTL and isinstance(cached.get("response"), dict):
                print("Reusing Pixabay search cache (less than 24 hours old).", flush=True)
                return cached["response"]
        except (ValueError, KeyError, OSError, TypeError):
            pass

    query = urllib.parse.urlencode({
        "key": api_key,
        "q": SEARCH_QUERY,
        "safesearch": "true",
        "order": "popular",
        "per_page": "30"
    })
    req = urllib.request.Request(
        API_URL + "?" + query,
        headers={"User-Agent": "FrameForge/2.0", "Accept": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=60) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if not isinstance(payload.get("hits"), list):
        raise RuntimeError("Pixabay returned an unexpected video search response.")
    cache_file.write_text(
        json.dumps({"queried_at_epoch": time.time(), "response": payload}, indent=2),
        encoding="utf-8"
    )
    return payload


def choose_candidates(payload):
    chosen = []
    for hit in payload.get("hits", []):
        tags = str(hit.get("tags") or "").lower()
        has_fire = "fire" in tags or "flame" in tags
        has_keyable_background = any(
            token in tags for token in ("overlay", "black background", "green screen", "greenscreen", "chroma key")
        )
        if not (has_fire and has_keyable_background):
            continue
        variants = hit.get("videos") or {}
        variant = variants.get("medium") or variants.get("small") or variants.get("tiny")
        if not isinstance(variant, dict) or not variant.get("url"):
            continue
        width = int(variant.get("width") or 0)
        height = int(variant.get("height") or 0)
        duration = float(hit.get("duration") or 0)
        if width < 960 or height < 540 or duration < 3 or duration > 90:
            continue
        green = any(token in tags for token in ("green screen", "greenscreen", "chroma key"))
        score = 0
        score += 5 if "overlay" in tags else 0
        score += 4 if "black background" in tags else 0
        score += 4 if green else 0
        score += 2 if "flame" in tags else 0
        score += 1 if width >= 1280 and height >= 720 else 0
        score += min(3, int(hit.get("downloads") or 0) // 1000)
        chosen.append({
            "hit": hit,
            "variant": variant,
            "score": score,
            "key_color": "0x00FF00" if green else "0x000000",
            "key_background": "green" if green else "black"
        })
    chosen.sort(key=lambda x: (x["score"], int(x["hit"].get("downloads") or 0)), reverse=True)
    return chosen


def download_fire(path, api_key):
    results = choose_candidates(search_pixabay(api_key))
    if not results:
        raise RuntimeError(
            "No suitable keyable fire-overlay clip was returned. The pipeline will not substitute unrelated footage."
        )
    errors = []
    for item in results[:5]:
        hit, variant = item["hit"], item["variant"]
        parts = urllib.parse.urlsplit(str(variant["url"]))
        query = urllib.parse.parse_qsl(parts.query, keep_blank_values=True)
        if not any(k == "download" for k, _ in query):
            query.append(("download", "1"))
        video_url = urllib.parse.urlunsplit((
            parts.scheme, parts.netloc, parts.path, urllib.parse.urlencode(query), parts.fragment
        ))
        try:
            print("Downloading one pre-rendered Pixabay VFX asset (item %s)." % hit.get("id"), flush=True)
            fetch(video_url, path)
            probe = json.loads(run([
                "ffprobe", "-v", "error", "-select_streams", "v:0",
                "-show_entries", "stream=width,height,r_frame_rate,codec_name",
                "-show_entries", "format=duration,size", "-of", "json", str(path)
            ]))
            stream = probe["streams"][0]
            duration = float(probe["format"]["duration"])
            if int(stream["width"]) < 960 or int(stream["height"]) < 540 or duration < 3:
                raise RuntimeError("Asset did not pass resolution/duration validation.")
            size = int(probe["format"]["size"])
            return {
                "provider": "Pixabay",
                "asset_id": str(hit.get("id", "")),
                "title": "Pixabay fire overlay " + str(hit.get("id", "")),
                "creator": str(hit.get("user") or "Pixabay contributor"),
                "source_page": str(hit.get("pageURL") or ""),
                "tags": str(hit.get("tags") or ""),
                "license": "Pixabay Content License",
                "license_url": LICENSE_URL,
                "api_documentation": "https://pixabay.com/api/docs/",
                "key_background": item["key_background"],
                "key_color": item["key_color"],
                "duration_seconds": duration,
                "width": int(stream["width"]),
                "height": int(stream["height"]),
                "fps": str(stream["r_frame_rate"]),
                "codec": str(stream["codec_name"]),
                "size_bytes": size,
                "size_mb": round(size / 1048576, 3),
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest()
            }
        except Exception as exc:
            errors.append("item %s: %s" % (hit.get("id"), exc))
            path.unlink(missing_ok=True)
    raise RuntimeError("Pixabay pre-rendered candidates failed download/validation: " + " | ".join(errors))


def make_cutout(source, output):
    print("Creating transparent portrait cut-out…", flush=True)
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
        "width": result.width,
        "height": result.height,
        "foreground_coverage": round(coverage, 4),
        "alpha_bounds": list(bbox),
        "transparent_background": True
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
    """Keep the approved red grade, timing and bottom-to-top subject reveal."""
    folder.mkdir(parents=True, exist_ok=True)
    rgba = subject_canvas(red_cutout).copy()
    base_alpha = rgba[:, :, 3].astype(np.float32)
    yy = np.arange(720, dtype=np.float32)[:, None]
    coverage = []
    samples = {24, 48, 72, 96, 120}
    for frame_number in range(FRAME_COUNT):
        seconds = frame_number / float(FPS)
        progress = np.clip((seconds - 0.8) / 2.8, 0.0, 1.0)
        reveal_edge = 720.0 * (1.0 - progress)
        reveal = smoothstep(reveal_edge - 22.0, reveal_edge + 22.0, yy)
        frame = rgba.copy()
        frame[:, :, 3] = np.uint8(np.clip(base_alpha * reveal, 0, 255))
        Image.fromarray(frame, "RGBA").save(folder / ("red_%04d.png" % frame_number), optimize=True)
        if frame_number in samples:
            coverage.append(float(np.count_nonzero(frame[:, :, 3] > 16)) / float(520 * 720))
    if not all(left < right for left, right in zip(coverage, coverage[1:])):
        raise RuntimeError("The red reveal did not progress bottom-to-top.")
    return coverage


def compose(portrait, subject_png, red_sequence, fire_video, fire_info, output):
    regular = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    bold = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    text_chain = (
        f"drawtext=fontfile={bold}:text='FRAMEFORGE VFX TEST':fontcolor=white:fontsize=32:x=(w-text_w)/2:y=24:box=1:boxcolor=0x07111dcc:boxborderw=12,"
        f"drawtext=fontfile={regular}:text='PRE-RENDERED FIRE VFX':fontcolor=white:fontsize=16:x=(w-text_w)/2:y=h-52:box=1:boxcolor=0x07111dcc:boxborderw=8,"
        f"drawtext=fontfile={regular}:text='Kremlin.ru portrait - CC BY 4.0':fontcolor=0xe6edf5:fontsize=12:x=20:y=h-18:box=1:boxcolor=0x07111dcc:boxborderw=5,"
        f"drawtext=fontfile={regular}:text='Pixabay fire overlay':fontcolor=0xe6edf5:fontsize=12:x=w-text_w-20:y=h-18:box=1:boxcolor=0x07111dcc:boxborderw=5"
    )
    key_color = fire_info["key_color"]
    graph = ";".join([
        "[0:v]scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,boxblur=28:12,eq=brightness=-0.25:saturation=0.78[bg]",
        f"[3:v]fps=24,scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2:color=black,format=rgb24,colorkey={key_color}:0.14:0.10,format=rgba,colorchannelmixer=aa=0.94[fire]",
        "[bg][fire]overlay=0:0:shortest=1:format=auto[bgfire]",
        "[1:v]scale=520:720,format=rgba[subject]",
        "[bgfire][subject]overlay=(W-w)/2:(H-h)/2:shortest=1:format=auto[person]",
        "[2:v]format=rgba[redsubject]",
        "[person][redsubject]overlay=(W-w)/2:(H-h)/2:shortest=1:format=auto[redperson]",
        "[redperson]" + text_chain + "[outv]"
    ])
    run([
        "ffmpeg", "-hide_banner", "-y",
        "-loop", "1", "-framerate", str(FPS), "-i", str(portrait),
        "-loop", "1", "-framerate", str(FPS), "-i", str(subject_png),
        "-framerate", str(FPS), "-start_number", "0", "-i", str(red_sequence / "red_%04d.png"),
        "-stream_loop", "-1", "-i", str(fire_video),
        "-filter_complex", graph, "-map", "[outv]", "-t", str(DURATION), "-frames:v", str(FRAME_COUNT),
        "-r", str(FPS), "-fps_mode", "cfr", "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-an", str(output)
    ])


def main():
    api_key = os.environ.get("PIXABAY_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError(
            "PIXABAY_API_KEY is not configured in GitHub Actions secrets. "
            "Add it in repository Settings > Secrets and variables > Actions; never hard-code it."
        )

    OUT.mkdir(parents=True, exist_ok=True)
    portrait = OUT / "putin-original.png"
    cutout = OUT / "putin-cutout-transparent.png"
    red = OUT / "putin-red-tinted-transparent.png"
    subject_png = OUT / "putin-cutout-composite.png"
    output = OUT / "frameforge-vfx-russia-president-10s-prebuilt-fire.mp4"
    if not portrait.exists():
        fetch(PORTRAIT_URL, portrait)

    cutout_report = make_cutout(portrait, cutout)
    make_red_cutout(cutout, red)
    Image.fromarray(subject_canvas(cutout), "RGBA").save(subject_png, optimize=True)

    with tempfile.TemporaryDirectory(prefix="frameforge-prebuilt-vfx-") as temp_dir:
        fire_video = Path(temp_dir) / "pixabay-fire-overlay.mp4"
        fire_report = download_fire(fire_video, api_key)
        with tempfile.TemporaryDirectory(prefix="frameforge-red-frames-") as red_dir:
            red_sequence = Path(red_dir) / "red-sweep"
            red_coverage = prepare_red_sweep(red, red_sequence)
            compose(portrait, subject_png, red_sequence, fire_video, fire_report, output)

    probe = json.loads(run([
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=codec_name,width,height,r_frame_rate,nb_frames",
        "-show_entries", "format=duration,size", "-of", "json", str(output)
    ]))
    stream = probe["streams"][0]
    duration = float(probe["format"]["duration"])
    size = int(probe["format"]["size"])
    if not (
        stream["codec_name"] == "h264" and int(stream["width"]) == W and int(stream["height"]) == H
        and stream["r_frame_rate"] == "24/1" and abs(duration - DURATION) < 0.03
        and int(stream["nb_frames"]) == FRAME_COUNT
    ):
        raise RuntimeError("The MP4 failed 1280x720, 24 FPS, 240-frame, 10-second validation.")

    for second in (1, 3, 6, 9):
        run([
            "ffmpeg", "-hide_banner", "-y", "-ss", str(second), "-i", str(output),
            "-frames:v", "1", "-q:v", "2", str(OUT / ("preview-%02ds.jpg" % second))
        ])

    (OUT / "CREDITS.txt").write_text(
        "FRAMEFORGE V2 - PRE-RENDERED FIRE OVERLAY PORTRAIT TEST\n\n"
        "SUBJECT PHOTO\nVladimir Putin portrait, 23 February 2024. Source: Kremlin.ru via Wikimedia Commons.\n"
        + PORTRAIT_URL + "\nLicence: Creative Commons Attribution 4.0 International (CC BY 4.0).\n"
        "Changes: background removed; the established red grade and bottom-to-top reveal are kept on the isolated subject only.\n\n"
        "PRE-RENDERED FIRE VFX\n"
        + fire_report["title"] + "\nCreator: " + fire_report["creator"] + "\n"
        + "Source page: " + fire_report["source_page"] + "\n"
        + "Licence: Pixabay Content License. The item page and creator are recorded above.\n"
        + "Licence summary: " + LICENSE_URL + "\n"
        + "The pre-rendered clip is composited as a keyed overlay; no fire simulation or volume render is created.\n\n"
        + "CUT-OUT SOFTWARE\nrembg / BiRefNet portrait model; MIT licence.\n"
        + "https://github.com/danielgatis/rembg\nhttps://github.com/ZhengPeng7/BiRefNet\n",
        encoding="utf-8"
    )

    report = {
        "render": {
            "file": output.name, "duration_seconds": duration, "width": W, "height": H,
            "fps": stream["r_frame_rate"], "frames": int(stream["nb_frames"]),
            "codec": stream["codec_name"], "size_bytes": size,
            "size_mb": round(size / 1048576, 3), "audio": False
        },
        "subject_cutout": cutout_report,
        "fire_overlay": fire_report,
        "processing": {
            "priority_policy": "pre-rendered VFX first",
            "red_tint_target": "isolated transparent subject PNG only",
            "red_tint_reveal": "bottom-to-top",
            "red_tint_reveal_start_seconds": 0.8,
            "red_tint_reveal_duration_seconds": 2.8,
            "red_reveal_coverage_samples": red_coverage,
            "fire_layer": "pre-rendered Pixabay video with keyable background",
            "heavy_3d_rendering": False,
            "source_video_in_delivery_artifact": False,
            "audio": False
        }
    }
    (OUT / "technical-report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("PASS: %.3fs, 1280x720, 24 FPS, 240 frames, H.264, %.2f MB" % (
        duration, size / 1048576), flush=True)
    print("PASS: the existing red portrait reveal is preserved.", flush=True)
    print("PASS: one pre-rendered Pixabay VFX clip; no Blender/VDB render.", flush=True)


if __name__ == "__main__":
    main()
