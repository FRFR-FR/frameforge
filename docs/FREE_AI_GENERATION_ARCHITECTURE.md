# Free AI generation architecture

## Status

The Frameforge branch includes:
- A GitHub Actions orchestrator for image/video generation.
- A private Hugging Face Gradio Space worker template at spaces/free-worker/.
- A deployment script and manual workflow that create/update the private Space.
- An issue-based chat trigger, restricted to repository owners, members and collaborators.

The worker code is prepared but has not been deployed to a Hugging Face Space
or run against a real GPU. The pull request must be merged before these
workflows become active on the default branch.

## Operating model

GitHub Actions is the control plane; a private Hugging Face Space performs
inference. The standard GitHub-hosted runner is CPU-only for this workflow and
never loads the image/video model. The workflow packages the generated file as
a seven-day artifact. Large model weights and generated media are not committed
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

## Deployment

1. Add GitHub Actions variable HF_SPACE_ID=owner/space-name.
2. Add a Hugging Face token with Spaces write access as Actions secret HF_TOKEN.
3. Run the Deploy free AI worker workflow. It creates or updates a private
   Gradio Space and uploads the worker source.
4. In Hugging Face Space Settings → Hardware, select ZeroGPU.
5. Wait for the build and model downloads, then verify the two API endpoints.
6. Merge the pull request to activate the workflows in the default branch.

The Space is private; the Actions workflow authenticates with the stored token.
Never place access tokens in chat, source files or workflow inputs.

## Chat trigger

The workflow supports two trigger methods:

1. Manual Actions form (workflow_dispatch).
2. An issue created with a title beginning [AI-GENERATE] and a raw JSON body
   such as {"kind":"image","prompt":"...","seed":-1}.

The issue route is restricted to repository owners, members and collaborators.
On success, a comment links to the workflow run and temporary artifact. A
connected GitHub action can create this issue from ChatGPT, making the request
chat-initiated after the PR is merged and the worker is deployed.

## Production recommendation

Use ZeroGPU for occasional image assets and short motion tests. For repeatable
documentary output, use generated images as selected keyframes and create most
motion with the existing Frameforge/Blender pipeline. A persistent GPU service
would be needed for predictable throughput; that is not part of the free
architecture. Do not relax footage provenance, rights or final-render quality
checks.
