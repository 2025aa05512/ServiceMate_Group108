"""Build and enforce ServiceMate's small-context-window prompt budget.

The assignment limit is 3,000 tokens in total, including 400 tokens reserved
for the model response. Therefore, no more than 2,600 input tokens are sent.
Only old history and old memory lines may be removed. System instructions,
the current user request and the latest tool observation are never truncated.
"""


class PromptTooLong(ValueError):
    """Raised when the non-removable part of a prompt exceeds the input budget."""

    def __init__(self, cut_log):
        self.cut_log = cut_log
        super().__init__("The essential prompt content exceeds the context budget.")


class ContextManager:
    def __init__(self, max_total_tokens=3000, reserved_reply=400, history_limit=10):
        if type(max_total_tokens) is not int or max_total_tokens <= 0:
            raise ValueError("max_total_tokens must be a positive integer")
        if type(reserved_reply) is not int or not 0 <= reserved_reply < max_total_tokens:
            raise ValueError("reserved_reply must be between zero and max_total_tokens")
        if type(history_limit) is not int or history_limit < 0:
            raise ValueError("history_limit must be a non-negative integer")

        self.max_total_tokens = max_total_tokens
        self.max_input = max_total_tokens - reserved_reply
        self.reserved_reply = reserved_reply
        self.history_limit = history_limit

    @staticmethod
    def _render(instructions, current, observation, memory_lines, history_items):
        sections = [instructions, "\n".join(memory_lines)]
        sections.extend(f"{msg['role']}: {msg['content']}" for msg in history_items)
        sections.extend([observation, current])
        return "\n\n".join(value for value in sections if value)

    def build_prompt(self, count, instructions, current, history, memory="", observation=""):
        """Return (prompt, audit_log), cutting oldest history then oldest memory.

        The audit log contains counts and metadata only; it deliberately does
        not contain customer message or memory text.
        """
        if not callable(count):
            raise TypeError("count must be a token-counting callable")
        if not isinstance(instructions, str) or not isinstance(current, str):
            raise TypeError("instructions and current must be strings")
        if not isinstance(observation, str) or not isinstance(memory, str):
            raise TypeError("observation and memory must be strings")

        original_history_count = len(history or [])
        history_items = list(history or [])
        if any(
            not isinstance(item, dict)
            or not isinstance(item.get("role"), str)
            or not isinstance(item.get("content"), str)
            for item in history_items
        ):
            raise ValueError("Each history item must contain string role and content fields")

        # Keep only the configured most recent messages before token fitting.
        window_removed = max(0, len(history_items) - self.history_limit)
        if self.history_limit == 0:
            history_items = []
        elif window_removed:
            history_items = history_items[-self.history_limit:]

        memory_lines = [line for line in memory.splitlines() if line.strip()]
        initial_memory_lines = len(memory_lines)
        actions = []
        if window_removed:
            actions.append({
                "section": "history",
                "reason": "history_window_limit",
                "messages_removed": window_removed,
            })

        prompt = self._render(instructions, current, observation, memory_lines, history_items)
        initial_tokens = count(prompt)
        current_tokens = initial_tokens

        # Remove the oldest remaining conversation messages first.
        while current_tokens > self.max_input and history_items:
            removed = history_items.pop(0)
            before = current_tokens
            prompt = self._render(instructions, current, observation, memory_lines, history_items)
            current_tokens = count(prompt)
            actions.append({
                "section": "history",
                "reason": "token_budget",
                "messages_removed": 1,
                "role": removed["role"],
                "content_characters": len(removed["content"]),
                "tokens_before": before,
                "tokens_after": current_tokens,
            })

        # If still too large, remove oldest memory lines. The memory getter
        # returns newest records first, so the last line is the oldest.
        while current_tokens > self.max_input and memory_lines:
            removed_line = memory_lines.pop()
            before = current_tokens
            prompt = self._render(instructions, current, observation, memory_lines, history_items)
            current_tokens = count(prompt)
            actions.append({
                "section": "memory",
                "reason": "token_budget",
                "lines_removed": 1,
                "content_characters": len(removed_line),
                "tokens_before": before,
                "tokens_after": current_tokens,
            })

        kept_history = len(history_items)
        kept_memory = len(memory_lines)
        report = {
            "status": "accepted" if current_tokens <= self.max_input else "rejected",
            "max_total_tokens": self.max_total_tokens,
            "reserved_reply_tokens": self.reserved_reply,
            "max_input_tokens": self.max_input,
            "input_tokens": current_tokens,
            "total_with_reserved_reply": current_tokens + self.reserved_reply,
            "initial_input_tokens": initial_tokens,
            "history_messages_before_window": original_history_count,
            "history_messages_after_window": max(0, original_history_count - window_removed),
            "history_messages_kept": kept_history,
            "memory_lines_before": initial_memory_lines,
            "memory_lines_kept": kept_memory,
            "removed": actions,
        }

        if current_tokens > self.max_input:
            raise PromptTooLong(report)

        return prompt, report
