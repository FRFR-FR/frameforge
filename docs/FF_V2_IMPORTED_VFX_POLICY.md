# FrameForge V2 — Pre-rendered VFX-first production policy

**Default:** use a ready-made, pre-rendered VFX asset and composite it. Do not launch a heavyweight 3D simulation or recreate an effect if a suitable licensed overlay, footage plate, PNG frame pack, EXR sequence or sprite sheet already exists.

## Required source priority

1. User-supplied, already-rendered effects or frame packs with documented permission.
2. Licensed, pre-rendered VFX packs: transparent MOV/WebM, keyed MP4, PNG sequences, EXR sequences and sprite sheets.
3. Licensed stock VFX footage/plates (fire, smoke, sparks, light, weather and transitions).
4. Prebuilt real-time 3D assets or baked animation, only when a pre-rendered asset cannot meet the shot requirement.
5. Offline 3D simulation and volume rendering (OpenVDB, EmberGen caches, Blender volume passes or custom particle simulations) as a **last resort**.

This priority is recorded in the machine-readable assets/vfx-pipeline-policy.json. When a suitable pre-rendered match exists, do not launch an equivalent VDB or particle simulation.

## Default-pipeline limits

- Ordinary VFX-overlay jobs do not install Blender or extract VDB archives.
- Offline volumetric rendering is disabled by default. Require explicit approval or document why no suitable pre-rendered asset can satisfy the shot.
- Target less than five minutes for the first preview; the preferred VFX route has no 3D effect-render phase.
- If a provider blocks automated download, do not work around the restriction. Use a different provider with an accessible, documented download/API route or report the blocker.
- Do not substitute unrelated footage silently. Preview the effect for direction of motion, subject fit, framing, loop points and keying quality.
- Limit automatic retries to one asset-level retry. If that fails, report the blocker instead of repeating an expensive render.

## Source checks and licensing

For every chosen asset, record its exact title/ID, creator, item page, provider, item-specific licence and licence URL, commercial/monetised-use rights, restrictions, attribution requirements, account/API requirement, resolution, frame rate, duration, file size and review date. Provider-wide marketing pages do not replace an individual asset licence.

Pixabay's video API returns a source page and selectable video variants. Its API documentation asks API users to cache search responses for 24 hours and avoid systematic mass downloads. FrameForge therefore makes one narrowly scoped lookup, caches the result for 24 hours and downloads only the selected effect. The original stock binary stays in temporary render storage and is not uploaded as a standalone asset.

Pixabay's Content License permits free use and adaptation subject to its prohibited-use terms and third-party rights. Record the individual item page and creator even though attribution is generally not required. Review the actual item and avoid misleading or deceptive use.

Mixkit and other stock sites can have different licences for different items. Check the specific clip page. If automated downloads are blocked, use the provider's permitted route or choose a different source; do not work around HTTP 403 or account gates.

## Cut-outs and selective grading

Background removal must produce a genuine alpha channel. A red/blue/green grade intended for a person or object must be applied only to that isolated alpha layer, never to the full rectangular source image. Keep the original background on a separate ungraded layer.

For recognisable public figures, clearly identify staged effects as simulated and do not imply the visual effect is authentic documentary footage.

## Quality gate

A render is not complete until the MP4 is inspected at multiple timestamps; the effect is visible, correctly keyed and framed; the subject matte has no black rectangle or halo; the red reveal remains on the isolated subject and travels in the intended direction; duration/frame-rate/frame-count validation passes; and source/licence details are present in delivery credits. A workflow success flag alone does not satisfy visual review.
