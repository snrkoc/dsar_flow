import unittest

import ai


def fake_chat(answer):
    """Stands in for the model, so tests run without Ollama."""
    return lambda **kwargs: {"message": {"content": answer}}


class ClassifyTests(unittest.TestCase):
    def test_valid_label(self):
        self.assertEqual(ai.classify("text", fake_chat('{"label": "erasure"}')), "erasure")

    def test_unknown_label_is_unclear(self):
        self.assertEqual(ai.classify("text", fake_chat('{"label": "approve"}')), "unclear")

    def test_broken_answer_is_unclear(self):
        self.assertEqual(ai.classify("text", fake_chat("sure!")), "unclear")

    def test_empty_text(self):
        with self.assertRaises(ValueError):
            ai.classify("  ", fake_chat('{"label": "access"}'))


if __name__ == "__main__":
    unittest.main()
