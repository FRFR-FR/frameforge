# FrameForge V2 — VFX and transitions

## Production default: pre-rendered VFX first

Use the source priority in FF_V2_IMPORTED_VFX_POLICY.md and assets/vfx-pipeline-policy.json.

1. Find a matching ready-made VFX overlay, footage plate, frame pack or sprite sheet.
2. Confirm the individual asset licence allows the intended use, including monetised video.
3. Download only the chosen asset through the provider's documented route; preserve source, creator, licence and item-page metadata.
4. Composite it with the correct alpha, luma, chroma or black-matte key.
5. Preview multiple frames and confirm direction, scale, placement, timing and key quality.
6. Encode with FFmpeg or the lightest suitable compositor.

Do not render an equivalent OpenVDB/volume simulation when a suitable pre-rendered asset exists. Offline 3D/VDB work is disabled by default and requires explicit approval.

## Portrait fire-test implementation

The 10-second portrait demonstration uses:
- BiRefNet to create the isolated transparent portrait;
- the original portrait as a separate, ungraded background layer;
- the established red grade and bottom-to-top reveal on the isolated portrait only;
- one licensed, pre-rendered fire overlay retrieved through Pixabay's video API and composited with a keyed background;
- FFmpeg H.264 encoding at 1280x720, 24 FPS and exactly 240 frames.

The original stock clip is kept in temporary storage and excluded from the delivery artifact. Its item page, creator and licence are recorded in CREDITS.txt and technical-report.json. This pipeline does not install Blender or render VDB volumes.

The Pixabay API key is read only from the GitHub Actions secret PIXABAY_API_KEY. It must never appear in source code, logs, credits or rendered frames. Search responses are cached for 24 hours.
