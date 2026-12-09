"""Offline tests for Group 108 / V01 small-context-window challenge.

Run from project root:
    python -m unittest tests.test_task6_context -v
"""
import unittest

from context_manager import ContextManager, PromptTooLong


def word_counter(text):
    # Deterministic test double. Live runs use Gemini count_tokens.
    return len(text.split())


class SmallContextWindowTests(unittest.TestCase):
    def test_keeps_prompt_under_2600_input_tokens_and_reserves_400(self):
        manager = ContextManager(max_total_tokens=3000, reserved_reply=400, history_limit=10)
        history = [{"role": "user", "content": f"old message {i} with extra words"} for i in range(20)]
        prompt, audit = manager.build_prompt(
            word_counter, "System instructions", "Current request", history,
            "preference: Conference A", "Latest tool observation"
        )
        self.assertLessEqual(audit["input_tokens"], 2600)
        self.assertLessEqual(audit["total_with_reserved_reply"], 3000)
        self.assertIn("Current request", prompt)
        self.assertIn("System instructions", prompt)
        self.assertIn("Latest tool observation", prompt)

    def test_removes_oldest_history_before_memory(self):
        manager = ContextManager(max_total_tokens=3000, reserved_reply=400, history_limit=10)
        history = [
            {"role": "user", "content": "oldest " + "word " * 1500},
            {"role": "assistant", "content": "older " + "word " * 1500},
            {"role": "user", "content": "recent message"},
        ]
        prompt, audit = manager.build_prompt(
            word_counter, "instructions", "current request", history,
            "newest memory\noldest memory", "observation"
        )
        self.assertNotIn("user: oldest", prompt)
        self.assertIn("recent message", prompt)
        self.assertTrue(any(x["section"] == "history" for x in audit["removed"]))

    def test_trims_oldest_memory_line_when_history_is_not_enough(self):
        manager = ContextManager(max_total_tokens=3000, reserved_reply=400, history_limit=10)
        memory = "newest " + "word " * 1500 + "\noldest " + "word " * 1500
        prompt, audit = manager.build_prompt(
            word_counter, "instructions", "current request", [], memory, "observation"
        )
        self.assertIn("newest", prompt)
        self.assertNotIn("oldest", prompt)
        self.assertTrue(any(x["section"] == "memory" for x in audit["removed"]))

    def test_rejects_when_essential_current_request_alone_is_too_large(self):
        manager = ContextManager(max_total_tokens=3000, reserved_reply=400, history_limit=10)
        huge_current = "important " * 3000
        with self.assertRaises(PromptTooLong) as caught:
            manager.build_prompt(
                word_counter, "instructions", huge_current, [], "old memory", ""
            )
        self.assertEqual(caught.exception.cut_log["status"], "rejected")
        self.assertGreater(caught.exception.cut_log["input_tokens"], 2600)

    def test_audit_log_does_not_expose_removed_customer_text(self):
        manager = ContextManager(max_total_tokens=3000, reserved_reply=400, history_limit=10)
        secret = "synthetic_private_preference " + "word " * 1500
        history = [{"role": "user", "content": secret}]
        _, audit = manager.build_prompt(
            word_counter, "instructions", "current", history, "", ""
        )
        self.assertNotIn(secret, str(audit))

    def test_invalid_configuration_is_rejected(self):
        with self.assertRaises(ValueError):
            ContextManager(max_total_tokens=3000, reserved_reply=3000)
        with self.assertRaises(ValueError):
            ContextManager(history_limit=-1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
