#!/usr/bin/env python3
"""Fetch one known, licensed Pixabay fire-film-burn overlay as a fallback to Mixkit.

FrameForge test revision: single-file fallback smoke test.
"""
from __future__ import annotations

import json
import os
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

PIXABAY_API = "https://pixabay.com/api/videos/"
PIXABAY_LICENSE = "https://pixabay.com/service/license-summary/"
# Verified Pixabay item: "Fire, burn, flame", described on its page as a film-burn overlay
# on a black background. The page identifies the creator and Pixabay Content License.
PIXABAY_ITEM_ID = "248468"
PIXABAY_PAGE = "https://pixabay.com/videos/fire-burn-flame-hot-burning-248468/"
CACHE_TTL_SECONDS = 24 * 60 * 60
MAX_DOWNLOAD_BYTES = 150 * 1024 * 1024


def _read_json(url: str) -> tuple[dict, object]:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "FrameForge/2.1 (https://github.com/FRFR-FR/frameforge)",
            "Accept": "application/json",
            "Referer": "https://pixabay.com/",
        },
    )
    with urllib.request.urlopen(req, timeout=60) as response:
        return json.loads(response.read().decode("utf-8")), response.headers


def _load_item(api_key: str, cache_dir: Path) -> dict:
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_file = cache_dir / ("pixabay-video-" + PIXABAY_ITEM_ID + ".json")
    if cache_file.is_file():
        try:
            cached = json.loads(cache_file.read_text(encoding="utf-8"))
            age = time.time() - float(cached["cached_at"])
            if 0 <= age < CACHE_TTL_SECONDS and isinstance(cached.get("item"), dict):
                print("Using cached Pixabay fire-overlay metadata; no additional API request.", flush=True)
                return cached["item"]
        except (OSError, ValueError, KeyError, TypeError):
            pass

    query = urllib.parse.urlencode({
        "key": api_key,
        "id": PIXABAY_ITEM_ID,
        "per_page": "3",
        "safesearch": "true",
    })
    url = PIXABAY_API + "?" + query
    try:
        payload, _headers = _read_json(url)
    except urllib.error.HTTPError as exc:
        detail = exc.read(800).decode("utf-8", errors="replace")
        if exc.code == 429:
            raise RuntimeError(
                "Pixabay API returned HTTP 429 (rate limit). No repeated search was sent. "
                "Wait for the provider's rate-limit window to reset, then retry."
            ) from None
        raise RuntimeError("Pixabay API returned HTTP %d: %s" % (exc.code, detail)) from None
    except (urllib.error.URLError, TimeoutError) as exc:
        raise RuntimeError("Could not reach the Pixabay video API: %s" % exc) from None

    hits = payload.get("hits") if isinstance(payload, dict) else None
    if not isinstance(hits, list):
        raise RuntimeError("Pixabay API response did not contain a video hits list.")
    item = next((hit for hit in hits if str(hit.get("id")) == PIXABAY_ITEM_ID), None)
    if not isinstance(item, dict):
        raise RuntimeError("The verified Pixabay fire-overlay item was not returned by the API.")
    if not str(item.get("pageURL") or "").startswith("https://pixabay.com/videos/"):
        raise RuntimeError("Pixabay returned an unexpected source page for the selected item.")
    cache_file.write_text(
        json.dumps({"cached_at": time.time(), "item": item}, indent=2),
        encoding="utf-8",
    )
    return item


def _download(url: str, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "FrameForge-Pixabay-Asset-Download/1.0",
            "Accept": "video/mp4,*/*",
            "Referer": PIXABAY_PAGE,
        },
    )
    total = 0
    try:
        with urllib.request.urlopen(req, timeout=180) as response, destination.open("wb") as target:
            length = response.headers.get("Content-Length")
            if length and int(length) > MAX_DOWNLOAD_BYTES:
                raise RuntimeError("Pixabay video exceeds the 150 MB fallback download cap.")
            while True:
                block = response.read(1024 * 1024)
                if not block:
                    break
                total += len(block)
                if total > MAX_DOWNLOAD_BYTES:
                    raise RuntimeError("Pixabay video exceeded the 150 MB fallback download cap.")
                target.write(block)
    except urllib.error.HTTPError as exc:
        destination.unlink(missing_ok=True)
        raise RuntimeError("Pixabay video CDN returned HTTP %d." % exc.code) from None
    if total < 100_000:
        destination.unlink(missing_ok=True)
        raise RuntimeError("Pixabay video download is missing or unexpectedly small.")


def _probe(path: Path) -> dict:
    proc = subprocess.run(
        [
            "ffprobe", "-v", "error", "-select_streams", "v:0",
            "-show_entries", "stream=width,height,r_frame_rate,codec_name",
            "-show_entries", "format=duration,size", "-of", "json", str(path),
        ],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    if proc.returncode:
        raise RuntimeError("Downloaded Pixabay file is not a readable video: " + proc.stdout[-1000:])
    payload = json.loads(proc.stdout)
    stream = payload["streams"][0]
    duration = float(payload["format"]["duration"])
    width, height = int(stream["width"]), int(stream["height"])
    if width < 960 or height < 540 or duration < 3:
        raise RuntimeError("Selected Pixabay clip is too small or too short for the 720p test.")
    return {
        "duration_seconds": duration,
        "width": width,
        "height": height,
        "fps": str(stream["r_frame_rate"]),
        "codec": str(stream["codec_name"]),
        "size_bytes": int(payload["format"]["size"]),
    }


def search_and_download_fire(api_key: str, destination: Path, cache_dir: Path | None = None) -> dict:
    """Use one item-ID lookup, cache metadata for 24h, then download one 1080p overlay."""
    if not api_key:
        raise RuntimeError(
            "PIXABAY_API_KEY is not configured; add it under repository Actions secrets."
        )
    cache = cache_dir or Path(os.environ.get("PIXABAY_CACHE_DIR", ".cache/pixabay-vfx"))
    item = _load_item(api_key, cache)

    variants = item.get("videos") or {}
    selected = variants.get("medium") or variants.get("large") or variants.get("small")
    if not isinstance(selected, dict) or not str(selected.get("url") or "").startswith("https://"):
        raise RuntimeError("Pixabay item did not provide a usable direct MP4 rendition.")
    if int(selected.get("width") or 0) < 960 or int(selected.get("height") or 0) < 540:
        raise RuntimeError("Pixabay item has no suitable 720p-or-better rendition.")

    _download(selected["url"], destination)
    technical = _probe(destination)
    creator = str(item.get("user") or "Pixabay contributor")
    creator_id = str(item.get("user_id") or "")
    creator_url = (
        "https://pixabay.com/users/%s-%s/" % (urllib.parse.quote(creator), creator_id)
        if creator_id else ""
    )
    return {
        "provider": "Pixabay",
        "item_id": PIXABAY_ITEM_ID,
        "title": "Fire, burn, flame — film-burn overlay",
        "description": "Pixabay item page describes this as a film-burn overlay on a black background.",
        "creator": creator,
        "creator_url": creator_url,
        "source_page": str(item.get("pageURL") or PIXABAY_PAGE),
        "license": "Free for use under the Pixabay Content License",
        "license_url": PIXABAY_LICENSE,
        "license_checked": "Pixabay item page and Content License summary",
        "selected_quality": "medium",
        "duration_seconds": technical["duration_seconds"],
        "width": technical["width"],
        "height": technical["height"],
        "fps": technical["fps"],
        "codec": technical["codec"],
        "size_bytes": technical["size_bytes"],
        "size_mb": round(technical["size_bytes"] / 1048576, 3),
        "key_background": "black",
        "key_color": "0x000000",
        "source_video_in_delivery_artifact": False,
    }
