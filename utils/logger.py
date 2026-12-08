import json
import os
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from threading import Lock
from uuid import uuid4

LOG_DIR = os.getenv(
    "SERVICEMATE_LOG_DIR", os.path.join(os.path.dirname(os.path.dirname(__file__)), "logs"),
)
_turn_id = ContextVar("turn_id", default=None)
_write_lock = Lock()


@contextmanager
def log_turn():
    token = _turn_id.set(uuid4().hex)
    try:
        yield
    finally:
        _turn_id.reset(token)


def log_event(event_type: str, data: dict):
    """Append telemetry without customer payloads."""
    now = datetime.now(timezone.utc)
    entry = {
        "timestamp": now.isoformat(),
        "turn_id": _turn_id.get(),
        "type": event_type,
        **data,
    }
    with _write_lock:
        os.makedirs(LOG_DIR, exist_ok=True)
        path = os.path.join(LOG_DIR, f"servicemate_{now:%Y%m%d}.jsonl")
        with open(path, "a", encoding="utf-8") as file:
            file.write(json.dumps(entry, ensure_ascii=False) + "\n")
