
import json
import glob
from collections import defaultdict

# Standard paid-tier USD prices per million tokens.
PRICES = {
    "gemini-3.1-flash-lite": {
        "input": 0.25,
        "output": 1.50
    },
    "gemini-3.1-pro-preview": {
        "input": 2.00,
        "output": 12.00
    }
}

# Change this to your actual number of requests per day.
REQUESTS_PER_DAY = 100
DAYS_PER_MONTH = 30

totals = defaultdict(lambda: {
    "calls": 0,
    "input_tokens": 0,
    "candidate_output_tokens": 0,
    "thinking_tokens": 0,
    "latency_ms": []
})

log_files = glob.glob("logs/servicemate_*.jsonl")

for path in log_files:
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            event = json.loads(line)

            if (
                event.get("type") == "llm"
                and event.get("operation") == "generate"
                and event.get("status") == "ok"
            ):
                model = event.get("model")

                if model not in PRICES:
                    continue

                t = totals[model]
                t["calls"] += 1
                t["input_tokens"] += event.get("input_tokens", 0)
                t["candidate_output_tokens"] += event.get("output_tokens", 0)
                t["thinking_tokens"] += event.get("thinking_tokens", 0)
                t["latency_ms"].append(event.get("latency_ms", 0))

for model, data in totals.items():
    rates = PRICES[model]

    billable_output = (
        data["candidate_output_tokens"]
        + data["thinking_tokens"]
    )

    measured_calls = data["calls"]

    if measured_calls == 0:
        continue

    avg_input = data["input_tokens"] / measured_calls
    avg_output = billable_output / measured_calls

    avg_latency = (
        sum(data["latency_ms"]) / len(data["latency_ms"])
        if data["latency_ms"] else 0
    )

    daily_input = avg_input * REQUESTS_PER_DAY
    daily_output = avg_output * REQUESTS_PER_DAY

    monthly_input = daily_input * DAYS_PER_MONTH
    monthly_output = daily_output * DAYS_PER_MONTH

    monthly_cost = (
        monthly_input * rates["input"]
        + monthly_output * rates["output"]
    ) / 1_000_000

    print("\nMODEL:", model)
    print("Measured calls:", measured_calls)
    print("Average input tokens:", round(avg_input, 2))
    print("Average billable output tokens:", round(avg_output, 2))
    print("Average latency (ms):", round(avg_latency, 2))
    print("Monthly input tokens:", round(monthly_input))
    print("Monthly output tokens:", round(monthly_output))
    print("Estimated monthly cost (USD):", round(monthly_cost, 6))
