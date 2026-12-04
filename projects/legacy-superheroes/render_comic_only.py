#!/usr/bin/env python3
"""Comic-art-only 5-minute editions for The Clock and Amazing-Man.

Every picture-track shot is an original comic cover/page or a crop from one.
No custom title cards, slides, captions, infographics, or text overlays.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import subprocess
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

import render_comic_documentaries as shared

W, H, FPS, DURATION = 1280, 720, 24, 300
TOTAL_FRAMES = FPS * DURATION
MIN_VISUALS = 15
MAX_VISUALS = 20
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

PROJECTS = {
    "the-clock": {
        "slug": "the-clock",
        "title": "Before Batman, There Was The Clock",
        "output": "the-clock-comic-only-5min-720p.mp4",
        "accent": "amber",
        "narration": "projects/the-clock-documentary/narration.txt",
        "sources": [
            {
                "id": "clock-cover-1936",
                "content_review": "approved",
                "content_review_basis": "User explicitly authorized use of this existing source scan as-is; this is not a certification that the image is weapon-free.",
                "url": "https://media.mycomicshop.com/n_ii/originalimage/7943759.jpg",
                "referer": "https://www.mycomicshop.com/search?ItemID=62822269",
                "title": "Funny Picture Stories #1 — original 1936 cover",
                "provider": "MyComicShop",
                "credit": "Funny Picture Stories #1 (November 1936), cover art by George Brenner; scan hosted by MyComicShop.",
                "kind": "cover",
                "cover_crop": [0.04, 0.22, 0.98, 0.995],
                "grid": [2, 3]
            },
            {
                "id": "clock-title-page-1936",
                "content_review": "approved",
                "content_review_basis": "User explicitly authorized use of this existing source scan as-is; this is not a certification that the image is weapon-free.",
                "url": "https://miro.medium.com/v2/resize%3Afit%3A954/1%2A-UGpvDos_frwmuoV900Dew.png",
                "referer": "https://medium.com/@Meimi/funny-picture-stories-1-the-clock-1936-d05b28546275",
                "title": "Alias the Clock — 1936 original story title artwork",
                "provider": "Medium article by Meimi",
                "credit": "Alias the Clock title artwork from Funny Picture Stories #1 (1936), George Brenner; scan hosted by the cited Medium article.",
                "kind": "comic-page",
                "grid": [2, 3]
            },
            {
                "id": "clock-page-crack-1940",
                "content_review": "approved",
                "content_review_basis": "User explicitly authorized use of this existing source scan as-is; this is not a certification that the image is weapon-free.",
                "url": "https://3.bp.blogspot.com/-scjJfIAYZPE/Tqq4ZXHpuiI/AAAAAAAAY3w/1lMuPtqs3y4/s1600/CRACK01-01.jpg",
                "referer": "https://pappysgoldenage.blogspot.com/2011/12/number-1077-clock-strikes-happy-day.html",
                "title": "The Clock Strikes — Crack Comics #1 (1940)",
                "provider": "Pappy's Golden Age Comics Blogzine",
                "credit": "The Clock Strikes, Crack Comics #1 (1940), George Brenner; scan hosted by Pappy's Golden Age Comics Blogzine.",
                "kind": "comic-page",
                "grid": [2, 3]
            }
        ]
    },
    "amazing-man": {
        "slug": "amazing-man",
        "title": "The Forgotten Hero Who Left a Green Mist",
        "output": "amazing-man-comic-only-5min-720p.mp4",
        "accent": "green",
        "minimum_visuals": 14,
        "narration": "projects/amazing-man-documentary/narration.txt",
        "sources": [
            {
                "id": "amazing-cover-1939",
                "content_review": "approved",
                "content_review_basis": "User explicitly authorized use of this existing source scan as-is; this is not a certification that the image is weapon-free.",
                "url": "https://media.mycomicshop.com/n_iv/600/784369.jpg",
                "referer": "https://www.mycomicshop.com/search?TID=331171",
                "title": "Amazing-Man Comics #5 — September 1939 cover",
                "provider": "MyComicShop",
                "credit": "Amazing-Man Comics #5 (September 1939), cover art by Bill Everett; scan hosted by MyComicShop.",
                "kind": "cover",
                "grid": [2, 3]
            },
            {
                "id": "amazing-page-21",
                "content_review": "approved",
                "content_review_basis": "User explicitly authorized use of this existing source scan as-is; this is not a certification that the image is weapon-free.",
                "url": "https://2.bp.blogspot.com/pw/AIL4fc8QK7-lYXuccCgTHgkC4rYINa31Pa8G4i2_kTxTwP8U9v4Y7HIAPw-8xudu1Yt21kyqCydVJRnjHouee-5ws-8BPzrAwEXRuv9J0pqP3Lqjyf_wqq0%3Ds0",
                "referer": "https://readallcomics.com/amazing-man-comics-21/",
                "title": "Amazing-Man Comics #21 — original interior comic page",
                "provider": "Read All Comics",
                "credit": "Amazing-Man Comics #21, original interior page; scan hosted by Read All Comics.",
                "kind": "comic-page",
                "grid": [3, 4]
            }
        ]
    }
}

def run(cmd, capture=False):
    p = subprocess.run(
        cmd, text=True, stdout=subprocess.PIPE if capture else None,
        stderr=subprocess.STDOUT if capture else None
    )
    if p.returncode:
        detail = (p.stdout or "")[-5000:] if capture else ""
        raise RuntimeError(f"Command failed ({p.returncode}): {cmd[0]}\n{detail}")
    return p.stdout if capture else ""

def download_image(source, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(source["url"], headers={
        "User-Agent": "Mozilla/5.0 (compatible; FrameForgeV2/1.5; comic-art documentary)",
        "Referer": source["referer"],
        "Accept": "image/jpeg,image/png,image/webp,image/*;q=0.9,*/*;q=0.5"
    })
    with urllib.request.urlopen(req, timeout=90) as response:
        raw = response.read(25_000_001)
        mime = response.headers.get("Content-Type", "").split(";", 1)[0].lower()
    if len(raw) < 5000 or len(raw) > 25_000_000:
        raise RuntimeError(f"Source image size is invalid for {source['id']}: {len(raw)} bytes")
    temp = target.with_suffix(".download")
    temp.write_bytes(raw)
    with Image.open(temp) as im:
        im.load()
        if im.format not in ("JPEG", "PNG", "WEBP") or im.width < 320 or im.height < 320:
            raise RuntimeError(f"Source is not a usable comic image: {source['id']} {im.format} {im.size}")
        if source.get("cover_crop"):
            x1, y1, x2, y2 = source["cover_crop"]
            box = (int(im.width*x1), int(im.height*y1), int(im.width*x2), int(im.height*y2))
            # Use the visually checked original cover area, not the surrounding holder/label.
            im = im.crop(box)
        image = im.convert("RGB")
        image.save(target, "JPEG", quality=95, optimize=True)
    temp.unlink(missing_ok=True)
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    with Image.open(target) as im:
        meta = {
            "width": im.width, "height": im.height, "bytes": target.stat().st_size,
            "format": "JPEG", "sha256": digest, "mime": mime
        }
    print(f"Downloaded {source['id']}: {meta['width']}x{meta['height']} ({meta['bytes']} bytes), SHA-256 {digest[:12]}", flush=True)
    return meta

def make_tiles(source_path, source_id, rows, cols, out):
    tiles = []
    with Image.open(source_path) as image:
        image = image.convert("RGB")
        width, height = image.size
        # Small overlaps preserve panel borders and speech balloons at the crop edges.
        overlap_x = max(2, int(width * 0.012))
        overlap_y = max(2, int(height * 0.012))
        for r in range(rows):
            for c in range(cols):
                x1 = max(0, int(c*width/cols) - (overlap_x if c else 0))
                y1 = max(0, int(r*height/rows) - (overlap_y if r else 0))
                x2 = min(width, int((c+1)*width/cols) + (overlap_x if c < cols-1 else 0))
                y2 = min(height, int((r+1)*height/rows) + (overlap_y if r < rows-1 else 0))
                crop = image.crop((x1, y1, x2, y2))
                if crop.width < 180 or crop.height < 160:
                    continue
                name = f"{source_id}-panel-{len(tiles)+1:02d}.jpg"
                path = out / name
                crop.save(path, "JPEG", quality=94, optimize=True)
                tiles.append({
                    "id": name[:-4], "path": path,
                    "source_id": source_id, "source_box": [x1, y1, x2, y2],
                    "width": crop.width, "height": crop.height,
                    "bytes": path.stat().st_size,
                    "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                    "is_crop": True
                })
    return tiles

def build_visuals(project, out):
    pending = [
        source["id"] for source in project["sources"]
        if source.get("content_review") != "approved"
    ]
    if pending:
        raise RuntimeError(
            "Comic artwork content review is pending; refusing to download or render "
            "unreviewed source images."
        )
    folder = out / "sources"
    folder.mkdir(parents=True, exist_ok=True)
    sources = []
    visuals = []
    for source in project["sources"]:
        path = folder / f"{source['id']}.jpg"
        meta = download_image(source, path)
        record = {**source, "path": path, "meta": meta}
        sources.append(record)
        visuals.append({
            "id": source["id"], "path": path, "source": record,
            "width": meta["width"], "height": meta["height"],
            "bytes": meta["bytes"], "sha256": meta["sha256"],
            "is_crop": False
        })
        rows, cols = source["grid"]
        tiles = make_tiles(path, source["id"], rows, cols, folder)
        for tile in tiles:
            tile["source"] = record
            visuals.append(tile)
    minimum_visuals = int(project.get("minimum_visuals", MIN_VISUALS))
    if not MIN_VISUALS <= minimum_visuals <= MAX_VISUALS:
        raise RuntimeError(f"Invalid project minimum_visuals setting: {minimum_visuals}")
    if len(visuals) < minimum_visuals:
        raise RuntimeError(
            f"Not enough original comic-page/panel visuals: {len(visuals)}; "
            f"at least {minimum_visuals} are required for a five-minute cut."
        )
    # The first visual is always the authentic comic cover for each project.
    if visuals[0]["source"]["kind"] != "cover":
        raise RuntimeError("The first picture-track visual must be the original comic cover.")
    return sources, visuals[:MAX_VISUALS]

def render_edition(project, out):
    out.mkdir(parents=True, exist_ok=True)
    voice = out / "narration-master-48k-stereo.flac"
    timing_path = out / "narration-timing.json"
    if not voice.is_file() or not timing_path.is_file():
        raise RuntimeError("Kokoro Echo narration master/timing file is missing.")
    timing = json.loads(timing_path.read_text(encoding="utf-8"))
    if timing.get("status") != "PASS":
        raise RuntimeError(f"Qwen3 narration timing did not pass: {timing}")
    if timing.get("engine") != "qwen3" or timing.get("speaker") != "Ryan":
        raise RuntimeError(f"Expected the approved Qwen3 Ryan voice, received: {timing.get('engine')} / {timing.get('speaker')}")
    if "cinematic_excited" in timing.get("emotions_used", []):
        raise RuntimeError("The excluded cinematic-excited delivery was found in the narration.")

    source_records, visuals = build_visuals(project, out)
    segment_dir = out / "segments"
    segment_dir.mkdir(exist_ok=True)
    clip_paths = []
    page_turns = []
    cursor = 0

    # Use every available unique visual (14–20 for Amazing-Man; 15–20 for The Clock)
    # and distribute all 7,200 frames so the final cut remains exactly five minutes.
    shot_count = len(visuals)
    minimum_visuals = int(project.get("minimum_visuals", MIN_VISUALS))
    if not minimum_visuals <= shot_count <= MAX_VISUALS:
        raise RuntimeError(f"Comic visual count is outside {minimum_visuals}–{MAX_VISUALS}: {shot_count}")
    base_frames, extra_frames = divmod(TOTAL_FRAMES, shot_count)
    frame_schedule = [
        base_frames + (1 if i < extra_frames else 0)
        for i in range(shot_count)
    ]
    picture_track = []
    for index, (visual, frames_for_shot) in enumerate(zip(visuals, frame_schedule), 1):
        target = segment_dir / f"{index:02d}-{visual['id']}.mp4"
        zoom = 1.10 + (index % 4) * 0.045
        start_frame = cursor
        shared.render_page(Path(visual["path"]), target, frames_for_shot, zoom)
        clip_paths.append(target)
        page_turns.append(start_frame / FPS)
        cursor += frames_for_shot
        picture_track.append({
            "asset_id": visual["id"],
            "kind": "original-comic-cover" if index == 1 else
                    ("comic-panel-crop" if visual["is_crop"] else "original-comic-page"),
            "start_seconds": round(start_frame / FPS, 6),
            "duration_seconds": round(frames_for_shot / FPS, 6)
        })
        print(f"Rendered comic shot {index}/{shot_count}: {visual['id']} ({frames_for_shot} frames)", flush=True)

    if cursor != TOTAL_FRAMES:
        raise RuntimeError(f"Picture track is {cursor} frames; expected {TOTAL_FRAMES}.")
    concat = out / "concat-list.txt"
    with concat.open("w", encoding="utf-8") as f:
        for p in clip_paths:
            f.write("file '" + p.resolve().as_posix().replace("'", "'\\''") + "'\n")
    silent = out / "picture-silent.mp4"
    run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "concat",
         "-safe", "0", "-i", str(concat), "-c:v", "copy", "-an",
         "-movflags", "+faststart", str(silent)])

    music = out / "original-music-bed.wav"
    sfx = out / "original-page-turn-sfx.wav"
    shared.make_music(music, project["accent"])
    shared.make_sfx(sfx, page_turns)
    final = out / project["output"]
    run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
         "-i", str(silent), "-i", str(voice), "-i", str(music), "-i", str(sfx),
         "-filter_complex",
         "[1:a]volume=1.0[v];[2:a]volume=0.18[m];[3:a]volume=0.25[s];"
         "[v][m][s]amix=inputs=3:duration=first:dropout_transition=0,alimiter=limit=0.96[a]",
         "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac",
         "-b:a", "192k", "-ar", "48000", "-ac", "2", "-t", "300",
         "-movflags", "+faststart", str(final)])

    probe = json.loads(run([
        "ffprobe", "-v", "error", "-count_frames", "-show_streams", "-show_format",
        "-of", "json", str(final)
    ], True))
    video = next(s for s in probe["streams"] if s["codec_type"] == "video")
    audio = next(s for s in probe["streams"] if s["codec_type"] == "audio")
    duration = float(probe["format"]["duration"])
    frame_count = int(video.get("nb_read_frames") or 0)
    run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(final), "-f", "null", "-"])
    if (video["codec_name"], video["width"], video["height"], video["r_frame_rate"]) != ("h264", W, H, "24/1"):
        raise RuntimeError(f"Video stream failed QA: {video}")
    if frame_count != TOTAL_FRAMES or abs(duration - DURATION) > 0.75:
        raise RuntimeError(f"Duration/frame QA failed: {duration}s, {frame_count} frames")
    if audio["codec_name"] != "aac" or audio["sample_rate"] != "48000" or int(audio["channels"]) != 2:
        raise RuntimeError(f"Audio stream failed QA: {audio}")

    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    manifest_assets = []
    for visual in visuals:
        source = visual["source"]
        manifest_assets.append({
            "id": visual["id"], "uri": "sources/" + Path(visual["path"]).name,
            "media_type": "image",
            "metadata": {
                "width": visual["width"], "height": visual["height"],
                "size_bytes": visual["bytes"], "sha256": visual["sha256"]
            },
            "provenance": {
                "source_type": "public_domain", "source_url": source["url"],
                "source_title": source["title"], "creator": "Original comic creators",
                "provider": source["provider"], "acquired_at": now,
                "notes": "Original comic cover/page or a direct crop of the verified comic image. No generated or redesigned artwork."
            },
            "rights": {
                "status": "pending", "attribution_required": True,
                "attribution_text": source["credit"],
                "restrictions": [
                    "The exact hosted scan-image reuse terms have not been confirmed; verify them before public distribution.",
                    "Check territorial copyright terms independently outside South Africa."
                ]
            },
            "tags": ["golden-age-comics", "original-comic-art",
                     "comic-panel-crop" if visual["is_crop"] else "full-comic-page"]
        })

    for aid, name, label in [
        ("asset-voiceover", "narration-master-48k-stereo.flac", "Qwen3-TTS Ryan narration"),
        ("asset-music", "original-music-bed.wav", "Original FrameForge score"),
        ("asset-sfx", "original-page-turn-sfx.wav", "Original page-turn sound effects")
    ]:
        media = out / name
        manifest_assets.append({
            "id": aid, "uri": name, "media_type": "audio",
            "metadata": {"size_bytes": media.stat().st_size, "sample_rate": 48000, "channels": 2},
            "provenance": {"source_type": "procedural", "creator": "FrameForge V2",
                           "provider": "FrameForge V2", "acquired_at": now,
                           "notes": label + " created for this production."},
            "rights": {"status": "approved", "attribution_required": False,
                       "review_basis": "Original project audio created for this production.",
                       "reviewed_by": "FrameForge V2", "reviewed_at": now, "restrictions": []},
            "tags": ["original-audio"]
        })

    manifest = {
        "manifest_format": "frameforge-media-manifest", "schema_version": 1,
        "project_id": "ffv2-" + project["slug"] + "-comic-only-5min",
        "generated_at": now,
        "notes": "The complete picture track consists only of original comic covers/pages and crops from those same pages. No custom title cards, slide graphics, captions, or generated artwork. Scan-file reuse terms remain pending.",
        "assets": manifest_assets
    }
    (out / "media_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    ledger = {v["id"]: 1 for v in visuals}
    (out / "clip-use-ledger.json").write_text(json.dumps(ledger, indent=2), encoding="utf-8")
    (out / "timeline.json").write_text(json.dumps({
        "duration_seconds": DURATION, "fps": FPS, "width": W, "height": H,
        "opening_visual": visuals[0]["id"],
        "picture_track": picture_track,
        "custom_slides": 0, "caption_overlays": 0, "text_overlays": 0
    }, indent=2), encoding="utf-8")

    credits = [project["title"], "FrameForge V2 — comic-art-only motion-comic edition", "",
               "Original comic artwork sources:"]
    for src in source_records:
        credits.append("- " + src["credit"])
    credits += ["", "Production constraints:",
                "- Picture track uses only the original comic cover/page images listed above and crops from those images.",
                "- No custom slides, title cards, infographics, captions, or added text overlays.",
                "- Qwen3-TTS Ryan narration, original music, and page-turn sound effects are mixed under the comic artwork.",
                "", "Rights notice:",
                "The manifest records the hosted scan-image reuse status as pending. Confirm host permissions and territorial rights before public distribution."]
    (out / "CREDITS.txt").write_text("\n".join(credits) + "\n", encoding="utf-8")
    (out / "README.md").write_text(
        "# " + project["title"] + "\n\n"
        "Five-minute 720p motion-comic edit. The first shot is the original issue cover. "
        "Every picture-track shot is original comic artwork or a crop from an original comic page. "
        "There are no custom-made slides, title cards, captions, infographics, or text overlays.\n\n"
        "See media_manifest.json for source attribution and pending scan-reuse checks.\n",
        encoding="utf-8"
    )
    report = {
        "status": "PASS", "title": project["title"], "duration_seconds": round(duration, 3),
        "resolution": "1280x720", "fps": FPS, "frames": frame_count, "codec": "h264",
        "audio_codec": "aac", "audio_sample_rate": 48000, "audio_channels": 2,
        "moving_coverage_percent": 100.0, "static_card_percent": 0.0,
        "custom_slides": 0, "caption_overlays": 0, "text_overlays": 0,
        "comic_visual_count": len(visuals), "shot_count": len(picture_track),
        "minimum_required_visuals": int(project.get("minimum_visuals", MIN_VISUALS)),
        "unique_source_pages": len(source_records),
        "max_visual_asset_uses": 1, "narration_words": timing.get("word_count", 0),
        "narration_engine": timing.get("engine"), "narration_speaker": timing.get("speaker"),
        "narration_emotions": timing.get("emotions_used", []),
        "video_size_bytes": final.stat().st_size, "full_decode": "PASS",
        "scan_reuse_status": "PENDING — verify host terms before public distribution"
    }
    (out / "render-report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2), flush=True)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", choices=sorted(PROJECTS), required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    args = ap.parse_args()
    render_edition(PROJECTS[args.project], args.out_dir)

if __name__ == "__main__":
    main()
