# Group 108 Prayogshala evidence

The application JSONL and Streamlit server logs below are copies of the downloaded files. The run folders keep files with identical names separate.

| Folder | Evidence |
| --- | --- |
| `ui/` | Application and server logs from the downloaded UI run. |
| `ui-case10/` | Application and server logs from the `servicemate-C10-XG0MLW` run. |
| `prompt-comparison/` | Zero-shot and few-shot results and the application log, including provider errors. |
| `temperature/` | Temperature experiment CSV and application log. |
| `model-comparison/gemini-3.1-flash-lite/` | The ten fallback benchmark results and the raw model log, including the access check. |
| `cost-replay/` | The prepared input to the cost calculator. The raw fallback log is in the model-comparison folder. |
| `task6/` | The generated live context-budget audit. |

The downloaded model-comparison files cover Gemini 3.1 Flash-Lite. The original Task 5 CSV and raw JSONL for the Gemini 3.5 Flash-Lite and 3.8 Flash run were absent from the supplied files.

The matching Task 1 token summary is in [logs/task1_token_summary.csv](../task1_token_summary.csv). The monthly cost estimates are in [task5_evidence/monthly_cost_estimates.csv](../../task5_evidence/monthly_cost_estimates.csv).

The repository's schema and seed script recreate the synthetic test data. The downloaded SQLite working copies stay outside this evidence folder.
