import tiktoken

class ContextManager:
    def __init__(self, max_total_tokens=3000, reserved_reply=400):
        self.max_input = max_total_tokens - reserved_reply  # 2600
        self.encoding = tiktoken.get_encoding("cl100k_base")

    def count_tokens(self, text: str) -> int:
        return len(self.encoding.encode(text or ""))

    def build_prompt(self, system_prompt: str, tools_desc: str,
                     memory_summary: str, recent_messages: list,
                     current_user: str, pending: str = "") -> tuple[str, dict]:
        """
        Returns (final_prompt, cut_log)
        Priority: system > tools > current > pending > memory > recent history
        """
        parts = {
            "system": system_prompt,
            "tools": tools_desc,
            "memory": memory_summary,
            "pending": pending,
            "current": f"Current user message: {current_user}",
            "history": ""
        }

        # Build history from newest
        history_lines = []
        for msg in reversed(recent_messages[-10:]):
            history_lines.insert(0, f"{msg['role']}: {msg['content']}")

        cut_log = {"removed": [], "kept_tokens": {}}

        # Start with highest priority
        final_parts = []
        used = 0

        for key in ["system", "tools", "current", "pending", "memory"]:
            text = parts[key]
            tokens = self.count_tokens(text)
            if used + tokens <= self.max_input:
                final_parts.append(text)
                used += tokens
                cut_log["kept_tokens"][key] = tokens
            else:
                cut_log["removed"].append(key)

        # Add as much history as possible
        remaining = self.max_input - used
        history_text = ""
        for line in reversed(history_lines):
            t = self.count_tokens(line + "\n")
            if t <= remaining:
                history_text = line + "\n" + history_text
                remaining -= t
            else:
                cut_log["removed"].append("older_history")
                break

        if history_text:
            final_parts.append("Recent conversation:\n" + history_text)
            cut_log["kept_tokens"]["history"] = self.count_tokens(history_text)

        final_prompt = "\n\n".join(final_parts)
        cut_log["total_input_tokens"] = self.count_tokens(final_prompt)
        return final_prompt, cut_log