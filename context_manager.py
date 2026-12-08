"""Build the exact single text payload checked by Gemini countTokens."""


class PromptTooLong(ValueError):
    def __init__(self, cut_log):
        self.cut_log = cut_log


class ContextManager:
    def __init__(self, max_total_tokens=3000, reserved_reply=400, history_limit=10):
        self.max_input = max_total_tokens - reserved_reply
        self.reserved_reply = reserved_reply
        self.history_limit = history_limit

    def build_prompt(self, count, instructions, current, history, memory="", observation=""):
        removed = []
        recent = history[-self.history_limit:] if self.history_limit else []
        if len(history) > len(recent):
            removed.append({"section": "history_window", "messages": len(history) - len(recent)})
        parts = [
            ("instructions", instructions),
            ("current", current),
            ("observation", observation),
            ("memory", memory),
            *[("history", f"{msg['role']}: {msg['content']}") for msg in recent],
        ]
        while True:
            prompt = "\n\n".join(value for _, value in parts if value)
            tokens = count(prompt)
            report = {
                "removed": removed, "kept": [name for name, value in parts if value],
                "total_input_tokens": tokens, "reserved_reply": self.reserved_reply,
                "max_input_tokens": self.max_input,
            }
            if tokens <= self.max_input:
                return prompt, report
            for index, (name, value) in enumerate(parts):
                if name in {"history", "memory"} and value:
                    removed.append({"section": name})
                    parts.pop(index)
                    break
            else:
                raise PromptTooLong(report)
