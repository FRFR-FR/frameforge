# Felix the Cat — The Cartoon Superstar the Internet Almost Forgot

**FrameForge V2 documentary build · 20:00 · 1280×720 · 24 fps**

An entertainment-centred nostalgia documentary built around original silent-era Felix shorts, with a fast-moving archival montage, ten animated chapter cards, moving picture-in-picture archival PNGs, new Kokoro Echo narration, original music and original transition SFX.

## Sources
The render pipeline downloads the original picture tracks for:
- [Felix Saves the Day (1922)](https://archive.org/details/FelixTheCat-FelixSavesTheDay1922)
- [Felix Lends a Hand (1922)](https://archive.org/details/FelixTheCat-FelixLendsAHand1922)
- [Felix Revolts (1923)](https://archive.org/details/FelixTheCat-FelixRevolts1923)

The Internet Archive item pages identify these historical source films as Public Domain. The pipeline records the item page and source file details. Source-film audio is muted; the final soundtrack is newly created for this project. Public-domain status can vary by territory. This does not grant rights to later Felix TV productions, modern artwork, character branding or trademarks. Review rights for the intended publication territory before monetisation.

## Edit design
- Curiosity-gap cold open and ten topic chapters.
- New title-card graphics built from real archival stills.
- A new visual cut approximately every ten seconds.
- Gentle camera push-ins and pans, archival framing, vignette, sharpening and restrained film grain.
- Floating framed PNG stills as picture-in-picture overlays.
- Original synthesized underscore with voice-led ducking and original chapter transition stingers.
- H.264/AAC delivery, no source-film soundtrack.

## Build
The workflow `.github/workflows/ff-v2-felix-nostalgia.yml` downloads the listed Internet Archive source pictures, synthesizes narration with Kokoro Echo, builds the full-length edit, validates the editable V2 project and MP4, then uploads a reviewable artifact.

The editable timeline is `build/felix-nostalgia/frameforge-v2-project.json` in the workflow artifact. The final MP4, credits, contact sheet, thumbnail, voice master, source films, and used stills are included. Temporary encoded segments are excluded from the artifact.

## Editorial chapter list
1. The Cat Who Was Everywhere
2. Before Felix Was Felix
3. The Creator Mystery
4. Why the Gags Still Work
5. The First Cartoon Merchandising Machine
6. A Very Strange Little World
7. How the Films Were Made
8. The Sound Revolution Changes Everything
9. The Cat Comes Back
10. Why Felix Still Matters
