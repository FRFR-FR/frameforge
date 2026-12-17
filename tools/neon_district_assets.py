#!/usr/bin/env python3
"""Fetch the licensed, photographic PBR pack used by NEON DISTRICT.

All Poly Haven assets are CC0. This script resolves URLs through the public
Poly Haven files API, validates the downloaded JPEGs, and records exact source
URLs and hashes for reproducible builds.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / "neon-district" / "assets" / "textures"
API = "https://api.polyhaven.com/files/{}"
USER_AGENT = "FrameForge-NeonDistrict-AssetSync/1.0"

TEXTURE_PACKS = {
    "asphalt_02": ("4k", {
        "diff": ("diffuse", "albedo", "color"),
        "nor_gl": ("nor_gl", "normal (gl)", "normal_gl"),
        "rough": ("rough",),
    }),
    "concrete_floor_02": ("2k", {
        "diff": ("diffuse", "albedo", "color"),
        "nor_gl": ("nor_gl", "normal (gl)", "normal_gl"),
        "rough": ("rough",),
    }),
    "concrete_wall_001": ("2k", {
        "diff": ("diffuse", "albedo", "color"),
        "nor_gl": ("nor_gl", "normal (gl)", "normal_gl"),
        "rough": ("rough",),
    }),
    "metal_plate_02": ("2k", {
        "diff": ("diffuse", "albedo", "color"),
        "nor_gl": ("nor_gl", "normal (gl)", "normal_gl"),
        "rough": ("rough",),
        "metal": ("metalness", "metal"),
    }),
}

def request_bytes(url: str, attempts: int = 4) -> bytes:
    last_error = None
    for attempt in range(attempts):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=45) as response:
                return response.read()
        except (urllib.error.URLError, TimeoutError) as exc:
            last_error = exc
            time.sleep(2 ** attempt)
    raise RuntimeError(f"Download failed after {attempts} attempts: {url}: {last_error}")

def find_url(node, resolution: str, aliases: tuple[str, ...], path=()):
    """Walk the API tree and return the first JPG URL matching a map + size."""
    if isinstance(node, dict):
        url = node.get("url")
        if isinstance(url, str):
            text = " ".join(path).lower() + " " + url.lower()
            size_match = resolution.lower() in text or f"_{resolution.lower()}" in text
            map_match = any(alias.lower() in text for alias in aliases)
            jpg_match = ".jpg" in url.lower() or ".jpeg" in url.lower()
            if size_match and map_match and jpg_match:
                return url
        for key, value in node.items():
            if key == "url":
                continue
            match = find_url(value, resolution, aliases, path + (str(key),))
            if match:
                return match
    elif isinstance(node, list):
        for index, value in enumerate(node):
            match = find_url(value, resolution, aliases, path + (str(index),))
            if match:
                return match
    return None

def download_asset(asset_id: str, resolution: str, map_name: str,
                   aliases: tuple[str, ...], required: bool = True):
    metadata = json.loads(request_bytes(API.format(asset_id)))
    url = find_url(metadata, resolution, aliases)
    # Some API versions label the OpenGL normal simply "Normal"; only use it
    # as a fallback after preferring an explicitly tagged GL map.
    if not url and map_name == "nor_gl":
        url = find_url(metadata, resolution, ("normal",))
    if not url:
        if required:
            raise RuntimeError(f"Poly Haven has no {resolution} JPG for {asset_id}/{map_name}")
        return None, None
    filename = f"{asset_id}_{map_name}_{resolution}.jpg"
    path = DEST / filename
    data = request_bytes(url)
    if len(data) < 10_000 or not data.startswith(bytes.fromhex("ffd8ff")):
        raise RuntimeError(f"Unexpected or incomplete JPEG for {filename} ({len(data)} bytes)")
    path.write_bytes(data)
    return {
        "asset": asset_id,
        "map": map_name,
        "resolution": resolution.upper(),
        "file": filename,
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "url": url,
        "license": "CC0 1.0 Universal",
        "source": f"https://polyhaven.com/a/{asset_id}",
    }, path

def main():
    DEST.mkdir(parents=True, exist_ok=True)
    manifest = {
        "project": "NEON DISTRICT",
        "license": "CC0 1.0 Universal",
        "note": "Photographic PBR textures and a real photographic night-city HDRI. No attribution required; source URLs and hashes retained for provenance.",
        "assets": [],
    }

    for asset_id, (resolution, maps) in TEXTURE_PACKS.items():
        for map_name, aliases in maps.items():
            record, _ = download_asset(asset_id, resolution, map_name, aliases)
            manifest["assets"].append(record)
            print(f"ASSET_OK {record['file']} {record['bytes']} bytes")

    # A genuine photographic 4K night-city panorama by Greg Zaal.
    # Poly Haven exposes the equirectangular JPG under its 4K HDRI file entry.
    hdri_meta = json.loads(request_bytes(API.format("modern_buildings_night")))
    hdri_url = find_url(hdri_meta, "4k", ("hdri", "jpg"))
    if not hdri_url:
        # In some API responses the channel is implicit; the asset endpoint
        # contains only HDRI formats, so selecting its 4K JPG is unambiguous.
        hdri_url = find_url(hdri_meta, "4k", ("jpg",))
    if not hdri_url:
        raise RuntimeError("Poly Haven modern_buildings_night 4K JPG was not found")
    hdri_data = request_bytes(hdri_url)
    if len(hdri_data) < 100_000 or not hdri_data.startswith(bytes.fromhex("ffd8ff")):
        raise RuntimeError("Night-city HDRI download is not a valid JPEG")
    hdri_path = DEST / "modern_buildings_night_4k.jpg"
    hdri_path.write_bytes(hdri_data)
    manifest["assets"].append({
        "asset": "modern_buildings_night",
        "map": "equirectangular_hdri",
        "resolution": "4K",
        "file": hdri_path.name,
        "bytes": len(hdri_data),
        "sha256": hashlib.sha256(hdri_data).hexdigest(),
        "url": hdri_url,
        "author": "Greg Zaal",
        "license": "CC0 1.0 Universal",
        "source": "https://polyhaven.com/a/modern_buildings_night",
    })
    print(f"ASSET_OK {hdri_path.name} {len(hdri_data)} bytes")

    output = ROOT / "neon-district" / "assets" / "ASSET_MANIFEST.json"
    output.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    total = sum(item["bytes"] for item in manifest["assets"])
    print(f"ASSET_PACK_PASS files={len(manifest['assets'])} bytes={total}")

if __name__ == "__main__":
    main()
