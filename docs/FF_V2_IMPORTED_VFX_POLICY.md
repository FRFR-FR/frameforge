# FrameForge V2 — Pre-rendered VFX-first production policy

**Default:** use a ready-made, pre-rendered VFX asset and composite it. Do not launch a heavyweight 3D simulation or recreate an effect if a suitable licensed overlay, footage plate, PNG frame pack, EXR sequence or sprite sheet already exists.

## Required source priority

1. User-supplied, already-rendered effects or frame packs with documented permission.
2. Licensed, pre-rendered VFX packs: transparent MOV/WebM, keyed MP4, PNG sequences, EXR sequences and sprite sheets.
3. Licensed stock VFX footage/plates (fire, smoke, sparks, light, weather and transitions).
4. Prebuilt real-time 3D assets or baked animation, only when a pre-rendered asset cannot meet the shot requirement.
5. Offline 3D simulation and volume rendering (OpenVDB, EmberGen caches, Blender volume passes or custom particle simulations) as a **last resort**.

This priority is recorded in assets/vfx-pipeline-policy.json. When a suitable pre-rendered match exists, do not launch an equivalent VDB or particle simulation.

## Default-pipeline limits

- Ordinary VFX-overlay jobs do not install Blender or extract VDB archives.
- Offline volumetric rendering is disabled by default. Require explicit approval or document why no suitable pre-rendered asset can satisfy the shot.
- Target less than five minutes for the first preview; the preferred VFX route has no 3D effect-render phase.
- If a provider blocks automated download, do not work around the restriction. Use a different provider with an accessible, documented download/API route or report the blocker.
- Do not substitute unrelated footage silently. Preview the effect for direction of motion, subject fit, framing, loop points and keying quality.
- Limit automatic retries to one asset-level retry. If that fails, report the blocker instead of repeating an expensive render.

## Mixkit discovery and downloads through Apify

FrameForge uses the community Actor `hipersoft/mixkit-scraper` through Apify's documented REST API. The Actor returns title, source item page, creator, licence, tags, duration, orientation, popularity metadata and direct video file links. The integration requests video assets only and limits each paid run to no more than 10 results.

- GitHub Actions secret: `APIFY_API_TOKEN`. Never paste the token in code, chat, command output or repository files.
- Actor input fields: `searchQueries`, `types: ["video"]`, `orientation`, `minDuration`, `maxDuration`, and `maxItems`.
- Billing cap: `maxTotalChargeUsd=0.02` on the Apify run URL; it is separate from the Actor JSON input.
- At the supplied starting rate of USD 0.0015 per item, 10 results are approximately USD 0.015 before any subscription discount. The hard API charge cap is USD 0.02 per run.
- Search metadata is cached for 24 hours to avoid duplicate paid searches. The original video is downloaded only to a temporary render directory.
- Only individual items whose returned licence field explicitly identifies a Free License are eligible; Restricted License and unknown licence records are rejected. Check the item page before publication, especially for monetised video.
- The direct file URL must be one returned by the Actor. If it is inaccessible, stop and report the failure; never bypass access controls.
- The original stock file is excluded from the final artifact unless its licence explicitly permits standalone redistribution.

Actor page: https://apify.com/hipersoft/mixkit-scraper
Actor documentation: https://apify.com/hipersoft/mixkit-scraper.md
Mixkit licence information: https://mixkit.co/license/

## Cut-outs and selective grading

Background removal must produce a genuine alpha channel. A red/blue/green grade intended for a person or object must be applied only to that isolated alpha layer, never to the full rectangular source image. Keep the original background on a separate ungraded layer.

For recognisable public figures, clearly identify staged effects as simulated and do not imply the visual effect is authentic documentary footage.

## Quality gate

A render is not complete until the MP4 is inspected at multiple timestamps; the effect is visible, correctly keyed and framed; the subject matte has no black rectangle or halo; the red reveal remains on the isolated subject and travels in the intended direction; duration/frame-rate/frame-count validation passes; and source/licence details are present in delivery credits. A workflow success flag alone does not satisfy visual review.
