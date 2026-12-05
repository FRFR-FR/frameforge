---
title: Frameforge Free Image and Video Worker
emoji: 🎬
colorFrom: blue
colorTo: red
sdk: gradio
python_version: "3.10"
app_file: app.py
pinned: false
---

# Frameforge ZeroGPU worker

This directory is a deployable Hugging Face Gradio Space template. Upload the
contents of this directory to a new Hugging Face Space configured for Gradio
and ZeroGPU.

## API contract

- /generate_image(prompt, seed) returns a PNG file.
- /generate_video(prompt, seed) returns an MP4 file.
- Pass seed=-1 for a random seed or a non-negative integer for reproducibility.

The default image model is stabilityai/sd-turbo. Its model card directs
commercial users to Stability AI's separate license. Review that license
before monetized use. The default video model is
Wan-AI/Wan2.1-T2V-1.3B-Diffusers; read its model card and applicable terms.
You can change either model using Space variables IMAGE_MODEL_ID and
VIDEO_MODEL_ID, but not every alternative will fit a free worker.

## Deploy

1. Create a Hugging Face Gradio Space.
2. In Space Settings → Hardware, select ZeroGPU.
3. Upload app.py, requirements.txt, and this README.
4. Wait for the Space to build and download model weights.
5. Confirm both named endpoints appear in the Space's View API page.
6. Set GitHub Actions variable HF_SPACE_ID to account-name/space-name.
7. Add a Hugging Face read token as the GitHub Actions secret HF_TOKEN.
   A token is needed to use your authenticated free-account quota (currently
   5 GPU minutes/day). Without it, requests use the unauthenticated allowance
   (currently 2 GPU minutes/day). Never paste the token into chat or commit it.

## Practical limits

Hugging Face currently documents 5 GPU-minutes/day for a free authenticated
account, shared across ZeroGPU Spaces, with medium queue priority. Unauthenticated
usage is 2 GPU-minutes/day. The quota resets 24 hours after first use.

The image endpoint is configured for a single 512×512 image in four steps.
The video endpoint is configured for a very short 480p clip (17 frames at 16 fps,
roughly one second) with 12 inference steps. That video may still time out or
consume a substantial share of the daily allowance. These settings are best
effort, not guaranteed generation times or output quality.

Both model pipelines load during Space startup. The first build can take a long
time because weights must be downloaded. Cold starts, queue delays, model
changes, dependency incompatibilities, quota exhaustion and GPU errors can all
prevent a job from completing. The worker does not bypass quotas or retry
endlessly.

## Licensing and output review

Model licenses are separate from this code. Check the model card and any
additional terms for each model before publishing or monetizing generated
outputs. Review outputs for factual accuracy, rights issues, artifacts and
suitability before use.
