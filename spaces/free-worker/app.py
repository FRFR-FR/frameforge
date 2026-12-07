"""Private Hugging Face ZeroGPU image-to-video worker for Frameforge.

The model is loaded from the public Wan repository, while this app is deployed
to the existing private Gradio Space using the repository's HF_SPACE_ID/HF_TOKEN.
"""
import os
import secrets
import tempfile
from pathlib import Path

import gradio as gr
import spaces
import torch
from PIL import Image, ImageOps
from diffusers import AutoModel, AutoencoderKLWan, WanImageToVideoPipeline
from diffusers.hooks.group_offloading import apply_group_offloading
from diffusers.utils import export_to_video
from transformers import CLIPVisionModel, UMT5EncoderModel

MODEL_ID = os.getenv(
    "IMAGE_TO_VIDEO_MODEL_ID",
    "Wan-AI/Wan2.1-I2V-14B-720P-Diffusers",
)
OUTPUT_AREA = 1280 * 720
VIDEO_FPS = 16
VIDEO_FRAMES = 81  # Wan frame constraint: 4n+1; 81 frames = 5.06 seconds.
GPU_TIME_LIMIT_SECONDS = 240

# Load the full image-to-video model on the existing Space. The transformer,
# text encoder and vision encoder are group-offloaded to lower peak VRAM use.
text_encoder = UMT5EncoderModel.from_pretrained(
    MODEL_ID,
    subfolder="text_encoder",
    torch_dtype=torch.bfloat16,
)
image_encoder = CLIPVisionModel.from_pretrained(
    MODEL_ID,
    subfolder="image_encoder",
    torch_dtype=torch.float32,
)
vae = AutoencoderKLWan.from_pretrained(
    MODEL_ID,
    subfolder="vae",
    torch_dtype=torch.float32,
)
transformer = AutoModel.from_pretrained(
    MODEL_ID,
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
apply_group_offloading(
    image_encoder,
    onload_device=onload_device,
    offload_device=offload_device,
    offload_type="block_level",
    num_blocks_per_group=2,
)
transformer.enable_group_offload(
    onload_device=onload_device,
    offload_device=offload_device,
    offload_type="leaf_level",
    use_stream=True,
)

video_pipe = WanImageToVideoPipeline.from_pretrained(
    MODEL_ID,
    text_encoder=text_encoder,
    image_encoder=image_encoder,
    vae=vae,
    transformer=transformer,
    torch_dtype=torch.bfloat16,
)
video_pipe.to("cuda")
video_pipe.vae.enable_slicing()
video_pipe.vae.enable_tiling()


def _validate(prompt: str, seed: int) -> tuple[str, int]:
    prompt = (prompt or "").strip()
    if not prompt:
        raise gr.Error("Enter a motion prompt.")
    if len(prompt) > 1200:
        raise gr.Error("Keep prompts to 1,200 characters or fewer.")
    seed = int(seed)
    if seed < -1:
        raise gr.Error("Seed must be -1 (random) or a non-negative integer.")
    if seed == -1:
        seed = secrets.randbelow(2**31 - 1)
    return prompt, seed


def _fit_input_image(image_path: str):
    if not image_path or not Path(image_path).is_file():
        raise gr.Error("Upload a valid starting image.")
    with Image.open(image_path) as source:
        image = ImageOps.exif_transpose(source).convert("RGB")

    if image.width < 64 or image.height < 64:
        raise gr.Error("The starting image must be at least 64×64 pixels.")

    aspect_ratio = image.height / image.width
    patch = video_pipe.vae_scale_factor_spatial * video_pipe.transformer.config.patch_size[1]
    height = max(patch, round((OUTPUT_AREA * aspect_ratio) ** 0.5) // patch * patch)
    width = max(patch, round((OUTPUT_AREA / aspect_ratio) ** 0.5) // patch * patch)
    image = image.resize((width, height), resample=Image.Resampling.LANCZOS)
    return image, height, width


@spaces.GPU(duration=GPU_TIME_LIMIT_SECONDS)
def generate_video_from_image(image_path: str, prompt: str, seed: int):
    prompt, seed = _validate(prompt, seed)
    image, height, width = _fit_input_image(image_path)
    generator = torch.Generator(device="cuda").manual_seed(seed)

    result = video_pipe(
        image=image,
        prompt=prompt,
        negative_prompt=(
            "frozen subject, still image, no movement, flicker, jitter, "
            "morphing, identity change, duplicate people, extra limbs, "
            "deformed hands, distorted faces, warped background, camera shake, "
            "text, captions, subtitles, watermark, logo, blurry, low quality"
        ),
        height=height,
        width=width,
        num_frames=VIDEO_FRAMES,
        num_inference_steps=8,
        guidance_scale=5.0,
        generator=generator,
    )
    frames = result.frames[0]

    output_dir = Path(tempfile.mkdtemp(prefix="frameforge_i2v_"))
    output_path = output_dir / f"image_to_video_{seed}_{width}x{height}.mp4"
    export_to_video(frames, str(output_path), fps=VIDEO_FPS)
    return str(output_path)


with gr.Blocks(title="Frameforge 720p Image-to-Video Animator") as demo:
    gr.Markdown(
        "# Frameforge image-to-video animator\n"
        "Upload a starting frame and describe only the motion. "
        "The worker preserves the source composition as the generation reference "
        "and returns an approximately five-second MP4."
    )
    source_image = gr.Image(
        label="Starting image",
        type="filepath",
        sources=["upload"],
    )
    motion_prompt = gr.Textbox(
        label="Motion prompt",
        lines=4,
        placeholder=(
            "Only the characters move naturally; preserve their appearance, "
            "clothing, positions and the original background. Keep the camera fixed."
        ),
    )
    seed_input = gr.Number(label="Seed (-1 = random)", value=-1, precision=0)
    generate_button = gr.Button("Animate image")
    video_output = gr.Video(label="Approximately 5-second MP4", format="mp4")
    generate_button.click(
        fn=generate_video_from_image,
        inputs=[source_image, motion_prompt, seed_input],
        outputs=video_output,
        api_name="generate_video_from_image",
    )

demo.queue(max_size=1, default_concurrency_limit=1).launch(show_error=True)
