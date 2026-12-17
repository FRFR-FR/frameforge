# NEON DISTRICT — Asset sources and licence record

The visual material upgrade uses photographic PBR textures and an 8K photographic night-city panorama from **Poly Haven**. The assets are downloaded from the official Poly Haven files API by `tools/neon_district_assets.py`; the exact download URLs, byte sizes and SHA-256 hashes are written to `assets/ASSET_MANIFEST.json`.

All selected Poly Haven assets are released under **CC0 1.0 Universal**. They may be copied, modified and redistributed, including in commercial projects, without attribution.

| Asset | Resolution | Usage in the game |
|---|---:|---|
| Asphalt 02 | 4K diffuse + 2K detail maps | Main roads and the bridge road surface; diffuse, OpenGL normal and roughness maps |
| Concrete Floor 02 | 2K | Ground and pavement surfaces; diffuse, OpenGL normal and roughness maps |
| Concrete Wall 001 | 2K | Building facade material; diffuse, OpenGL normal and roughness maps |
| Metal Plate 02 | 2K | Harbor containers and shelter metalwork; diffuse, OpenGL normal, roughness and metalness maps |
| Modern Buildings Night | 8K | Real photographic equirectangular city environment for sky/background and material reflections; photograph by Greg Zaal |

Official sources:

- [Asphalt 02 — Poly Haven](https://polyhaven.com/a/asphalt_02)
- [Concrete Floor 02 — Poly Haven](https://polyhaven.com/a/concrete_floor_02)
- [Concrete Wall 001 — Poly Haven](https://polyhaven.com/a/concrete_wall_001)
- [Metal Plate 02 — Poly Haven](https://polyhaven.com/a/metal_plate_02)
- [Modern Buildings Night — Poly Haven](https://polyhaven.com/a/modern_buildings_night)
- [Poly Haven licence](https://polyhaven.com/license)

## Scope and remaining original game geometry

This update replaces the major world-surface materials and the procedural sky/reflection environment with real photographic assets. It does **not** falsely label every mesh as replaced: the PULSE GT remains the existing original Blender model, while the building layouts, pedestrians, trees, traffic silhouettes, street furniture and gameplay effects still include original code-generated geometry. These pieces need separate model-by-model sourcing, compatibility checks and performance validation before they can be replaced safely.

The loader uses the downloaded local files rather than hotlinking them at runtime. If an asset is missing or fails to load, the game falls back to its existing materials and still starts. Asset sizes and checksums are tracked in `assets/ASSET_MANIFEST.json`.
