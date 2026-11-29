# FrameForge V2 — Cost and rights policy

## 8. Pre-rendered VFX before heavy rendering

For production VFX, prefer licensed, externally authored, already-rendered footage overlays, PNG/EXR frame packs and sprite sheets. The normal operation is download, validate and composite; do not spend CPU time rebuilding an effect that already exists as a usable pre-rendered asset.

Offline OpenVDB/EmberGen/Blender volumetric simulations are last-resort options only. They are disabled by default and require explicit approval or a documented shot requirement that no suitable pre-rendered asset can satisfy. Target less than five minutes for the first preview and prefer zero effect-render time.

Keep original stock binaries in temporary render storage, not the Git repository or delivery artifact, unless redistribution is explicitly permitted. Preserve creator, item page, exact licence, intended use, restrictions, attribution and review date in the manifest and delivery credits. Check the individual asset licence; provider-wide marketing pages are not enough.

Use provider-documented APIs or download links only. Cache API search responses for the required period, avoid bulk/systematic downloads and never bypass access restrictions. If an automated source returns 403, stop using that endpoint and select a different provider or report the blocker.

See FF_V2_IMPORTED_VFX_POLICY.md and assets/vfx-pipeline-policy.json.
