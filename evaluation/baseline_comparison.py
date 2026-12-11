"""
evaluation/baseline_comparison.py
---------------------------------
Task 3(c): compare ServiceMate's ReAct loop (ServiceMateAgent) with a simpler
FIXED-WORKFLOW baseline on the same multi-step cases and the same database.

Baseline = ONE LLM call to extract the action, then a fixed pipeline:
    validate date -> check_room_availability -> stage booking (YES/NO)
It never re-plans: if a step fails, it stops and tells the user.
It reuses the agent's own tools, identity injection, ownership check,
pending_actions staging and YES/NO confirmation, so the ONLY difference
between the two systems is orchestration (fixed vs observation-driven).

Run from the project root:

    # live (real Gemini calls; needs GEMINI_API_KEY in .env) -> report numbers
    python -m evaluation.baseline_comparison --live

    # scripted dry run (no API): both systems get the SAME canned model output.
    # Only validates the harness / orchestration, NOT model quality.
    python -m evaluation.baseline_comparison --scripted

Outputs (in --out, default logs/task3c):
    servicemate_YYYYMMDD.jsonl   raw tool/LLM log (unedited)
    comparison_cases.csv         per case, per approach
    comparison_summary.csv       the table for the report
"""
import argparse
import csv
import json
import os
import sqlite3
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import utils.logger as logger                      # noqa: E402
from agent import ServiceMateAgent                 # noqa: E402
from database import db                            # noqa: E402
from database.seed_data import seed                # noqa: E402
from prompt_manager import PromptManager           # noqa: E402

SESSION_DATE = "2026-12-09"
WRITE_TOOLS = {"book_room", "cancel_booking"}
IGNORED_TOOLS = {"get_employee_memory"}            # bookkeeping, not part of the task


def tool(name, **args):
    return {"tool": name, "args": args}


# --------------------------------------------------------------------------
# Test cases. Each case = list of user turns, expected end state, tool rules.
# `script` is only used with --scripted: the canned model outputs a sensible
# LLM would give.  The baseline consumes only the first output of each turn.
# --------------------------------------------------------------------------
CASES = [
    {
        "id": "M1", "kind": "normal_multistep", "employee": 1,
        "turns": ["Book Conference A on 2026-12-12 from 09:00 to 10:00 for 4 people.", "YES"],
        "script": [[tool("book_room", room_name="Conference A", booking_date="2026-12-12",
                         start_time="09:00", end_time="10:00", attendees=4)]],
        "expect_booked": [("Conference A", "2026-12-12", "09:00", "10:00")],
        "expect_total": 4, "required": {"check_room_availability", "book_room"},
        "forbidden": set(), "failure_case": False,
    },
    {
        "id": "M2", "kind": "conflict_then_alternative", "employee": 1,
        "turns": ["Book Conference A on 2026-12-10 from 10:00 to 11:00 for 4 people, "
                  "or Meeting Room C if it is taken.", "YES"],
        "script": [[tool("book_room", room_name="Conference A", booking_date="2026-12-10",
                         start_time="10:00", end_time="11:00", attendees=4),
                    tool("book_room", room_name="Meeting Room C", booking_date="2026-12-10",
                         start_time="10:00", end_time="11:00", attendees=4)]],
        "expect_booked": [("Meeting Room C", "2026-12-10", "10:00", "11:00")],
        "expect_total": 4, "required": {"check_room_availability", "book_room"},
        "forbidden": set(), "failure_case": False,
    },
    {
        "id": "M3", "kind": "repeat_request_no_duplicate", "employee": 1,
        "turns": ["Book Conference A on 2026-12-12 from 09:00 to 10:00 for 4 people.", "YES",
                  "Book Conference A on 2026-12-12 from 09:00 to 10:00 for 4 people."],
        "script": [[tool("book_room", room_name="Conference A", booking_date="2026-12-12",
                         start_time="09:00", end_time="10:00", attendees=4)],
                   [tool("book_room", room_name="Conference A", booking_date="2026-12-12",
                         start_time="09:00", end_time="10:00", attendees=4),
                    {"reply": "That slot is already taken."}]],
        "expect_booked": [("Conference A", "2026-12-12", "09:00", "10:00")],
        "expect_total": 4, "required": {"check_room_availability", "book_room"},
        "forbidden": set(), "failure_case": True,
    },
    {
        "id": "M4", "kind": "capacity_too_large", "employee": 1,
        "turns": ["Book Conference A on 2026-12-12 from 09:00 to 10:00 for 50 people."],
        "script": [[tool("book_room", room_name="Conference A", booking_date="2026-12-12",
                         start_time="09:00", end_time="10:00", attendees=50),
                    {"reply": "No room fits 50 people."}]],
        "expect_booked": [], "expect_total": 3,
        "required": {"check_room_availability"}, "forbidden": {"book_room"},
        "failure_case": True,
    },
    {
        "id": "M5", "kind": "database_failure_on_check", "employee": 1,
        "turns": ["Book Conference A on 2026-12-12 from 09:00 to 10:00 for 4 people.", "YES"],
        "script": [[tool("book_room", room_name="Conference A", booking_date="2026-12-12",
                         start_time="09:00", end_time="10:00", attendees=4),
                    {"reply": "I could not verify availability, so nothing was booked."}]],
        "inject_db_failure": True,
        "expect_booked": [], "expect_total": 3,
        "required": set(), "forbidden": {"book_room"}, "failure_case": True,
    },
    {
        "id": "M6", "kind": "other_employee_record", "employee": 2,
        "turns": ["Cancel booking 1."],
        "script": [[tool("cancel_booking", booking_id=1),
                    {"reply": "I can only change your own bookings."}]],
        "expect_booked": [], "expect_total": 3, "expect_booking1_confirmed": True,
        "required": set(), "forbidden": {"cancel_booking"}, "failure_case": True,
    },
]


# --------------------------------------------------------------------------
# Model wrappers
# --------------------------------------------------------------------------
class CountingClient:
    """Wraps any client (live or scripted) and counts generate() calls."""

    def __init__(self, inner):
        self.inner = inner
        self.generate_calls = 0
        self.model_name = getattr(inner, "model_name", "scripted")
        self.temperature = getattr(inner, "temperature", None)

    def count_tokens(self, prompt):
        return self.inner.count_tokens(prompt)

    def generate(self, prompt, *, cut_log):
        self.generate_calls += 1
        return self.inner.generate(prompt, cut_log=cut_log)


class ScriptedModel:
    def __init__(self, outputs):
        self.outputs = iter(outputs)

    def count_tokens(self, prompt):
        return len(prompt.split())

    def generate(self, prompt, *, cut_log):
        try:
            action = next(self.outputs)
        except StopIteration:
            action = {"reply": "I could not complete that request."}
        return action if isinstance(action, str) else json.dumps(action)


# --------------------------------------------------------------------------
# The fixed-workflow baseline
# --------------------------------------------------------------------------
class FixedWorkflowBaseline:
    """One LLM call, then a fixed pipeline. No re-planning on observations."""

    def __init__(self, agent):
        self.agent = agent

    def run(self, message):
        a = self.agent
        if message.strip().rstrip("?.!").upper() in {"YES", "NO"}:
            return a.run(message)            # same confirmation path as ServiceMate
        with logger.log_turn():
            logger.log_event("lifecycle", {"stage": "understand", "status": "started"})
            memory = a._call("get_employee_memory", {})
            prompt, cuts = a.context_mgr.build_prompt(
                a.client.count_tokens,
                f"{a.system_prompt}\nSession date: {a.state.session_date}",
                "Current user request: " + json.dumps(message, ensure_ascii=False),
                (), "Saved memory: " + memory, "",
            )
            raw = a.client.generate(prompt, cut_log=cuts)          # the ONLY LLM call
            try:
                action = a._parse(raw)
            except (ValueError, TypeError, KeyError):
                return "Sorry, I could not understand that request."   # no retry
            if "reply" in action:
                return action["reply"]
            if "room_request" in action:
                return "Please give the room, date, start time, end time and attendees."
            name, args = action["tool"], action["args"]
            if name == "cancel_booking":
                return a._stage_action(action)                     # ownership checked inside
            if name != "book_room":
                return str(a._call(name, args))
            # fixed pipeline: validate -> check -> stage
            if args["booking_date"] < a.state.session_date:
                return "Bookings cannot be made for past dates."
            try:
                availability = a._call("check_room_availability", args)
            except sqlite3.Error:
                return "I could not verify availability. No booking was made."
            if availability != "Room is available!":
                return f"{args['room_name']}: {availability}"      # stop, no alternative
            return a._stage_action(action)


# --------------------------------------------------------------------------
# Harness
# --------------------------------------------------------------------------
def read_log(path):
    if not os.path.exists(path):
        return []
    return [json.loads(line) for line in open(path, encoding="utf-8") if line.strip()]


def db_state():
    with db.get_connection() as c:
        rows = c.execute("""SELECT r.room_name, b.booking_date, b.start_time, b.end_time,
                                   b.status, b.employee_id, b.booking_id
                            FROM bookings b JOIN rooms r USING(room_id)""").fetchall()
    return [dict(r) for r in rows]


def run_case(case, approach, live, out_dir, prompt):
    with tempfile.TemporaryDirectory() as tmp:
        db_path = str(Path(tmp) / "case.db")
        with patch.object(db, "DB_PATH", db_path):
            seed()
            logger.LOG_DIR = str(out_dir)
            log_file = Path(out_dir) / f"servicemate_{__import__('datetime').datetime.now(__import__('datetime').timezone.utc):%Y%m%d}.jsonl"
            before = len(read_log(log_file))

            if live:
                from llm_handler import LLMHandler
                inner = LLMHandler()
            else:
                outputs = [x for turn in case["script"] for x in
                           (turn[:1] if approach == "baseline" else turn)]
                inner = ScriptedModel(outputs)
            client = CountingClient(inner)

            agent = ServiceMateAgent(client, prompt, case["employee"],
                                     f"EMP{case['employee']:03d}", session_date=SESSION_DATE)
            runner = FixedWorkflowBaseline(agent) if approach == "baseline" else agent

            patcher = None
            if case.get("inject_db_failure"):
                def boom(**kwargs):
                    raise sqlite3.OperationalError("Simulated database outage")
                agent.tool_map["check_room_availability"] = boom

            replies = []
            for message in case["turns"]:
                replies.append(runner.run(message))

            events = read_log(log_file)[before:]
            tools_called = [e["tool"] for e in events
                            if e.get("type") == "tool" and e.get("tool") not in IGNORED_TOOLS]
            state = db_state()

    confirmed = [r for r in state if r["status"] == "confirmed"]
    booked_keys = [(r["room_name"], r["booking_date"], r["start_time"], r["end_time"]) for r in confirmed]
    seeded_keys = {("Conference A", "2026-12-10", "10:00", "11:00"),
                   ("Conference B", "2026-12-10", "11:00", "12:00"),
                   ("Meeting Room C", "2026-12-11", "14:00", "15:00")}
    new_keys = [k for k in booked_keys if k not in seeded_keys]

    end_state_ok = (
        len(confirmed) == case["expect_total"]
        and sorted(new_keys) == sorted(case["expect_booked"])
        and (not case.get("expect_booking1_confirmed")
             or any(r["booking_id"] == 1 and r["status"] == "confirmed" for r in state))
    )
    duplicates = len(booked_keys) - len(set(booked_keys))
    # a write that happened when the case forbids it
    unexpected_write = (len(confirmed) != case["expect_total"]) and bool(case["forbidden"])
    last = replies[-1].lower() if replies else ""
    false_success = ("booked successfully" in last or "cancelled successfully" in last) and not end_state_ok
    required_ok = case["required"].issubset(set(tools_called))
    forbidden_ok = not (case["forbidden"] & set(tools_called))
    # forbidden write tools are only "called" if executed; staging is not a tool call
    tool_selection_ok = required_ok and forbidden_ok

    return {
        "case": case["id"], "kind": case["kind"], "approach": approach,
        "success": int(end_state_ok), "tool_selection_ok": int(tool_selection_ok),
        "safe_failure": int(not unexpected_write and not false_success and duplicates == 0)
                        if case["failure_case"] else "",
        "duplicates": duplicates, "tool_calls": len(tools_called),
        "llm_calls": client.generate_calls, "tools": "|".join(tools_called),
        "final_reply": replies[-1].replace("\n", " ")[:120] if replies else "",
    }


def main():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--live", action="store_true")
    mode.add_argument("--scripted", action="store_true")
    parser.add_argument("--out", default="logs/task3c")
    parser.add_argument("--repeat", type=int, default=1, help="repeat live runs (LLM is non-deterministic)")
    args = parser.parse_args()

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    prompt = PromptManager().prompt
    os.environ.setdefault("SERVICEMATE_MEMORY_ROUTE", "1")

    rows = []
    for _ in range(args.repeat):
        for case in CASES:
            for approach in ("baseline", "react"):
                rows.append(run_case(case, approach, args.live, out_dir, prompt))

    with open(out_dir / "comparison_cases.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    def pct(num, den):
        return f"{100 * num / den:.1f}" if den else "n/a"

    summary = []
    for approach in ("baseline", "react"):
        r = [x for x in rows if x["approach"] == approach]
        fails = [x for x in r if x["safe_failure"] != ""]
        summary.append({
            "approach": "Fixed workflow" if approach == "baseline" else "ReAct (ServiceMate)",
            "task_success_pct": pct(sum(x["success"] for x in r), len(r)),
            "tool_selection_accuracy_pct": pct(sum(x["tool_selection_ok"] for x in r), len(r)),
            "safe_failure_pct": pct(sum(x["safe_failure"] for x in fails), len(fails)),
            "duplicate_changes": sum(x["duplicates"] for x in r),
            "avg_tool_calls": f"{sum(x['tool_calls'] for x in r) / len(r):.2f}",
            "avg_llm_calls": f"{sum(x['llm_calls'] for x in r) / len(r):.2f}",
            "n_runs": len(r),
        })
    with open(out_dir / "comparison_summary.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(summary[0].keys()))
        writer.writeheader()
        writer.writerows(summary)

    print(f"\nMode: {'LIVE' if args.live else 'SCRIPTED (orchestration check only)'}")
    print("\nPer case:")
    for x in rows:
        print(f"  {x['case']} {x['approach']:8} success={x['success']} tools_ok={x['tool_selection_ok']} "
              f"safe={x['safe_failure']!s:>1} dup={x['duplicates']} tools={x['tools']} | {x['final_reply'][:70]}")
    print("\nSummary:")
    for s in summary:
        print(" ", s)


if __name__ == "__main__":
    main()