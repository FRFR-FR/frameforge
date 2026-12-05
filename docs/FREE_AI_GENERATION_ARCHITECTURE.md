# Free AI generation architecture

## Status

The Frameforge branch includes a GitHub Actions orchestrator, a remote-worker
dispatcher, and a deployable Hugging Face Gradio Space template at
spaces/free-worker/. The worker code is prepared but has not been deployed to
a Hugging Face Space or run against a real GPU. The pull request must be merged
before its issue-based chat trigger becomes available on the default branch.

## Operating model

GitHub Actions is the control plane; a Hugging Face Space performs inference.
The standard GitHub-hosted runner is CPU-only for this workflow and never loads
the image/video model. The workflow packages the generated file as a
seven-day artifact. Large model weights and generated media are not committed
to Git.

## Included worker

| Job | Default model | Default output configuration |
|---|---|---|
| Image | SD-Turbo | One 512×512 PNG, four inference steps |
| Video | Wan2.1 T2V-1.3B Diffusers | 480p, 17 frames at 16 fps (about one second), 12 inference steps |

The worker exposes Gradio API methods /generate_image and /generate_video,
each accepting prompt and seed. Both pipelines load during Space startup.
The first deployment may take a long time while the Space downloads its weights.

The image model card refers commercial users to Stability AI's separate
license. Review that license before monetized use. Review Wan's model card and
license terms as well. Model-weight licensing is separate from this repository's
code license.

## Free-tier limits

Hugging Face's current ZeroGPU documentation states that free authenticated
accounts receive 5 GPU-minutes per day; unauthenticated users receive 2
GPU-minutes per day. The quota is shared across ZeroGPU Spaces and resets
24 hours after first use. Queue priority and available GPU capacity are shared.
The default GPU is a half RTX Pro 6000 Blackwell with 48 GB VRAM; choosing the
larger option consumes twice the quota.

These limits make this suitable for occasional tests and selected hero images,
not unlimited use or bulk video production. The short video configuration may
still consume a large share of the daily allowance or time out. No output
duration, generation speed, free capacity or successful inference is
guaranteed.

## Chat trigger

The workflow supports two trigger methods:

1. Manual Actions form (workflow_dispatch).
2. An issue created with a title beginning [AI-GENERATE] and a raw JSON body
   such as {"kind":"image","prompt":"...","seed":-1}.

The issue route is restricted to repository owners, members and collaborators.
On success, a comment links to the workflow run and temporary artifact. A
connected GitHub action can create this issue from ChatGPT, making the request
chat-initiated after the PR is merged. This still depends on the deployed
Hugging Face Space and configured GitHub secret/variable.

## Setup

1. Create a Hugging Face Gradio Space and select ZeroGPU hardware.
2. Upload app.py, requirements.txt, and the Space README from spaces/free-worker/.
3. Configure repository Actions variable HF_SPACE_ID=owner/space-name.
4. Add a read token as repository Actions secret HF_TOKEN to use the
   authenticated 5-minute free-account allowance. Without it, the anonymous
   2-minute allowance applies.
5. Merge the pull request to enable the issue-based ChatGPT trigger.
6. Start with one image request and verify the artifact before attempting video.

Never place access tokens in chat, source files or workflow inputs.

## Production recommendation

Use ZeroGPU for occasional image assets and short motion tests. For repeatable
documentary output, use generated images as selected keyframes and create most
motion with the existing Frameforge/Blender pipeline. A persistent GPU service
would be needed for predictable throughput; that is not part of the free
architecture. Do not relax footage provenance, rights or final-render quality
checks.
