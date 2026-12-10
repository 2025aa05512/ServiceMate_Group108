"""ServiceMate orchestration shared by Streamlit and regression tests."""
import inspect
import json
import os
import re
import sqlite3
from datetime import date
from time import perf_counter
from typing import get_type_hints
from uuid import uuid4

from context_manager import ContextManager, PromptTooLong
from conversation_state import ConversationState
from database.db import get_connection
from room_request import (
    FIELDS, SLOT_FIELDS, describe_slot, explicit_availability_slot, missing_details, room_choice,
    room_mention_pattern, slot_followup,
)
from tools import ALL_TOOLS
from tools.maintenance import TICKET_STATUSES
from utils.logger import log_event, log_turn


READ_TOOLS = {"check_room_availability", "find_rooms", "get_employee_memory", "list_my_bookings", "list_my_tickets"}
CANCEL_ROOM_REQUEST = {"cancel", "cancel this request", "start over", "never mind"}
BOOKING_LOOKUP = re.compile(
    r"^(?:my (?:room )?bookings?|(?:show|list|view|see|check|find|can i see)"
    r"(?: me)?(?: (?:all|my|confirmed|room))* bookings?"
    r"|(?:show|list|view|see|check|find|what|which|do i have|can i see)\b"
    r"(?=.*\b(?:bookings?|booked|reserved)\b)"
    r"(?=.*(?:\bmy\b|\bi (?:have )?(?:booked|reserved)\b|^do i have\b)).*)"
)
BOOKED_ROOM_REFERENCE = re.compile(
    r"^(?:the |my )?(?:room (?:i |we )?(?:booked|reserved)|booked room)"
    r"(?: (?:under|in|on) my name)?$"
)
BOOKING_REFERENCE = re.compile(r"^(?:use )?booking(?: id)?\s*#?\s*([1-9]\d{0,17})$")
TICKET_LOOKUP = re.compile(
    r"^(?:my (?:maintenance )?tickets?|(?:(?:can|could|would) you )?"
    r"(?:show|list|view|check|find|what|which|are there|is there|do i have|can i see|any|status)"
    r"\b.*\btickets?\b.*)$"
)
TICKET_ID = re.compile(r"\bticket(?: id)?\s*#?\s*([1-9]\d{0,17})\b")
CANCEL_RECORD = re.compile(r"^(?:please )?cancel (?:my )?(booking|(?:maintenance )?ticket)(?: id)?\s*#?\s*([1-9]\d{0,17})$")
SET_TICKET_STATUS = re.compile(
    r"^(?:please )?(?:mark|set|change|update) (?:my )?(?:maintenance )?ticket"
    r"(?: id)?\s*#?\s*([1-9]\d{0,17})(?: status)? (?:as|to) (open|in[ _]progress|resolved|cancelled)$"
)
SAVE_ROOM_PREFERENCE = re.compile(r"^remember (?:that )?i prefer (.+)$")
BOOKING_REQUEST = re.compile(r"\b(?:book|reserve)\s+(?!a ticket\b|a maintenance ticket\b)\w")
MAINTENANCE_REQUEST = re.compile(
    r"\b(?:(?:raise|create|open|submit|file|log) (?:a |an |the )?(?:maintenance )?ticket"
    r"|report (?:a |an |the )?(?:broken|faulty|maintenance|issue|problem))\b"
)
REQUEST_JOIN = re.compile(r"\b(?:and(?: also| then)?|also|then)\b")
IDENTITY_FIELDS = {"employee_id", "customer_id"}

STYLE_EXAMPLE = """
FEW-SHOT EXAMPLES

Example 1: Missing booking information

User: I need a meeting room for 5 people.

Assistant:
{"room_request":{"attendees":5}}

Example 2: Selecting a room during an existing booking request

User: Use Conference B.

Assistant:
{"room_request":{"room_name":"Conference B"}}

Example 3: Direct lookup

User: Show my bookings.

Assistant:
{"tool":"list_my_bookings","args":{}}

Example 4: Out-of-scope request

User: What is my salary?

Assistant:
{"reply":"I can help with office facilities requests such as room bookings and maintenance tickets."}

Example 5: Maintenance issue without room information

User: The projector is not working.

Assistant:
{"tool":"create_maintenance_ticket","args":{"issue_description":"Projector is not working"}}

Example 6: Multiple requests

User: Book Conference B and also raise a ticket for a broken light.

Assistant:
{"reply":"You asked to book a room and raise a maintenance ticket. Please send the request you want to handle first on its own."}

Return exactly one JSON object. Do not copy example values unless they are supplied in the current conversation.
"""



class ServiceMateAgent:
    def __init__(self, llm_client, system_prompt, employee_id, customer_id, *,
                 session_date=None, history_limit=10, max_steps=6, prompt_style=None,
                 room_draft=None, maintenance_draft=None, availability_offer=None):
        self.client = llm_client
        self.system_prompt = system_prompt
        self.prompt_style = prompt_style or os.getenv("SERVICEMATE_PROMPT_STYLE", "zero-shot")
        self.prompt_version = os.path.basename(
            os.getenv("SERVICEMATE_PROMPT_FILE", "prompts/system_prompt.txt")
        )
        if self.prompt_style == "few-shot":
            self.system_prompt += STYLE_EXAMPLE
        self.state = ConversationState(
            current_employee_id=employee_id, current_customer_id=customer_id,
            session_date=session_date or date.today().isoformat(),
        )
        self.context_mgr = ContextManager(history_limit=history_limit)
        self.max_steps = max_steps
        self.room_draft = room_draft if room_draft is not None else {}
        self.maintenance_draft = maintenance_draft if maintenance_draft is not None else {}
        self.availability_offer = availability_offer if availability_offer is not None else {}
        self.tool_map = {tool.__name__: tool for tool in ALL_TOOLS}
        self.context_cuts = []
        self.clear_history = False

    def _call(self, name, arguments):
        start = perf_counter()
        status = "returned"
        try:
            tool = self.tool_map[name]
            identity = self.state.to_dict()
            arguments = dict(arguments)
            params = inspect.signature(tool).parameters
            if "employee_id" in params:
                arguments["employee_id"] = identity["current_employee_id"]
            if "customer_id" in params:
                arguments["customer_id"] = identity["current_customer_id"]
            log_event("lifecycle", {"stage": "act", "tool": name, "status": "started"})
            result = tool(**arguments)
            log_event("lifecycle", {"stage": "observe", "tool": name, "status": "result_received"})
            return result
        except Exception:
            status = "error"
            raise
        finally:
            log_event("tool", {
                "tool": name, "status": status,
                "latency_ms": round((perf_counter() - start) * 1000),
            })

    def _parse(self, raw):
        action = json.loads(raw)
        if not isinstance(action, dict):
            raise ValueError
        if set(action) == {"reply"} and isinstance(action["reply"], str) and action["reply"].strip():
            return action
        if set(action) == {"room_request"}:
            details = action["room_request"]
            if isinstance(details, dict) and all(
                key in FIELDS and type(value) is FIELDS[key] and
                (0 < value <= 100000 if isinstance(value, int) else bool(value.strip()) and len(value) <= 100)
                for key, value in details.items()
            ):
                return action
            raise ValueError("Provide only known, valid room request details.")
        if set(action) != {"tool", "args"} or not isinstance(action["tool"], str):
            raise ValueError
        tool = self.tool_map.get(action["tool"])
        args = action["args"]
        if tool is None or not isinstance(args, dict) or IDENTITY_FIELDS.intersection(args):
            raise ValueError
        params = inspect.signature(tool).parameters
        required = {key for key, param in params.items() if param.default is param.empty} - IDENTITY_FIELDS
        if not required <= args.keys() <= params.keys():
            raise ValueError
        hints = get_type_hints(tool)
        for key, value in args.items():
            if type(value) is not hints[key]:
                raise ValueError
            if isinstance(value, int) and value < 1:
                raise ValueError
            if isinstance(value, str) and (not value.strip() or len(value) > 500):
                raise ValueError
        if "memory_type" in args and args["memory_type"] not in {"preference", "past_event"}:
            raise ValueError
        if "new_status" in args and args["new_status"] not in TICKET_STATUSES:
            raise ValueError
        if "status" in args and args["status"] not in TICKET_STATUSES:
            raise ValueError
        return action

    def _owns_record(self, connection, args):
        if "booking_id" in args:
            return connection.execute(
                "SELECT 1 FROM bookings WHERE booking_id=? AND employee_id=?",
                (args["booking_id"], self.state.current_employee_id),
            ).fetchone()
        if "ticket_id" in args:
            return connection.execute(
                "SELECT 1 FROM maintenance_tickets WHERE ticket_id=? AND employee_id=?",
                (args["ticket_id"], self.state.current_employee_id),
            ).fetchone()
        return True

    def _pending(self, connection):
        row = connection.execute(
            "SELECT action FROM pending_actions WHERE employee_id=?", (self.state.current_employee_id,),
        ).fetchone()
        return json.loads(row["action"]) if row else None

    def discard_pending(self):
        with get_connection(write=True) as connection:
            connection.execute("DELETE FROM pending_actions WHERE employee_id=?", (self.state.current_employee_id,))

    @staticmethod
    def confirmation_text(action):
        if action["tool"] == "create_maintenance_ticket" and not action["args"].get("room_name"):
            return "Which room is the maintenance issue in?"
        if action["tool"] == "book_room":
            details = action["args"]
            headcount = details.get("attendees")
            group = f" for {headcount} {'person' if headcount == 1 else 'people'}" if headcount else ""
            return (
                f"{details['room_name']} is available on {describe_slot(details)}{group}. "
                "Reply YES to book it or NO to discard this proposal."
            )
        name = action["tool"].replace("_", " ").capitalize()
        values = ", ".join(f"{key.replace('_', ' ')}: {value}" for key, value in action["args"].items())
        return f"{name} ({values}). Reply YES to confirm or NO to discard."

    def pending_confirmation(self):
        with get_connection() as connection:
            return self._pending(connection)

    def _chosen_room(self, message):
        with get_connection() as connection:
            names = [row["room_name"] for row in connection.execute("SELECT room_name FROM rooms")]
        return room_choice(message, names)

    def _maintenance_room(self, message):
        normalized = " ".join(message.casefold().split())
        with get_connection() as connection:
            matches = [
                row["room_name"] for row in connection.execute("SELECT room_name FROM rooms")
                if re.search(room_mention_pattern(row["room_name"]), normalized)
            ]
        return matches[0] if len(matches) == 1 else None

    @staticmethod
    def _format_bookings(bookings):
        if not bookings:
            return "You have no confirmed room bookings."
        heading = "Your latest confirmed room bookings:" if len(bookings) > 5 else "Your confirmed room bookings:"
        lines = [
            f"- Booking {row['booking_id']} · {row['room_name']} · "
            f"{row['booking_date']}, {row['start_time']}–{row['end_time']}"
            for row in bookings[:5]
        ]
        return "\n".join([heading, *lines])

    def _stage_maintenance(self, room):
        return self._stage_action({
            "tool": "create_maintenance_ticket",
            "args": {**self.maintenance_draft, "room_name": room},
        })

    def _show_tickets(self, args):
        tickets = self._call("list_my_tickets", args)
        if not tickets:
            if args.get("ticket_id"):
                return "That maintenance ticket wasn’t found under your account."
            status = args.get("status", "").replace("_", " ")
            label = f"{status} maintenance tickets" if status else "maintenance tickets"
            return f"You have no {label}."
        heading = "Your latest maintenance tickets:" if len(tickets) > 5 else "Your maintenance tickets:"
        lines = [
            f"- Ticket {ticket['ticket_id']} · {ticket['status'].replace('_', ' ')} · "
            f"{ticket['room_name'] or 'Room not recorded'} · {ticket['issue_description']}"
            for ticket in tickets[:5]
        ]
        return "\n".join([heading, *lines])

    def _maintenance_booking_room(self, booking_id=None):
        bookings = self._call("list_my_bookings", {"booking_id": booking_id} if booking_id else {})
        if not bookings:
            message = (
                "That confirmed booking wasn’t found under your account." if booking_id
                else self._format_bookings(bookings)
            )
            return message + " Which room is the maintenance issue in?"
        rooms = {row["room_name"] for row in bookings}
        if len(rooms) == 1 and len(bookings) <= 5:
            return self._stage_maintenance(rooms.pop())
        return self._format_bookings(bookings) + "\n\nWhich room or booking ID should I use for the maintenance ticket?"

    def _keep_slot(self, details):
        self.room_draft.clear()
        self.room_draft.update({key: value for key, value in details.items() if key != "room_name"})
        if details.get("room_name"):
            self.room_draft["declined_room"] = details["room_name"]
        return (
            "Room proposal discarded. I’ve kept your date and time. You can ask for available alternatives, "
            "choose a room, or ask me to pick one for the same slot."
        )

    def _offer_available_slot(self, slot):
        summary = f"{slot['room_name']} is available on {describe_slot(slot)}."
        if slot["booking_date"] < self.state.session_date:
            return summary
        self.availability_offer.update(slot)
        return summary + " Would you like me to prepare a booking for that slot?"

    def _check_confirmation(self, message, confirmation_id, offered_slot):
        answer = message.rstrip("?.!").strip().upper()
        with get_connection(write=True) as connection:
            pending = self._pending(connection)
            self.state.pending_action = pending
            if pending is None:
                if offered_slot:
                    if answer == "YES":
                        self.room_draft.clear()
                        self.room_draft.update(offered_slot)
                        return self._prepare_room_request()
                    if answer == "NO":
                        return "Okay, I’ll leave that slot unbooked."
                if self.maintenance_draft and answer in {"YES", "NO"}:
                    return None
                if self.room_draft and answer in {"YES", "NO"}:
                    if answer == "NO":
                        if all(field in self.room_draft for field in SLOT_FIELDS):
                            return self._keep_slot(dict(self.room_draft))
                        self.room_draft.clear()
                        return "Room request discarded."
                    return "I’m still collecting the booking details. " + missing_details(self.room_draft)
                if answer in {"YES", "NO"}:
                    return "There is no pending request to confirm. Tell me what you’d like to book or change."
                return None
            if (pending["tool"] == "create_maintenance_ticket"
                    and not pending["args"].get("room_name") and answer != "NO"):
                if confirmation_id is not None and confirmation_id != pending.get("id", ""):
                    return "The pending request changed. Review it before editing."
                self.discard_pending()
                self.state.clear_pending()
                self.maintenance_draft["issue_description"] = pending["args"]["issue_description"]
                return None
            if answer not in {"YES", "NO"}:
                if pending["tool"] == "book_room":
                    if answer.casefold() in CANCEL_ROOM_REQUEST:
                        if confirmation_id is not None and confirmation_id != pending.get("id", ""):
                            return "The pending request changed. Review it before discarding."
                        self.discard_pending()
                        self.state.clear_pending()
                        self.room_draft.clear()
                        log_event("confirmation", {"decision": "declined"})
                        return "Room request discarded."
                    change = message.casefold().removeprefix("change ").removeprefix("make it ")
                    change = change.removeprefix("to ")
                    change = change.replace("end time to ", "end at ", 1).replace("start time to ", "start at ", 1)
                    room = self._chosen_room(message)
                    details = (
                        {"room_name": room} if room
                        else slot_followup(change, pending["args"], self.state.session_date)
                    )
                    if details:
                        if confirmation_id is not None and confirmation_id != pending.get("id", ""):
                            return "The pending request changed. Review it before editing."
                        self.discard_pending()
                        self.state.clear_pending()
                        self.room_draft.clear()
                        self.room_draft.update(pending["args"])
                        self.room_draft.update(details)
                        return self._prepare_room_request()
                return self.confirmation_text(pending)
            if confirmation_id is not None and confirmation_id != pending.get("id", ""):
                return "The pending request changed. Review it before confirming."
            self.discard_pending()
            self.state.clear_pending()
            if answer == "NO":
                log_event("confirmation", {"decision": "declined"})
                if pending["tool"] == "book_room":
                    return self._keep_slot(pending["args"])
                return "Request discarded."
            log_event("confirmation", {"decision": "approved", "tool": pending["tool"]})
            if pending["tool"] == "book_room" and pending["args"]["booking_date"] < self.state.session_date:
                return "That booking date has passed. Please request a new slot."
            result = self._call(pending["tool"], pending["args"])
            if pending["tool"] == "book_room" and result == "Room is NOT available.":
                self.room_draft.update(pending["args"])
                return self._prepare_room_request()
            self.clear_history = pending["tool"] == "forget_memory"
            return result

    def _stage_action(self, action):
        with get_connection(write=True) as connection:
            if not self._owns_record(connection, action["args"]):
                return "That record was not found under your account."
            previous = self._pending(connection)
            if previous:
                return self.confirmation_text(previous)
            action["id"] = uuid4().hex
            connection.execute(
                "INSERT INTO pending_actions(employee_id, action) VALUES (?, ?)",
                (self.state.current_employee_id, json.dumps(action)),
            )
        self.state.pending_action = action
        if action["tool"] == "book_room":
            self.room_draft.clear()
        if action["tool"] == "create_maintenance_ticket":
            self.maintenance_draft.clear()
        return self.confirmation_text(action)

    def _prepare_room_request(self, memory="", *, list_options=False, exclude_room=None):
        draft = self.room_draft
        with get_connection() as connection:
            candidates = [row["room_name"] for row in connection.execute(
                "SELECT room_name FROM rooms WHERE capacity >= ? ORDER BY capacity, room_name",
                (draft.get("attendees", 1),),
            )]
        if not candidates:
            if "attendees" in draft:
                count = draft["attendees"]
                return f"No meeting room seats {count} people. How many seats do you need?"
            return "There are no meeting rooms in the office directory."
        if any(field not in draft for field in SLOT_FIELDS):
            return missing_details(draft)
        try:
            describe_slot(draft)
        except ValueError:
            return "Use YYYY-MM-DD for the date and include AM or PM or a 24-hour time."
        if draft["booking_date"] < self.state.session_date:
            draft.pop("booking_date")
            return "That date has passed. What date should I use?"
        if draft["end_time"] <= draft["start_time"]:
            draft.pop("end_time")
            return "The end time needs to be after the start time. What time should the meeting end?"
        room = None if list_options else draft.get("room_name")
        excluded_room = draft.get("declined_room") or draft.get("room_name")
        slot = {key: draft[key] for key in FIELDS if key != "room_name" and key in draft}
        if room:
            result = self._call("check_room_availability", {**slot, "room_name": room})
            if result == "Room is available!":
                return self._stage_action({"tool": "book_room", "args": {**slot, "room_name": room}})
        preferred = next(
            (name for name in candidates if f"preference: prefers {name}".casefold()
             in memory.casefold().splitlines()), None,
        )
        if preferred:
            candidates.remove(preferred)
            candidates.insert(0, preferred)
        available = []
        for name in candidates:
            if name in (room, excluded_room, exclude_room):
                continue
            args = {**slot, "room_name": name}
            if self._call("check_room_availability", args) == "Room is available!":
                if not room and not list_options:
                    return self._stage_action({"tool": "book_room", "args": args})
                available.append(name)
                if len(available) == 3:
                    break
        if available:
            if list_options:
                return (
                    f"Available on {describe_slot(draft)}: {', '.join(available)}. "
                    "Choose a room or say “you pick”."
                )
            return (
                f"{room}: {result} Available on {describe_slot(draft)}: "
                f"{', '.join(available)}. Which room would you like?"
            )
        return f"No suitable room is available on {describe_slot(draft)}. Would another date or time work?"

    def run(self, user_message, history=(), *, confirmation_id=None):
        self.context_cuts = []
        self.clear_history = False
        with log_turn():
            log_event("lifecycle", {"stage": "understand", "status": "started"})
            try:
                answer = self._run(user_message.strip(), history, confirmation_id)
            except sqlite3.Error:
                log_event("error", {"stage": "database"})
                log_event("lifecycle", {"stage": "respond", "status": "database_error"})
                return "The database operation could not complete. Please try again."
            log_event("lifecycle", {"stage": "respond", "status": "completed"})
            return answer

    def _run(self, user_message, history, confirmation_id):
        offered_slot = dict(self.availability_offer)
        self.availability_offer.clear()
        if not user_message:
            return "How can I help with office facilities?"
        with get_connection() as connection:
            if not connection.execute(
                "SELECT 1 FROM employees WHERE employee_id=? AND customer_id=?",
                (self.state.current_employee_id, self.state.current_customer_id),
            ).fetchone():
                return "Select a valid employee account."
        normalized = " ".join(user_message.casefold().rstrip("?.!").split())
        requests = REQUEST_JOIN.split(normalized)
        if any(
            left != right
            for left, request in enumerate(requests) if BOOKING_REQUEST.search(request)
            for right, other in enumerate(requests) if MAINTENANCE_REQUEST.search(other)
        ):
            return (
                "You asked to book a room and raise a maintenance ticket. "
                "Please send the request you want to handle first on its own."
            )
        slot = explicit_availability_slot(user_message, self.state.session_date)
        if slot and (room := self._chosen_room(slot["room_name"])):
            slot["room_name"] = room
            result = self._call("check_room_availability", slot)
            if result == "Room is available!":
                return self._offer_available_slot(slot)
            if result == "Room is NOT available.":
                return f"{slot['room_name']} is unavailable on {describe_slot(slot)}."
            return result
        if TICKET_LOOKUP.fullmatch(normalized):
            args = {}
            if match := TICKET_ID.search(normalized):
                args["ticket_id"] = int(match[1])
            elif match := re.search(r"\b(open|in progress|resolved|cancelled) (?:maintenance )?tickets?\b", normalized):
                args["status"] = match[1].replace(" ", "_")
            reply = self._show_tickets(args)
            if BOOKING_LOOKUP.fullmatch(normalized):
                reply = self._format_bookings(self._call("list_my_bookings", {})) + "\n\n" + reply
            return reply
        if BOOKING_LOOKUP.fullmatch(normalized):
            reply = self._format_bookings(self._call("list_my_bookings", {}))
            if self.maintenance_draft:
                reply += "\n\nWhich room or booking ID should I use for the maintenance ticket?"
            return reply
        if os.getenv("SERVICEMATE_MEMORY_ROUTE", "1") == "1" and normalized == "what do you remember about me":
            log_event("route", {"route": "memory_read"})
            return self._call("get_employee_memory", {})
        confirmation = self._check_confirmation(user_message, confirmation_id, offered_slot)
        if confirmation is not None:
            return confirmation

        if match := CANCEL_RECORD.fullmatch(normalized):
            record = "booking" if match[1] == "booking" else "ticket"
            return self._stage_action({"tool": f"cancel_{record}", "args": {f"{record}_id": int(match[2])}})
        if match := SET_TICKET_STATUS.fullmatch(normalized):
            return self._stage_action({
                "tool": "update_ticket_status",
                "args": {"ticket_id": int(match[1]), "new_status": match[2].replace(" ", "_")},
            })
        if match := SAVE_ROOM_PREFERENCE.fullmatch(normalized):
            room = self._chosen_room(match[1])
            if not room:
                return "Which meeting room should I save as your preference?"
            return self._stage_action({
                "tool": "update_memory",
                "args": {"memory_type": "preference", "memory_value": f"Prefers {room}"},
            })
        if normalized in {"forget my room preference", "forget my meeting room preference"}:
            return self._stage_action({"tool": "forget_memory", "args": {"memory_type": "preference"}})

        if self.maintenance_draft:
            answer = normalized
            if answer in CANCEL_ROOM_REQUEST or answer == "no":
                self.maintenance_draft.clear()
                return "Maintenance request discarded."
            room = self._maintenance_room(user_message)
            if room:
                return self._stage_maintenance(room)
            if BOOKED_ROOM_REFERENCE.fullmatch(answer):
                return self._maintenance_booking_room()
            if match := BOOKING_REFERENCE.fullmatch(answer):
                return self._maintenance_booking_room(int(match[1]))
            return "Which room is the maintenance issue in? Please give its room name."

        if self.room_draft:
            if normalized in {"what is missing", "what's missing", "what else do you need"}:
                return missing_details(self.room_draft)
            if normalized in CANCEL_ROOM_REQUEST:
                self.room_draft.clear()
                return "Room request discarded."
            if options := re.fullmatch(
                r"(?:(?:what are|show me|list) (?:the )?)?"
                r"(?:available (?:room options|options|rooms)|alternatives|other rooms)"
                r"(?: (?:other than|besides) (.+))?",
                normalized,
            ):
                excluded = options[1]
                if excluded:
                    excluded = self._chosen_room(excluded) or self._chosen_room(f"Conference {excluded}")
                    if not excluded:
                        return "Which room should I exclude? Please give its room name."
                return self._prepare_room_request(list_options=True, exclude_room=excluded)
            if normalized in {"you pick", "you choose", "pick one", "choose one", "pick one for me",
                              "pick a room for me", "choose a room for me"}:
                if room := self.room_draft.pop("room_name", None):
                    self.room_draft["declined_room"] = room
                return self._prepare_room_request(self._call("get_employee_memory", {}))
            room = self._chosen_room(user_message)
            details = (
                {"room_name": room} if room
                else slot_followup(user_message, self.room_draft, self.state.session_date)
            )
            if details is not None:
                if not details:
                    return "Please enter a valid time, such as 10:00 AM or 14:30."
                self.room_draft.update(details)
                return self._prepare_room_request(self._call("get_employee_memory", {}))

        memory = self._call("get_employee_memory", {})
        observation = ""
        last_outcome = ""
        checked_slot = None
        seen = set()
        for _ in range(self.max_steps):
            try:
                prompt, cuts = self.context_mgr.build_prompt(
                    self.client.count_tokens,
                    f"{self.system_prompt}\nSession date: {self.state.session_date}",
                    "Current user request: " + json.dumps(user_message, ensure_ascii=False)
                    + ("\nSaved room request: " + json.dumps(self.room_draft) if self.room_draft else ""),
                    history, "Saved memory: " + memory, observation,
                )
            except PromptTooLong as exc:
                self.context_cuts.append(exc.cut_log)
                log_event("context", {"status": "rejected", "cut_log": exc.cut_log})
                return "This request exceeds the context limit. Please send a shorter request."
            self.context_cuts.append(cuts)
            log_event("prompt_experiment", {
                "prompt_version": self.prompt_version,
                "prompt_style": self.prompt_style,
                "model": getattr(self.client, "model_name", None),
                "temperature": getattr(self.client, "temperature", None),
                "test_configuration": "Task2",
            })
            raw = self.client.generate(prompt, cut_log=cuts)
            try:
                action = self._parse(raw)
                log_event("lifecycle", {
                    "stage": "plan",
                    "action_type": next(iter(action)) if "tool" not in action else action["tool"],
                    "status": "validated",
                })
            except (ValueError, TypeError, KeyError):
                log_event("validation", {
                    "status": "invalid",
                    "reason": "JSON or schema validation failed",
                })
                observation = (
                    "The previous response failed validation. Return one valid JSON object using "
                    "reply, room_request, or a registered tool with correctly typed args. "
                    "Do not invent missing information or include employee identity fields."
                )
                continue
            if "reply" in action:
                if checked_slot:
                    return self._offer_available_slot(checked_slot)
                return action["reply"]
            if "room_request" in action:
                self.room_draft.update(action["room_request"])
                if not self.room_draft:
                    self.room_draft["room_name"] = ""
                return self._prepare_room_request(memory)
            name, args = action["tool"], action["args"]
            if name == "list_my_tickets":
                return self._show_tickets(args)
            if name == "create_maintenance_ticket":
                room = self._maintenance_room(user_message)
                if not room:
                    self.maintenance_draft["issue_description"] = args["issue_description"]
                    return "Which room is the maintenance issue in?"
                return self._stage_action({"tool": name, "args": {**args, "room_name": room}})
            fingerprint = json.dumps(action, sort_keys=True)
            if fingerprint in seen:
                if checked_slot:
                    return self._offer_available_slot(checked_slot)
                return last_outcome or "Please tell me which room or action you’d like to use."
            seen.add(fingerprint)
            checked_slot = None
            if name in READ_TOOLS:
                try:
                    result = self._call(name, args)

                except sqlite3.Error:
                    observation = (
                        f"Tool {name} failed because the database was unavailable. "
                        "Do not claim that the request succeeded. "
                        "Choose a different safe action, or explain that the information "
                        "cannot currently be retrieved."
                    )
                    last_outcome = (
                        "I could not retrieve the information because the database "
                        "operation failed. No change was made."
                    )
                    continue

                if name == "list_my_bookings":
                    return self._format_bookings(result)
                last_outcome = result
                if name == "check_room_availability" and result == "Room is available!":
                    checked_slot = args
                    if self.max_steps == 1:
                        return self._offer_available_slot(checked_slot)
                if self.max_steps == 1 or (
                    name == "get_employee_memory" and "forget" not in user_message.casefold()
                ):
                    return result
                observation = f"Tool result ({name}): {result}"
                continue
            if name == "book_room":
                if args["booking_date"] < self.state.session_date:
                    observation = "Bookings cannot be made for past dates. Ask for a current or future date."
                    continue
                try:
                    availability = self._call("check_room_availability", args)

                except sqlite3.Error:
                    observation = (
                        "The availability tool failed. Do not assume the room is free. "
                        "Try a different safe read action, or tell the user that "
                        "availability could not be verified."
                    )
                    last_outcome = (
                        "I could not verify room availability because the database "
                        "operation failed. The booking was not created."
                    )
                    continue
                if availability != "Room is available!":
                    if self.max_steps == 1:
                        return availability
                    observation = f"Availability check failed: {availability}"
                    last_outcome = f"{args['room_name']}: {availability} Would another room or time work?"
                    continue
            return self._stage_action(action)
        if checked_slot:
            return self._offer_available_slot(checked_slot)
        log_event("error", {"stage": "step_limit"})
        return last_outcome or (
            missing_details(self.room_draft) if self.room_draft
            else "I couldn’t identify the request. Tell me whether you want to check a room, make a booking, or report a maintenance issue."
        )
