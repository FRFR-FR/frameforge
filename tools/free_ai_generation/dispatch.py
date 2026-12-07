#!/usr/bin/env python3
"""Dispatch one image-to-video job to Frameforge's existing private HF Space."""
from __future__ import annotations

import argparse
import hashlib
import json
import mimetypes
import os
import shutil
import sys
import urllib.request
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from gradio_client import Client


def find_file(value: Any) -> Path | None:
    if isinstance(value, (str, os.PathLike)):
        candidate = Path(value)
        return candidate if candidate.is_file() else None
    if isinstance(value, dict):
        for key in ("path", "name", "video", "image"):
            if key in value:
                found = find_file(value[key])
                if found:
                    return found
        for nested in value.values():
            found = find_file(nested)
            if found:
                return found
    if isinstance(value, (list, tuple)):
        for nested in value:
            found = find_file(nested)
            if found:
                return found
    path = getattr(value, "path", None)
    return find_file(path) if path else None


def prepare_image(local_path: str | None, image_url: str | None, output_dir: Path) -> Path:
    if bool(local_path) == bool(image_url):
        raise ValueError("Provide exactly one of --image or --image-url.")
    if local_path:
        path = Path(local_path)
        if not path.is_file():
            raise ValueError(f"Starting image does not exist: {path}")
        return path

    parsed = urlparse(image_url or "")
    if parsed.scheme != "https" or not parsed.netloc:
        raise ValueError("--image-url must be a valid HTTPS URL.")
    request = urllib.request.Request(
        image_url,
        headers={"User-Agent": "Frameforge-HF-I2V/1.0"},
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        content_type = response.headers.get("Content-Type", "").split(";", 1)[0].lower()
        payload = response.read(20 * 1024 * 1024 + 1)
    if not content_type.startswith("image/"):
        raise ValueError(f"Remote starting file is not an image (content type: {content_type or 'unknown'}).")
    if not payload or len(payload) > 20 * 1024 * 1024:
        raise ValueError("Starting image must be non-empty and no larger than 20 MB.")
    ext = mimetypes.guess_extension(content_type) or ".jpg"
    path = output_dir / f"starting-image{ext}"
    path.write_bytes(payload)
    return path


def main() -> int:
    parser = argparse.ArgumentParser()
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--image", help="Local starting image path")
    source.add_argument("--image-url", help="HTTPS URL of the starting image")
    parser.add_argument("--prompt", required=True)
    parser.add_argument("--seed", type=int, default=-1)
    parser.add_argument("--output-dir", default="generated")
    args = parser.parse_args()

    space_id = os.environ.get("HF_SPACE_ID", "").strip()
    token = os.environ.get("HF_TOKEN", "").strip()
    if not space_id or "/" not in space_id:
        parser.error("Set HF_SPACE_ID as a GitHub Actions variable (owner/space-name).")
    if not token:
        parser.error("Missing HF_TOKEN GitHub Actions secret.")
    if args.seed < -1:
        parser.error("Seed must be -1 or a non-negative integer.")
    if not args.prompt.strip() or len(args.prompt.strip()) > 1200:
        parser.error("Prompt must contain 1 to 1,200 characters.")

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    try:
        image_path = prepare_image(args.image, args.image_url, output_dir)
    except Exception as exc:
        parser.error(str(exc))

    api_name = (
        os.environ.get("HF_IMAGE_TO_VIDEO_API_NAME", "").strip()
        or "/generate_video_from_image"
    )

    print(f"Connecting to the existing private Hugging Face Space: {space_id}")
    print(f"Calling configured Gradio API endpoint: {api_name}")
    client = Client(space_id, hf_token=token)

    try:
        result = client.predict(
            str(image_path.resolve()),
            args.prompt.strip(),
            args.seed,
            api_name=api_name,
        )
    except Exception as exc:
        print(f"Remote image-to-video generation failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2

    source_file = find_file(result)
    if source_file is None:
        print("The Space returned no downloadable video file.", file=sys.stderr)
        print(f"Returned value type: {type(result).__name__}", file=sys.stderr)
        return 3

    destination = output_dir / "frameforge-image-to-video.mp4"
    shutil.copy2(source_file, destination)
    output_hash = hashlib.sha256(destination.read_bytes()).hexdigest()
    image_hash = hashlib.sha256(image_path.read_bytes()).hexdigest()
    metadata = {
        "kind": "image-to-video",
        "prompt": args.prompt.strip(),
        "requested_seed": args.seed,
        "space_id": space_id,
        "api_name": api_name,
        "model": "Wan-AI/Wan2.1-I2V-14B-720P-Diffusers",
        "input_image": image_path.name,
        "input_image_sha256": image_hash,
        "output": str(destination),
        "output_sha256": output_hash,
        "output_size_bytes": destination.stat().st_size,
    }
    (output_dir / "generation.json").write_text(
        json.dumps(metadata, indent=2) + "\n", encoding="utf-8"
    )
    print(f"Saved image-to-video MP4: {destination}")
    print(f"SHA-256: {output_hash}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
