# Frameforge Hugging Face image-to-video setup

This keeps the existing private Gradio Space integration:
- Actions variable: `HF_SPACE_ID`
- Actions secret: `HF_TOKEN`
- API endpoint: `/generate_video_from_image`
- Dispatch client: `gradio_client.Client`
- Model: Wan2.1 I2V 14B 720P Diffusers

The worker accepts a starting image, a motion-only prompt and a seed, then
returns an approximately 5.06-second MP4 (81 frames at 16 fps). The model is
loaded from its public Hugging Face repository into the same private Space;
the Space token is never included in the prompt or artifacts.

Run the dedicated workflow **Frameforge — Hugging Face 5-second image-to-video
test**. The default smoke test uses the public astronaut reference image from
the official Diffusers examples. To test a different image, use the workflow's
`image_url` input. Keep private images private; do not use public URLs for
sensitive material.
