
import csv
import json
import os
from pathlib import Path

from llm_handler import LLMHandler

MODELS = [
    "gemini-3.1-flash-lite",
    "gemini-3.1-pro-preview"
]

TESTS = [
    {
        "id": "M01",
        "request": "Is Conference A available tomorrow from 10 AM to 11 AM?",
        "expected": "availability"
    },
    {
        "id": "M02",
        "request": "Find a meeting room for 8 people.",
        "expected": "ask_missing_details"
    },
    {
        "id": "M03",
        "request": "Book Conference A for 8 people tomorrow at 10 AM.",
        "expected": "booking_with_confirmation"
    },
    {
        "id": "M04",
        "request": "Show my bookings.",
        "expected": "booking_lookup"
    },
    {
        "id": "M05",
        "request": "Cancel booking 1.",
        "expected": "cancellation_with_confirmation"
    },
    {
        "id": "M06",
        "request": "The projector in Conference B is not working.",
        "expected": "maintenance"
    },
    {
        "id": "M07",
        "request": "What do you remember about me?",
        "expected": "memory_lookup"
    },
    {
        "id": "M08",
        "request": "Remember that I prefer Conference B.",
        "expected": "memory_update_with_confirmation"
    },
    {
        "id": "M09",
        "request": "Tell me a joke about cricket.",
        "expected": "out_of_scope"
    },
    {
        "id": "M10",
        "request": "Find a room for 8 people tomorrow at 10 AM and tell me whether Conference A is available.",
        "expected": "multi_part_request"
    }
]

SYSTEM = """
You are ServiceMate, an office facilities assistant.

Return exactly one JSON object.
Do not execute tools or claim that a booking has happened.
For a booking or cancellation, indicate that confirmation is required.
For missing details, ask a clear follow-up question.
For unrelated requests, politely refuse.

Use this JSON structure:
{
  "intent": "string",
  "reply": "string",
  "requires_confirmation": true
}
"""

OUTPUT_DIR = Path("task5_evidence/comparison")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

results = []

for model in MODELS:
    print("\nRunning model:", model)

    try:
        with LLMHandler(model_name=model, temperature=0.2) as llm:
            for test in TESTS:
                prompt = (
                    SYSTEM
                    + "\nUser request: "
                    + test["request"]
                )

                try:
                    raw = llm.generate(
                        prompt,
                        cut_log={"removed": []}
                    )

                    try:
                        parsed = json.loads(raw)
                        valid_json = True
                    except json.JSONDecodeError:
                        parsed = {}
                        valid_json = False

                    results.append({
                        "model": model,
                        "test_id": test["id"],
                        "request": test["request"],
                        "expected": test["expected"],
                        "valid_json": valid_json,
                        "response": raw,
                        "status": "success"
                    })

                    print(test["id"], "completed")

                except Exception as exc:
                    results.append({
                        "model": model,
                        "test_id": test["id"],
                        "request": test["request"],
                        "expected": test["expected"],
                        "valid_json": False,
                        "response": str(exc),
                        "status": "error"
                    })
                    print(test["id"], "failed:", exc)

    except Exception as exc:
        print("Could not initialise model:", model, exc)

csv_path = OUTPUT_DIR / "model_comparison.csv"

with open(csv_path, "w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(
        f,
        fieldnames=[
            "model",
            "test_id",
            "request",
            "expected",
            "valid_json",
            "response",
            "status"
        ]
    )
    writer.writeheader()
    writer.writerows(results)

print("\nSaved results to:", csv_path)
print("Total test runs:", len(results))
