"""
memory/short_term.py
--------------------
Simple sliding-window short-term memory.
Keeps the last N turns of the conversation.
"""

from typing import List, Dict
from collections import deque


class ShortTermMemory:
    def __init__(self, max_turns: int = 8):
        """
        max_turns: maximum number of (user + assistant) pairs to keep.
        """
        self.max_turns = max_turns
        self.history: deque = deque(maxlen=max_turns * 2)  # user + assistant

    def add(self, role: str, content: str):
        """Add one message (role = 'user' or 'assistant')."""
        self.history.append({"role": role, "content": content})

    def get_recent(self, n: int = None) -> List[Dict]:
        """Return the most recent messages (default = all kept)."""
        if n is None:
            return list(self.history)
        return list(self.history)[-n:]

    def clear(self):
        self.history.clear()

    def as_text(self) -> str:
        """Return a readable string of the current window."""
        lines = []
        for msg in self.history:
            lines.append(f"{msg['role'].capitalize()}: {msg['content']}")
        return "\n".join(lines)

    def __len__(self):
        return len(self.history)