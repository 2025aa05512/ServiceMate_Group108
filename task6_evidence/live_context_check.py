"""Live Gemini verification for Group 108 / V01 context-window challenge.

Run from the project root after setting GEMINI_API_KEY in .env:
    python task6_evidence/live_context_check.py

This script calls Gemini countTokens and makes one small generation call.
It uses synthetic test text only. The oversized-current-request case is only
counted and rejected locally; it is not sent to generate_content.
"""
import json
from pathlib import Path

from context_manager import ContextManager, PromptTooLong
from llm_handler import LLMHandler

OUT = Path("task6_evidence/live_results.json")
OUT.parent.mkdir(parents=True, exist_ok=True)

instructions = (
    "You are ServiceMate, an office facilities assistant. "
    "Answer briefly. Return a JSON object with one key named reply."
)
current = 'Current user request: "What room did I most recently say I prefer?"'
history = []
for i in range(18):
    history.append({"role": "user", "content": f"Synthetic older conversation detail {i}. " + ("meeting room context " * 90)})
    history.append({"role": "assistant", "content": f"Synthetic assistant acknowledgement {i}. " + ("noted for this example " * 25)})
memory = "\n".join([
    "preference: Conference B",
    "past_event: Quarterly facilities review",
    "past_event: Projector maintenance demonstration",
    "preference: Projector-equipped room",
])

results = {"model": None, "normal_long_conversation": {}, "oversized_current_request": {}}

with LLMHandler() as llm:
    results["model"] = llm.model_name
    manager = ContextManager(max_total_tokens=3000, reserved_reply=400, history_limit=10)

    prompt, audit = manager.build_prompt(
        llm.count_tokens, instructions, current, history, memory,
        "Latest observation: no tool call has been made yet."
    )
    results["normal_long_conversation"] = audit

    # Make one real model request using the bounded prompt.
    response = llm.generate(prompt, cut_log=audit)
    results["normal_long_conversation"]["generation_returned_text"] = bool(response.strip())

    huge_current = "Current user request: " + ("synthetic oversized request " * 5000)
    try:
        _, huge_audit = manager.build_prompt(
            llm.count_tokens, instructions, huge_current, [], memory, ""
        )
        results["oversized_current_request"] = huge_audit
    except PromptTooLong as exc:
        results["oversized_current_request"] = exc.cut_log

with open(OUT, "w", encoding="utf-8") as f:
    json.dump(results, f, indent=2)

print(json.dumps(results, indent=2))
print(f"\nSaved live evidence to {OUT}")
