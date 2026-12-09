
import json
from pathlib import Path

from llm_handler import LLMHandler
from context_manager import ContextManager

# Synthetic first-session conversation.
# Include facts at the beginning and end to test what gets forgotten.
history = [
    {"role": "user", "content": "My preferred room is Conference A."},
    {"role": "assistant", "content": "I can use Conference A as your preference."},
    {"role": "user", "content": "My meeting is for the facilities review."},
    {"role": "assistant", "content": "Understood."},
    {"role": "user", "content": "The meeting is for 8 people."},
    {"role": "assistant", "content": "I will consider the capacity."},
    {"role": "user", "content": "I prefer a projector."},
    {"role": "assistant", "content": "Understood."},
    {"role": "user", "content": "The meeting is on Thursday."},
    {"role": "assistant", "content": "Understood."},
    {"role": "user", "content": "The meeting is about quarterly planning."},
    {"role": "assistant", "content": "Understood."},
    {"role": "user", "content": "I need a whiteboard."},
    {"role": "assistant", "content": "Understood."},
    {"role": "user", "content": "There will be 8 attendees."},
    {"role": "assistant", "content": "Understood."},
    {"role": "user", "content": "Please remember that I prefer Conference B now."},
    {"role": "assistant", "content": "I will use Conference B as your latest preference."},
]

instructions = "You are ServiceMate, an office facilities assistant."
current = "What room do I currently prefer, and what was the meeting about?"

# Strategy A: full history
full_prompt = "\n".join(
    [instructions, current] +
    [f"{m['role']}: {m['content']}" for m in history]
)

# Strategy B: last 10 messages
window = history[-10:]
window_prompt = "\n".join(
    [instructions, current] +
    [f"{m['role']}: {m['content']}" for m in window]
)

with LLMHandler() as llm:
    full_tokens = llm.count_tokens(full_prompt)
    window_tokens = llm.count_tokens(window_prompt)

results = {
    "strategy_A_full_history": {
        "message_count": len(history),
        "input_tokens": full_tokens,
        "keeps_Conference_A_message": any(
            "Conference A" in m["content"] for m in history
        ),
        "keeps_Conference_B_message": any(
            "Conference B" in m["content"] for m in history
        ),
        "keeps_meeting_topic": any(
            "quarterly planning" in m["content"] for m in history
        )
    },
    "strategy_B_sliding_window": {
        "message_count": len(window),
        "input_tokens": window_tokens,
        "keeps_Conference_A_message": any(
            "Conference A" in m["content"] for m in window
        ),
        "keeps_Conference_B_message": any(
            "Conference B" in m["content"] for m in window
        ),
        "keeps_meeting_topic": any(
            "quarterly planning" in m["content"] for m in window
        )
    }
}

results["token_reduction_percent"] = round(
    (full_tokens - window_tokens) / full_tokens * 100, 2
) if full_tokens else 0

output = Path("task4_evidence/short_term_comparison")
output.mkdir(parents=True, exist_ok=True)

with open(output / "comparison.json", "w", encoding="utf-8") as f:
    json.dump(results, f, indent=2)

print(json.dumps(results, indent=2))
