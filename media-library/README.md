# Meme + MCU Reference Library

This is the starter catalogue for a target library of 10,000 distinct meme/reaction-media references, with a separate MCU reference section.

## Current build policy

- Catalogue records are not the same as downloaded media files. Counts must always be reported separately.
- Every record has a stable ID, title, aliases, tags, intended reaction/use, source URL, source ID, rights status, and media status.
- `link_only` means the source is indexed but no file is bundled.
- `rights_to_check` means the creator/licence/reuse basis has not been verified.
- Actual media files enter a ZIP only after a human records an approval in `approved_assets.csv` and places the file under `approved-media/`.
- No source is treated as reusable merely because it is accessible or does not display a paid licence.
- No duplicates are counted as new items. The builder uses stable IDs and source URLs to avoid false inflation.

## Main sections

- `seed/meme_catalog.csv`: recognisable starter meme templates and aliases.
- `seed/mcu_clip_references.csv`: official MCU/Marvel reference sources; metadata and links only.
- `generated/meme_catalog.generated.csv`: metadata collected from public search APIs. No image or video binaries are downloaded by the collector.
- `approved-media/`: files that have been independently checked and approved for inclusion.
- `approved_assets.csv`: approval and attribution ledger for local files.

## Sources and limits

- Imgflip's free endpoint exposes its current top meme templates as metadata. Its terms state that accessing the service does not grant IP rights to content; each template remains a rights-check item.
- Openverse indexes works reported as Creative Commons or public domain. Its documentation cautions that licence data can be inaccurate and must be checked at the original source. Its API also limits anonymous pagination and prohibits scraping, so the collector makes a small, query-led set of searches rather than attempting a bulk scrape.
- Wikimedia Commons is useful for individually checked public-domain/CC works, but each file's page must be checked.
- MCU sources are indexed for discovery only. No movie/episode footage, GIF, audio or image is downloaded by this project.
- Yarn.co is listed as a metadata-only discovery source. Its current terms and per-item content provenance still need review; this project does not assume bulk downloading or permission to reproduce clip files. Do not confuse Yarn.co with the separate Yarn.so service.

## Run

The GitHub Actions workflow **Build meme + MCU catalogue ZIP** can be run manually from the Actions tab. It builds a metadata catalogue ZIP and uploads it as an artifact. The first run is a starter catalogue, not a 10,000-item or 5 GB media archive.

## Rights ledger fields

For each local file, add one row to `approved_assets.csv`:
- `asset_id`: matching catalogue ID.
- `local_path`: path under `media-library/approved-media/`.
- `source_url`: original work page, not a direct CDN guess.
- `license`: exact licence name/version or written permission.
- `license_url`: licence text or permission record.
- `attribution`: exact attribution required by the licence.
- `approval_status`: set to `approved` only after checking the individual asset and intended use.

A missing or unclear licence stays metadata-only. Fair use/fair dealing is context-specific and is not used as an automatic bulk-download permission.
