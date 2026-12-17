#!/usr/bin/env python3
"""Import selected CC0 Kenney GLB models into NEON DISTRICT.

The source library's catalog lists these packs as CC0-1.0. Every model is
downloaded as its original GLB, validated, hashed and recorded in a manifest.
No mesh geometry is generated or converted by this script.
"""
from __future__ import annotations

import hashlib
import json
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / "neon-district" / "assets" / "models"
BASE = "https://raw.githubusercontent.com/Hidencod/tge-assets/main/"
USER_AGENT = "FrameForge-NeonDistrict-CC0-Model-Importer/1.0"

PACKS = {
    "city-kit-commercial": [
        "building-a", "building-c", "building-e", "building-i",
        "building-skyscraper-a", "building-skyscraper-b",
        "building-skyscraper-c", "building-skyscraper-d",
    ],
    "city-kit-industrial": [
        "building-a", "building-e", "building-i", "building-m",
        "shipping-container-a", "shipping-container-b",
    ],
    "city-kit-roads": [
        "road-straight", "road-crossroad", "road-crossing",
        "road-bend", "road-bridge", "traffic-light",
    ],
    "car-kit": [
        "sedan-sports", "hatchback-sports", "race-future",
        "race", "suv-luxury", "van",
    ],
    "mini-characters": [
        "character-male-a", "character-male-c", "character-male-e",
        "character-female-a", "character-female-c", "character-female-e",
    ],
    "nature-kit": [
        "tree-detailed", "tree-oak", "tree-palm", "tree-pinedefaulta",
    ],
    "furniture-kit": ["bench", "trashcan"],
    "factory-kit": ["crane"],
    "watercraft-kit": ["ship-cargo-a"],
    "prototype-kit": ["coin"],
}

def get(url: str, tries: int = 4) -> bytes:
    last = None
    for attempt in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=60) as response:
                return response.read()
        except (urllib.error.URLError, TimeoutError) as exc:
            last = exc
            time.sleep(2 ** attempt)
    raise RuntimeError(f"Download failed: {url}: {last}")

def main() -> None:
    DEST.mkdir(parents=True, exist_ok=True)
    models = []
    for pack, names in PACKS.items():
        for name in names:
            rel = f"packs/{pack}/{name}.glb"
            url = BASE + rel
            data = get(url)
            if len(data) < 1_000 or data[:4] != b"glTF":
                raise RuntimeError(f"Invalid GLB payload: {rel} ({len(data)} bytes)")
            target = DEST / pack / f"{name}.glb"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            item = {
                "file": f"{pack}/{name}.glb",
                "source_url": url,
                "source_pack": pack,
                "creator": "Kenney",
                "license": "CC0-1.0",
                "bytes": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
                "embedded_materials": True,
            }
            models.append(item)
            print(f"IMPORTED_GLTF {item['file']} {item['bytes']} bytes")

    manifest = {
        "project": "NEON DISTRICT",
        "source_repository": "https://github.com/Hidencod/tge-assets",
        "source_catalog": "https://github.com/Hidencod/tge-assets/blob/main/catalog.json",
        "license": "CC0-1.0",
        "geometry_policy": "Imported GLB geometry only. The game may clone/instance imported models, but must not create replacement 3D meshes procedurally.",
        "model_count": len(models),
        "total_bytes": sum(x["bytes"] for x in models),
        "models": models,
    }
    manifest_path = DEST / "MODEL_MANIFEST.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"NEON_DISTRICT_IMPORTED_MODELS_PASS count={len(models)} bytes={manifest['total_bytes']}")

if __name__ == "__main__":
    main()
