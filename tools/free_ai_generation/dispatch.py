#!/usr/bin/env python3
"""Dispatch one image/video job to a configured Hugging Face Gradio Space.

The Space must expose a Gradio API endpoint accepting prompt (str) and seed (int),
and return a Gradio-compatible image or video file.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any

from gradio_client import Client


def find_file(value: Any) -> Path | None:
    """Find a local file in common Gradio return structures."""
    if isinstance(value, (str, os.PathLike)):
        candidate = Path(value)
        if candidate.is_file():
            return candidate
        return None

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
    if path:
        return find_file(path)

    return None


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--kind", choices=("image", "video"), required=True)
    parser.add_argument("--prompt", required=True)
    parser.add_argument("--seed", type=int, default=-1)
    parser.add_argument("--output-dir", default="generated")
    args = parser.parse_args()

    space_id = os.environ.get("HF_SPACE_ID", "").strip()
    if not space_id or "/" not in space_id:
        parser.error("Set HF_SPACE_ID as a GitHub Actions variable (owner/space-name).")

    token = os.environ.get("HF_TOKEN") or None
    if args.kind == "image":
        api_name = os.environ.get("HF_IMAGE_API_NAME", "/generate_image")
        suffix = ".png"
    else:
        api_name = os.environ.get("HF_VIDEO_API_NAME", "/generate_video")
        suffix = ".mp4"

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    print(f"Connecting to Hugging Face Space: {space_id}")
    print(f"Submitting {args.kind} job using API endpoint: {api_name}")
    client = Client(space_id, hf_token=token)

    try:
        result = client.predict(prompt=args.prompt, seed=args.seed, api_name=api_name)
    except Exception as exc:
        print(f"Remote generation failed: {exc}", file=sys.stderr)
        return 2

    source = find_file(result)
    if source is None:
        print(
            "The Space returned no downloadable local file. Ensure the endpoint "
            "returns a Gradio image/video file, not only a text description.",
            file=sys.stderr,
        )
        print(f"Returned value type: {type(result).__name__}", file=sys.stderr)
        return 3

    destination = output_dir / f"generated_{args.kind}{suffix}"
    shutil.copy2(source, destination)

    resolved_seed = args.seed
    if args.seed == -1:
        try:
            resolved_seed = int(source.stem.rsplit("_", 1)[-1])
        except ValueError:
            resolved_seed = -1

    metadata = {
        "kind": args.kind,
        "prompt": args.prompt,
        "requested_seed": args.seed,
        "seed": resolved_seed,
        "space_id": space_id,
        "api_name": api_name,
        "output": str(destination),
        "source_filename": source.name,
    }
    (output_dir / "generation.json").write_text(
        json.dumps(metadata, indent=2) + "\n", encoding="utf-8"
    )
    print(f"Saved generated output: {destination}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
