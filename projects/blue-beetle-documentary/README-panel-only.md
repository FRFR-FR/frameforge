# Blue Beetle: Before the Scarab — Panel-only remake

This remake is designed to use **authentic comic-panel artwork for every video frame**. The 21 curated panel crops are full-bleed, with slow camera motion and editorial cuts. There are no title cards, generated backgrounds, custom motion graphics, logos, overlays, captions or on-screen credits.

- 12 minutes, 1280×720, 24 fps
- 42 shots built from 21 individually selected panel crops
- Maximum two appearances of any individual crop
- Authentic comic pages are the only picture source
- Source and creator credits are in the production pack, not on the video
- Final narration voice is selected after listening to the separate audition samples

## Voice choices

The audition workflow compares three Kokoro voices (Echo, Fenrir and Heart) with two Qwen3-TTS 1.7B CustomVoice readings (Ryan and Aiden). Kokoro is the lightweight baseline; Qwen3-TTS is the recommended test for natural-language control of emotion, emphasis and prosody. The final render workflow stays gated until a voice is selected.

Copy `voice-choice.example.json` to `voice-choice.json`, edit the engine/speaker/style instruction to the chosen sample, then create the `RENDER_PANEL_CUT` marker to start the panel-only render workflow.

## Rights and attribution

The production pack contains the selected-source inventory, identified creators and rights notes. These excerpts are not claimed to be public domain or licensed. A full-panel visual treatment may increase copyright risk compared with brief excerpts; assess the actual final edit and obtain permission where needed before publication.
