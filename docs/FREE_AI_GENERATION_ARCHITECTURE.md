# Free AI generation architecture

## Status and operating model

This repository uses GitHub Actions as the control plane. Generation happens in a separately deployed Hugging Face Space (or another compatible remote worker) that exposes Gradio API endpoints. GitHub-hosted runners do not provide a standard GPU, so Actions must never attempt to load FLUX, Wan, LTX or another large model itself.

The workflow is manual by default. This prevents accidental consumption of a remote provider's free quota. Generated files are returned as short-lived GitHub Actions artifacts; large binary outputs must not be committed to Git.

## Recommended stack

| Layer | Component | Purpose |
|---|---|---|
| Orchestration | GitHub Actions | Manual job dispatch, validation, artifact packaging |
| Worker interface | Gradio Client | Calls a user-configured remote Space |
| Image model | FLUX.1 Schnell where worker VRAM permits; SDXL Turbo/SD-Turbo for constrained free GPU | Stills, keyframes, concept frames |
| Video model | Wan2.1 T2V-1.3B for constrained experiments; Wan 14B or LTX-2.5 only on suitably provisioned GPUs | Short image-to-video/text-to-video clips |
| Workflow engine | ComfyUI on a persistent GPU host, if one is later available | Repeatable node workflows and model switching |
| Output | GitHub Actions artifact | Temporary retrieval without bloating repository history |

Model licenses are distinct from code licenses. Check the exact model card and license before commercial publication or redistribution. FLUX.1 Schnell is Apache 2.0. Wan and LTX model weights have their own terms; do not assume that repository code licensing covers model weights.

## Important free-tier limits

Hugging Face ZeroGPU currently documents a 5-minute daily GPU quota for free accounts, 2 minutes for unauthenticated users, and queue-based shared capacity. This is useful for prototyping and occasional generation, not bulk documentary production. A 5-minute allowance is GPU execution time, not five minutes of generated video. Video models can consume that allowance quickly.

Wan2.1's own model documentation reports that its 1.3B model can run with about 8.19 GB VRAM and that a 5-second 480p clip takes about four minutes on an RTX 4090 under the stated setup. This is a benchmark, not a promise for ZeroGPU. Wan 14B and LTX-2.5 need substantially more compute. LTX-2.5 documentation lists 32 GB+ VRAM as a minimum, with A100/H100 recommended.

GitHub Actions is not the GPU. Standard GitHub-hosted runners are CPU VMs. Public repositories receive free standard runner usage, but this does not add GPU acceleration.

## Worker contract

Deploy a Gradio Space and expose two API functions. The API names are configurable as GitHub repository variables:

- Image endpoint default: `/generate_image`
- Video endpoint default: `/generate_video`

Each endpoint must accept keyword arguments `prompt` (string) and `seed` (integer), and return a Gradio-compatible image or video file. The Actions client calls the configured endpoint and packages the returned file.

The worker is responsible for loading the selected model, enforcing its own GPU limits, returning a generated file, and surfacing errors. Do not put model weights in this Git repository.

## GitHub setup

1. Create a Hugging Face Space configured for Gradio and select a GPU-backed runtime when available.
2. Implement the two endpoints above using models whose license and hardware requirements suit the intended use.
3. In the GitHub repository, add Actions variables:
   - `HF_SPACE_ID`: `owner/space-name`
   - `HF_IMAGE_API_NAME`: optional; defaults to `/generate_image`
   - `HF_VIDEO_API_NAME`: optional; defaults to `/generate_video`
4. Add repository secret `HF_TOKEN` only if the Space requires authentication. A public Space may work without it.
5. Open Actions → Free AI generation → Run workflow. Choose image or video, enter the prompt and seed.
6. Download the generated output from the run's artifact. Artifacts expire after seven days by default in this workflow.

The repository does not contain a token, provider URL, generated model weights, or a hard-coded third-party account.

## Why this is the practical design

- No per-generation API is required by the orchestration layer.
- GitHub owns the queue, prompts, validation and output packaging.
- The remote worker can be replaced without rewriting the workflow.
- Image and video jobs use separate endpoints, so each can use a model suited to its VRAM budget.
- A manual trigger avoids surprise usage and repeated free-tier quota exhaustion.
- The workflow does not pretend that free GPU capacity is unlimited or guaranteed.

## Production recommendation

Use free ZeroGPU only for small tests, hero frames and occasional short clips. For repeatable documentary output, use image generation for selected keyframes and create most motion with the existing Blender/FrameForge scene pipeline. If a persistent GPU becomes available later, deploy ComfyUI there and retain the same GitHub job/manifest conventions.

Do not weaken FrameForge's footage-first, rights/provenance, or final-render quality gates. AI-generated visuals do not automatically satisfy documentary evidence or footage coverage requirements.
