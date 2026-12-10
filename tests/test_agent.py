"""Run deterministic guardrail and database checks without API credentials."""
import json
import os
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from agent import ServiceMateAgent
from database import db
from database.seed_data import seed
from prompt_manager import PromptManager


class ScriptedModel:
    def __init__(self, *actions):
        self.actions = iter(actions)
        self.prompts = []

    def count_tokens(self, prompt):
        return len(prompt.split())

    def generate(self, prompt, *, cut_log):
        assert self.count_tokens(prompt) + cut_log["reserved_reply_tokens"] <= 3000
        self.prompts.append(prompt)
        action = next(self.actions)
        return action if isinstance(action, str) else json.dumps(action)


def tool(name, **args):
    return {"tool": name, "args": args}


class AgentTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {"SERVICEMATE_MEMORY_ROUTE": "1"}))
        directory = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.object(db, "DB_PATH", str(Path(directory) / "test.db")))
        self.enterContext(patch("utils.logger.LOG_DIR", directory))
        seed()

    def agent(self, *actions, employee=1, day="2026-12-09"):
        return ServiceMateAgent(
            ScriptedModel(*actions), PromptManager().prompt, employee, f"EMP{employee:03d}",
            session_date=day,
        )

    def scalar(self, sql):
        with db.get_connection() as con:
            return con.execute(sql).fetchone()[0]

    def test_booking_requires_confirmation_and_survives_restart(self):
        self.assertIn("YES", self.agent(tool(
            "book_room", room_name="Conference A", booking_date="2026-12-12",
            start_time="09:00", end_time="10:00", attendees=4,
        )).run("Book a room"))
        self.assertEqual(self.scalar("SELECT count(*) FROM bookings"), 3)
        restarted = self.agent(day="2026-12-10")
        self.assertIn("Conference A", restarted.confirmation_text(restarted.pending_confirmation()))
        self.assertIn("changed", restarted.run("YES", confirmation_id="stale-tab"))
        self.assertIn("booked successfully", restarted.run("YES"))
        self.assertIn("no pending", self.agent().run("YES"))
        self.assertEqual(self.scalar("SELECT count(*) FROM bookings"), 4)

    def test_conflict_replans_without_writing(self):
        first = tool("book_room", room_name="Conference A", booking_date="2026-12-10",
                     start_time="10:00", end_time="11:00")
        second = tool("book_room", **{**first["args"], "room_name": "Meeting Room C"})
        agent = self.agent(first, second)
        self.assertIn("Meeting Room C", agent.run("Book Conference A or Meeting Room C"))
        self.assertIn("NOT available", agent.client.prompts[1])
        self.assertIn("discarded", agent.run("NO"))
        self.assertEqual(self.scalar("SELECT count(*) FROM bookings"), 3)

    def test_declined_room_lists_and_picks_an_alternative_for_the_same_slot(self):
        agent = self.agent(tool(
            "book_room", room_name="Conference A", booking_date="2026-12-15",
            start_time="16:00", end_time="17:00", attendees=4,
        ))
        self.assertIn("Conference A", agent.run("Book Conference A for me"))
        self.assertIn("discarded", agent.run("NO"))
        options = agent.run("What are the available options other than A?")
        self.assertIn("16:00–17:00", options)
        self.assertNotIn("Conference A", options)
        self.assertIsNone(agent.pending_confirmation())
        self.assertIn("Reply YES", agent.run("You pick"))
        proposal = agent.pending_confirmation()["args"]
        self.assertNotEqual(proposal["room_name"], "Conference A")
        self.assertEqual(proposal["booking_date"], "2026-12-15")
        self.assertEqual(proposal["start_time"], "16:00")
        self.assertEqual(proposal["end_time"], "17:00")
        self.assertEqual(proposal["attendees"], 4)
        self.assertEqual(self.scalar("SELECT count(*) FROM bookings"), 3)
        self.assertIn("booked successfully", agent.run("YES"))

    def test_combined_booking_and_maintenance_requests_require_a_choice(self):
        agent = self.agent()
        for message in (
            "Book Conference B and also raise a ticket for a broken light.",
            "Create a maintenance ticket for the broken light, then reserve Conference B.",
        ):
            with self.subTest(message=message):
                reply = agent.run(message)
                self.assertIn("book a room and raise a maintenance ticket", reply)
                self.assertIn("handle first", reply)
                self.assertIsNone(agent.pending_confirmation())
        self.assertIn("no pending request", agent.run("YES"))
        self.assertEqual(self.scalar("SELECT count(*) FROM bookings"), 3)
        self.assertEqual(self.scalar("SELECT count(*) FROM maintenance_tickets"), 3)

    def test_booking_followups_keep_details_without_model_help(self):
        agent = self.agent({"room_request": {"attendees": 5}})
        self.assertIn("date, start time, and end time", agent.run("i need a meeting room for 5 people"))
        self.assertIn("end time", agent.run("tomorrow 10AM"))
        self.assertIn("still collecting", agent.run("Yes"))
        self.assertIn("end time", agent.run("what is missing"))
        self.assertIsNone(agent.pending_confirmation())
        proposal = agent.run("10:00 AM to 12:00PM")
        self.assertIn("10:00–12:00 for 5 people", proposal)
        self.assertNotIn("Conference A", proposal)
        self.assertEqual(self.scalar("SELECT count(*) FROM bookings"), 3)
        self.assertIn("booked successfully", agent.run("YES!"))
        self.assertEqual(self.scalar("SELECT count(*) FROM bookings"), 4)
        self.assertEqual(len(agent.client.prompts), 1)

    def test_single_end_time_and_revised_confirmation(self):
        agent = self.agent({"room_request": {"attendees": 5}})
        agent.run("I need a room")
        agent.run("tomorrow 10AM")
        self.assertIn("end time", agent.run("9 AM"))
        self.assertIn("10:00–12:00", agent.run("12:00PM"))
        previous = agent.pending_confirmation()["id"]
        self.assertIn("10:00–13:00", agent.run("change end time to 1 PM", confirmation_id=previous))
        self.assertIn("changed", agent.run("YES", confirmation_id=previous))
        self.assertEqual(self.scalar("SELECT count(*) FROM bookings"), 3)

    def test_named_room_conflict_returns_verified_choices(self):
        agent = self.agent({"room_request": {
            "room_name": "Conference A", "attendees": 5, "booking_date": "2026-12-10",
            "start_time": "10:00", "end_time": "12:00",
        }})
        self.assertIn("NOT available", agent.run("I need Conference A tomorrow from 10 to 12"))
        self.assertIsNone(agent.pending_confirmation())
        self.assertIn("Meeting Room C is available", agent.run("Use Meeting Room C"))
        self.assertEqual(agent.pending_confirmation()["args"]["attendees"], 5)

    def test_declining_proposal_preserves_slot_and_headcount(self):
        agent = self.agent(tool(
            "book_room", room_name="Meeting Room F", booking_date="2026-12-10",
            start_time="10:00", end_time="12:00", attendees=4,
        ))
        agent.run("Book Meeting Room F tomorrow from 10 to 12")
        previous = agent.pending_confirmation()["id"]
        self.assertIn("kept your date", agent.run("NO", confirmation_id=previous))
        self.assertIn("still collecting", agent.run("YES"))
        self.assertIsNone(agent.pending_confirmation())
        proposal = agent.run("I want to book meeting room I")
        self.assertIn("Meeting Room I is available", proposal)
        self.assertIn("10:00–12:00 for 4 people", proposal)
        self.assertIn("changed", agent.run("YES", confirmation_id=previous))
        self.assertEqual(self.scalar("SELECT count(*) FROM bookings"), 3)
        self.assertIn("booked successfully", agent.run(
            "YES", confirmation_id=agent.pending_confirmation()["id"],
        ))

    def test_unavailable_room_change_retires_old_proposal_and_keeps_slot(self):
        with db.get_connection(write=True) as connection:
            connection.execute("""
                INSERT INTO bookings(employee_id, room_id, booking_date, start_time, end_time)
                SELECT 2, room_id, '2026-12-10', '10:00', '12:00'
                FROM rooms WHERE room_name = 'Meeting Room I'
            """)
        agent = self.agent(tool(
            "book_room", room_name="Meeting Room F", booking_date="2026-12-10",
            start_time="10:00", end_time="12:00", attendees=4,
        ))
        agent.run("Book Meeting Room F tomorrow from 10 to 12")
        previous = agent.pending_confirmation()["id"]
        reply = agent.run("Can i book meeting room I ?", confirmation_id=previous)
        self.assertIn("Meeting Room I: Room is NOT available", reply)
        self.assertIn("10:00–12:00", reply)
        self.assertIn("Meeting Room F", reply)
        self.assertIsNone(agent.pending_confirmation())
        self.assertIn("kept your date", agent.run("NO"))
        self.assertIn("Meeting Room I: Room is NOT available", agent.run("I want to book meeting room I"))
        self.assertIn("10:00–12:00 for 4 people", agent.run("What about Meeting Room F?"))
        self.assertEqual(len(agent.client.prompts), 1)
        self.assertEqual(self.scalar("SELECT count(*) FROM bookings"), 4)

    def test_validation_and_ownership(self):
        agent = self.agent(tool("cancel_booking", booking_id=1, employee_id=1),
                           tool("cancel_booking", booking_id=1), employee=2)
        self.assertIn("under your account", agent.run("Could you cancel booking 1?"))
        self.assertIsNone(agent.pending_confirmation())
        self.assertIn("failed validation", agent.client.prompts[1])

    def test_maintenance_change_and_duplicate(self):
        proposal = tool("create_maintenance_ticket", issue_description="Window jammed", room_name="Conference A")
        agent = self.agent(proposal, proposal, tool("update_ticket_status", ticket_id=4, new_status="resolved"))
        self.assertIn("YES", agent.run("Report a jammed window in Conference A"))
        self.assertIn("created successfully", agent.run("YES"))
        agent.run("Report the same issue in Conference A")
        self.assertIn("already exists", agent.run("YES"))
        agent.run("Resolve the ticket")
        self.assertIn("updated", agent.run("YES"))
        self.assertEqual(self.scalar("SELECT count(*) FROM maintenance_tickets"), 4)

    def test_maintenance_aliases_and_rephrased_ac_report_reuse_seeded_ticket(self):
        description = "air conditioning in conf room A is not working"
        agent = self.agent(
            tool("create_maintenance_ticket", issue_description=description),
            tool("create_maintenance_ticket", issue_description="AC is not working"),
            tool("create_maintenance_ticket", issue_description="AC is leaking"),
        )
        self.assertIn("Reply YES", agent.run(description))
        self.assertEqual(agent.pending_confirmation()["args"]["room_name"], "Conference A")
        self.assertIn("already exists. Ticket ID: 1", agent.run("YES"))
        self.assertIn("Which room", agent.run("AC is not working"))
        self.assertIn("Reply YES", agent.run("Conference room A"))
        self.assertIn("already exists. Ticket ID: 1", agent.run("YES"))
        self.assertEqual(self.scalar("SELECT count(*) FROM maintenance_tickets"), 3)
        self.assertIn("Reply YES", agent.run("AC is leaking in Conference A"))
        self.assertIn("created successfully", agent.run("YES"))

    def test_maintenance_requires_room_after_booking(self):
        agent = self.agent(
            tool("book_room", room_name="Conference A", booking_date="2026-12-15",
                 start_time="10:00", end_time="11:00"),
            tool("create_maintenance_ticket", issue_description="AC is not working",
                 room_name="Conference A"),
        )
        agent.run("Book Conference A on December 15 from 10 to 11")
        agent.run("YES")
        self.assertIn("Which room", agent.run("AC is not working"))
        self.assertIsNone(agent.pending_confirmation())
        self.assertIn("Which room", agent.run("YES"))
        self.assertEqual(self.scalar("SELECT count(*) FROM maintenance_tickets"), 3)
        self.assertIn("Meeting Room I", agent.run("in Meeting Room I"))
        self.assertIn("AC is not working", agent.confirmation_text(agent.pending_confirmation()))
        self.assertIn("created successfully", agent.run("YES"))
        self.assertEqual(self.scalar("""
            SELECT count(*) FROM maintenance_tickets JOIN rooms USING (room_id)
            WHERE room_name = 'Meeting Room I' AND issue_description = 'AC is not working'
        """), 1)
        with self.assertRaises(sqlite3.IntegrityError), db.get_connection() as connection:
            connection.execute(
                "INSERT INTO maintenance_tickets(employee_id, issue_description) VALUES (1, 'No room')"
            )

    def test_booking_lookup_during_maintenance_is_account_scoped(self):
        agent = self.agent(tool("create_maintenance_ticket", issue_description="Light is not working"))
        agent.run("Light is not working in our meeting room")
        listing = agent.run("What room is booked on my name")
        self.assertIn("Booking 1 · Conference A", listing)
        self.assertNotIn("Conference B", listing)
        self.assertIsNone(agent.pending_confirmation())
        self.assertIn("wasn’t found under your account", agent.run("booking 2"))
        proposal = agent.run("the room booked under my name")
        self.assertIn("Conference A", proposal)
        self.assertIn("Light is not working", proposal)
        self.assertEqual(self.scalar("SELECT count(*) FROM maintenance_tickets"), 3)
        self.assertIn("created successfully", agent.run("YES"))

    def test_ticket_lookup_after_empty_bookings_reads_current_account(self):
        with db.get_connection(write=True) as connection:
            connection.execute("""
                INSERT INTO maintenance_tickets(employee_id, customer_id, room_id, issue_description, status)
                VALUES (7, 'EMP007', 1, 'Window latch is loose', 'open')
            """)
        agent = self.agent(employee=7)
        self.assertIn("no confirmed room bookings", agent.run("what rooms are booked under my name"))
        reply = agent.run("are there any maintenance tickets?")
        self.assertIn("Ticket 4 · open · Conference A · Window latch is loose", reply)
        self.assertNotIn("Air conditioning", reply)
        self.assertIn("wasn’t found under your account", agent.run("What is the status of ticket 1?"))
        self.assertIn("no resolved maintenance tickets", agent.run("show my resolved tickets"))
        self.assertIn("Ticket 4 · open", agent.run("check ticket 4"))
        self.assertEqual(agent.client.prompts, [])

    def test_ticket_changes_require_confirmation_during_another_draft(self):
        agent = self.agent(tool("create_maintenance_ticket", issue_description="New light issue"))
        agent.run("Report a new light issue")
        self.assertIn("under your account", agent.run("Cancel ticket 2"))
        self.assertIn("Reply YES", agent.run("Mark ticket 1 as resolved"))
        self.assertIn("Ticket 1 · open", agent.run("Check ticket 1"))
        self.assertIn("updated", agent.run("YES"))
        self.assertIn("Ticket 1 · resolved", agent.run("Check ticket 1"))
        self.assertIn("Which room", agent.run("What is missing?"))

    def test_ambiguous_booked_room_reference_asks_which_booking(self):
        agent = self.agent(tool("create_maintenance_ticket", issue_description="Broken light"))
        with db.get_connection(write=True) as connection:
            connection.execute("""
                INSERT INTO bookings(employee_id, room_id, booking_date, start_time, end_time)
                VALUES (1, 2, '2026-12-12', '10:00', '11:00')
            """)
            connection.execute("UPDATE bookings SET status = 'cancelled' WHERE booking_id = 3")
        agent.run("Report a broken light")
        listing = agent.run("the room booked under my name")
        self.assertIn("Booking 4 · Conference B", listing)
        self.assertIn("Booking 1 · Conference A", listing)
        self.assertIsNone(agent.pending_confirmation())
        self.assertIn("Conference B", agent.run("use booking 4"))
        self.assertIn("Booking 1 · Conference A", agent.run("show my bookings"))
        self.assertIn("Conference B", agent.confirmation_text(agent.pending_confirmation()))

    def test_memory_replacement_and_forget_across_three_dates(self):
        first = self.agent(tool("update_memory", memory_type="preference", memory_value="Prefers Conference B"))
        self.assertIn("YES", first.run("Remember Conference B"))
        self.assertIn("updated", first.run("YES"))
        second = self.agent(tool("get_employee_memory"), tool("forget_memory", memory_type="past_event"),
                            day="2026-12-10")
        memories = second.run("What do you remember?")
        self.assertIn("Prefers Conference B", memories)
        self.assertNotIn("Prefers Conference A", memories)
        self.assertIn("Previously reported AC issue", memories)
        second.run("Forget my past events")
        self.assertIn("Rows affected: 1", second.run("YES"))
        self.assertTrue(second.clear_history)
        seed()
        third = self.agent(day="2026-12-11")
        self.assertNotIn("AC issue", third.run("What do you remember about me?"))

    def test_trims_history_and_rejects_oversized_current_message(self):
        agent = self.agent({"reply": "How can I help?"})
        history = [{"role": "user", "content": "older " * 1000}] * 15
        self.assertEqual(agent.run("Hi", history), "How can I help?")
        self.assertTrue(agent.context_cuts[0]["removed"])
        self.assertIn("exceeds the context limit", agent.run("long " * 4000))
        self.assertEqual(len(agent.client.prompts), 1)

    def test_malformed_model_output_recovers(self):
        agent = self.agent("broken json", {"reply": "What date and time?"})
        self.assertIn("date and time", agent.run("Book Conference B"))
        self.assertIn("failed validation", agent.client.prompts[1])


if __name__ == "__main__":
    unittest.main()
