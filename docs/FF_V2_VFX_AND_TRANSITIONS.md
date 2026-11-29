# FrameForge V2 — VFX and transitions

## Production default: pre-rendered VFX first

Use the priority in FF_V2_IMPORTED_VFX_POLICY.md and assets/vfx-pipeline-policy.json.

1. Find a matching ready-made VFX overlay, footage plate, frame pack or sprite sheet.
2. Confirm the individual asset licence allows the intended use, including monetised video.
3. Find and download Mixkit clips using Apify Actor hipersoft/mixkit-scraper; inspect the returned item-level licence and creator details.
4. Download only the chosen asset through the Actor-provided direct file URL; preserve source, creator, licence and item-page metadata.
5. Composite with the correct alpha, luma, chroma or black-matte key and preview multiple frames.
6. Encode with FFmpeg or the lightest suitable compositor.

Do not render an equivalent OpenVDB/volume simulation when a suitable pre-rendered asset exists. Offline 3D/VDB work is disabled by default and requires explicit approval.

## Portrait fire-test implementation

The 10-second portrait demonstration uses:
- BiRefNet to create the isolated transparent portrait;
- the original portrait as a separate, ungraded background layer;
- the established red grade and bottom-to-top reveal on the isolated portrait only;
- one Mixkit Free License video returned by the Apify scraper and composited as a keyed overlay;
- FFmpeg H.264 encoding at 1280x720, 24 FPS and exactly 240 frames.

The original stock clip is kept in temporary storage and excluded from the delivery artifact. Its item page, creator and item-level licence are recorded in CREDITS.txt and technical-report.json. This pipeline does not install Blender or render VDB volumes.

The Apify API token is read only from the GitHub Actions secret APIFY_API_TOKEN. Do not hard-code it. The workflow is manual-only to avoid unintentional paid Actor runs. It uses a 10-item maximum, a USD 0.02 API charge cap, and a 24-hour search-result cache.
