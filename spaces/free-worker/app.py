---
title: Frameforge Free Image and Video Worker
emoji: 🎬
colorFrom: blue
colorTo: red
sdk: gradio
app_file: app.py
pinned: false
---

import os
import secrets
import tempfile
from pathlib import Path

import gradio as gr
import spaces
import torch
from diffusers import (
    AutoencoderKLWan,
    AutoPipelineForText2Image,
    UniPCMultistepScheduler,
    WanPipeline,
)
from diffusers.utils import export_to_video

# The default image model is fast, but its model card points commercial users
# to Stability AI's separate license. Review that license before monetized use.
IMAGE_MODEL_ID = os.getenv("IMAGE_MODEL_ID", "stabilityai/sd-turbo")
VIDEO_MODEL_ID = os.getenv(
    "VIDEO_MODEL_ID", "Wan-AI/Wan2.1-T2V-1.3B-Diffusers"
)

# ZeroGPU emulates CUDA during startup so models can be placed on CUDA here.
# This follows Hugging Face's recommended module-level loading pattern.
image_pipe = AutoPipelineForText2Image.from_pretrained(
    IMAGE_MODEL_ID,
    torch_dtype=torch.float16,
)
image_pipe.to("cuda")

video_vae = AutoencoderKLWan.from_pretrained(
    VIDEO_MODEL_ID,
    subfolder="vae",
    torch_dtype=torch.float32,
)
video_pipe = WanPipeline.from_pretrained(
    VIDEO_MODEL_ID,
    vae=video_vae,
    torch_dtype=torch.bfloat16,
)
video_pipe.scheduler = UniPCMultistepScheduler.from_config(
    video_pipe.scheduler.config,
    flow_shift=5.0,
)
video_pipe.to("cuda")


def _validate(prompt: str, seed: int) -> tuple[str, int]:
    prompt = (prompt or "").strip()
    if not prompt:
        raise gr.Error("Enter a prompt before starting generation.")
    if len(prompt) > 1200:
        raise gr.Error("Keep prompts to 1,200 characters or fewer.")
    seed = int(seed)
    if seed < -1:
        raise gr.Error("Seed must be -1 (random) or a non-negative integer.")
    if seed == -1:
        seed = secrets.randbelow(2**31 - 1)
    return prompt, seed


@spaces.GPU(duration=45)
def generate_image(prompt: str, seed: int):
    prompt, seed = _validate(prompt, seed)
    generator = torch.Generator(device="cuda").manual_seed(seed)
    image = image_pipe(
        prompt=prompt,
        height=512,
        width=512,
        num_inference_steps=4,
        guidance_scale=0.0,
        generator=generator,
    ).images[0]

    output_dir = Path(tempfile.mkdtemp(prefix="frameforge_image_"))
    output_path = output_dir / f"image_{seed}.png"
    image.save(output_path, format="PNG")
    return str(output_path)


@spaces.GPU(duration=120)
def generate_video(prompt: str, seed: int):
    prompt, seed = _validate(prompt, seed)
    generator = torch.Generator(device="cuda").manual_seed(seed)

    # Deliberately short 480p output: the free daily GPU allowance is small.
    result = video_pipe(
        prompt=prompt,
        negative_prompt=(
            "text, captions, subtitles, watermark, logo, low quality, "
            "blurry, distorted motion, frozen subject"
        ),
        height=480,
        width=832,
        num_frames=17,
        num_inference_steps=12,
        guidance_scale=5.0,
        generator=generator,
    )
    frames = result.frames[0]

    output_dir = Path(tempfile.mkdtemp(prefix="frameforge_video_"))
    output_path = output_dir / f"video_{seed}.mp4"
    export_to_video(frames, str(output_path), fps=16)
    return str(output_path)


with gr.Blocks(title="Frameforge Free Generation Worker") as demo:
    gr.Markdown(
        "# Frameforge image and video worker\n"
        "Short experimental generations on shared GPU capacity. "
        "Availability and free-tier quotas are controlled by Hugging Face."
    )
    with gr.Tab("Image"):
        image_prompt = gr.Textbox(
            label="Prompt",
            lines=4,
            placeholder="Describe the image...",
        )
        image_seed = gr.Number(label="Seed (-1 = random)", value=-1, precision=0)
        image_button = gr.Button("Generate image")
        image_output = gr.Image(label="Generated image", type="filepath")
        image_button.click(
            fn=generate_image,
            inputs=[image_prompt, image_seed],
            outputs=image_output,
            api_name="generate_image",
        )

    with gr.Tab("Video"):
        video_prompt = gr.Textbox(
            label="Prompt",
            lines=4,
            placeholder="Describe a short moving scene...",
        )
        video_seed = gr.Number(label="Seed (-1 = random)", value=-1, precision=0)
        video_button = gr.Button("Generate short video")
        video_output = gr.Video(label="Generated video")
        video_button.click(
            fn=generate_video,
            inputs=[video_prompt, video_seed],
            outputs=video_output,
            api_name="generate_video",
        )

demo.queue(max_size=4, default_concurrency_limit=1).launch(show_error=True)
