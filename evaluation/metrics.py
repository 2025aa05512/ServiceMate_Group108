"""
evaluation/metrics.py
---------------------
Simple helper to read the JSONL log and compute the main metrics
needed for the report (Tasks 2, 3, 5, 7).
"""

import json
import os
from typing import List, Dict


def load_log(log_path: str) -> List[Dict]:
    """Load a JSONL log file."""
    if not os.path.exists(log_path):
        raise FileNotFoundError(f"Log file not found: {log_path}")

    events = []
    with open(log_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                events.append(json.loads(line))
    return events


def summarise(events: List[Dict]) -> Dict:
    """
    Compute a summary of the most useful metrics.
    Extend this function as you add more fields to the log.
    """
    summary = {
        "total_events": len(events),
        "llm_calls": 0,
        "count_calls": 0,
        "total_thinking_tokens": 0,
        "tool_calls": 0,
        "confirmations": 0,
        "errors": 0,
        "total_input_tokens": 0,
        "total_output_tokens": 0,
        "context_cuts": 0,
    }

    for e in events:
        etype = e.get("type", "")

        if etype == "llm" and e.get("operation") == "count_tokens":
            summary["count_calls"] += 1
            summary["errors"] += e.get("status") == "error"
        elif etype == "llm":
            summary["errors"] += e.get("status") == "error"
            summary["total_thinking_tokens"] += e.get("thinking_tokens", 0)
            summary["llm_calls"] += 1
            summary["total_input_tokens"] += e.get("input_tokens", 0)
            summary["total_output_tokens"] += e.get("output_tokens", 0)
            if e.get("cut_log", {}).get("removed"):
                summary["context_cuts"] += 1

        elif etype == "tool":
            summary["tool_calls"] += 1

        elif etype == "confirmation":
            summary["confirmations"] += 1

        elif etype == "error":
            summary["errors"] += 1

    # Averages
    if summary["llm_calls"] > 0:
        summary["avg_input_tokens"] = round(
            summary["total_input_tokens"] / summary["llm_calls"], 1
        )
        summary["avg_output_tokens"] = round(
            summary["total_output_tokens"] / summary["llm_calls"], 1
        )
    else:
        summary["avg_input_tokens"] = 0
        summary["avg_output_tokens"] = 0

    return summary


def print_summary(log_path: str):
    """Convenience function – print a readable summary."""
    events = load_log(log_path)
    s = summarise(events)

    print("=" * 50)
    print("ServiceMate Evaluation Summary")
    print("=" * 50)
    print(f"Log file          : {log_path}")
    print(f"Total events      : {s['total_events']}")
    print(f"LLM calls         : {s['llm_calls']}")
    print(f"Count-token calls  : {s['count_calls']}")
    print(f"Tool calls        : {s['tool_calls']}")
    print(f"Confirmations     : {s['confirmations']}")
    print(f"Errors            : {s['errors']}")
    print(f"Context cuts      : {s['context_cuts']}")
    print(f"Avg input tokens  : {s['avg_input_tokens']}")
    print(f"Avg output tokens : {s['avg_output_tokens']}")
    print("=" * 50)


if __name__ == "__main__":
    # Example usage – change the path to your actual log
    import glob
    logs = sorted(glob.glob(os.path.join(os.getenv("SERVICEMATE_LOG_DIR", "logs"), "servicemate_*.jsonl")))
    if logs:
        print_summary(logs[-1])   # most recent log
    else:
        print("No log files found in logs/")