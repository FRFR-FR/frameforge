---
title: Frameforge 5-second Image-to-Video Animator
emoji: 🎬
colorFrom: blue
colorTo: red
sdk: gradio
python_version: "3.10"
app_file: app.py
pinned: false
---

# Frameforge Hugging Face image-to-video worker

This is the existing private Gradio Space worker deployed from the
`FRFR-FR/frameforge` repository. It is controlled by the existing
`HF_SPACE_ID` Actions variable and `HF_TOKEN` Actions secret.

## API

- Endpoint: `/generate_video_from_image`
- Inputs: starting image (file), motion prompt (string), seed (integer)
- Model: `Wan-AI/Wan2.1-I2V-14B-720P-Diffusers`
- Output: MP4, target 1280×720 landscape, 16 fps
- Duration: 81 frames / approximately 5.06 seconds
- No captions, subtitles, UI or watermark are requested by the worker.

The image is resized while preserving its aspect ratio to fit the 720p pixel
area. The prompt should describe the motion only and instruct the model to keep
the source character identities and composition stable.

## Existing deployment configuration

1. Actions variable: `HF_SPACE_ID`, formatted as `owner/space-name`.
2. Actions secret: `HF_TOKEN`, with write access to the private Space.
3. The same token authenticates the existing Gradio API client. Never put the
   token in workflow inputs, logs or source files.
4. Deployment uses the pre-existing private ZeroGPU Space; it does not create
   an Inference Provider account or a new paid third-party endpoint.

## Compute constraints

The worker runs through the existing Hugging Face ZeroGPU configuration.
Authenticated free accounts have a documented daily GPU quota; the quota,
queue, model cold-start and GPU memory determine whether a request completes.
The function is capped at 240 seconds. A five-second 14B image-to-video job is
compute-intensive and a successful run is not guaranteed. The workflow does
not evade limits or retry endlessly.

## Model and licence

The model card identifies Wan2.1 I2V 14B 720P Diffusers and Apache-2.0.
See https://huggingface.co/Wan-AI/Wan2.1-I2V-14B-720P-Diffusers.
