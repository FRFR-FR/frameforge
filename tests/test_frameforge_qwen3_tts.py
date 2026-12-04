"""Tests for the Qwen3-only FrameForge V2 narration policy.

Keep this suite lightweight: it tests policy without downloading model weights.
"""
from __future__ import annotations
from pathlib import Path
import unittest
from tools.frameforge_qwen3_tts import DEFAULT_CONFIG, canonical_emotion, chunk_text, load_tts_config, split_emotion_segments

class FrameForgeQwen3TTSTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = load_tts_config(DEFAULT_CONFIG)

    def test_config_is_qwen3_only_and_uses_ryan_by_default(self):
        self.assertEqual(self.config["engine"], "qwen3")
        self.assertEqual(self.config["default_speaker"], "Ryan")

    def test_only_four_approved_emotion_styles_are_enabled(self):
        self.assertEqual(set(self.config["allowed_emotions"]), {"curious_conversational", "reflective_somber", "urgent_intense", "neutral_documentary"})
        self.assertNotIn("cinematic_excited", self.config["allowed_emotions"])

    def test_short_emotion_aliases_are_supported(self):
        self.assertEqual(canonical_emotion("curious", self.config), "curious_conversational")
        self.assertEqual(canonical_emotion("reflective", self.config), "reflective_somber")

    def test_cinematic_excited_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "disabled"):
            canonical_emotion("cinematic excited", self.config)

    def test_inline_markers_change_emotion_and_are_removed(self):
        segments = split_emotion_segments("Opening line. [[emotion:curious]]A question follows. [[emotion:urgent]]Now the reveal.", config=self.config)
        self.assertEqual([x.emotion for x in segments], ["neutral_documentary", "curious_conversational", "urgent_intense"])
        self.assertEqual([x.text for x in segments], ["Opening line.", "A question follows.", "Now the reveal."])

    def test_unmarked_text_defaults_to_neutral_documentary(self):
        self.assertEqual(split_emotion_segments("Plain narration.", config=self.config)[0].emotion, "neutral_documentary")


    def test_blue_beetle_narration_uses_all_four_approved_styles(self):
        narration_path = Path(__file__).resolve().parents[1] / "projects" / "blue-beetle-documentary" / "narration.txt"
        text = narration_path.read_text(encoding="utf-8")
        styles = {segment.emotion for segment in split_emotion_segments(text, config=self.config)}
        self.assertEqual(styles, set(self.config["allowed_emotions"]))
        self.assertNotIn("cinematic_excited", styles)

    def test_blue_beetle_voice_choice_is_qwen3_ryan(self):
        import json
        choice_path = Path(__file__).resolve().parents[1] / "projects" / "blue-beetle-documentary" / "voice-choice.json"
        choice = json.loads(choice_path.read_text(encoding="utf-8"))
        self.assertEqual(choice["engine"], "qwen3")
        self.assertEqual(choice["speaker"], "Ryan")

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
