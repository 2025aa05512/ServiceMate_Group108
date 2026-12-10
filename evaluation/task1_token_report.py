
import json
import glob
import os
import csv
from collections import defaultdict

LOG_DIR = os.getenv(
    "SERVICEMATE_LOG_DIR",
    os.path.join(
        os.path.dirname(os.path.dirname(__file__)),
        "logs"
    )
)

files = glob.glob(
    os.path.join(LOG_DIR, "servicemate_*.jsonl")
)

turns = defaultdict(lambda: {
    "count_calls": 0,
    "input_tokens": 0,
    "output_tokens": 0,
    "thinking_tokens": 0,
    "llm_calls": 0,
    "tool_calls": 0,
    "tool_names": [],
    "latency_ms": 0
})

for path in files:
    with open(path, encoding="utf-8") as f:
        for line in f:
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue

            turn_id = event.get("turn_id")
            if not turn_id:
                continue

            row = turns[turn_id]
            event_type = event.get("type")

            if event_type == "llm":
                row["llm_calls"] += 1
                row["latency_ms"] += event.get("latency_ms", 0)

                if event.get("operation") == "count_tokens":
                    row["count_calls"] += 1

                if event.get("operation") == "generate":
                    row["input_tokens"] += event.get("input_tokens") or 0
                    row["output_tokens"] += event.get("output_tokens") or 0
                    row["thinking_tokens"] += event.get("thinking_tokens") or 0

            elif event_type == "tool":
                row["tool_calls"] += 1
                row["tool_names"].append(event.get("tool", "unknown"))

print("\nTASK 1(d) TOKEN AND TOOL REPORT\n")

for turn_id, row in turns.items():
    print("Turn:", turn_id)
    print("Token count API calls:", row["count_calls"])
    print("Input tokens:", row["input_tokens"])
    print("Output tokens:", row["output_tokens"])
    print("Thinking tokens:", row["thinking_tokens"])
    print("LLM calls:", row["llm_calls"])
    print("Tool calls:", row["tool_calls"])
    print("Tools:", ", ".join(row["tool_names"]))
    print("LLM latency (ms):", row["latency_ms"])
    print("-" * 45)

output_path = os.path.join(
    LOG_DIR,
    "task1_token_summary.csv"
)

with open(output_path, "w", newline="", encoding="utf-8") as f:
    fields = [
        "turn_id", "count_calls", "input_tokens",
        "output_tokens", "thinking_tokens",
        "llm_calls", "tool_calls", "tool_names",
        "latency_ms"
    ]

    writer = csv.DictWriter(f, fieldnames=fields)
    writer.writeheader()

    for turn_id, row in turns.items():
        writer.writerow({
            "turn_id": turn_id,
            **{
                **row,
                "tool_names": "; ".join(row["tool_names"])
            }
        })

print("CSV saved:", output_path)
