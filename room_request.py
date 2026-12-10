"""Collect room details across turns before creating a confirmation."""

import re
from datetime import date, time, timedelta


FIELDS = {
    "room_name": str, "booking_date": str, "start_time": str,
    "end_time": str, "attendees": int,
}
SLOT_FIELDS = ("booking_date", "start_time", "end_time")
CLOCK = r"(?:[0-9]{1,2}:[0-9]{2}\s*(?:[ap]m)?|[0-9]{1,2}\s*[ap]m)"
FOLLOWUP = re.compile(
    rf"(?:(?:on )?(?P<day>today|tomorrow|\d{{4}}-\d{{2}}-\d{{2}})\s*)?"
    rf"(?:,?\s*(?:(?P<label>ends?(?: at)?|starts?(?: at)?|from|at)\s+)?"
    rf"(?P<first>{CLOCK})(?:\s*(?:to|until|[-–])\s*(?P<second>{CLOCK}))?)?",
    re.IGNORECASE,
)
ROOM_CHOICE = re.compile(
    r"(?:(?:(?:can|could|may) (?:i|we)|i (?:want|would like) to|i['’]d like to) (?:book|use)|"
    r"book|use|switch to|change (?:the room )?to|make it|what about|how about)\s+",
    re.IGNORECASE,
)
AVAILABILITY_QUESTION = re.compile(
    r"(?:is (?P<question>.+?) available|check (?:availability (?:for|of) )?(?P<command>.+?)) "
    r"(?P<slot>(?:on )?(?:today|tomorrow|\d{4}-\d{2}-\d{2})\b.*)",
    re.IGNORECASE,
)


def room_choice(message, room_names):
    """Match a room choice against the directory without interpreting other requests."""
    choice = " ".join(message.casefold().strip().rstrip("?.!").split())
    choice = ROOM_CHOICE.sub("", choice, count=1)
    for suffix in (" at the same time", " for the same slot", " instead", " please"):
        choice = choice.removesuffix(suffix)
    choice = choice.removeprefix("the ")
    return next((name for name in room_names if name.casefold() == choice), None)


def room_mention_pattern(room_name):
    """Match a directory name and common aliases as complete words."""
    name = room_name.casefold()
    if name.startswith("conference "):
        label = re.escape(name.removeprefix("conference "))
        return rf"(?<!\w)(?:conference|conf)(?: room)? {label}(?!\w)"
    return rf"(?<!\w){re.escape(name)}(?!\w)"


def _clock(value):
    match = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?\s*([ap]m)?", value.lower())
    hour, minute, period = match.groups()
    hour = int(hour)
    if period:
        if not 1 <= hour <= 12:
            raise ValueError
        hour = hour % 12 + (12 if period == "pm" else 0)
    return time(hour, int(minute or 0)).strftime("%H:%M")


def slot_followup(message, draft, session_date):
    """Recognize an unambiguous date or time answer to an open room request."""
    match = FOLLOWUP.fullmatch(message.strip().rstrip("?.!"))
    if not match or not (match["day"] or match["first"]):
        return None
    values = {}
    day = match["day"]
    if day:
        day = day.lower()
        if day in {"today", "tomorrow"}:
            day = (date.fromisoformat(session_date) + timedelta(days=day == "tomorrow")).isoformat()
        values["booking_date"] = day
    if match["first"]:
        try:
            first = _clock(match["first"])
            if match["second"]:
                values.update(start_time=first, end_time=_clock(match["second"]))
            else:
                label = (match["label"] or "").lower()
                is_end = label.startswith("end") or (
                    not label and not day and "start_time" in draft and "end_time" not in draft
                )
                if is_end:
                    values["end_time"] = first
                else:
                    values["start_time"] = first
        except ValueError:
            return {}
    return values


def explicit_availability_slot(message, session_date):
    """Extract a complete, standalone availability check from the current turn."""
    match = AVAILABILITY_QUESTION.fullmatch(" ".join(message.strip().rstrip("?.!").split()))
    if not match:
        return None
    slot = slot_followup(match["slot"], {}, session_date)
    if slot and all(field in slot for field in SLOT_FIELDS):
        return {"room_name": match["question"] or match["command"], **slot}
    return None


def missing_details(draft):
    missing = [field for field in SLOT_FIELDS if not draft.get(field)]
    labels = {"booking_date": "date", "start_time": "start time", "end_time": "end time"}
    if len(missing) == 1:
        return f"What {labels[missing[0]]} should I use?"
    if len(missing) == 2:
        return f"What {labels[missing[0]]} and {labels[missing[1]]} should I use?"
    if missing:
        return "What date, start time, and end time do you need?"
    return "Which available room would you like, or should I pick one for you?"


def describe_slot(draft):
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", draft["booking_date"]) or any(
        not re.fullmatch(r"\d{2}:\d{2}", draft[field]) for field in ("start_time", "end_time")
    ):
        raise ValueError("Invalid slot format")
    day = date.fromisoformat(draft["booking_date"])
    start = time.fromisoformat(draft["start_time"])
    end = time.fromisoformat(draft["end_time"])
    return f"{day:%A, %B} {day.day}, {start:%H:%M}–{end:%H:%M}"
