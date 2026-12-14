# Free AI generation architecture

## Status

The Frameforge branch includes:
- A GitHub Actions orchestrator for image/video generation.
- A private Hugging Face Gradio Space worker template at spaces/free-worker/.
- A deployment script and workflow that create/update the private Space and request ZeroGPU hardware.
- An issue-based chat trigger, restricted to repository owners, members and collaborators.

The worker code is prepared but has not been deployed to a Hugging Face Space
or run against a real GPU. The pull request must be merged before these
workflows become active on the default branch.

## Output specifications

| Job | Model | Resolution | Configuration |
|---|---|---:|---|
| Image | SDXL Base 1.0 | 1280×720 | Direct 16:9 render, 25 steps |
| Video | Wan 2.1 T2V-14B Diffusers | 1280×720 | Native 720p, 17 frames at 16 fps (about 1.06 seconds), 12 steps |

The 14B Wan text-to-video model is selected because the official Wan model
matrix lists it for 720p; Wan T2V 1.3B is listed for 480p. The worker uses
Diffusers group offloading on the text encoder and transformer plus VAE
slicing/tiling to reduce peak memory pressure.

## Free-tier limits

Hugging Face ZeroGPU currently documents 5 GPU-minutes/day for authenticated
free accounts and 2 minutes/day for unauthenticated users. The quota is shared
across ZeroGPU Spaces and resets 24 hours after first GPU use. The default
large allocation has 48 GB VRAM. A full 96 GB xlarge allocation costs twice
the quota and is not requested by this project.

This means the 720p video path is experimental on the free tier. Its GPU
runtime ceiling is 240 seconds, which could consume most or all of a free
account's daily allocation; the actual render may be faster, or it may fail
from memory, queue, cold-start or time limits. It is not unlimited or
guaranteed. The still-image path has a 90-second ceiling.

## Deployment

1. Add GitHub Actions variable HF_SPACE_ID=owner/space-name.
2. Add a Hugging Face token with Spaces write access as Actions secret HF_TOKEN.
3. Run the Deploy free AI worker workflow. It creates or updates a private
   Gradio Space and requests the ZeroGPU hardware tier.
4. Wait for the build and model downloads, then verify the two API endpoints.
5. Merge the pull request to activate the workflows in the default branch.

The Space is private; the Actions workflow authenticates with the stored token.
Never place access tokens in chat, source files or workflow inputs.

## Chat trigger

The workflow supports:
1. Manual Actions form (workflow_dispatch).
2. An issue created with a title beginning [AI-GENERATE] and a raw JSON body
   such as {"kind":"image","prompt":"...","seed":-1}.

The issue route is restricted to repository owners, members and collaborators.
On success, a comment links to the workflow run and temporary artifact. A
connected GitHub action can create this issue from ChatGPT after the PR is
merged and the worker is deployed.

## Production recommendation

Use ZeroGPU for occasional 720p images and very short 720p motion tests.
For repeatable documentary output, create most longer motion with Frameforge/
Blender and use generated video selectively. A persistent GPU allocation would
be needed for predictable throughput; that is not part of this free design.
Do not relax footage provenance, rights or final-render quality checks.
