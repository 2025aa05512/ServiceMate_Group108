"""
prompt_manager.py
-----------------
Loads and manages the system prompt.
Allows easy versioning and small experiments.
"""


"""Load a versioned ServiceMate system prompt."""

import os
from pathlib import Path


class PromptManager:
    def __init__(self, prompt_path=None):
        project_dir = Path(__file__).resolve().parent

        selected_path = (
            prompt_path
            or os.getenv("SERVICEMATE_PROMPT_FILE")
            or "prompts/system_prompt.txt"
        )

        self.prompt_path = (
            Path(selected_path)
            if Path(selected_path).is_absolute()
            else project_dir / selected_path
        )

        self._prompt = None

    def load(self):
        if not self.prompt_path.exists():
            raise FileNotFoundError(
                f"System prompt not found: {self.prompt_path}"
            )

        self._prompt = self.prompt_path.read_text(
            encoding="utf-8"
        ).strip()

        if not self._prompt:
            raise ValueError("System prompt cannot be empty.")

        return self._prompt

    @property
    def prompt(self):
        if self._prompt is None:
            self.load()
        return self._prompt

    def get_with_extra(self, extra_instructions=""):
        base = self.prompt

        if extra_instructions:
            return base + "\n\n" + extra_instructions.strip()

        return base
