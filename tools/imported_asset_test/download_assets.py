#!/usr/bin/env python3
"""Download only externally-authored, licensed assets for the Fern-style test.

No meshes, textures, characters, props, or environments are generated here.
Poly Haven model/texture downloads are requested at 2K. The character is an
externally-authored CC0 rigged GLB with 4K PBR maps (above the 2K target).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else "input/imported_assets").resolve()
UA = "Frameforge-Imported-Asset-Test/1.0 (asset import workflow)"
API = "https://api.polyhaven.com"
CHARACTER_URL = "https://grab3d.com/dl/man-in-t-shirt-rigged/man-in-t-shirt-rigged.glb"

def request_bytes(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=90) as response:
        return response.read()

def save_url(url: str, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    data = request_bytes(url)
    if not data:
        raise RuntimeError(f"Empty download: {url}")
    destination.write_bytes(data)
    print(f"Downloaded {destination.relative_to(ROOT)} ({len(data):,} bytes)")

def api_json(path: str) -> dict:
    return json.loads(request_bytes(f"{API}/{path}").decode("utf-8"))

def file_basename(url: str) -> str:
    name = urllib.parse.unquote(Path(urllib.parse.urlparse(url).path).name)
    if not name:
        raise RuntimeError(f"Could not infer file name from {url}")
    return name

def download_model(slug: str) -> Path:
    info = api_json(f"files/{slug}")
    try:
        entry = info["gltf"]["2k"]["gltf"]
    except (KeyError, TypeError) as exc:
        raise RuntimeError(f"Poly Haven has no 2K glTF export for {slug}") from exc

    folder = ROOT / "polyhaven" / slug / "gltf"
    main_path = folder / file_basename(entry["url"])
    save_url(entry["url"], main_path)

    # Poly Haven's current API calls this object "include" (singular):
    # { "fern_02.bin": {"url": "...", "md5": "...", "size": ...}, ... }.
    # Older responses may use an "includes" array, so accept both forms.
    dependencies = entry.get("include") or entry.get("includes") or {}
    if isinstance(dependencies, dict):
        dependency_items = [
            (relative_path, metadata)
            for relative_path, metadata in dependencies.items()
        ]
    elif isinstance(dependencies, list):
        dependency_items = [
            (metadata.get("path") or file_basename(metadata["url"]), metadata)
            for metadata in dependencies
            if isinstance(metadata, dict) and metadata.get("url")
        ]
    else:
        raise RuntimeError(f"Unsupported dependency manifest for {slug}")

    for relative_path, metadata in dependency_items:
        url = metadata.get("url") if isinstance(metadata, dict) else None
        if not url:
            continue
        rel = Path(str(relative_path))
        if rel.is_absolute() or ".." in rel.parts:
            raise RuntimeError(f"Unsafe dependency path for {slug}: {rel}")
        save_url(url, folder / rel)

    if main_path.suffix.lower() != ".gltf":
        raise RuntimeError(f"Expected a glTF scene file, got {main_path.name}")

    # Fail early if a model descriptor still references a missing dependency.
    document = json.loads(main_path.read_text(encoding="utf-8"))
    for resource in (
        list(document.get("buffers", []))
        + list(document.get("images", []))
    ):
        uri = resource.get("uri")
        if not uri or uri.startswith("data:"):
            continue
        rel = Path(urllib.parse.unquote(uri))
        if rel.is_absolute() or ".." in rel.parts:
            raise RuntimeError(f"Unsafe glTF resource URI for {slug}: {uri}")
        if not (folder / rel).is_file():
            raise RuntimeError(f"Missing downloaded glTF dependency for {slug}: {rel}")
    return main_path

def collect_2k_urls(node, keys=()):
    found = []
    if isinstance(node, dict):
        if isinstance(node.get("url"), str):
            if any("2k" in str(k).lower() for k in keys):
                found.append((keys, node["url"]))
        for key, value in node.items():
            found.extend(collect_2k_urls(value, keys + (key,)))
    elif isinstance(node, list):
        for i, value in enumerate(node):
            found.extend(collect_2k_urls(value, keys + (str(i),)))
    return found

def download_texture_asset(slug: str) -> list[Path]:
    info = api_json(f"files/{slug}")
    entries = collect_2k_urls(info)
    # Only image-based maps are needed for this small render.
    entries = [(keys, url) for keys, url in entries
               if Path(urllib.parse.urlparse(url).path).suffix.lower()
               in {".jpg", ".jpeg", ".png", ".exr"}]
    if not entries:
        raise RuntimeError(f"No 2K image maps found for Poly Haven texture {slug}")

    out = ROOT / "polyhaven" / slug / "textures"
    paths = []
    seen = set()
    for keys, url in entries:
        name = file_basename(url)
        if name in seen:
            continue
        seen.add(name)
        path = out / name
        save_url(url, path)
        paths.append(path)
    return paths

def verify_jpeg_dimensions(path: Path) -> tuple[int, int] | None:
    try:
        from PIL import Image
        with Image.open(path) as im:
            return im.size
    except Exception:
        return None

def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()

def main():
    ROOT.mkdir(parents=True, exist_ok=True)
    records = []

    # Imported character: CC0, authored and published by Grab3D.
    character_path = ROOT / "character" / "man-in-t-shirt-rigged.glb"
    save_url(CHARACTER_URL, character_path)
    if character_path.read_bytes()[:4] != b"glTF":
        raise RuntimeError("Character download is not a valid binary glTF (GLB)")
    records.append({
        "asset": "Man in T-Shirt and Jeans — rigged",
        "source": "https://grab3d.com/models/characters/man-in-t-shirt/",
        "download": CHARACTER_URL,
        "creator": "Grab3D",
        "license": "CC0 1.0",
        "quality": "High-detail rigged character; 371,758 triangles; 4K PBR maps; imported, not generated in Frameforge",
        "file": str(character_path.relative_to(ROOT)),
        "sha256": sha256(character_path),
    })

    # The models, textures and lighting are downloaded from the official
    # Poly Haven API at 2K. Every asset is CC0.
    for slug, label in [
        ("fern_02", "Fern 02 foliage model"),
        ("pine_sapling_small", "Pine Sapling Small environment model"),
        ("seadogs_compass", "Seadogs Compass prop"),
    ]:
        path = download_model(slug)
        records.append({
            "asset": label,
            "source": f"https://polyhaven.com/a/{slug}",
            "creator": "Poly Haven contributing artist",
            "license": "CC0 1.0",
            "quality": "Imported glTF model with 2K texture dependencies",
            "file": str(path.relative_to(ROOT)),
            "sha256": sha256(path),
        })

    ground_maps = download_texture_asset("forest_ground_04")
    ground_dims = []
    for p in ground_maps:
        dims = verify_jpeg_dimensions(p)
        if dims:
            ground_dims.append({"file": str(p.relative_to(ROOT)), "size": list(dims)})
    if ground_dims and not any(min(x["size"]) >= 2048 for x in ground_dims):
        raise RuntimeError("Forest ground maps were downloaded below the 2K minimum")
    records.append({
        "asset": "Forest Ground 04 PBR surface",
        "source": "https://polyhaven.com/a/forest_ground_04",
        "creator": "Poly Haven contributing artist",
        "license": "CC0 1.0",
        "quality": "Imported 2K PBR texture maps",
        "files": [str(p.relative_to(ROOT)) for p in ground_maps],
        "dimensions": ground_dims,
    })

    hdri_info = api_json("files/forest_slope")
    try:
        hdri_entry = hdri_info["hdri"]["2k"]["hdr"]
    except (KeyError, TypeError) as exc:
        raise RuntimeError("Poly Haven forest_slope 2K HDRI is unavailable") from exc
    hdri_path = ROOT / "polyhaven" / "forest_slope" / "forest_slope_2k.hdr"
    save_url(hdri_entry["url"], hdri_path)
    records.append({
        "asset": "Forest Slope HDRI lighting",
        "source": "https://polyhaven.com/a/forest_slope",
        "creator": "Poly Haven contributing artist",
        "license": "CC0 1.0",
        "quality": "Imported 2K environment lighting",
        "file": str(hdri_path.relative_to(ROOT)),
        "sha256": sha256(hdri_path),
    })

    manifest = {
        "project": "Frameforge 5-second imported-asset forest test",
        "resolution": "1280x720",
        "fps": 24,
        "duration_seconds": 5,
        "asset_creation_policy": "No generated models, textures, characters, or props. Geometry and PBR maps come from named external sources. The only new elements are scene assembly, camera/light setup, and keyframes on an imported rig.",
        "assets": records,
    }
    (ROOT / "asset_manifest.json").write_text(json.dumps(manifest, indent=2))
    print(json.dumps({"assets": len(records), "manifest": str(ROOT / "asset_manifest.json")}, indent=2))

if __name__ == "__main__":
    main()
