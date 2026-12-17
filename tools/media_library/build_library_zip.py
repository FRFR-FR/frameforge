#!/usr/bin/env python3
"""Build a ZIP of catalogues plus only human-approved local media."""
from __future__ import annotations

import csv
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LIB = ROOT / "media-library"
OUTPUT = ROOT / "meme_mcu_reference_library.zip"
APPROVED_ROOT = LIB / "approved-media"
LEDGER = LIB / "approved_assets.csv"

def read_csv(path: Path):
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))

def within(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False

def main():
    fixed_files = [
        LIB / "README.md",
        LIB / "seed" / "meme_catalog.csv",
        LIB / "seed" / "mcu_clip_references.csv",
        LIB / "approved_assets.csv",
        LIB / "generated" / "meme_catalog.generated.csv",
    ]
    included = []
    approved_media = []
    for row in read_csv(LEDGER):
        if (row.get("approval_status") or "").strip().lower() != "approved":
            continue
        rel = (row.get("local_path") or "").strip()
        if not rel:
            continue
        path = (ROOT / rel).resolve()
        if not within(path, APPROVED_ROOT) or not path.is_file():
            print(f"SKIP invalid/missing approved path: {rel}")
            continue
        approved_media.append((path, "approved-media/" + path.relative_to(APPROVED_ROOT.resolve()).as_posix()))
    manifest = {
        "package_type": "reference_catalogue_plus_human_approved_media",
        "media_files_included": len(approved_media),
        "warning": "Only entries marked approved in approved_assets.csv are packaged. Metadata-only entries are not permission to reuse.",
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(OUTPUT, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for path in fixed_files:
            if path.is_file():
                zf.write(path, path.relative_to(ROOT).as_posix())
                included.append(path)
        for path, arcname in approved_media:
            zf.write(path, arcname)
        zf.writestr("package_manifest.json", json.dumps(manifest, indent=2))
    print(f"ZIP: {OUTPUT}")
    print(f"Catalogue files: {len(included)}")
    print(f"Approved media files: {len(approved_media)}")
    print(f"ZIP size: {OUTPUT.stat().st_size} bytes")

if __name__ == "__main__":
    main()
