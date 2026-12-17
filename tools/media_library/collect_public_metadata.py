#!/usr/bin/env python3
"""Collect a small, query-led metadata index. Never downloads image/video binaries."""
from __future__ import annotations

import argparse
import csv
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "media-library" / "generated" / "meme_catalog.generated.csv"
FIELDS = [
    "asset_id", "title", "aliases", "format", "category", "tags", "primary_use",
    "source_platform", "source_url", "external_id", "rights_status",
    "license_evidence", "media_status", "match_confidence", "notes",
]
QUERIES = [
    "reaction meme",
    "internet meme",
    "image macro",
    "confused math lady meme",
    "side eye dog meme",
    "pretending to understand meme",
]

def fetch_json(url: str) -> dict:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "FrameForge-MemeCatalogue/1.0 (metadata-only; contact: repository maintainer)"},
    )
    for attempt in range(5):
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code == 429 or 500 <= exc.code < 600:
                retry_after = exc.headers.get("Retry-After")
                delay = float(retry_after) if retry_after and retry_after.isdigit() else min(2 ** attempt, 30)
                time.sleep(delay)
                continue
            raise
    raise RuntimeError(f"Request failed after retries: {url}")

def safe_tags(value) -> str:
    if not isinstance(value, list):
        return ""
    names = []
    for item in value:
        if isinstance(item, dict) and item.get("name"):
            names.append(str(item["name"]))
        elif isinstance(item, str):
            names.append(item)
    return "|".join(dict.fromkeys(names))

def collect_imgflip() -> list[dict]:
    data = fetch_json("https://api.imgflip.com/get_memes")
    if not data.get("success"):
        raise RuntimeError("Imgflip API reported an unsuccessful response")
    rows = []
    for item in data.get("data", {}).get("memes", []):
        template_id = str(item.get("id", "")).strip()
        title = str(item.get("name", "")).strip()
        if not template_id or not title:
            continue
        rows.append({
            "asset_id": "IMGFLIP-" + template_id,
            "title": title,
            "aliases": "",
            "format": "image template",
            "category": "popular meme template",
            "tags": "meme-template|reaction|caption-template",
            "primary_use": "reusable meme format; exact use depends on context",
            "source_platform": "Imgflip",
            "source_url": f"https://imgflip.com/memetemplate/{template_id}",
            "external_id": template_id,
            "rights_status": "rights_to_check",
            "license_evidence": "API exposes template metadata, not a content reuse licence",
            "media_status": "link_only",
            "match_confidence": "high",
            "notes": f"Metadata only. Original template dimensions: {item.get('width', '')}x{item.get('height', '')}.",
        })
    return rows

def collect_openverse(query: str, page_size: int = 20) -> list[dict]:
    params = urllib.parse.urlencode({"q": query, "page": 1, "page_size": page_size})
    data = fetch_json("https://api.openverse.org/v1/images/?" + params)
    rows = []
    for item in data.get("results", []):
        source_url = item.get("foreign_landing_url") or item.get("detail_url") or ""
        external_id = str(item.get("id", ""))
        if not source_url or not external_id:
            continue
        rows.append({
            "asset_id": "OPENVERSE-" + external_id,
            "title": str(item.get("title") or "Untitled").strip(),
            "aliases": "",
            "format": item.get("filetype") or "image",
            "category": "openverse search result",
            "tags": safe_tags(item.get("tags")),
            "primary_use": query,
            "source_platform": "Openverse / " + str(item.get("source") or item.get("provider") or "unknown"),
            "source_url": source_url,
            "external_id": external_id,
            "rights_status": "reported_open_licence_verify_original_source",
            "license_evidence": f"{item.get('license', '')} {item.get('license_version', '')} | {item.get('license_url', '')} | {item.get('attribution', '')}".strip(),
            "media_status": "link_only",
            "match_confidence": "unreviewed",
            "notes": "Metadata only; Openverse cautions that licence data can be inaccurate. Check the original item page.",
        })
    return rows

def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--openverse-queries", type=int, default=len(QUERIES))
    parser.add_argument("--page-size", type=int, default=20)
    parser.add_argument("--limit", type=int, default=250)
    args = parser.parse_args()

    rows = []
    try:
        rows.extend(collect_imgflip())
    except Exception as exc:
        print(f"WARNING: Imgflip metadata not collected: {exc}")

    for query in QUERIES[:max(0, min(args.openverse_queries, len(QUERIES)))]:
        try:
            rows.extend(collect_openverse(query, min(max(args.page_size, 1), 20)))
            time.sleep(1.0)
        except Exception as exc:
            print(f"WARNING: Openverse query failed ({query!r}): {exc}")

    # Deduplicate by source URL and stable provider ID; never inflate counts.
    unique = {}
    for row in rows:
        key = row["source_url"].strip().lower() or row["asset_id"]
        if key and key not in unique:
            unique[key] = row
    rows = list(unique.values())[:max(1, args.limit)]

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    print(f"Metadata records written: {len(rows)}")
    print("Binary downloads performed: 0")
    print(f"Output: {OUT}")

if __name__ == "__main__":
    main()
