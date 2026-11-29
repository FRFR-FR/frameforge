#!/usr/bin/env python3
"""Run the Mixkit Scraper Apify Actor and download one licensed pre-rendered VFX clip.

The Actor is pay-per-item. This client uses:
- input.maxItems <= 10
- an Apify API maxTotalChargeUsd query cap of USD 0.02
- a 24-hour metadata cache to avoid repeated paid searches
- the Actor's own returned direct file URLs (no scraping or access-control bypass)
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

ACTOR_ID = "hipersoft~mixkit-scraper"
ACTOR_PAGE = "https://apify.com/hipersoft/mixkit-scraper"
ACTOR_MARKDOWN = "https://apify.com/hipersoft/mixkit-scraper.md"
APIFY_API = "https://api.apify.com/v2"
MIXKIT_LICENSE_PAGE = "https://mixkit.co/license/"
MAX_ITEMS_HARD_LIMIT = 10
MAX_TOTAL_CHARGE_USD = 0.02
CACHE_TTL_SECONDS = 24 * 60 * 60
MIN_RESOLUTION_WIDTH = 960
MIN_RESOLUTION_HEIGHT = 540


def _request_json(url: str, token: str, payload: dict | None = None, timeout: int = 60) -> Any:
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {
        "Authorization": "Bearer " + token,
        "Accept": "application/json",
        "User-Agent": "FrameForge-Mixkit-Apify/1.0",
    }
    if body is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=body, headers=headers, method="GET" if body is None else "POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            raw = response.read()
    except urllib.error.HTTPError as exc:
        # Do not print request headers or the API token.
        detail = exc.read(1200).decode("utf-8", errors="replace")
        raise RuntimeError(
            "Apify API returned HTTP %d for %s: %s" % (exc.code, urllib.parse.urlsplit(url).path, detail)
        ) from None
    except urllib.error.URLError as exc:
        raise RuntimeError("Apify API connection failed: %s" % exc.reason) from None
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise RuntimeError("Apify API returned a non-JSON response for %s." % urllib.parse.urlsplit(url).path) from None


def _extract_data(response: Any) -> dict:
    if not isinstance(response, dict):
        raise RuntimeError("Apify returned an unexpected response structure.")
    data = response.get("data", response)
    if not isinstance(data, dict):
        raise RuntimeError("Apify response is missing its data object.")
    return data


def _flatten_dataset_items(payload: Any) -> list[dict]:
    if isinstance(payload, list):
        raw_items = payload
    elif isinstance(payload, dict):
        raw_items = payload.get("items") or payload.get("results") or []
    else:
        raw_items = []

    items: list[dict] = []
    for value in raw_items:
        if isinstance(value, dict):
            nested = value.get("results")
            if isinstance(nested, str):
                try:
                    nested = json.loads(nested)
                except json.JSONDecodeError:
                    nested = None
            if isinstance(nested, list):
                items.extend(x for x in nested if isinstance(x, dict))
            elif isinstance(nested, dict):
                items.append(nested)
            else:
                items.append(value)
        elif isinstance(value, str):
            try:
                parsed = json.loads(value)
            except json.JSONDecodeError:
                continue
            if isinstance(parsed, dict):
                items.append(parsed)
            elif isinstance(parsed, list):
                items.extend(x for x in parsed if isinstance(x, dict))
    return items


def _run_actor(
    token: str,
    search_queries: list[str],
    max_items: int,
    orientation: str,
    min_duration: int,
    max_duration: int,
) -> list[dict]:
    """Start one actor run with both input item limit and API-side billing cap."""
    capped_items = max(1, min(int(max_items), MAX_ITEMS_HARD_LIMIT))
    if orientation not in {"any", "horizontal", "vertical"}:
        raise ValueError("orientation must be any, horizontal or vertical")
    clean_queries = [str(q).strip() for q in search_queries if str(q).strip()]
    if not clean_queries:
        raise ValueError("At least one Mixkit search query is required.")

    actor_input = {
        "searchQueries": clean_queries,
        "types": ["video"],
        "orientation": orientation,
        "minDuration": max(1, int(min_duration)),
        "maxDuration": max(1, int(max_duration)),
        "maxItems": capped_items,
        "proxyConfiguration": {"useApifyProxy": False},
    }
    encoded_cap = urllib.parse.urlencode({"maxTotalChargeUsd": "%.2f" % MAX_TOTAL_CHARGE_USD})
    run_url = "%s/actors/%s/runs?%s" % (APIFY_API, ACTOR_ID, encoded_cap)
    print(
        "Starting Apify Actor %s with maxItems=%d and maxTotalChargeUsd=%.2f."
        % (ACTOR_ID, capped_items, MAX_TOTAL_CHARGE_USD),
        flush=True,
    )
    started = _extract_data(_request_json(run_url, token, actor_input, timeout=90))
    run_id = started.get("id")
    dataset_id = started.get("defaultDatasetId")
    if not run_id:
        raise RuntimeError("Apify accepted no usable Actor run ID.")
    print("Apify Actor run created; polling its status.", flush=True)

    deadline = time.monotonic() + 300
    status = str(started.get("status") or "")
    run_data = started
    while status not in {"SUCCEEDED", "FAILED", "TIMED-OUT", "ABORTED"}:
        if time.monotonic() >= deadline:
            raise RuntimeError("Apify Actor did not finish within five minutes; run ID: %s" % run_id)
        time.sleep(5)
        run_data = _extract_data(
            _request_json("%s/actor-runs/%s" % (APIFY_API, urllib.parse.quote(str(run_id))), token)
        )
        status = str(run_data.get("status") or "")
        dataset_id = dataset_id or run_data.get("defaultDatasetId")
    if status != "SUCCEEDED":
        raise RuntimeError(
            "Mixkit Scraper ended with status %s: %s"
            % (status, run_data.get("statusMessage") or "No status message supplied")
        )
    if not dataset_id:
        dataset_id = run_data.get("defaultDatasetId")
    if not dataset_id:
        raise RuntimeError("Mixkit Scraper succeeded but did not provide a default dataset ID.")

    items_url = "%s/datasets/%s/items?%s" % (
        APIFY_API,
        urllib.parse.quote(str(dataset_id)),
        urllib.parse.urlencode({"format": "json", "clean": "true", "limit": str(capped_items)}),
    )
    payload = _request_json(items_url, token, timeout=90)
    items = _flatten_dataset_items(payload)
    if not items:
        raise RuntimeError("Mixkit Scraper succeeded but its dataset contained no usable items.")
    print("Apify returned %d dataset item(s)." % len(items), flush=True)
    return items


def _cached_search(
    token: str,
    queries: list[str],
    max_items: int,
    orientation: str,
    min_duration: int,
    max_duration: int,
    cache_dir: Path,
) -> list[dict]:
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_key_data = {
        "actor": ACTOR_ID,
        "queries": [q.strip().lower() for q in queries if q.strip()],
        "max_items": max(1, min(int(max_items), MAX_ITEMS_HARD_LIMIT)),
        "orientation": orientation,
        "min_duration": min_duration,
        "max_duration": max_duration,
    }
    digest = hashlib.sha256(json.dumps(cache_key_data, sort_keys=True).encode("utf-8")).hexdigest()
    cache_file = cache_dir / ("mixkit-" + digest + ".json")
    if cache_file.is_file():
        try:
            cached = json.loads(cache_file.read_text(encoding="utf-8"))
            age = time.time() - float(cached["cached_at_epoch"])
            if 0 <= age < CACHE_TTL_SECONDS and isinstance(cached.get("items"), list):
                print("Using cached Mixkit search results; no paid Actor run needed.", flush=True)
                return _flatten_dataset_items(cached["items"])
        except (ValueError, KeyError, OSError, TypeError):
            pass

    items = _run_actor(token, queries, max_items, orientation, min_duration, max_duration)
    cache_file.write_text(
        json.dumps({"cached_at_epoch": time.time(), "input": cache_key_data, "items": items}, indent=2),
        encoding="utf-8",
    )
    return items


def _license_is_free_for_video(item: dict) -> bool:
    license_name = str(item.get("license") or "").strip().lower()
    if "restricted" in license_name or "personal use only" in license_name:
        return False
    return "free" in license_name and "licen" in license_name


def _candidate_score(item: dict, query_terms: list[str], orientation: str) -> int:
    title = str(item.get("title") or "")
    desc = str(item.get("description") or "")
    tags = item.get("tags") or []
    categories = item.get("categories") or []
    if isinstance(tags, str):
        tags = [x.strip() for x in tags.split(",")]
    if isinstance(categories, str):
        categories = [x.strip() for x in categories.split(",")]
    haystack = " ".join([title, desc, " ".join(map(str, tags)), " ".join(map(str, categories))]).lower()
    if not _license_is_free_for_video(item):
        return -10_000
    page_url = str(item.get("url") or "")
    if not page_url.startswith("https://mixkit.co/free-stock-video/"):
        return -10_000
    duration = int(item.get("durationSec") or 0)
    if not 3 <= duration <= 90:
        return -10_000
    aspect = str(item.get("orientation") or "").lower()
    if orientation in {"horizontal", "vertical"} and aspect and aspect != orientation:
        return -10_000
    if not any(term in haystack for term in ("fire", "flame", "explosion", "inferno")):
        return -10_000
    if not any(term in haystack for term in ("overlay", "black background", "green screen", "greenscreen", "chroma key", "on black")):
        return -10_000

    score = 0
    if "overlay" in haystack:
        score += 8
    if "black background" in haystack or "on black" in haystack:
        score += 7
    if "green screen" in haystack or "greenscreen" in haystack or "chroma key" in haystack:
        score += 6
    if "explosion" in haystack:
        score += 5
    if "flame" in haystack or "fire" in haystack:
        score += 4
    for term in query_terms:
        if term.lower() in haystack:
            score += 2
    score += min(4, int(item.get("downloads30Days") or 0) // 500)
    score += min(3, int(item.get("downloadsAllTime") or 0) // 5000)
    return score


def _download_link(item: dict) -> tuple[str, str]:
    # 720p is sufficient for this 720p render and keeps file sizes lower.
    variants = [
        ("720p", item.get("video720Url")),
        ("1080p", item.get("video1080Url")),
        ("4K", item.get("video2160Url")),
        ("360p", item.get("video360Url")),
    ]
    for label, url in variants:
        if isinstance(url, str) and url.startswith("https://"):
            return label, url
    raise RuntimeError("Selected Mixkit item has no direct video file link.")


def _download_video(url: str, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "FrameForge-Mixkit-Asset-Download/1.0", "Accept": "video/mp4,*/*"},
    )
    try:
        with urllib.request.urlopen(req, timeout=180) as response, destination.open("wb") as target:
            while True:
                block = response.read(1024 * 1024)
                if not block:
                    break
                target.write(block)
    except urllib.error.HTTPError as exc:
        raise RuntimeError(
            "The Actor-provided Mixkit file link returned HTTP %d. No access-control workaround will be attempted."
            % exc.code
        ) from None
    if not destination.is_file() or destination.stat().st_size < 100_000:
        raise RuntimeError("Mixkit video download is missing or unexpectedly small.")


def _probe_video(path: Path) -> dict:
    proc = subprocess.run(
        [
            "ffprobe", "-v", "error", "-select_streams", "v:0",
            "-show_entries", "stream=width,height,r_frame_rate,codec_name",
            "-show_entries", "format=duration,size",
            "-of", "json", str(path),
        ],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    if proc.returncode:
        raise RuntimeError("Downloaded Mixkit file is not a readable video: " + proc.stdout[-1200:])
    data = json.loads(proc.stdout)
    stream = data["streams"][0]
    duration = float(data["format"]["duration"])
    if int(stream["width"]) < MIN_RESOLUTION_WIDTH or int(stream["height"]) < MIN_RESOLUTION_HEIGHT:
        raise RuntimeError("Mixkit asset is below the minimum usable resolution.")
    if duration < 3:
        raise RuntimeError("Mixkit asset is too short for this effect.")
    return {
        "duration_seconds": duration,
        "width": int(stream["width"]),
        "height": int(stream["height"]),
        "fps": str(stream["r_frame_rate"]),
        "codec": str(stream["codec_name"]),
        "size_bytes": int(data["format"]["size"]),
    }


def scrape_and_download_fire(
    token: str,
    destination: Path,
    search_queries: list[str],
    max_items: int = 10,
    orientation: str = "horizontal",
    min_duration: int = 3,
    max_duration: int = 30,
    cache_dir: Path | None = None,
) -> dict:
    """Search Mixkit via Apify, select a free-licensed keyed fire clip and download it."""
    if not token:
        raise RuntimeError(
            "APIFY_API_TOKEN is missing. Add it in GitHub Settings > Secrets and variables > Actions; "
            "never paste the token into source code or chat."
        )
    effective_cache = cache_dir or Path(os.environ.get("MIXKIT_CACHE_DIR", ".cache/mixkit-apify"))
    items = _cached_search(
        token, search_queries, max_items, orientation, min_duration, max_duration, effective_cache
    )
    ranked = sorted(
        (
            (_candidate_score(item, search_queries, orientation), item)
            for item in items
            if isinstance(item, dict)
        ),
        key=lambda pair: pair[0],
        reverse=True,
    )
    eligible = [(score, item) for score, item in ranked if score > 0]
    if not eligible:
        raise RuntimeError(
            "No Mixkit result passed the free-licence, keyable-background, effect, orientation and duration filters. "
            "No unrelated video will be substituted."
        )

    errors = []
    for score, item in eligible[:3]:
        try:
            quality, direct_url = _download_link(item)
            _download_video(direct_url, destination)
            technical = _probe_video(destination)
            tags = item.get("tags") or []
            if isinstance(tags, str):
                tags = [x.strip() for x in tags.split(",")]
            license_name = str(item.get("license") or "")
            return {
                "provider": "Mixkit via Apify",
                "actor_id": ACTOR_ID,
                "actor_page": ACTOR_PAGE,
                "item_id": str(item.get("itemId") or ""),
                "title": str(item.get("title") or "Mixkit VFX clip"),
                "creator": str(item.get("author") or "Mixkit contributor"),
                "source_page": str(item.get("url") or ""),
                "license": license_name,
                "license_url": MIXKIT_LICENSE_PAGE,
                "license_checked": "Actor item-level license field; rejected Restricted License or unknown licence",
                "tags": tags,
                "search_queries": search_queries,
                "orientation": str(item.get("orientation") or ""),
                "selected_quality": quality,
                "duration_seconds": technical["duration_seconds"],
                "width": technical["width"],
                "height": technical["height"],
                "fps": technical["fps"],
                "codec": technical["codec"],
                "size_bytes": technical["size_bytes"],
                "size_mb": round(technical["size_bytes"] / 1048576, 3),
                "downloads_all_time": int(item.get("downloadsAllTime") or 0),
                "downloads_30_days": int(item.get("downloads30Days") or 0),
                "match_score": score,
                "key_background": "black",
                "key_color": "0x000000",
                "source_video_in_delivery_artifact": False,
            }
        except Exception as exc:
            errors.append("%s: %s" % (item.get("url") or item.get("itemId"), exc))
            destination.unlink(missing_ok=True)
    raise RuntimeError("Top Mixkit candidates could not be downloaded/validated: " + " | ".join(errors))
