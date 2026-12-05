# Remote worker setup

The Actions workflow is an orchestrator, not a model host. It requires a Gradio Space that exposes two callable endpoints:

- `/generate_image(prompt: str, seed: int) -> image file`
- `/generate_video(prompt: str, seed: int) -> video file`

Set repository Actions variables:

| Variable | Required | Example |
|---|---|---|
| `HF_SPACE_ID` | Yes | `your-account/frameforge-free-worker` |
| `HF_IMAGE_API_NAME` | No | `/generate_image` |
| `HF_VIDEO_API_NAME` | No | `/generate_video` |

Set `HF_TOKEN` as a repository Actions secret only if the Space is private or requires authentication. Never put tokens in source files, workflow inputs, prompts or commit history.

## Model selection guidance

- Image endpoint: start with a compact SDXL Turbo/SD-Turbo workflow on a constrained worker. FLUX.1 Schnell is higher capacity (12B parameters) and may not fit the free worker's VRAM/time quota.
- Video endpoint: Wan2.1 T2V-1.3B is the smallest listed Wan2.1 text-to-video model. Start at 480p and very short duration. Do not select Wan 14B or LTX-2.5 unless the worker has the required GPU memory.
- Keep the endpoint signatures stable. Models can be swapped inside the Space without changing GitHub Actions.

The worker must return an actual image/video file, not just a URL in a text string. Gradio Client downloads returned file outputs to the runner.

## Deployment checklist

1. Create a Gradio Space under your own Hugging Face account.
2. Select a GPU runtime only if it is available under the account's free quota.
3. Add two Gradio functions with the exact endpoint names and argument names above.
4. Ensure image endpoint returns an image component and video endpoint returns a video component.
5. Check the Space's API page and confirm the endpoint names.
6. Add the repository variables and optional secret described above.
7. Trigger the workflow manually and inspect the Actions log and artifact.

## Limits and failure behavior

- ZeroGPU quotas and queue times are controlled by Hugging Face, not this repository.
- The free-account ZeroGPU quota is small (currently documented as 5 GPU minutes/day). The workflow does not multiply, rotate or evade quotas.
- A queue timeout, GPU quota exhaustion, cold start, model download failure or OOM error should fail the job visibly. Retry later or reduce model size/resolution; do not loop retries.
- The artifact is retained for seven days. Download it or move it to an approved long-term asset store before expiry.
- Do not commit generated binary media or model weights to Git.
