---
title: Frameforge 720p Image and Video Worker
emoji: 🎬
colorFrom: blue
colorTo: red
sdk: gradio
python_version: "3.10"
app_file: app.py
pinned: false
---

# Frameforge 720p ZeroGPU worker

This private Gradio Space is deployed from the Frameforge repository.

## Output specifications

- **Images:** PNG, 1280×720 (16:9), generated with SDXL Base at the requested size.
- **Video:** MP4, native 1280×720 (16:9), Wan 2.1 T2V-14B Diffusers.
- **Video clip length:** approximately 1.06 seconds at 16 fps (17 frames) per job.
- **API names:** /generate_image and /generate_video.
- Each API accepts prompt (string) and seed (integer). Use -1 for a random seed.

The video model is Wan 2.1 T2V-14B because the official Wan model matrix lists
the 14B text-to-video model for 720p; the 1.3B text-to-video model is listed
for 480p. The 14B pipeline uses Diffusers group offloading to reduce VRAM use.

## Deploy

1. Add GitHub Actions variable HF_SPACE_ID with value account-name/space-name.
2. Add secret HF_TOKEN with a Hugging Face token that has write access to Spaces.
3. Run the Deploy free AI worker workflow. It creates or updates a private
   Gradio Space and requests the ZeroGPU hardware tier.
4. Wait for the Space to build and download both model pipelines.
5. Confirm both named endpoints appear in the Space's View API page.

The same token is used by the deployment workflow to upload files and by the
generation workflow to authenticate requests to the private Space. Never paste
the token into chat or commit it.

## Practical limits

Hugging Face currently documents 5 GPU-minutes/day for an authenticated free
account, shared across ZeroGPU Spaces. Unauthenticated use receives 2 minutes.
The quota resets 24 hours after first GPU use.

The image function has a 90-second GPU runtime ceiling. The 720p video function
has a 240-second ceiling and may consume most or all of the free daily allowance.
These are upper limits, not expected render times. Queues, cold starts, model
downloads, memory pressure, dependency conflicts and inference time can prevent
a job from completing. No throughput or successful render is guaranteed.

The video pipeline uses group offloading and VAE slicing/tiling, but 14B video
generation at 720p is compute-intensive. If it exceeds the free allocation's
memory or time limits, the practical choices are a reduced frame count or a
larger paid GPU allocation; the workflow does not bypass quotas.

## Licensing and review

The default image model is stabilityai/stable-diffusion-xl-base-1.0. Review
its model card and OpenRAIL++ terms before publishing or monetizing outputs.
Wan 2.1 T2V-14B Diffusers lists Apache-2.0. Review outputs for quality,
factual accuracy, rights issues and suitability before publication.
