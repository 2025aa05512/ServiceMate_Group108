import json
import os
from datetime import datetime

LOG_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "logs")
os.makedirs(LOG_DIR, exist_ok=True)

def get_log_file():
    today = datetime.now().strftime("%Y%m%d")
    return os.path.join(LOG_DIR, f"servicemate_{today}.jsonl")

def log_event(event_type: str, data: dict):
    """Append one JSON line to the daily log file."""
    entry = {
        "timestamp": datetime.now().isoformat(),
        "type": event_type,
        **data
    }
    with open(get_log_file(), "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")