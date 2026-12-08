# ServiceMate · Group 108

Group 108 is allocated **V01**, the office facilities desk with a 3,000-token context budget (2,600 input and 400 reply tokens). Employees can check room availability, book and cancel rooms, and manage maintenance tickets. The demo uses synthetic accounts. Account selection is intended for classroom demonstrations.

## Setup and launch

Run from the repository root with Python 3.12. Use PowerShell.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

Set `GEMINI_API_KEY` in `.env` to a Gemini Developer API key. Confirm your project has access to the model configured in `GEMINI_MODEL`.

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py
```

The first launch creates and seeds SQLite. To use a fresh dataset, set `SERVICEMATE_DB_PATH` before launching, for example `$env:SERVICEMATE_DB_PATH = "$PWD/demo.db"`. For the dated assignment fixtures, set `$env:SERVICEMATE_SESSION_DATE = "2026-12-09"` before launching. The normal app uses today's date. Use a distinct database path for each independent experiment and reuse the same path across restart tests.

## Request flow

`app.py` selects the synthetic account and displays the chat. `agent.py` interprets a structured Gemini response, validates tool arguments and uses observations to ask for corrections or choose another action. `context_manager.py` checks the full text prompt through Gemini's token-count API and removes older history and then optional memory as needed. The sidebar and JSONL logs record the context decisions. A request that cannot fit is rejected before generation.

SQLite stores bookings, tickets, memory and pending confirmations. Confirmed writes and consumption of pending actions share a transaction. The confirmation path uses the database result as its reply and can complete after a program restart. Room availability is rechecked inside the booking transaction. A saved room preference replaces the old one and forget requests clear the active UI transcript. Live customer messages, arguments, memories and generated replies are omitted from telemetry.

To try a multi-turn booking, send `I need a meeting room for 5 people`, then `tomorrow 10 AM`, then `12 PM`. The app keeps the details in a draft during the chat, checks which rooms fit the time and group size, and offers a specific room. Ask for another room to check the same slot, or send `NO` to decline the proposed room while keeping the slot. Send `cancel this request` to discard the whole draft. Send `YES` after reviewing the current proposal. You can correct a pending slot with a message such as `change end time to 1 PM` and confirm the revised proposal.

Use `Show my bookings` and `Show my maintenance tickets` to see the selected account's records. Use `Check ticket 1` or `Show my open tickets` for status lookups. These reads work during an open draft. To change a record, use its ID, for example `Cancel booking 1` or `Mark ticket 1 as resolved`, then review and confirm. Each request operates on the selected demo account.

## Verify memory across sessions

The chat transcript and unfinished drafts belong to the current chat. Confirmed preferences and saved events belong to the selected account and persist in SQLite. Use the same account and database path for each launch in this check.

| Session date | Messages and expected result |
| --- | --- |
| 2026-12-09 | Choose EMP001. Send `Remember that I prefer Meeting Room I`, then `YES`. |
| 2026-12-10 | Relaunch Streamlit, choose EMP001, and ask `What do you remember about me?`. It should show Meeting Room I. Save Conference B with `Remember that I prefer Conference B` and `YES`. |
| 2026-12-11 | Relaunch using the same database. Recall should show Conference B in place of Meeting Room I. Send `Forget my room preference` and `YES`. Click **Start new conversation** and recall again. The preference should be gone and the seeded past event should still appear on a fresh fixture. |

Set `SERVICEMATE_SESSION_DATE` before each launch to run on these simulated dates. For an isolation check, switch to another demo account and verify it cannot see EMP001's preference.

## Verification and evaluation

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m tests.run_tests list
.\.venv\Scripts\python.exe -m evaluation.metrics
```

The agent and Streamlit regression tests script model responses and use disposable databases. To generate evidence of an actual restart, exit Streamlit between the three dated sessions and launch again against the same database. For a provider-backed check, launch Streamlit and run the fixed prompts in `tests/test_cases.json` with the specified synthetic account. Use the prompt style, model and temperature settings in `.env.example` to compare runs, changing one at a time. Set `SERVICEMATE_PROMPT_STYLE=few-shot` to add demonstrations. Use SERVICEMATE_HISTORY_LIMIT=4 to compare a shorter history window. Use SERVICEMATE_MAX_STEPS=1 for a single-decision baseline and 6 for the bounded ReAct loop. Keep the fixture, session dates, model and prompt style fixed for those comparisons. For the optimization experiment, compare the exact request “What do you remember about me?” with SERVICEMATE_MEMORY_ROUTE set to 0 and 1. The direct route performs the same account-scoped lookup and skips both provider calls. Capture dependency versions with `python -m pip freeze`. The script `python -m tests.run_tests` prints the cases and records human judgments from live replies. Use fresh databases for independent comparisons. Set SERVICEMATE_LOG_DIR to a fresh directory for each final experiment so it has its own JSONL evidence. Record model, settings, case IDs, verdicts and database end states. Count-token requests and generation requests have distinct telemetry operations.

The official assignment also requires provider-backed experiments and unedited logs, Prayogshala screenshots, a PDF with real team contributions, a demo video and a tagged source snapshot. Record those using the final build and the team's actual results.
