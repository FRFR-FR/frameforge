# Mixkit Scraper integration (Apify)

## What this integration does

FrameForge uses Apify Actor `hipersoft/mixkit-scraper` to search Mixkit videos and retrieve the metadata and direct file links provided by the Actor. The render pipeline selects one qualifying asset, downloads it into temporary storage, composites it with FFmpeg, and excludes the original stock clip from the delivery artifact.

## Credential setup

1. Create or sign in to an Apify account.
2. Create an API token in Apify Console: https://console.apify.com/settings/integrations
3. In the GitHub repository, open Settings → Secrets and variables → Actions.
4. Create a repository secret named `APIFY_API_TOKEN` and paste the token there.
5. Never commit the token, paste it into chat, or place it in a workflow input.

## Cost guard

The Actor is pay-per-item. The listing supplied for this integration states a starting price of USD 0.0015 per item. The default request uses at most 10 items (about USD 0.015 at that rate) and passes `maxTotalChargeUsd=0.02` as an Apify API query parameter. That API parameter is a billing cap, not an Actor input field.

The workflow is manual-only. Pushing repository code will not start a paid scraper run. Before the first run, review and approve the stated maximum of USD 0.02.

## Search settings

- `searchQueries`: comma-separated workflow input, e.g. fire overlay black background, fire explosion, flames rising.
- `types`: video only.
- `orientation`: horizontal, vertical or any.
- `minDuration`: 3 seconds.
- `maxDuration`: 30 seconds.
- `maxItems`: selected from 5 or 10; code hard-caps at 10.
- `proxyConfiguration.useApifyProxy`: false.

The Actor results are cached for 24 hours by search settings. A cache hit downloads the selected file again without starting another Actor run.

## Licensing

The Actor returns an item-level `license` field. FrameForge rejects records marked Restricted License and records with missing/unknown licence metadata. It accepts only values explicitly indicating a Free License. Check the individual Mixkit item page before publishing, including monetised video rights and any required attribution.

## Failure handling

- If `APIFY_API_TOKEN` is absent, the workflow stops before starting the Actor.
- If the Actor fails or returns no suitable effect, the workflow stops; it will not substitute unrelated media.
- If an Actor-provided direct download URL is blocked, FrameForge reports the HTTP error and does not attempt to bypass it.
- No Blender, OpenVDB, EmberGen or heavy volume rendering is used in this default path.

## Documentation

- Actor: https://apify.com/hipersoft/mixkit-scraper
- Actor README/input schema: https://apify.com/hipersoft/mixkit-scraper.md
- Apify API quickstart: https://apify.com/agents.md
- Apify API reference: https://docs.apify.com/api/v2
- Mixkit licences: https://mixkit.co/license/
