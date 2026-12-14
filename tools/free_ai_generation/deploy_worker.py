#!/usr/bin/env python3
"""Create/update the private Frameforge ZeroGPU Space and upload its worker files."""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

from huggingface_hub import HfApi


def main() -> int:
    repo_id = os.environ.get("HF_SPACE_ID", "").strip()
    token = os.environ.get("HF_TOKEN", "").strip()

    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*/[A-Za-z0-9][A-Za-z0-9._-]*", repo_id):
        print("HF_SPACE_ID must be in owner/space-name format.", file=sys.stderr)
        return 2
    if not token:
        print("Missing HF_TOKEN. Store a Hugging Face token with Spaces write access as a GitHub Actions secret.", file=sys.stderr)
        return 2

    worker_dir = Path("spaces/free-worker")
    required = ("README.md", "app.py", "requirements.txt")
    missing = [name for name in required if not (worker_dir / name).is_file()]
    if missing:
        print(f"Worker directory is incomplete: {', '.join(missing)}", file=sys.stderr)
        return 2

    api = HfApi(token=token)
    print(f"Creating or updating private ZeroGPU Space: {repo_id}")
    api.create_repo(
        repo_id=repo_id,
        repo_type="space",
        space_sdk="gradio",
        space_hardware="zero-a10g",  # Legacy Hub identifier for the ZeroGPU tier.
        private=True,
        exist_ok=True,
    )
    # Apply hardware request even when the Space already existed before this run.
    api.request_space_hardware(repo_id=repo_id, hardware="zero-a10g")
    api.upload_folder(
        repo_id=repo_id,
        repo_type="space",
        folder_path=str(worker_dir),
        commit_message="Deploy Frameforge free image/video worker",
        ignore_patterns=["__pycache__/**", "*.pyc"],
    )
    print(f"Uploaded worker files to https://huggingface.co/spaces/{repo_id}")
    print("The Space will rebuild with the requested ZeroGPU hardware.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
