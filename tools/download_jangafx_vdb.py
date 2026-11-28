#!/usr/bin/env python3
"""Download the JangaFX Small Camp Fire CC0 VDB archive without storing it in Git."""
from __future__ import annotations

import argparse
import json
import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests

OFFICIAL_PAGE = "https://jangafx.com/software/embergen/download/free-vdb-animations"
MEDIAFIRE_PAGE = "https://www.mediafire.com/file/9xx9icyomy2txv7/SmallCampfireVDB.zip/file"
USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36"


class DownloadButtonParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.href = ""

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag.lower() == "a" and values.get("id") == "downloadButton":
            self.href = values.get("href", "") or ""


def resolve_download_url(html: str, page_url: str) -> str:
    parser = DownloadButtonParser()
    parser.feed(html)
    candidate = parser.href
    if not candidate:
        patterns = [
            r'<a[^>]+href=["\']([^"\']+)["\'][^>]+id=["\']downloadButton["\']',
            r'<a[^>]+id=["\']downloadButton["\'][^>]+href=["\']([^"\']+)["\']',
            r'(https?:)?//download\d+\.mediafire\.com/[^"\'\\s<>]+',
        ]
        for pattern in patterns:
            match = re.search(pattern, html, re.I)
            if match:
                candidate = match.group(1) if match.lastindex else match.group(0)
                break
    if not candidate:
        raise RuntimeError("MediaFire did not expose a direct download link in its public file page.")
    if candidate.startswith("//"):
        candidate = "https:" + candidate
    candidate = urljoin(page_url, candidate)
    parsed = urlparse(candidate)
    if parsed.scheme != "https" or not (parsed.hostname or "").lower().endswith(".mediafire.com"):
        raise RuntimeError("MediaFire returned a download host outside its own domain.")
    if not parsed.path.lower().endswith(".zip"):
        raise RuntimeError("The returned direct link does not identify a ZIP archive.")
    return candidate


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True)
    parser.add_argument("--metadata", required=True)
    args = parser.parse_args()

    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})
    page = session.get(MEDIAFIRE_PAGE, timeout=45)
    page.raise_for_status()
    download_url = resolve_download_url(page.text, MEDIAFIRE_PAGE)

    destination = Path(args.output)
    destination.parent.mkdir(parents=True, exist_ok=True)
    response = session.get(download_url, stream=True, timeout=(30, 180))
    response.raise_for_status()
    total = 0
    with destination.open("wb") as target:
        for block in response.iter_content(chunk_size=1024 * 1024):
            if block:
                target.write(block)
                total += len(block)
    with destination.open("rb") as source:
        signature = source.read(8)
    if total < 5 * 1024 * 1024 or total > 200 * 1024 * 1024:
        raise RuntimeError("Downloaded VDB archive size is outside the expected safe range.")
    if signature[:2] != b"PK":
        raise RuntimeError("MediaFire response was not a ZIP archive; refusing to extract it.")

    metadata = {
        "asset_id": "jangafx:embergen-free-vdb:small-camp-fire",
        "title": "Small Camp Fire",
        "creator": "JangaFX",
        "type": "3D OpenVDB volumetric campfire simulation sequence",
        "source_page": OFFICIAL_PAGE,
        "archive_page": MEDIAFIRE_PAGE,
        "license_name": "CC0 1.0 Universal (public domain dedication)",
        "license_url": "https://creativecommons.org/publicdomain/zero/1.0/",
        "source_claims": {"frames": 200, "listed_archive_size_mb": 59.51},
        "downloaded_size_bytes": total,
        "storage": "Temporary CI workspace only; archive is not committed or included in final delivery."
    }
    Path(args.metadata).parent.mkdir(parents=True, exist_ok=True)
    Path(args.metadata).write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    print(json.dumps({"status":"downloaded","size_mb":round(total/1048576,2),"metadata":metadata},indent=2))


if __name__ == "__main__":
    main()
