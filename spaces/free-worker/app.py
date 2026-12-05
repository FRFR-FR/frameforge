import os
import secrets
import tempfile
from pathlib import Path

from PIL import Image

import gradio as gr
import spaces
import torch
from diffusers import AutoModel, AutoPipelineForText2Image, WanPipeline
from diffusers.hooks.group_offloading import apply_group_offloading
from diffusers.utils import export_to_video
from transformers import UMT5EncoderModel

IMAGE_WIDTH = 1280
IMAGE_HEIGHT = 720
VIDEO_WIDTH = 1280
VIDEO_HEIGHT = 720
VIDEO_FPS = 16
VIDEO_FRAMES = 17  # About 1.06 seconds at 16 fps; keep the free-tier job bounded.

IMAGE_MODEL_ID = os.getenv(
    "IMAGE_MODEL_ID", "stabilityai/stable-diffusion-xl-base-1.0"
)
VIDEO_MODEL_ID = os.getenv(
    "VIDEO_MODEL_ID", "Wan-AI/Wan2.1-T2V-14B-Diffusers"
)

# SDXL Base is used at the requested 16:9 output size, not at 512x512.
image_pipe = AutoPipelineForText2Image.from_pretrained(
    IMAGE_MODEL_ID,
    torch_dtype=torch.float16,
    variant="fp16",
)
image_pipe.to("cuda")
image_pipe.enable_vae_slicing()
image_pipe.enable_vae_tiling()

# Wan 2.1 T2V-14B is the Wan 2.1 text-to-video model documented for native 720p.
# Group offloading reduces peak VRAM demand on ZeroGPU's 48 GB "large" allocation.
text_encoder = UMT5EncoderModel.from_pretrained(
    VIDEO_MODEL_ID,
    subfolder="text_encoder",
    torch_dtype=torch.bfloat16,
)
vae = AutoModel.from_pretrained(
    VIDEO_MODEL_ID,
    subfolder="vae",
    torch_dtype=torch.float32,
)
transformer = AutoModel.from_pretrained(
    VIDEO_MODEL_ID,
    subfolder="transformer",
    torch_dtype=torch.bfloat16,
)

onload_device = torch.device("cuda")
offload_device = torch.device("cpu")
apply_group_offloading(
    text_encoder,
    onload_device=onload_device,
    offload_device=offload_device,
    offload_type="block_level",
    num_blocks_per_group=4,
)
transformer.enable_group_offload(
    onload_device=onload_device,
    offload_device=offload_device,
    offload_type="leaf_level",
    use_stream=True,
)

video_pipe = WanPipeline.from_pretrained(
    VIDEO_MODEL_ID,
    vae=vae,
    transformer=transformer,
    text_encoder=text_encoder,
    torch_dtype=torch.bfloat16,
)
video_pipe.to("cuda")
video_pipe.vae.enable_slicing()
video_pipe.vae.enable_tiling()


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


@spaces.GPU(duration=90)
def generate_image(prompt: str, seed: int):
    prompt, seed = _validate(prompt, seed)
    generator = torch.Generator(device="cuda").manual_seed(seed)
    image = image_pipe(
        prompt=prompt,
        height=IMAGE_HEIGHT,
        width=IMAGE_WIDTH,
        num_inference_steps=25,
        guidance_scale=5.5,
        generator=generator,
    ).images[0]

    # Enforce exact 1280x720 delivery dimensions if a pipeline version rounds
    # the requested dimensions to its internal latent grid.
    if image.size != (IMAGE_WIDTH, IMAGE_HEIGHT):
        image = image.resize(
            (IMAGE_WIDTH, IMAGE_HEIGHT),
            resample=Image.Resampling.LANCZOS,
        )

    output_dir = Path(tempfile.mkdtemp(prefix="frameforge_image_"))
    output_path = output_dir / f"image_{seed}_1280x720.png"
    image.convert("RGB").save(output_path, format="PNG")
    return str(output_path)


@spaces.GPU(duration=240)
def generate_video(prompt: str, seed: int):
    prompt, seed = _validate(prompt, seed)
    generator = torch.Generator(device="cuda").manual_seed(seed)
    result = video_pipe(
        prompt=prompt,
        negative_prompt=(
            "text, captions, subtitles, watermark, logo, low quality, "
            "blurry, distorted motion, frozen subject"
        ),
        height=VIDEO_HEIGHT,
        width=VIDEO_WIDTH,
        num_frames=VIDEO_FRAMES,
        num_inference_steps=12,
        guidance_scale=5.0,
        generator=generator,
    )
    frames = result.frames[0]

    output_dir = Path(tempfile.mkdtemp(prefix="frameforge_video_"))
    output_path = output_dir / f"video_{seed}_1280x720.mp4"
    export_to_video(frames, str(output_path), fps=VIDEO_FPS)
    return str(output_path)


with gr.Blocks(title="Frameforge 720p Image and Video Worker") as demo:
    gr.Markdown(
        "# Frameforge 720p image and video worker\n"
        "Images: 1280×720. Videos: native 1280×720, approximately 1.06 seconds "
        "per generation. Free GPU availability and quotas are controlled by Hugging Face."
    )
    with gr.Tab("720p Image"):
        image_prompt = gr.Textbox(
            label="Prompt",
            lines=4,
            placeholder="Describe the image...",
        )
        image_seed = gr.Number(label="Seed (-1 = random)", value=-1, precision=0)
        image_button = gr.Button("Generate 720p image")
        image_output = gr.Image(label="1280×720 PNG", type="filepath")
        image_button.click(
            fn=generate_image,
            inputs=[image_prompt, image_seed],
            outputs=image_output,
            api_name="generate_image",
        )

    with gr.Tab("720p Video"):
        video_prompt = gr.Textbox(
            label="Prompt",
            lines=4,
            placeholder="Describe a short moving scene...",
        )
        video_seed = gr.Number(label="Seed (-1 = random)", value=-1, precision=0)
        video_button = gr.Button("Generate 720p video")
        video_output = gr.Video(label="1280×720 MP4")
        video_button.click(
            fn=generate_video,
            inputs=[video_prompt, video_seed],
            outputs=video_output,
            api_name="generate_video",
        )

demo.queue(max_size=2, default_concurrency_limit=1).launch(show_error=True)
