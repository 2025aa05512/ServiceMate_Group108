"""
prompt_manager.py
-----------------
Loads and manages the system prompt.
Allows easy versioning and small experiments.
"""

import os


class PromptManager:
    def __init__(self, prompt_path: str = "prompts/system_prompt.txt"):
        self.prompt_path = prompt_path
        self._prompt = None

    def load(self) -> str:
        """Load the system prompt from disk."""
        if not os.path.exists(self.prompt_path):
            raise FileNotFoundError(f"System prompt not found at: {self.prompt_path}")

        with open(self.prompt_path, "r", encoding="utf-8") as f:
            self._prompt = f.read().strip()
        return self._prompt

    @property
    def prompt(self) -> str:
        if self._prompt is None:
            self.load()
        return self._prompt

    def get_with_extra(self, extra_instructions: str = "") -> str:
        """
        Return the base system prompt plus any extra instructions
        (useful for experiments or special challenge notes).
        """
        base = self.prompt
        if extra_instructions:
            return base + "\n\n" + extra_instructions.strip()
        return base