# FrameForge V2 — Cost and rights policy

## 8. Pre-rendered VFX before heavy rendering

For production VFX, prefer licensed, externally authored, already-rendered footage overlays, PNG/EXR frame packs and sprite sheets. The normal operation is download, validate and composite; do not spend CPU time rebuilding an effect that already exists as a usable pre-rendered asset.

Offline OpenVDB/EmberGen/Blender volumetric simulations are last-resort options only. They are disabled by default and require explicit approval or a documented shot requirement that no suitable pre-rendered asset can satisfy. Target less than five minutes for the first preview and prefer zero effect-render time.

For Mixkit, FrameForge uses Apify Actor hipersoft/mixkit-scraper. The supplied starting price is USD 0.0015 per item. The automated search is limited to ten results (approximately USD 0.015 at that rate) and applies an API-side hard cap of USD 0.02 per run. Only an explicitly Free License item is eligible. A 24-hour metadata cache reduces duplicate paid queries.

Keep original stock binaries in temporary render storage, not the Git repository or delivery artifact, unless redistribution is explicitly permitted. Preserve creator, item page, exact licence, intended use, restrictions, attribution and review date in the manifest and delivery credits. Check the individual asset licence; provider-wide marketing pages are not enough.

Use provider-documented APIs or returned download URLs only. Never bypass access restrictions. See FF_V2_IMPORTED_VFX_POLICY.md and assets/vfx-pipeline-policy.json.
