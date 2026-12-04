"""Lightweight tests for the Qwen3 VoiceDesign FrameForge V2 policy."""
from __future__ import annotations

import json
from pathlib import Path
import unittest

import numpy as np

from tools.frameforge_qwen3_tts import (
    DEFAULT_CONFIG,
    Qwen3Narrator,
    canonical_emotion,
    chunk_text,
    load_tts_config,
    split_emotion_segments,
)


class FakeVoiceDesignModel:
    def __init__(self):
        self.calls = []
        self.model = type("ModelInfo", (), {"tts_model_type": "voice_design"})()

    def generate_voice_design(self, *, text, language, instruct, non_streaming_mode, max_new_tokens):
        self.calls.append({
            "text": text,
            "language": language,
            "instruct": instruct,
            "non_streaming_mode": non_streaming_mode,
            "max_new_tokens": max_new_tokens,
        })
        return [np.full(2400, 0.08, dtype=np.float32)], 24000


class FrameForgeQwen3TTSTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = load_tts_config(DEFAULT_CONFIG)

    def test_config_is_qwen3_voice_design_and_uses_urgent_profile(self):
        self.assertEqual(self.config["engine"], "qwen3")
        self.assertTrue(self.config["model_id"].endswith("-VoiceDesign"))
        self.assertEqual(self.config["voice_profile"], "urgent_raspy_midrange")

    def test_only_four_approved_emotion_styles_are_enabled(self):
        self.assertEqual(
            set(self.config["allowed_emotions"]),
            {"curious_conversational", "reflective_somber", "urgent_intense", "neutral_documentary"},
        )
        self.assertNotIn("cinematic_excited", self.config["allowed_emotions"])

    def test_cinematic_excited_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "disabled"):
            canonical_emotion("cinematic excited", self.config)

    def test_short_emotion_aliases_are_supported(self):
        self.assertEqual(canonical_emotion("curious", self.config), "curious_conversational")
        self.assertEqual(canonical_emotion("reflective", self.config), "reflective_somber")
        self.assertEqual(canonical_emotion("urgent", self.config), "urgent_intense")

    def test_inline_markers_change_emotion_and_are_removed(self):
        segments = split_emotion_segments(
            "Opening line. [[emotion:curious]]A question follows. [[emotion:urgent]]Now the reveal.",
            config=self.config,
        )
        self.assertEqual(
            [x.emotion for x in segments],
            ["neutral_documentary", "curious_conversational", "urgent_intense"],
        )
        self.assertEqual(
            [x.text for x in segments],
            ["Opening line.", "A question follows.", "Now the reveal."],
        )

    def test_unmarked_text_defaults_to_neutral_documentary(self):
        self.assertEqual(
            split_emotion_segments("Plain narration.", config=self.config)[0].emotion,
            "neutral_documentary",
        )

    def test_blue_beetle_narration_uses_all_four_approved_styles(self):
        narration_path = Path(__file__).resolve().parents[1] / "projects" / "blue-beetle-documentary" / "narration.txt"
        text = narration_path.read_text(encoding="utf-8")
        styles = {segment.emotion for segment in split_emotion_segments(text, config=self.config)}
        self.assertEqual(styles, set(self.config["allowed_emotions"]))
        self.assertNotIn("cinematic_excited", styles)

    def test_blue_beetle_voice_choice_selects_the_supplied_style_reference(self):
        choice_path = Path(__file__).resolve().parents[1] / "projects" / "blue-beetle-documentary" / "voice-choice.json"
        choice = json.loads(choice_path.read_text(encoding="utf-8"))
        self.assertEqual(choice["engine"], "qwen3")
        self.assertEqual(choice["model_id"], self.config["model_id"])
        self.assertEqual(choice["voice_profile"], "urgent_raspy_midrange")

    def test_narrator_uses_one_voice_identity_with_style_specific_instructions(self):
        fake = FakeVoiceDesignModel()
        narrator = Qwen3Narrator(model=fake)
        audio, sample_rate, report = narrator.synthesize_markup(
            "[[emotion:curious]]A curious sentence. [[emotion:urgent]]An urgent sentence."
        )
        self.assertEqual(sample_rate, 24000)
        self.assertGreater(len(audio), 0)
        self.assertEqual(
            [item["emotion"] for item in report],
            ["curious_conversational", "urgent_intense"],
        )
        self.assertEqual(len(fake.calls), 2)
        identity = self.config["voice_identity_instruction"]
        self.assertTrue(all(call["instruct"].startswith(identity) for call in fake.calls))
        self.assertNotEqual(fake.calls[0]["instruct"], fake.calls[1]["instruct"])

    def test_chunking_preserves_all_words(self):
        source = "This is sentence one. This is sentence two with additional words."
        self.assertEqual(" ".join(chunk_text(source)), source)

    def test_long_sentences_are_chunked_without_losing_text(self):
        source = " ".join([f"word{i}" for i in range(160)]) + "."
        chunks = chunk_text(source, max_characters=100)
        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(len(part) <= 100 for part in chunks))
        self.assertEqual(" ".join(chunks), source)


if __name__ == "__main__":
    unittest.main(verbosity=2)
